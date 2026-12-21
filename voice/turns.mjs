import { AsyncLocalStorage } from 'node:async_hooks';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const talk = new AsyncLocalStorage();
const runs = new Map();
export const consult = (reader, run) => talk.run(reader, run);

// Only emit complete, stable sections of the visible answer. Hold the last word
// until its punctuation arrives, and reconcile the saved answer with the prefix.
export function reader(emit) {
  let consumed = '';
  let item;
  return {
    progress(text) { emit(text); },
    update(text, final = false, itemId) {
      if (!text || /^\s*(?:NO_REPLY|HEARTBEAT_OK)/.test(text)) return;
      if (itemId && item && item !== itemId) consumed = '';
      if (itemId) item = itemId;
      text = text.slice(0,1600);
      if (!text.startsWith(consumed)) return;
      const tail = text.slice(consumed.length);
      let length = tail.length;
      if (!final) {
        const end = tail.match(/^.{9,50}?(?:[,.!?;:]\s+|\n+)/s);
        length = end ? end[0].length : tail.length > 54 ? tail.lastIndexOf(' ',50)+1 : 0;
      }
      if (!length) return;
      // Keep a numbered list marker with the item it introduces.
      if (!final) length -= tail.slice(0,length).match(/(?:^|\n)\s*\d+[.)]\s*$/)?.[0].length ?? 0;
      const piece = tail.slice(0,length);
      consumed += piece;
      if (piece.trim()) emit(piece.trim(), /^\s*\n/.test(piece) || /^\s*(?:\d+[.)]|[-•])\s/.test(piece));
    },
  };
}

export function markWake(ctx) {
  const run = runs.get(ctx?.sessionKey);
  if (!run || run.runId !== ctx.runId) return;
  run.id ||= ctx.sessionId;
  run.wake = true;
}

export function wakeRun(session, id, ts) {
  const run = runs.get(session);
  if (!run?.wake || run.talk || run.id !== id || run.start < ts-5000 || run.start > ts+15000) return;
  run.question ??= ts;
  if (run.question === ts) return run;
}

const progressText = {
  desktop: "I’m working on your PC now.",
  outlook: "I’m checking Outlook.",
  gmail: "I’m checking Gmail.",
  whatsapp: "I’m checking WhatsApp.",
  draft: "I’m preparing the draft.",
  notes: "I’m checking your notes.",
  browser: "I’m checking the browser.",
  work: "I’m working on that now.",
};

function stage(data) {
  const args = data.args ?? {};
  const name = String(data.name === 'dispatch_action' ? args.id : data.name).toLowerCase();
  if (/^(tool_search|tool_describe|skills_search|skills_read|session_status|get_goal|memory_get|memory_search)$/.test(name)) return;
  const params = args.args ?? args;
  const target = [params.targetUrl, params.url, params.goal, params.text].join(' ').toLowerCase();
  if (/skydive|browser/.test(name)) {
    if (/whatsapp/.test(target)) return 'whatsapp';
    if (/draft/.test(target)) return 'draft';
    if (/outlook/.test(target)) return 'outlook';
    if (/gmail|mail\.google/.test(target)) return 'gmail';
    return name.includes('skydive') ? 'desktop' : 'browser';
  }
  if (/obsidian/.test(name)) return 'notes';
  if (/exec|process|nodes|cron|create_goal/.test(name)) return 'work';
}

async function post(sessionKey, message) {
  const {callGatewayFromCli} = await import('file:///D:/AI/Assistant/runtime/node_modules/openclaw/dist/plugin-sdk/gateway-runtime.js');
  await callGatewayFromCli('chat.inject', {
    url:'ws://127.0.0.1:18789', token:process.env.OPENCLAW_GATEWAY_TOKEN, timeout:'5000', json:true,
  }, {sessionKey, message}, {progress:false, scopes:['operator.admin']});
}

export function registerTurns(api) {
  if (!api.runtime?.events || !process.env.OPENCLAW_STATE_DIR) return;
  let phone;
  try { phone = JSON.parse(readFileSync(join(process.env.OPENCLAW_STATE_DIR,'wake-speaker.json'),'utf8')).session; }
  catch { return; }
  const stop = api.runtime.events.onAgentEvent(({sessionKey:key, sessionId, runId, stream, data, ts}) => {
    if (!key || (key !== phone && !/^agent:main:[^:]+$/.test(key) && !talk.getStore())) return;
    let run = runs.get(key);
    if (stream==='lifecycle' && data.phase==='start') {
      run = {runId, id:sessionId, start:ts, stages:new Set(), messages:[], text:'', talk:talk.getStore()};
      runs.set(key,run);
    }
    if (!run || run.runId!==runId || run.ended) return;
    run.id ||= sessionId;
    run.talk ||= talk.getStore();
    if (stream==='assistant' && typeof data.text==='string' && data.phase!=='analysis') {
      run.text = data.text;
      run.item = data.itemId;
      run.talk?.update(run.text,false,run.item);
    }
    if (stream==='lifecycle' && ['end','error'].includes(data.phase)) {
      run.ended = true;
      run.cancelled = data.aborted || data.phase==='error';
      setTimeout(()=>{if(runs.get(key)===run) runs.delete(key);},25000).unref();
    }
  });
  api.lifecycle.onDispose(stop);
  api.on('before_tool_call', async ({toolName, params}, {sessionKey, runId}) => {
    const run = runs.get(sessionKey);
    if (!run || run.runId !== runId || run.ended) return;
    const next = stage({name:toolName, args:params});
    if (!next || run.stages.has(next) || (run.stages.size && ['work','desktop','browser'].includes(next))) return;
    run.stages.add(next);
    const message = progressText[next];
    run.messages.push(message);
    run.talk?.progress(message);
    await post(sessionKey,message).catch(()=>api.logger.warn('Progress message was not delivered'));
  });
}
