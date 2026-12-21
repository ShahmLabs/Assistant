import { readFileSync, createReadStream, statSync } from 'node:fs';
import { timingSafeEqual } from 'node:crypto';
import { setTimeout as wait } from 'node:timers/promises';
import { join } from 'node:path';

export function latest(db, session, onWake) {
  const rows = db.prepare(`SELECT t.session_id AS id, t.created_at AS ts, t.message_role AS role,
    json_extract(event_json,'$.message.provenance.sourceTool') AS source,
    json_extract(event_json,'$.message.stopReason') AS reason,
    json_extract(event_json,'$.message.content') AS content
    FROM transcript_events t JOIN session_windows w USING(session_id)
    WHERE session_key=? AND (message_role='user' OR (message_role='assistant' AND json_extract(event_json,'$.message.stopReason')='stop'))
    ORDER BY t.created_at DESC,t.seq DESC LIMIT 2`).all(session);
  const [reply, question] = rows;
  if (reply?.role === 'user' && reply.source === 'gateway.voice.transcript') onWake?.(reply.ts);
  if (reply?.role !== 'assistant' || reply.reason !== 'stop' || question?.role !== 'user' ||
      question.id !== reply.id || question.source !== 'gateway.voice.transcript') return;
  const text = JSON.parse(reply.content).filter(c => c.type === 'text').map(c => c.text).join(' ').trim();
  if (text && text !== 'NO_REPLY') return { text, ts:reply.ts };
}

export function registerSpeaker(api, speech, phrases) {
  const dir = process.env.OPENCLAW_STATE_DIR;
  if (!dir) return;
  const path = '/plugins/awac-voice';
  const file = join(dir,'agents/main/agent/openclaw-agent.sqlite');
  const apk = join(dir,'../packages/WakeSpeaker.apk');
  let delivered = Date.now(), primed = delivered, active = false;
  api.registerHttpRoute({ path: path + '/app.apk', auth:'plugin', handler(req,res) {
    if (req.method !== 'GET') return res.writeHead(405).end();
    res.writeHead(200, {'Content-Type':'application/vnd.android.package-archive',
      'Content-Length':statSync(apk).size,'Content-Disposition':'attachment; filename="WakeSpeaker.apk"'});
    createReadStream(apk).on('error',()=>res.destroy()).pipe(res);
    return true;
  }});
  api.registerHttpRoute({ path: path + '/reply', auth:'plugin', async handler(req,res) {
    const {session,key} = JSON.parse(readFileSync(join(dir,'wake-speaker.json'),'utf8'));
    const input = Buffer.from(req.headers.authorization || '');
    const auth = Buffer.from('Bearer ' + key);
    if (req.method !== 'POST' || input.length !== auth.length || !timingSafeEqual(input,auth)) {
      res.writeHead(403).end(); return true;
    }
    if (active) { res.writeHead(409).end(); return true; }
    active = true;
    const controller = new AbortController();
    const {signal} = controller;
    res.once('close',()=>controller.abort());
    let db;
    try {
      const {DatabaseSync} = await import('node:sqlite');
      db = new DatabaseSync(file,{readOnly:true});
      const revision = db.prepare('PRAGMA data_version');
      let version, reply;
      const until = Date.now() + 25000;
      while (Date.now() < until && !signal.aborted) {
        const stamp = revision.get().data_version;
        if (stamp !== version) {
          version = stamp;
          reply = latest(db,session, ts => {
            if (ts <= primed || ts < Date.now()-15000) return;
            primed = ts;
            // Prepare only Kokoro while the model generates the answer.
            void speech('prime','1',AbortSignal.timeout(20000)).catch(()=>{});
          });
          if (reply && reply.ts > Math.max(delivered,Date.now()-20000)) break;
          reply = undefined;
        }
        await wait(200,undefined,{signal});
      }
      if (!reply) { res.writeHead(204).end(); return true; }
      res.writeHead(200,{'Cache-Control':'no-store','Content-Type':'application/octet-stream'});
      res.flushHeaders();
      for (const part of phrases(reply.text.slice(0,1600))) {
        const pcm = await speech('audio',part.text,signal);
        signal.throwIfAborted();
        // A newer question may have arrived while Kokoro was preparing this phrase.
        if (latest(db,session)?.ts !== reply.ts) break;
        if (part.pause) res.write(Buffer.alloc(320*48));
        res.write(pcm);
        delivered = reply.ts;
      }
      res.end();
    } catch {
      if (!signal.aborted) {
        if (res.headersSent) res.destroy();
        else res.writeHead(503).end();
      }
    } finally { active = false; db?.close(); }
    return true;
  }});
}
