import {test} from 'node:test';
import assert from 'node:assert/strict';
import {advertisedPort,bridge,launchApp} from './index.mjs';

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

test('discovery requires a unique TLS connection port for the bound service',async ()=>{
  const line='adb-test\t_adb-tls-connect._tcp\t192.0.2.1:42001';
  const choose=(records,probe=async()=>true)=>advertisedPort(records,'adb-test','192.0.2.1',probe);
  assert.equal(await choose(line+'\r\n'+line),42001);
  const renamed=line.replace('test','test (2)').replace('42001','42002');
  assert.equal(await choose(line+'\n'+renamed,async(host,port)=>{
    assert.equal(host,'192.0.2.1');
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
