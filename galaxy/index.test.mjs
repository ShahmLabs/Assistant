import {test} from 'node:test';
import {EventEmitter} from 'node:events';
import {keypad,locate,toolbar,iconCell,screenAction,checkedTap} from './keypad.mjs';
import {validate} from './actions.mjs';
import assert from 'node:assert/strict';
import {adbAction,advertisedPort,galaxyPort,reconnectGalaxy,observeAction,startLauncher,bridge,launchApp,openApp,swipeSteps,voiceSwipe} from './index.mjs';

test('Loop ADB takes priority only on the bound host with a matching serial',async()=>{
  const binding={adbService:'adb-test-abc',tailnetIp:'100.64.0.1'};
  const run=async (...args)=>{
    if (args[0]==='devices') return '100.64.0.1:43210\tdevice\n100.64.0.2:5555\tdevice\n100.64.0.1:5555\tdevice\n';
    assert.deepEqual(args,['-s','100.64.0.1:5555','shell','getprop','ro.serialno']);
    return 'test';
  };
  assert.equal(await galaxyPort(binding,run),5555);
  assert.equal(await galaxyPort({...binding,adbService:'adb-other-abc'},run),undefined);
});

test('direct ADB checks the lock, foreground and bounds before sending input',async()=>{
  let windows='showing=false\ninputRestricted=false\ncur=1080x2340\nmCurrentFocus=Window{1 u0 example.app/.Main}';
  const sent=[];
  const shell=async (...args)=>args[0].startsWith('dumpsys ')?windows:sent.push(args);
  const tap={action:'tap',package:'example.app',x:32,y:40};
  assert.deepEqual(await adbAction({action:'status'},shell),{state:'ready',foreground:tap.package,size:'1080x2340'});
  assert.equal((await adbAction(tap,shell)).state,'dispatched');
  assert.equal((await adbAction({...tap,x:1080},shell)).state,'out_of_bounds');
  assert.equal((await adbAction({...tap,package:'other.app'},shell)).state,'wrong_app');
  windows=windows.replace('example.app','com.android.settings');
  assert.equal((await adbAction({...tap,package:'com.android.settings'},shell)).state,'wrong_app');
  windows=windows.replace('showing=false','showing=true');
  assert.equal((await adbAction({action:'home'},shell)).state,'locked');
  assert.deepEqual(sent,[['input','tap','32','40']]);
});

test('Loop ADB reconnects and checks identity before any phone action',async()=>{
  const binding={adbService:'adb-test-abc',tailnetIp:'100.64.0.1'};
  for (const stale of [true,false]) {
    let connected=false;
    const run=async (...args)=>{
      if (args[0]==='devices') return stale?'100.64.0.1:5555\tdevice\n':'';
      assert.equal(args[1],'100.64.0.1:5555');
      if (args[0]==='connect') {connected=true;return;}
      assert.deepEqual(args.slice(2),['shell','getprop','ro.serialno']);
      if (!connected) throw Object.assign(Error(),{stderr:'error: closed'});
      return 'test';
    };
    assert.equal(await galaxyPort(binding,run,async()=>true),5555);
    assert.ok(connected);
  }
});

test('a timed-out Galaxy identity check retries once and still rejects a different phone',async()=>{
  const binding={adbService:'adb-test-abc',tailnetIp:'100.64.0.1'};
  let attempts=0;
  const run=async (...args)=>{
    if (args[0]==='devices') return '100.64.0.1:5555\tdevice\n';
    if (args[0]==='connect') return;
    assert.deepEqual(args,['-s','100.64.0.1:5555','shell','getprop','ro.serialno']);
    if (++attempts===1) throw Object.assign(Error('timeout'),{timedOut:true});
    return 'other';
  };
  assert.equal(await galaxyPort(binding,run),undefined);
  assert.equal(attempts,2);
});

test('launch uses the resolved activity of the requested package only',async()=>{
  for (const component of ['example.app/.Main','other.app/.Main','example.app/.Main;bad','No activity found']) {
    const calls=[];
    const result=await startLauncher('example.app',async (...args)=>{
      calls.push(args);
      return args[0]==='cmd' ? 'priority=0\n'+component+'\n' : 'Status: ok\n';
    });
    if (component==='example.app/.Main') {
      assert.equal(result.state,'dispatched');
      assert.deepEqual(calls[1].slice(-2),['-n',component]);
    } else {
      assert.equal(result.state,'failed');
      assert.equal(calls.length,1);
    }
  }
});

test('voice actions stop on final failure or unchanged reads, not progress',()=>{
  const button={},status={action:'status'},ready={state:'ready',foreground:'example.app'};
  observeAction(button,status,{state:'unavailable'});
  observeAction(button,status,ready);
  observeAction(button,{action:'tap'},{state:'dispatched'});
  observeAction(button,status,ready);
  assert.equal(button.stopped,undefined);
  observeAction(button,status,ready);
  assert.equal(button.stopped.action,'status');
  const failed={};
  observeAction(failed,{action:'open'},{state:'failed',retry:false});
  assert.equal(failed.stopped.result.state,'failed');
});

test('launch verifies the actual foreground and never replays an ambiguous action',async()=>{
  const app={label:'Example',packageName:'example.app',launchable:true,enabled:true};
  const visible={state:'ready',foreground:app.packageName};
  const other={state:'ready',foreground:'example.other'};
  for(const [states,expected,opens] of [
    [[visible],/already open/,0], [[{state:'locked'}],/Unlock/,0],
    [[other,{state:'failed'},other,visible],/Opened/,1],
    [[other,{state:'unavailable'},other,{state:'dispatched'},visible],/Opened/,2],
    [[other,{state:'unavailable'},other,{state:'unavailable'},other,other,other],/unavailable/,2],
    [[other,{state:'unavailable'},visible],/already open/,1],
    [[other,{state:'unavailable'},{state:'locked'}],/Unlock/,1],
    [[other,{state:'dispatched'},other,other,other],/couldn’t confirm/,1]
  ]) {
    let count=0;
    const result=await launchApp(app,async p=>{
      if(p.action==='open') count++;
      return states.shift();
    });
    assert.match(result,expected);
    assert.equal(count,opens);
  }
});

test('compound launch waits for focus and never reports a launcher as locked',async()=>{
  const command={action:'open',package:'example.player'};
  const home={state:'ready',foreground:'example.home'};
  const visible={state:'ready',foreground:command.package};
  const replies=[home,{state:'unavailable'},home,{state:'dispatched'},visible];
  const calls=[];
  assert.deepEqual(await openApp(command,async p=>{
    calls.push(p.action);
    return replies.shift();
  }),{state:'verified',foreground:command.package});
  assert.deepEqual(calls,['status','open','status','open','status']);
  for (const [value,reason] of [[home,/Wrong foreground app/],[{state:'locked'},/Galaxy is locked/],[{state:'unavailable'},/status unavailable/]]) {
    await assert.rejects(screenAction({action:'find',package:command.package},null,null,async()=>value),reason);
  }
});

test('mobile screen lookup stays on the verified foreground and needs no ADB port',async()=>{
  const pkg='example.reader';
  const params={action:'find',package:pkg,label:'Search'};
  const calls=[];
  const send=async command=>{
    calls.push(command.action);
    if (command.action==='status') return {state:'ready',size:'1080x2340',foreground:pkg,transport:'shizuku'};
    assert.deepEqual(command,{action:'controls',package:pkg,keypad:false});
    return {state:'ready',controls:'<node package="example.reader" enabled="true" password="false" clickable="true" text="Search" bounds="[0,0][100,200]" />'};
  };
  assert.deepEqual(await screenAction(params,{},undefined,send),{state:'found',x:50,y:100});
  assert.deepEqual(calls,['status','controls','status']);
  await assert.rejects(screenAction(params,{},undefined,async()=>({state:'ready',foreground:pkg})),/No verified/);
});

test('voice scroll maps page direction to finger motion and limits repeated batches',()=>{
  const gesture={action:'swipe',package:'example.reader',direction:'down',count:2};
  const button={words:'Open Reader, scroll down three times, then open notes.',swipes:1};
  const ordered={words:'Go to Library and scroll down twice'};
  assert.throws(()=>voiceSwipe(ordered,gesture),/before scrolling/);
  assert.throws(()=>voiceSwipe({...ordered,tappedApp:'other.app'},gesture),/before scrolling/);
  assert.equal(voiceSwipe({...ordered,tappedApp:gesture.package},gesture).direction,'up');
  assert.deepEqual(voiceSwipe(button,gesture),{...gesture,direction:'up'});
  assert.throws(()=>voiceSwipe({...button,swipes:2},gesture),/exceeded/);
  assert.throws(()=>voiceSwipe({words:'scroll up twice',swipes:2},gesture),/exceeded/);
  assert.equal(voiceSwipe({words:'Scroll up 2 times'},{...gesture,direction:'left'}).direction,'down');
  for (const words of ['Swipe down twice','Scroll down then swipe up','Do not scroll down','Scroll down or right'])
    assert.equal(voiceSwipe({words},gesture),gesture);
});

test('counted swipes send individual gestures and stop on focus loss or cancellation',async()=>{
  const gesture={action:'swipe',package:'example.player',direction:'up'};
  const params={...gesture,count:3};
  assert.ok(validate(params));
  for (const count of [0,11,1.5,'3']) assert.ok(!validate({...params,count}));
  assert.ok(!validate({action:'open',package:gesture.package,count:2}));
  const calls=[];
  const result=await swipeSteps(params,async p=>{
    calls.push(p);
    return {state:calls.length===1?'dispatched':'wrong_app'};
  });
  assert.deepEqual(calls,[gesture,gesture]);
  assert.deepEqual(result,{state:'wrong_app',completed:1,retry:false});
  const stop=new AbortController();
  await assert.rejects(swipeSteps(params,async()=>{stop.abort();return {state:'dispatched'};},stop.signal),{name:'AbortError'});
});

test('voice launch is restricted to launcher entries and requires a live connection',async ()=>{
  let dispose;
  bridge({registerHttpRoute(){},registerTool(){},lifecycle:{onDispose(f){dispose=f;}}},
    {key:'0'.repeat(64),nodeId:'test'},async()=>true);
  const key=Symbol.for('assistant.galaxy.launch');
  try {
    await assert.rejects(globalThis[key]({packageName:'com.example.test',enabled:true}),/Invalid launcher/);
    const offline=await globalThis[key]({label:'Sample',packageName:'com.example.sample',enabled:true,launchable:true},AbortSignal.timeout(50));
    assert.match(offline,/No launch was sent/);
  } finally {dispose();}
  assert.equal(globalThis[key],undefined);
});

test('active Galaxy transport works without multicast only for the bound serial and IP',async ()=>{
  const binding={adbService:'adb-test-abc',tailnetIp:'100.64.0.1'};
  const run=async (...args)=>{
    if (args[0]==='devices') return '100.64.0.2:12345\tdevice\n100.64.0.1:43210\tdevice\n100.64.0.1:23456\toffline\n';
    assert.deepEqual(args,['-s','100.64.0.1:43210','shell','getprop','ro.serialno']);
    return 'test\n';
  };
  assert.equal(await galaxyPort(binding,run),43210);
  assert.equal(await galaxyPort({...binding,adbService:'adb-testing-abc'},run),undefined);
});

test('phone reports recover rotated ports only on the paired Galaxy',async ()=>{
  const binding={adbService:'adb-test-abc',tailnetIp:'100.64.0.1'};
  let devices='',serial='test';
  const connections=[];
  const run=async (...args)=>{
    if (args[0]==='devices') return devices;
    if (args[0]==='-s') {
      assert.deepEqual(args.slice(2),['shell','getprop','ro.serialno']);
      return serial;
    }
    connections.push(args);
  };
  for (const port of ['0','65536','1234:5555','12345\n','192.0.2.1:12345'])
    assert.equal(await reconnectGalaxy(binding,port,run),false);
  assert.equal(await reconnectGalaxy(binding,'42001',run),true);
  devices='100.64.0.1:42001\tdevice\n';
  assert.equal(await reconnectGalaxy(binding,'42001',run),true);
  assert.equal(await reconnectGalaxy(binding,'42002',run),true);
  serial='other';
  assert.equal(await reconnectGalaxy(binding,'42003',run),false);
  assert.deepEqual(connections,[['connect','100.64.0.1:42001'],['connect','100.64.0.1:42002'],
    ['connect','100.64.0.1:42003'],['disconnect','100.64.0.1:42003']]);
});

test('discovery requires a unique TLS connection port for the bound service',async ()=>{
  const line='adb-test\t_adb-tls-connect._tcp\t192.0.2.1:42001';
  const choose=(records,probe=async()=>true)=>advertisedPort(records,'adb-test','100.64.0.1',probe);
  assert.equal(await choose(line+'\r\n'+line),42001);
  const renamed=line.replace('test','test (2)').replace('42001','42002');
  assert.equal(await choose(line+'\n'+renamed,async(host,port)=>{
    assert.equal(host,'100.64.0.1');
    return port===42002;
  }),42002);
  assert.equal(await choose(line+'\n'+renamed),undefined);
  assert.equal(await choose(line,async()=>false),undefined);
  for (const invalid of [line.replace('test','other'),line.replace('connect','pairing'),
      line.replace('42001','99999'),line.replace('42001','1023'),line+'\n'+line.replace('42001','42002')])
    assert.equal(await choose(invalid),undefined);
});

test('only signed-in interactive requests can reach Galaxy dispatch',async ()=>{
  let factory;
  bridge({registerHttpRoute(){},registerTool(f){factory=f;}},{key:'0'.repeat(64),nodeId:'test'},async()=>true);
  const chat={messageChannel:'webchat',senderIsOwner:true,requesterSenderId:'owner',conversationReadOrigin:'delegated'};
  const status=ctx=>factory(ctx).execute('read',{action:'status'});
  for(const ctx of [chat,{conversationReadOrigin:'direct-operator'}])
    await assert.rejects(status(ctx),/No live Termux/);
  for(const overrides of [{senderIsOwner:false},{requesterSenderId:undefined},{messageChannel:'external'},
    {backgroundRun:{}},{memoryFlush:{}},{inputProvenance:{kind:'inter_session'}},
    {inputProvenance:{kind:'internal_system'}},{inputProvenance:{kind:'external_user',sourceTool:'sessions_send'}}])
    await assert.rejects(status({...chat,...overrides}),/signed-in/);
});

test('calculator uses visible button bounds and reads only an unambiguous numeric display',()=>{
  const pkg='example.calculator';
  const node=(text,kind='Button')=>'<node class="android.widget.'+kind+'" package="'+pkg+'" enabled="true" clickable="true" text="'+text+'" bounds="[20,32][60,52]"/>';
  const xml=[...'0123456789+C=×÷−'].map(k=>node(k)).join('');
  const pad=keypad(xml+node('42 Calculation result','EditText'),pkg);
  assert.equal(pad.display,'42');
  assert.deepEqual(pad.keys.get('*'),{x:40,y:42});
  assert.throws(()=>keypad(xml+node('9'),pkg));
  assert.throws(()=>keypad(xml,'example.other'));
  assert.equal(keypad(xml+node('8+2','EditText'),pkg).display,undefined);
  const input=expression=>validate({action:'calculate',package:pkg,expression});
  assert.ok(input('3*14'));
  assert.ok(input('12 + 7'));
  for(const invalid of ['1 2+3','2 + + 3','1\t+2','1;2','', '1+2=', '1+'.repeat(20)+'9']) assert.equal(input(invalid),false);
});

test('screen lookup returns only unambiguous visible labels in the requested app',()=>{
  const xml='<node package="example.app" enabled="true" password="false" content-desc="Search" bounds="[20,32][60,52]"/>';
  assert.deepEqual(locate(xml,'example.app','search'),{state:'found',x:40,y:42});
  assert.equal(locate(xml+xml,'example.app','Search').state,'ambiguous');
  const button=xml.replace('Search','Open or Search').replace('enabled=', 'clickable="true" resource-id="example.app:id/search_field" enabled=');
  assert.equal(locate(button,'example.app','Search').state,'found');
  assert.equal(locate(button,'example.app','Open').state,'not_found');
  assert.equal(locate(button+button,'example.app','Search').state,'ambiguous');
  assert.equal(locate(button+button+xml,'example.app','Search').state,'found');
  for (const other of [xml.replace('false','true'),xml.replace('example.app','example.other'),xml.replace('Search','Search results')])
    assert.equal(locate(other,'example.app','Search').state,'not_found');
});

test('label taps and control discovery use only visible foreground controls',()=>{
  const pkg='example.app';
  const tap={action:'tap',package:pkg,label:'Next'};
  assert.ok(validate(tap));
  assert.ok(validate({action:'find',package:pkg}));
  assert.ok(validate({...tap,x:1,y:2}));
  assert.ok(!validate({...tap,x:1}));
  assert.ok(!validate({...tap,y:2}));
  assert.ok(validate({action:'open',package:pkg,label:'Player'}));
  const match={state:'found',x:1,y:2};
  assert.deepEqual(checkedTap(pkg,match,1,2),{action:'tap',package:pkg,x:1,y:2});
  assert.throws(()=>checkedTap(pkg,match,1,3),/No tap sent/);
  assert.ok(!validate({...tap,label:''}));
  const node='<node package="example.app" enabled="true" clickable="true" password="false" text="Next" bounds="[0,0][32,48]"/>';
  const xml=node+node.replace('Next','Secret').replace('false','true')+
    node.replace('Next','Draft').replace('text=', 'class="android.widget.EditText" text=')+
    node.replace('Next','Hidden').replace('text=', 'visible-to-user="false" text=')+
    node.replace('text="Next"', 'resource-id="example.app:id/forward"');
  assert.deepEqual(locate(xml,pkg),{state:'controls',labels:['Next','forward']});
  assert.equal(locate(xml,pkg,'forward').state,'found');
  assert.equal(locate(xml,pkg,'Draft').state,'not_found');
});

test('visual lookup requires one unlabeled toolbar and a unique, evenly spaced icon',()=>{
  const xml='<node package="test.app" class="android.view.ViewGroup" enabled="true" password="false" clickable="false" bounds="[400,200][500,600]"/>';
  const bar=toolbar(xml,'test.app');
  assert.equal(toolbar(xml+xml,'test.app'),undefined);
  assert.equal(toolbar(xml,'other.app'),undefined);
  assert.equal(toolbar(xml.replace('false','true'),'test.app'),undefined);
  const icons=['Back','Comment','Save','unknown'];
  assert.deepEqual(iconCell(bar,icons,'Comments'),{x:400,y:300,w:100,h:100});
  assert.equal(iconCell(bar,icons,'unknown'),undefined);
  assert.equal(iconCell(bar,icons.slice(1),'Save'),undefined);
  assert.equal(iconCell(bar,['Back','Back','Save','More'],'Back'),undefined);
});

test('Side button authorization is scoped to its live run and does not apply to background tasks',async()=>{
  let factory;
  bridge({registerHttpRoute(){},registerTool(f){factory=f;}},{key:'0'.repeat(64),nodeId:'test'},async()=>true);
  const key=Symbol.for('assistant.galaxy.buttonRun');
  const live={runId:'active',sessionKey:'phone'};
  const button={targets:['example.app']};
  globalThis[key]=ctx=>ctx.runId===live.runId && ctx.sessionKey===live.sessionKey && button;
  try {
    const status=ctx=>factory(ctx).execute('test',{action:'status'});
    const send=p=>factory(live).execute('test',p);
    await assert.rejects(send({action:'swipe',direction:'up'}),/action, package, direction/);
    await assert.rejects(send({action:'open',package:'example.other'}),/outside/);
    await assert.rejects(send({action:'tap',package:'example.app',x:40,y:42}),/Use find/);
    button.lookupBlocked=true;
    await assert.rejects(send({action:'open',package:'example.app'}),/Lookup stopped/);
    delete button.lookupBlocked;
    await assert.rejects(status(live),/No live Termux/);
    for (const changed of [{runId:'old'},{sessionKey:'other'},{backgroundRun:{}},{inputProvenance:{kind:'internal_system'}}])
      await assert.rejects(status({...live,...changed}),/signed-in/);
  } finally {delete globalThis[key];}
});

test('a tool request between Termux polls waits for the next poll and is sent once',async()=>{
  let handler,tool;
  const key='a'.repeat(64);
  bridge({
    registerHttpRoute(route){handler=route.handler;},
    registerTool(factory){tool=factory({conversationReadOrigin:'direct-operator'});}
  },{key,nodeId:'test'},async()=>true);
  async function post(msg) {
    const req=Object.assign([JSON.stringify(msg)],{method:'POST',headers:{authorization:'Bearer '+key}});
    const res=new EventEmitter();
    res.writeHead=status=>{res.status=status;};
    res.end=data=>{res.data=data && JSON.parse(data);};
    await handler(req,res);
    return res;
  }
  const controller=new AbortController();
  const cancelled=tool.execute('cancelled',{action:'home'},controller.signal);
  controller.abort();
  await assert.rejects(cancelled,{name:'AbortError'});
  const pending=tool.execute('next',{action:'status'});
  const poll=await post({op:'poll'});
  assert.equal(poll.status,200);
  assert.deepEqual(poll.data.params,{action:'status'});
  const result={id:poll.data.id,result:{state:'ready'}};
  assert.equal((await post(result)).status,204);
  assert.equal((await pending).details.state,'ready');
  assert.equal((await post(result)).status,410);
});
