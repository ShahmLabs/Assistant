import {test} from 'node:test';
import assert from 'node:assert/strict';
import {advertisedPort,bridge} from './index.mjs';

test('voice launch is restricted to launcher entries and requires a live connection',async ()=>{
  let dispose;
  bridge({registerHttpRoute(){},registerTool(){},lifecycle:{onDispose(f){dispose=f;}}},
    {key:'0'.repeat(64),nodeId:'test'},async()=>true);
  const key=Symbol.for('assistant.galaxy.launch');
  try {
    await assert.rejects(globalThis[key]({packageName:'com.example.test',enabled:true}),/Invalid launcher/);
    await assert.rejects(globalThis[key]({label:'Sample',packageName:'com.example.sample',enabled:true,launchable:true}),/No live Termux/);
  } finally {dispose();}
  assert.equal(globalThis[key],undefined);
});

test('discovery requires a unique TLS connection port for the bound service',()=>{
  const line='adb-test\t_adb-tls-connect._tcp\t192.0.2.1:42001';
  assert.equal(advertisedPort(line+'\r\n'+line,'adb-test'),42001);
  for (const invalid of [line.replace('test','other'),line.replace('connect','pairing'),
      line.replace('42001','99999'),line.replace('42001','1023'),line+'\n'+line.replace('42001','42002')])
    assert.equal(advertisedPort(invalid,'adb-test'),undefined);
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
