import { reader, wakeRun, stopCommand } from './turns.mjs';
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
    WHERE session_key=? AND (message_role='user' OR (message_role='assistant'
      AND coalesce(json_extract(event_json,'$.message.provider'),'') <> 'openclaw'
      AND json_extract(event_json,'$.message.stopReason')='stop'))
    ORDER BY t.created_at DESC,t.seq DESC LIMIT 2`).all(session);
  const [reply, question] = rows;
  if (reply?.role === 'user' && reply.source === 'gateway.voice.transcript') onWake?.(reply.ts,reply.id);
  if (reply?.role !== 'assistant' || reply.reason !== 'stop' || question?.role !== 'user' ||
      question.id !== reply.id || question.source !== 'gateway.voice.transcript') return;
  const text = JSON.parse(reply.content).filter(c => c.type === 'text').map(c => c.text).join(' ').trim();
  if (text && text !== 'NO_REPLY') return { text, ts:reply.ts, question:question.ts, id:question.id };
}

export function registerSpeaker(api, speech, phrases) {
  const dir = process.env.OPENCLAW_STATE_DIR;
  if (!dir) return;
  const path = '/plugins/awac-voice';
  const file = join(dir,'agents/main/agent/openclaw-agent.sqlite');
  const apk = join(dir,'../packages/WakeSpeaker.apk');
  let delivered = Date.now(), primed = delivered, active = false, lastStandby = 0;
  api.registerHttpRoute({ path: path + '/app.apk', auth:'plugin', handler(req,res) {
    if (req.method === 'HEAD') {
      const code = readFileSync(apk + '.version','utf8').trim();
      res.writeHead(200, {'X-Version-Code':code,'Cache-Control':'no-store'}).end();
      return true;
    }
    if (req.method !== 'GET') { res.writeHead(405).end(); return true; }
    res.writeHead(200, {'Content-Type':'application/vnd.android.package-archive',
      'Cache-Control':'no-store','Content-Length':statSync(apk).size,'Content-Disposition':'attachment; filename="WakeSpeaker.apk"'});
    createReadStream(apk).on('error',()=>res.destroy()).pipe(res);
    return true;
  }});
  function authorize(req) {
    const {session,key} = JSON.parse(readFileSync(join(dir,'wake-speaker.json'),'utf8'));
    const input = Buffer.from(req.headers.authorization || '');
    const auth = Buffer.from('Bearer ' + key);
    if (req.method === 'POST' && input.length === auth.length && timingSafeEqual(input,auth)) return session;
  }
  let checking = false;
  api.registerHttpRoute({ path: path + '/interrupt', auth:'plugin', async handler(req,res) {
    if (!authorize(req)) { res.writeHead(403).end(); return true; }
    if (checking) { res.writeHead(429).end(); return true; }
    checking = true;
    const chunks = [];
    let size = 0;
    try {
      for await (const chunk of req) {
        size += chunk.length;
        if (size > 64000) { res.writeHead(413).end(); return true; }
        chunks.push(chunk);
      }
      if (size < 3200 || size % 2) { res.writeHead(400).end(); return true; }
      const words = await speech('interrupt',Buffer.concat(chunks),AbortSignal.timeout(4000));
      res.writeHead(stopCommand.test(words) ? 200 : 204,{'Cache-Control':'no-store'}).end();
    } catch {
      res.writeHead(503).end();
    } finally { checking = false; }
    return true;
  }});
  api.registerHttpRoute({ path: path + '/reply', auth:'plugin', async handler(req,res) {
    const session = authorize(req);
    if (!session) { res.writeHead(403).end(); return true; }
    if (active) { res.writeHead(409).end(); return true; }
    active = true;
    // Only a connected, authenticated companion renews the CPU speech lease.
    if (Date.now() - lastStandby >= 45000) {
      lastStandby = Date.now();
      void speech('standby','1',AbortSignal.timeout(20000)).catch(()=>{});
    }
    const controller = new AbortController();
    const {signal} = controller;
    res.once('close',()=>controller.abort());
    let db;
    try {
      const {DatabaseSync} = await import('node:sqlite');
      db = new DatabaseSync(file,{readOnly:true});
      const revision = db.prepare('PRAGMA data_version');
      let version, reply, question, id, announced = 0, done = false;
      let until = Date.now() + 25000;
      const pending = [];
      const output = reader((piece, pause) => {
        const parts = phrases(piece);
        if (pause && parts.length) parts[0].pause = true;
        pending.push(...parts);
      });
      while (Date.now() < until && !signal.aborted) {
        const stamp = revision.get().data_version;
        if (stamp !== version) {
          version = stamp;
          let current;
          reply = latest(db,session,(ts,sessionId) => {
            current = ts;
            id = sessionId;
            if (ts <= primed || ts < Date.now()-15000) return;
            primed = ts;
            void speech('prime','1',AbortSignal.timeout(20000)).catch(()=>{});
          });
          current ??= reply?.question;
          if (question && current !== question) break;
          if (!question && current > Math.max(delivered,Date.now()-20000)) {
            question = current;
            if (reply) id = reply.id;
          }
        }
        if (question && !done) {
          const run = wakeRun(session,id,question);
          if (run?.cancelled) break;
          if (run) {
            while (announced < run.messages.length) output.progress(run.messages[announced++]);
            if (!reply) output.update(run.text,false,run.item);
          }
          if (reply) {
            output.update(reply.text,true,run?.item);
            done = true;
          }
        }
        if (!pending.length) {
          if (done) break;
          await wait(question ? 80 : 200,undefined,{signal});
          continue;
        }
        if (!res.headersSent) {
          res.writeHead(200,{'Cache-Control':'no-store','Content-Type':'application/octet-stream'});
          res.flushHeaders();
        }
        const part = pending.shift();
        const pcm = await speech('audio',part.text,signal);
        signal.throwIfAborted();
        let current;
        const saved = latest(db,session,ts => {current = ts;});
        if ((current ?? saved?.question) !== question || wakeRun(session,id,question)?.cancelled) break;
        if (part.pause) res.write(Buffer.alloc(320*48));
        res.write(pcm);
        delivered = question;
        until = Date.now() + 45000;
      }
      if (!res.headersSent) res.writeHead(204);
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
