import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PassThrough } from 'node:stream';
import { once } from 'node:events';
import { mkdirSync, mkdtempSync, writeFileSync, unlinkSync, rmdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { zstdCompressSync } from 'node:zlib';
import { selectContext, reader, shortVoiceRequest, localClock, stopCommand, registerTurns, consult } from './turns.mjs';
import { registerSpeaker, needsProgress, localLaunch, mentionedApps, latest, voiceApp, streamReply } from './speaker.mjs';
import plugin, { createBridge, phrases } from './index.mjs';

test('Home Link checks the release before advertising or streaming it and closes interrupted downloads', async () => {
  const previous=process.env.OPENCLAW_STATE_DIR;
  const dir=mkdtempSync(join(tmpdir(),'home-link-'));
  const packages=join(dir,'packages'), apk=join(packages,'WakeSpeaker.apk');
  mkdirSync(packages);
  writeFileSync(apk,Buffer.alloc(256*1024));
  const version=apk+'.version';
  let handler, release, source;
  try {
    process.env.OPENCLAW_STATE_DIR=join(dir,'state');
    registerSpeaker({
      registerHttpRoute(route) { if (route.path.endsWith('/app.apk')) handler=route.handler; },
      lifecycle:{onDispose(fn){release=fn;}}
    });
    async function check(method,expected) {
      const response=new PassThrough();
      let status,headers;
      response.writeHead=(code,values)=>{status=code;headers=values;return response;};
      assert.equal(await handler({method},response),true);
      assert.equal(status,expected);
      assert.equal(headers?.['X-Version-Code'],expected===200?'39':undefined);
      assert.equal(response.readableLength,0);
    }
    await check('POST',405);
    await check('HEAD',503);
    for (const value of ['0','39\nbad','2147483648']) {
      writeFileSync(version,value);
      await check('GET',503);
    }
    writeFileSync(version,'39\n');
    unlinkSync(apk);
    await check('HEAD',503);
    await check('GET',503);
    writeFileSync(apk,'');
    await check('HEAD',503);
    writeFileSync(apk,Buffer.alloc(256*1024));
    await check('HEAD',200);
    const response=new PassThrough();
    response.writeHead=(code,headers)=>{
      assert.equal(code,200);
      assert.equal(headers['Content-Length'],256*1024);
    };
    response.once('pipe',file=>{source=file;});
    const closed=once(response,'close');
    response.once('data',()=>response.destroy());
    await handler({method:'GET'},response);
    await closed;
    assert.equal(source.destroyed,true);
  } finally {
    if (source && !source.closed) {
      const closed=once(source,'close');
      source.destroy();
      await closed;
    }
    release?.();
    if (previous===undefined) delete process.env.OPENCLAW_STATE_DIR;
    else process.env.OPENCLAW_STATE_DIR=previous;
    unlinkSync(apk);
    unlinkSync(version);
    rmdirSync(packages);
    rmdirSync(dir);
  }
});

test('Talk detects one prompt over quiet and steady loud backgrounds', async t => {
  let ms;
  const clips = [], warms = [];
  let clock = 0;
  t.mock.method(performance, 'now', () => clock);
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    if (url.endsWith('/warm') || url.endsWith('/listen-start')) warms.push(clock);
    if (url.endsWith('/listen')) clips.push([ms, options.body.length / 48]);
    return new Response(' ');
  });
  for (const floor of [0, 600, 1200]) {
    const bridge = createBridge({runAgentConsult: async () => ({text: ''}), onClearAudio() {}});
    clock = 0;
    await bridge.connect();
    await new Promise(resolve => setImmediate(resolve));
    for (ms = 0; ms < 3000; ms += 20) {
      const frame = Buffer.alloc(960);
      for (let i = 0; i < 480; i++) {
        const phase = 2 * Math.PI * (ms / 1000 + i / 24000);
        const background = floor * (Math.sin(100 * phase) + 0.8 * Math.sin(490 * phase));
        const speech = ms >= 800 && ms < 1800 ? 5500 * Math.sin(720 * phase) : 0;
        frame.writeInt16LE(Math.round(background + speech), i * 2);
      }
      clock = ms + (floor ? 91000 : 0);
      bridge.sendAudio(frame);
    }
    await new Promise(resolve => setImmediate(resolve));
    bridge.close();
    assert.deepEqual(clips.splice(0), [[2260, 1880]]);
    assert.deepEqual(warms.splice(0), floor ? [0, 91940] : [0]);
  }
});

test('voice keeps device calls and observations without replaying speculative narration',()=>{
  let prepare;
  plugin.register({on(name,fn){if(name==='before_model_request') prepare=fn;},
    registerRealtimeVoiceProvider(){},registerHttpRoute(){},lifecycle:{onDispose(){}}});
  const user={role:'user',content:'Locate a visible control'};
  const call={id:'step',function:{name:'galaxy_control',arguments:{action:'status'}}};
  const attempt={role:'assistant',content:'I think the button is near the top.',tool_calls:[call]};
  const observation={role:'tool',tool_call_id:'step',content:'ready'};
  const payload={messages:[user,attempt,observation],tools:[{function:{name:'galaxy_control'}}]};
  function run(kind) {
    return prepare({provider:'awac',messages:[{...user,provenance:{kind}}],payload},{}).payload.messages;
  }
  assert.deepEqual(run('realtime_voice').slice(-2),[{...attempt,content:''},observation]);
  assert.deepEqual(run('external_user').slice(-2),[attempt,observation]);
  assert.ok(attempt.content);
});

test('voice preserves pinned tool definitions required by the gateway',()=>{
  let prepare;
  plugin.register({on(name,fn){if(name==='before_model_request') prepare=fn;},
    registerRealtimeVoiceProvider(){},registerHttpRoute(){},lifecycle:{onDispose(){}}});
  const user={role:'user',content:'Scroll on my phone',provenance:{kind:'realtime_voice'}};
  const properties={action:{enum:['swipe','find']},label:{description:'For find only'}};
  const tool={function:{name:'galaxy_control',parameters:{properties}}};
  const run=tools=>prepare({provider:'awac',messages:[user],payload:{messages:[user],tools}},{}).payload;
  const tools=[tool];
  const original=structuredClone(tools);
  assert.deepEqual(run(tools).tools,original);
  assert.deepEqual(tools,original);
  const other={function:{name:'other'}};
  assert.deepEqual(run([other]).tools,[other]);
});

test('Talk never streams speculative assistant text during a tool-capable consult',async()=>{
  const previous=process.env.OPENCLAW_STATE_DIR;
  const dir=mkdtempSync(join(tmpdir(),'voice-test-'));
  const file=join(dir,'wake-speaker.json');
  writeFileSync(file,'{"session":"agent:main:test"}');
  process.env.OPENCLAW_STATE_DIR=dir;
  try {
    let emit;
    registerTurns({runtime:{events:{onAgentEvent(fn){emit=fn;}}},lifecycle:{onDispose(){}},on(){}});
    const audio=[];
    const event={sessionKey:'agent:main:test',sessionId:'test',runId:'test',ts:Date.now()};
    consult({update:text=>audio.push(text)},()=>{
      emit({...event,stream:'lifecycle',data:{phase:'start'}});
      emit({...event,stream:'assistant',data:{text:'Let me try a different approach.'}});
      emit({...event,stream:'lifecycle',data:{phase:'end'}});
    });
    assert.deepEqual(audio,[]);
  } finally {
    if (previous===undefined) delete process.env.OPENCLAW_STATE_DIR;
    else process.env.OPENCLAW_STATE_DIR=previous;
    unlinkSync(file);
    rmdirSync(dir);
  }
});

test('a newer Talk request cancels a waiting consult and clears its audio',async t=>{
  t.mock.method(globalThis,'fetch',async()=>new Response(''));
  const signals=[], cleared=[];
  const bridge=createBridge({
    onClearAudio:reason=>cleared.push(reason),
    runAgentConsult({signal}) {
      signals.push(signal);
      return new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(signal.reason),{once:true}));
    }
  });
  await bridge.connect();
  try {
    bridge.sendUserMessage('Review my notes');
    await new Promise(resolve=>setImmediate(resolve));
    bridge.sendUserMessage('Search the calendar');
    await new Promise(resolve=>setImmediate(resolve));
    assert.deepEqual(signals.map(s=>s.aborted),[true,false]);
    assert.deepEqual(cleared,['barge-in']);
  } finally {bridge.close();}
});

test('a long bullet pauses once even when synthesis splits it into several phrases',()=>{
  const parts=phrases('2. First sentence. The remainder of the second item continues for several more words.\n3. Next item.',true);
  assert.ok(parts.length>=3);
  assert.deepEqual(parts.filter(p=>p.pause).map(p=>p.text),['First sentence.','Next item.']);
});

test('speak stable text before completion and never replay its prefix', () => {
  const chunks = [];
  const out = reader(text => chunks.push(text));
  out.update('One, two, three, fo');
  assert.deepEqual(chunks,['One, two, three,']);
  out.update('One, two, three, four, five.');
  out.update('One, two, three, four, five.',true);
  assert.deepEqual(chunks,['One, two, three,','four, five.']);
});

test('keep the next numbered item intact and pause at the break', () => {
  const chunks = [];
  const out = reader((text,pause) => chunks.push([text,pause]));
  out.update('First item.\n2. ');
  out.update('First item.\n2. Second item.',true);
  assert.deepEqual(chunks,[['First item.',false],['2. Second item.',true]]);
});

test('only self-contained voice prompts shed history and preserve the gateway tool contract', () => {
  const payload = {messages:[{role:'system'},{role:'user'}],tools:[{}],think:true};
  for (const content of ['What time is it?', 'List the months in order.', 'Count to twenty', 'Can you please count slowly to fifty?', 'Would you please explain photosynthesis?', 'Explain photosynthesis', 'List the first 20 chemical elements', 'List one hundred cities.', 'List 100 cities', 'List me a hundred cities.', 'listening 100 cities']) {
    const short = shortVoiceRequest({content},payload);
    assert.equal(short.tools,payload.tools);
    assert.equal(short.think,false);
    assert.equal(short.messages.length,2);
  }
  for (const content of ['What time is it in London?', 'Count to ten and open Outlook', 'Do it again', 'What is my calendar today?', 'Explain this', 'What is the weather?', 'List 3 files', 'List one hundred cities and open Outlook', 'List 100 contacts', 'listening to 100 cities', 'listening 100 emails']) {
    assert.equal(shortVoiceRequest({content},payload),undefined);
  }
  assert.equal(payload.tools.length,1);
});

test('strip gateway sender metadata only from standalone voice requests', () => {
  const envelope = '[Mon 2026-12-21 18:13 GMT+3] Conversation info: ⟦openclaw:ctx⟧\n```json\n{"sender":{"id":"gateway-owner"}}\n```\n\n';
  const payload = {messages:[{role:'user'}],think:'low'};
  const short = shortVoiceRequest({content:envelope+'list me 100 cities'},payload);
  assert.equal(short.options.voice_list_limit,100);
  assert.equal(short.messages[1].content,'list 125 cities');
  assert.equal(short.think,false);
  assert.equal(shortVoiceRequest({content:envelope+'Open Outlook\nlist me 100 cities'},payload),undefined);
  const command='Open calculator on my phone and do 10 × 25';
  const chat=selectContext(payload,{content:envelope+command},undefined,['com.sec.android.app.popupcalculator']);
  assert.equal(chat.messages.at(-1).content,command);
});

test('scope chat history to one relevant text pair and retain current tool calls', () => {
  const system = {role:'system',content:'policy'};
  const history = [system, {role:'user',content:'Orchids'}, {role:'assistant',content:'Water once a week.'},
    {role:'user',content:'Name cities'}, {role:'assistant',content:'London '.repeat(500),images:['private']}];
  const live = [{role:'assistant',tool_calls:[{id:'a'}]}, {role:'tool',tool_call_id:'a',content:'result'}];
  function select(content) {
    const user = {role:'user',content};
    const meta = {role:'user',content:'Conversation info: ⟦openclaw:ctx⟧'};
    return selectContext({messages:[...history,meta,user,...live]},user).messages;
  }
  assert.deepEqual(select('Open Outlook'),[system,{role:'user',content:'Open Outlook'},...live]);
  assert.deepEqual(select('What time is it?').slice(1,-3),[]);
  const recent = select('Summarize that').slice(1,-3);
  assert.equal(recent.length,2);
  assert.equal(recent[0].content,'Name cities');
  assert.ok(recent[1].content.length <= 1200);
  assert.equal(recent[1].images,undefined);
  assert.deepEqual(select('What did we discuss earlier about orchids?').slice(1,-3),history.slice(1,3));
  assert.deepEqual(select('Earlier discussion about lemons').slice(1,-3),[]);
});

test('short topic follow-ups retain text but never tool output, images or unrelated history',()=>{
  const history=[
    {role:'user',content:'An old private topic'}, {role:'assistant',content:'An old answer'},
    {role:'user',content:'Can you link me an Obsidian file?'},
    {role:'assistant',tool_calls:[{id:'a'}]}, {role:'assistant',content:'I’m checking your notes.'},
    {role:'tool',content:'private note text'},
    {role:'assistant',content:[{type:'text',text:'The note is Work/Plan.md'},{type:'image',data:'private'}]}
  ];
  function prior(content) {
    const user={role:'user',content};
    const result=selectContext({messages:[...history,user]},user).messages;
    if (content==='clickable note link?') assert.match(result[0].content,/obsidian__link_note/);
    else assert.notEqual(result[0].role,'system');
    return result.filter(m=>m.role!=='system').slice(0,-1);
  }
  for (const query of ['clickable note link?', 'Plan details?', 'Explain this']) {
    assert.deepEqual(prior(query),[history[2],{role:'assistant',content:'The note is Work/Plan.md'}]);
  }
  for (const query of ['Open work calendar','Click speed?', 'List ten countries']) assert.deepEqual(prior(query),[]);
});

test('a direct phone result takes precedence over an unrelated prior exchange',()=>{
  const policy={role:'system',content:'policy'};
  const previous=[policy,{role:'user',content:'Who are you?'},{role:'assistant',content:'An assistant.'}];
  const action={request:'Launch my calendar',result:'Android did not confirm the launch.'};
  const question={role:'user',content:'And why is that?'};
  const brief=shortVoiceRequest(question,{messages:previous.concat(question)},new Date(),action);
  assert.equal(brief.messages.length,2);
  assert.deepEqual(JSON.parse(brief.messages[1].content).record,action);
  for(const content of ['Why did it fail and try again?','Is it open now?', 'What time is it in London?'])
    assert.equal(shortVoiceRequest({content},{},new Date(),action),undefined);
  const notice={role:'assistant',content:action.result};
  const user={role:'user',content:action.request};
  for(const history of [previous,[...previous,notice]]) {
    assert.deepEqual(selectContext({messages:[...history,question]},question,action).messages,
      [policy,user,notice,question]);
  }
  assert.deepEqual(selectContext({messages:[...previous,notice,question]},question).messages,
    [policy,notice,question]);
  const fresh={role:'user',content:'Describe a sunflower.'};
  assert.deepEqual(selectContext({messages:[...previous,fresh]},fresh,action).messages,[policy,fresh]);
});

test('speak the full answer beyond the previous character limit', () => {
  const chunks = [];
  const output = reader(piece=>chunks.push(piece));
  const text = 'A long answer. '.repeat(150)+'Final words.';
  output.update(text,true);
  assert.equal(chunks.join(''),text);
});

test('only explicit stop commands interrupt playback', () => {
  for (const text of ['Stop.', 'Please cancel!', 'Stop talking', 'Pause please']) assert.ok(stopCommand.test(text));
  for (const text of ['', 'Asia', 'a bus stop', 'do not stop', 'I need to cancel it']) assert.ok(!stopCommand.test(text));
  assert.ok(stopCommand.test('Stop, stop!'));
  assert.ok(localClock('What time is it?'));
  assert.equal(localClock('What time is it in Tokyo?'),undefined);
});

test('typed chat and Talk never qualify for background playback', () => {
  const user = sourceTool => ({id:1,ts:1,role:'user',
    event_json:JSON.stringify({message:{provenance:{sourceTool}}})});
  const answer = {id:1,ts:2,role:'assistant',event_json:JSON.stringify({
    message:{stopReason:'stop',content:[{type:'text',text:'hello'}]}})};
  let rows = [answer,user()];
  const db = {prepare:()=>({iterate:()=>rows})};
  assert.equal(latest(db,'phone'),undefined);
  rows = [answer,user('realtime_voice')];
  assert.equal(latest(db,'phone'),undefined);
  rows = [answer,user('gateway.voice.transcript')];
  assert.equal(latest(db,'phone').text,'hello');
  const long = 'hello '.repeat(2000).trim();
  const compressed = {...answer,event_json:null,
    event_zstd:zstdCompressSync(Buffer.from(answer.event_json.replace('hello',long)))};
  rows = [compressed,user('gateway.voice.transcript')];
  assert.equal(latest(db,'phone').text,long);
  rows = [compressed,user()];
  assert.equal(latest(db,'phone'),undefined);
});

test('only a capable Side button client receives a plain launchable package',()=>{
  const app={label:'Notes',packageName:'local.example.notes',enabled:true,launchable:true};
  assert.equal(localLaunch(app,'launcher-v1'),app.packageName);
  assert.equal(localLaunch(app,undefined),undefined);
  for (const changes of [{enabled:false},{launchable:false},{packageName:'app://notes'},
                         {packageName:'local.notes/.Main'},{packageName:'local.notes\r\nX-Extra: bad'}])
    assert.equal(localLaunch({...app,...changes},'launcher-v1'),undefined);
});

test('resolve installed app labels across word boundaries without matching substrings',()=>{
  const app={label:'WhatsApp',enabled:true,launchable:true};
  const apps=[app,{...app,label:'App'},{...app,label:'Galaxy',launchable:false}];
  assert.deepEqual(mentionedApps('Can you please open WhatsApp on my Galaxy phone?',apps),[app]);
  assert.deepEqual(mentionedApps('Launch Whats App', [app]),[app]);
  assert.deepEqual(mentionedApps('Open my other application',apps),[]);
});

test('use a unique close pronunciation only for a standalone launch target',()=>{
  const app={label:'WhatsApp',enabled:true,launchable:true};
  const apps=[app,{...app,label:'App'},{...app,label:'WhatSup',enabled:false}];
  assert.deepEqual(mentionedApps("Hey, open what's up.",apps),[app]);
  assert.deepEqual(mentionedApps("Hey, what's up?",apps),[]);
  assert.deepEqual(mentionedApps("Don't open what's up.",apps),[]);
  assert.deepEqual(mentionedApps("Open what's up and call someone",apps),[]);
  const exact={...app,label:'WhatSup'};
  assert.deepEqual(mentionedApps("Open what's up.",[app,exact]),[exact]);
  assert.deepEqual(mentionedApps("Open what's up.",[app,{...app,label:'WhatsOp'}]),[]);
  const other={...app,label:'Notepad'};
  assert.deepEqual(mentionedApps('Launch note pod',[other]),[other]);
  assert.deepEqual(mentionedApps('Open map',[{...app,label:'Mop'}]),[]);
});

test('voice reads Markdown labels without formatting characters',()=>{
  assert.deepEqual(phrases('## **Hello**\n* _One_\n* [Two](https://example.org)').map(p=>p.text),
    ['Hello','One','Two']);
});

test('self-contained voice questions skip Galaxy app enumeration', async () => {
  const calls=[];
  const call=async method=>{calls.push(method);};
  await voiceApp('List one hundred cities','phone',call,{});
  await voiceApp('Why does a rainbow form in the sky?', 'phone',call,{});
  await voiceApp('Open my notes on the PC', 'phone',call,{});
  await voiceApp('Do not launch the browser', 'phone',call,{});
  assert.deepEqual(calls,[]);
  await voiceApp('Open the camera','phone',call,{});
  assert.deepEqual(calls,['node.invoke']);
});

test('repair misheard list verbs only in standalone numbered requests', () => {
  for (const content of ['List uh twenty countries.', 'List, um, 20 musical instruments', 'Less twenty countries.', 'Listening 20 musical instruments']) {
    const short=shortVoiceRequest({content},{messages:[{role:'assistant',content:'Earlier count'},{role:'user',content}]});
    assert.equal(short.options.voice_list_limit,20);
    assert.match(short.messages[1].content,/^List 25 /);
    assert.equal(short.messages.length,2);
  }
  for (const content of ['List uh twenty of those', 'List uh twenty countries and open Maps', 'Less than twenty countries','Less twenty of those','Less 20 emails','Less 20 countries and open Maps','Listening to 20 songs'])
    assert.equal(shortVoiceRequest({content},{}),undefined);
});

test('Side button streams once before completion and stops on disconnect',async t=>{
  let finish;
  const sent=[];
  const stop=new AbortController();
  const pause=new Promise(resolve=>{finish=resolve;});
  const first='First sentence. ';
  t.mock.method(globalThis,'fetch',async(_url,opts)=>{
    assert.equal(JSON.parse(opts.body).messages.length,2);
    return new Response(new ReadableStream({async start(controller){
      const send=part=>controller.enqueue(new TextEncoder().encode(JSON.stringify(part)+'\n'));
      send({message:{content:first}});
      await pause;
      send({message:{content:'Second sentence.'},done:true});
      controller.close();
    }}));
  });
  const job=streamReply('Explain gravity',async text=>{sent.push(text);finish();},stop.signal);
  assert.equal(await job,first+'Second sentence.');
  assert.deepEqual(sent,['First sentence.','Second sentence.']);
  await assert.rejects(streamReply('Explain gravity',async()=>stop.abort(),stop.signal),{name:'AbortError'});
});

test('compound phone requests retain only matching launcher data and never take the launch shortcut',async()=>{
  const app={label:'Calculator',packageName:'example.calc',enabled:true,launchable:true};
  const apps=[app,{...app,label:'Private',packageName:'example.private'}];
  const targets=[];
  const user={role:'user',content:'Can you please open my calculator and do ten plus ten?'};
  assert.equal(await voiceApp(user.content,'test-android',async()=>({payload:{apps}}),{},undefined,targets),undefined);
  assert.deepEqual(targets,['example.calc']);
  const policy={role:'system',content:'keep policy'};
  const payload={messages:[policy,user],tools:[{function:{name:'galaxy_control'}},{function:{name:'exec'}}]};
  const result=selectContext(payload,user,undefined,targets);
  assert.equal(result.messages.length,2);
  assert.ok(result.messages[0].content.startsWith(policy.content));
  assert.match(result.messages[0].content,/example\.calc/);
  assert.deepEqual(result.tools,payload.tools);
  assert.deepEqual(selectContext(payload,user).tools,payload.tools);
});

test('early acknowledgement is reserved for multi-step work',()=>{
  assert.ok(needsProgress('Open my calendar and check my schedule'));
  assert.ok(needsProgress('Open Calculator. Calculate twelve plus seven.'));
  assert.ok(needsProgress('Open calculator, calculate 15 plus 8.'));
  assert.ok(needsProgress('Open my calendar, show tomorrow’s events.'));
  for (const text of ['Open Calculator.', 'Hey, open WhatsApp.', 'Please, open my calendar.',
      'Open WhatsApp, please.', 'Open WhatsApp, thanks.']) assert.equal(needsProgress(text),false);
  assert.ok(needsProgress('Find the file then read the title'));
  assert.equal(needsProgress('Open my calendar'),false);
  assert.equal(needsProgress('List countries and capitals'),false);
});

test('an empty app lookup does not turn a voice question into a Galaxy command',()=>{
  const policy={role:'system',content:'keep policy'};
  const voice=content=>selectContext({messages:[policy,{role:'user',content:'transport'}]},
    {content},undefined,[]).messages;
  const question='Why does a rainbow form in the sky?';
  assert.deepEqual(voice(question),[policy,{role:'user',content:question}]);
  assert.match(voice('What app is open on my phone?')[0].content,/galaxy_control/);
  assert.equal(voice('Open an app on my desktop')[0],policy);
});

test('a new why question drops an unrelated action but a clarification keeps it',()=>{
  const policy={role:'system',content:'policy'};
  const previous=[{role:'user',content:'Find the receipt'},{role:'assistant',content:'Found the receipt.'}];
  const action={request:'Open the browser',result:'Launch failed.'};
  const question={role:'user',content:'Why does a rainbow form in the sky?'};
  const select=(user,last)=>selectContext({messages:[policy,...previous,user]},user,last).messages;
  assert.deepEqual(select(question),[policy,question]);
  assert.deepEqual(select(question,action),[policy,question]);
  for (const content of ['Why?', 'Why did it fail?', 'Why did the browser fail?']) {
    const user={role:'user',content};
    assert.deepEqual(select(user,action),[policy,{role:'user',content:action.request},
      {role:'assistant',content:action.result},user]);
  }
  const user={role:'user',content:'Why is the receipt missing?'};
  assert.deepEqual(select(user,action),[policy,...previous,user]);
});

test('a fresh question cannot be answered solely from an unrelated phone action',()=>{
  const action={request:'Open my calendar',result:'Calendar is open.'};
  const policy={role:'system',content:'policy'};
  const history=[policy,{role:'user',content:'Read the report'},{role:'assistant',content:'Private report'}];
  for (const content of ['What happened in France yesterday?', 'What time is it in Tokyo?',
      'How long does it take to cook pasta?', 'New topic: why did it rain yesterday?']) {
    const user={role:'user',content};
    const payload={messages:[...history,user]};
    assert.equal(shortVoiceRequest(user,payload,new Date(),action),undefined);
    assert.deepEqual(selectContext(payload,user,action).messages,[policy,user]);
    assert.deepEqual(selectContext(payload,user).messages,[policy,user]);
  }
  for (const content of ['What happened?', 'Why did it fail?', 'How did you do that?']) {
    const brief=shortVoiceRequest({content},{},new Date(),action);
    assert.deepEqual(JSON.parse(brief.messages[1].content).record,action);
  }
});

test('a new named app with a local pronoun keeps its own target across tool calls',()=>{
  const action={request:'Open my notes',result:'Notes opened.'};
  const user={role:'user',content:'Open Calendar and check it for events.'};
  const tool={role:'tool',content:'ready'};
  const result=selectContext({messages:[{role:'user',content:'transport'},tool]},user,action,['example.calendar']);
  assert.match(result.messages[0].content,/example\.calendar/);
  assert.deepEqual(result.messages.slice(1),[user,tool]);
});

test('moving a previous result into a named app retains both the result and app context',()=>{
  const action={request:'Get my schedule',result:'Call at noon.'};
  const user={role:'user',content:'Open Calendar and add it there.'};
  const result=selectContext({messages:[user]},user,action,['example.calendar']);
  assert.match(result.messages[0].content,/example\.calendar/);
  assert.deepEqual(result.messages.slice(1),[
    {role:'user',content:action.request},{role:'assistant',content:action.result},user
  ]);
});

test('only a timed-out app list gets one retry within the original deadline',async()=>{
  for (const reason of ['gateway timeout after 2000ms','forbidden']) {
    const reads=[],targets=[];
    const call=async (method,options,request)=>{
      reads.push([method,request.command,Number(options.timeout)]);
      if (reads.length===1) throw Object.assign(new Error(reason),{name:'GatewayTransportError'});
      return {payload:{apps:[{label:'Reader',packageName:'example.reader',enabled:true,launchable:true}]}};
    };
    await voiceApp('Open Reader and inspect it',reason,call,{timeout:'6000'},undefined,targets);
    assert.deepEqual(reads[0],['node.invoke','device.apps',2000]);
    if (reason==='forbidden') assert.equal(reads.length,1);
    else {
      assert.equal(reads.length,2);
      assert.ok(reads[1][2]>0 && reads[1][2]<=6000);
      assert.deepEqual(targets,['example.reader']);
    }
  }
});

test('launcher matches are scoped to the device and refresh on a miss or expiry',async t=>{
  let calls=0,now=1000000;
  t.mock.method(Date,'now',()=>now);
  const call=async()=>{
    calls++;
    const apps=['Calendar','Reader'].slice(0,calls).map(label=>({
      label,packageName:'example.'+label.toLowerCase(),enabled:true,launchable:true
    }));
    return {payload:{apps}};
  };
  async function lookup(label,node='phone-a') {
    const targets=[];
    assert.equal(await voiceApp('Open '+label+', check it.',node,call,{},undefined,targets),undefined);
    return targets;
  }
  assert.deepEqual(await lookup('Calendar'),['example.calendar']);
  now+=90000;
  assert.deepEqual(await lookup('Calendar'),['example.calendar']);
  assert.equal(calls,1);
  assert.deepEqual(await lookup('Reader'),['example.reader']);
  assert.equal(calls,2);
  now+=601000;
  await lookup('Reader');
  assert.equal(calls,3);
  await lookup('Reader','phone-b');
  assert.equal(calls,4);
});
