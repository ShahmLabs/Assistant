import {test} from 'node:test';
import assert from 'node:assert/strict';
import {bridge} from './index.mjs';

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
