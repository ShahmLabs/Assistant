import {randomUUID,timingSafeEqual} from 'node:crypto';
import {createConnection} from 'node:net';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {setTimeout as wait} from 'node:timers/promises';
import {validate,parameters,fields,description} from './actions.mjs';
import {screenAction} from './keypad.mjs';

function reachable(host,port) {
  return new Promise(resolve=>{
    const socket=createConnection({host,port,timeout:1500});
    const finish=ok=>{ socket.destroy(); resolve(ok); };
    socket.once('connect',()=>finish(true));
    socket.once('timeout',()=>finish(false));
    socket.once('error',()=>finish(false));
  });
}

export async function advertisedPort(records, service, host, probe=reachable) {
  const ports=new Set();
  for (const line of records.split(/\r?\n/)) {
    const m=/^(\S+)(?: \([1-9]\d*\))?\s+_adb-tls-connect\._tcp\.?\s+\S+:(\d{4,5})\s*$/.exec(line);
    if (m && m[1]===service && +m[2]>=1024 && +m[2]<=65535) ports.add(+m[2]);
  }
  // mDNS can retain the old record alongside a renamed service after Wi-Fi changes.
  // Never connect to an address supplied by discovery.
  if (!host || !ports.size || ports.size>4) return;
  const live=(await Promise.all([...ports].map(async port=>await probe(host,port) ? port : null))).filter(Boolean);
  if (live.length===1) return live[0];
}

export async function galaxyPort({adbPath,adbService,tailnetIp},run=async (...args)=>
  (await promisify(execFile)(adbPath,args,{windowsHide:true,timeout:5000})).stdout,probe=reachable) {
  if (!adbService || !tailnetIp) return;
  // A paired PC can stay connected over Tailscale when LAN multicast is unavailable.
  const listing=await run('devices');
  const devices=listing.split(/\r?\n/).map(line=>line.match(/^(\S+):(\d{4,5})\s+device$/))
    .filter(m=>m && m[1]===tailnetIp && +m[2]>=1024 && +m[2]<=65535);
  let port=devices.find(m=>m[2]==='5555')?.[2] ?? (devices.length===1 ? devices[0][2] : undefined);
  if (!devices.length && /^100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+$/.test(tailnetIp)
      && await probe(tailnetIp,5555)) port=5555;
  port ??= await advertisedPort(await run('mdns','services'),adbService,tailnetIp);
  if (port && await reconnectGalaxy({adbService,tailnetIp},port,run,listing)) return +port;
}

export async function reconnectGalaxy({adbPath,adbService,tailnetIp},port,run=async (...args)=>
  (await promisify(execFile)(adbPath,args,{windowsHide:true,timeout:5000})).stdout,listing) {
  if (!adbService || !tailnetIp || !/^\d{4,5}$/.test(port) || +port<1024 || +port>65535) return false;
  const target=tailnetIp+':'+port;
  const devices=listing ?? await run('devices');
  const active=devices.split(/\r?\n/).some(line=>line.trim()===target+'\tdevice');
  if (!active) await run('connect',target);
  const identify=()=>run('-s',target,'shell','getprop','ro.serialno');
  const serial=(await identify().catch(async error=>{
    if (error.name==='AbortError') throw error;
    const timedOut=error.timedOut===true || (error.killed && error.signal==='SIGTERM' && error.code==null);
    if (!timedOut && (!active || !/closed|offline|not found/i.test(error.stderr ?? ''))) throw error;
    await run('connect',target);
    return identify();
  })).trim();
  if (serial && adbService.startsWith('adb-'+serial+'-')) return true;
  if (!active) await run('disconnect',target);
  return false;
}

async function verifiedDevice(binding,signal) {
  const adb=async(...args)=>(await promisify(execFile)(binding.adbPath,args,
    {windowsHide:true,timeout:7500,signal,maxBuffer:2*1024*1024})).stdout;
  const port=await galaxyPort(binding,adb);
  if (port) return {adb,target:binding.tailnetIp+':'+port};
}

export async function launchApp(app,send) {
  const {packageName:pkg,label:name}=app;
  const open={action:'open',package:pkg};
  if (!app.enabled || !app.launchable || !name || !validate(open)) throw Error('Invalid launcher app');
  const result=await openApp(open,send);
  if (result.state==='locked') return 'Unlock your Galaxy first.';
  if (result.state==='verified') return result.alreadyOpen ? name+' is already open on your Galaxy.' : 'Opened '+name+' on your Galaxy.';
  if (result.state==='unavailable') return 'Android reported the launch of '+name+' as unavailable. I couldn’t verify it opened.';
  if (result.state==='failed') return 'ADB reported a launch error for '+name+'. I couldn’t verify it opened.';
  return 'Android accepted the launch, but I couldn’t confirm '+name+' was in front.';
}

export function observeAction(button,params,details) {
  const read=params.action==='status' || params.action==='find';
  const observation=read ? JSON.stringify([params.action,params.package,params.label,details]) : undefined;
  if (details.retry===false || ['failed','unconfirmed','locked','wrong_app','out_of_bounds'].includes(details.state))
    button.stopped={action:params.action,result:details};
  else if (observation && observation===button.lastRead)
    button.stopped={action:params.action,result:details,reason:'Repeated check yielded no new information.'};
  button.lastRead=observation;
}

export async function startLauncher(pkg,shell) {
  const intent=['-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER'];
  const resolved=await shell('cmd','package','resolve-activity','--brief','--user','0',...intent,'-p',pkg);
  const component=resolved.trim().split(/\r?\n/).at(-1);
  if (!component.startsWith(pkg+'/') || !/^[\w.]+\/[\w.$]+$/.test(component)) return {state:'failed'};
  const result=await shell('am','start','-W','--user','0',...intent,'-n',component.replaceAll('$','\\$'));
  return {state:/^Status: ok\s*$/m.test(result)?'dispatched':'failed'};
}

// Keep the same lock, foreground and input limits as the Termux controller.
const blocked=['moe.shizuku.privileged.api','com.termux','com.android.settings','com.android.systemui',
  'com.android.permissioncontroller','com.google.android.permissioncontroller',
  'com.android.packageinstaller','com.google.android.packageinstaller'];

export async function adbAction(p,shell) {
  const windows=await shell("dumpsys window | grep -E '^[[:space:]]*(showing|inputRestricted|mCurrentFocus)=|cur=[0-9]+x'");
  if (!/^\s*showing=false\s*$/m.test(windows) || !/^\s*inputRestricted=false\s*$/m.test(windows))
    return {state:'locked'};
  const foreground=/mCurrentFocus=Window\{[^\n}]*\su0 ([\w.]+)\//.exec(windows)?.[1];
  const size=/\bcur=(\d+)x(\d+)\b/.exec(windows);
  if (!foreground || !size) return {state:'unavailable'};
  if (p.action==='status') return {state:'ready',foreground,size:size[1]+'x'+size[2]};
  if (p.action==='open') return startLauncher(p.package,shell);
  if (p.action==='home' || p.action==='recents') {
    await shell('input','keyevent',p.action==='home'?'HOME':'APP_SWITCH');
    return {state:'dispatched'};
  }
  if (p.package!==foreground || blocked.some(name=>foreground.startsWith(name))) return {state:'wrong_app'};
  const [,w,h]=size.map(Number);
  if (p.action==='back') await shell('input','keyevent','BACK');
  else if (p.action==='tap') {
    if (!(p.x>=0 && p.x<w && p.y>=0 && p.y<h)) return {state:'out_of_bounds'};
    await shell('input','tap',String(p.x),String(p.y));
  } else if (p.action==='swipe') {
    const [dx,dy]={up:[0,-1],down:[0,1],left:[-1,0],right:[1,0]}[p.direction];
    const coords=[w*(2-dx),h*(2-dy),w*(2+dx),h*(2+dy)].map(v=>String(Math.floor(v/4)));
    await shell('input','swipe',...coords,'300');
  } else if (p.action==='type' && validate(p)) await shell('input','text',p.text.replaceAll(' ','%s'));
  else return {state:'failed'};
  return {state:'dispatched'};
}

export async function openApp(open,send) {
  const pkg=open.package;
  const status={action:'status'};
  for (let attempt=0;attempt<2;attempt++) {
    if (attempt) await wait(300);
    const before=await send(status);
    if (before.state==='locked') return before;
    if (before.state!=='ready') continue;
    if (before.foreground===pkg) return {state:'verified',foreground:pkg,alreadyOpen:true};
    const result=await send({action:'open',package:pkg});
    // Only unavailable guarantees that Termux never called am start.
    if (result.state==='unavailable') continue;
    if (result.state==='locked') return result;
    for (let i=0;i<3;i++) {
      const after=await send(status);
      if (after.state==='locked') return after;
      if (after.state==='ready' && after.foreground===pkg) return {state:'verified',foreground:pkg};
    }
    return {state:result.state==='failed'?'failed':'unconfirmed',retry:false};
  }
  return {state:'unavailable',retry:false};
}

// The Android bridge takes finger motion, while scrolling names the destination.
export function voiceSwipe(button,params) {
  const words=button.words ?? '';
  if (words.match(/\b(?:scroll|swipe|drag|flick)\b/gi)?.length!==1 ||
      /\b(?:not|never|don't|don’t|instead|except|unless)\b/i.test(words)) return params;
  const match=/\bscroll (up|down)\b(?: (once|twice|(?:\d+|\w+) times?)\b)?/i.exec(words);
  if (!match || words.match(/\b(?:up|down|left|right)\b/gi)?.length!==1) return params;
  const before=words.slice(0,match.index);
  if (/\b(?:go to|switch to|tap|select)\b/i.test(before) && button.tappedApp!==params.package)
    throw Error('No swipe sent. Tap the requested section by label in this app before scrolling.');
  const direction=match[1].toLowerCase()==='down' ? 'up' : 'down';
  const amount=match[2]?.toLowerCase().split(' ')[0];
  const counts={once:1,twice:2,one:1,two:2,three:3,four:4,five:5,six:6,seven:7,eight:8,nine:9,ten:10};
  const limit=Number(amount) || counts[amount];
  if (limit>0 && (button.swipes ?? 0)+(params.count ?? 1)>limit)
    throw Error('Requested scroll count would be exceeded. No action sent.');
  return {...params,direction};
}

export async function swipeSteps({count,...gesture},send,signal) {
  for (let completed=0;completed<count;completed++) {
    if (completed) await wait(400,undefined,{signal});
    signal?.throwIfAborted();
    const result=await send(gesture);
    if (result.state!=='dispatched') return {...result,completed,retry:false};
  }
  return {state:'dispatched',completed:count};
}

export function bridge(api, binding, isConnected) {
  if (!/^[a-f0-9]{64}$/.test(binding.key) || !binding.nodeId)
    throw Error('Invalid Galaxy binding.');
  let listener, pending, busy=false, nextLookup=0;
  const expected=Buffer.from('Bearer '+binding.key);
  api.registerHttpRoute({path:'/plugins/galaxy-termux/session',auth:'plugin',async handler(req,res) {
    const auth=Buffer.from(req.headers.authorization || '');
    function reply(status,body) {
      res.writeHead(status,{'Cache-Control':'no-store','Content-Type':'application/json'});
      res.end(body && JSON.stringify(body));
      return true;
    }
    if (req.method!=='POST' || auth.length!==expected.length || !timingSafeEqual(auth,expected)) return reply(403);
    let data='';
    for await (const part of req) {
      data+=part;
      if (data.length>(pending?.action==='controls' ? 512*1024 : 1024)) return reply(413);
    }
    let msg;
    try { msg=JSON.parse(data); } catch { return reply(400); }
    if (msg?.op==='discovery') {
      if (!binding.adbPath || !binding.adbService || Date.now()<nextLookup) return reply(204);
      nextLookup=Date.now()+5000;
      try {
        const port=await galaxyPort(binding);
        return port ? reply(200,{port}) : reply(204);
      } catch { return reply(204); }
    }
    if (msg?.op==='poll') {
      if (listener || pending) return reply(409);
      return await new Promise(resolve=>{
        function finish(job) {
          clearTimeout(timer);
          listener=undefined;
          res.off('close',closed);
          if (!res.destroyed) reply(job?200:204,job);
          resolve(true);
        }
        const closed=()=>finish();
        const timer=setTimeout(closed,45000);
        res.once('close',closed);
        listener=finish;
      });
    }
    if (!pending || msg?.id!==pending.id) return reply(410);
    const r=msg.result;
    if (!r || !['dispatched','ready','locked','wrong_app','failed','unavailable','out_of_bounds'].includes(r.state))
      return reply(400);
    const result={state:r.state};
    if (pending.action==='status' && r.transport==='shizuku') result.transport=r.transport;
    if (pending.action==='controls' && typeof r.controls==='string') result.controls=r.controls;
    if (typeof r.foreground==='string' && /^[\w.]{1,160}$/.test(r.foreground)) result.foreground=r.foreground;
    if (typeof r.size==='string' && /^\d{2,5}x\d{2,5}$/.test(r.size)) result.size=r.size;
    pending.finish(result);
    return reply(204);
  }});
  async function dispatch(params,signal,verifyOpen=true) {
    if (!validate(params)) {
      if (typeof params?.action==='string' && Object.hasOwn(fields,params.action))
        throw Error('No action sent. Required fields: '+['action',...fields[params.action]].join(', ')+'. Check the tool schema before retrying.');
      throw Error('Invalid Android parameters.');
    }
    if (busy) throw Error('Another Android action is in progress.');
    busy=true;
    try {
      const opening=verifyOpen && params.action==='open';
      const device=binding.adbPath && binding.tailnetIp ? await verifiedDevice(binding,signal) : undefined;
      if (device && !await isConnected()) throw Error('Paired Galaxy disconnected.');
      const send=async command=>{
        if (device) return adbAction(command,(...args)=>device.adb('-s',device.target,'shell',...args))
          .catch(()=>{throw Error('Galaxy ADB failed. The outcome is unknown. Do not repeat the action.');});
        return (await step(command,signal)).details;
      };
      let details;
      if (opening) details=await openApp(params,send);
      else if (params.action==='open') details=await send(params);
      else if (params.action==='swipe' && params.count) details=await swipeSteps(params,send,signal);
      else if (['find','calculate'].includes(params.action) || (params.action==='tap' && params.label))
        details=await screenAction(params,binding,device,send,signal);
      else details=await send(params);
      return {content:[{type:'text',text:JSON.stringify(details)}],details};
    } finally {busy=false;}
  }
  async function step(params,signal) {
    // The previous result arrives before Termux opens its next poll. Wait only before submission.
    const end=Date.now()+1500;
    while (!listener && Date.now()<end) await wait(60,undefined,{signal});
    if (!listener) throw Error('No live Termux session. No action sent. Check Wi-Fi and Wireless debugging.');
    if (!await isConnected()) throw Error('Paired Galaxy disconnected.');
    signal?.throwIfAborted();
    while (!listener && Date.now()<end) await wait(60,undefined,{signal});
    if (!listener) throw Error('Termux connection changed. No action sent.');
    const details=await new Promise((resolve,reject)=>{
      const id=randomUUID();
      function finish(result) {
        clearTimeout(timer);
        signal?.removeEventListener('abort',abort);
        pending=undefined;
        if (result) resolve(result);
        else reject(Error('Android result unknown. Do not repeat the action.'));
      }
      const abort=()=>finish();
      const timer=setTimeout(abort,15000);
      signal?.addEventListener('abort',abort,{once:true});
      pending={id,finish,action:params.action};
      listener({id,params,expires:Date.now()+10000});
    });
    return {content:[{type:'text',text:JSON.stringify(details)}],details};
  }
  async function launch(app,signal) {
    let submitted=false;
    try {
      return await launchApp(app,async params=>{
        // After a gateway restart the phone can still be backing off its long poll.
        const deadline=Date.now()+(submitted?1500:6500);
        if (!binding.adbPath || !binding.tailnetIp) {
          while (!listener && Date.now()<deadline) await wait(100,undefined,{signal});
          if (!listener) throw Error('Termux offline');
        }
        if (params.action==='open') submitted=true;
        return (await dispatch(params,signal,false)).details;
      });
    } catch (error) {
      if (error.message==='Invalid launcher app') throw error;
      if (submitted) return 'I lost contact with your Galaxy during the launch. I couldn’t confirm whether '+app.label+' opened.';
      if (binding.adbPath && binding.tailnetIp) return 'Galaxy control is unavailable. No launch was sent.';
      if (!listener) return 'Termux hasn’t reconnected yet. No launch was sent.';
      if (error.name==='TimeoutError') return 'The Galaxy status check timed out before launch.';
      throw error;
    }
  }
  const wireless=Symbol.for('assistant.galaxy.wireless');
  const report=async port=>{
    if (port && !await reconnectGalaxy(binding,port)) return;
    return binding.adbService;
  };
  if (api.lifecycle) {
    globalThis[wireless]=report;
    api.lifecycle.onDispose(()=>{if(globalThis[wireless]===report) delete globalThis[wireless];});
  }
  const key=Symbol.for('assistant.galaxy.launch');
  if (api.lifecycle) {
    globalThis[key]=launch;
    api.lifecycle.onDispose(()=>{if(globalThis[key]===launch) delete globalThis[key];});
  }
  api.registerTool(ctx=>({
    name:'galaxy_control',
    description,
    parameters,
    async execute(_id,params,signal) {
      // Gateway chat tools run as delegated reads even for authenticated, interactive owners.
      const chat=ctx.messageChannel==='webchat' && ctx.senderIsOwner===true && !!ctx.requesterSenderId;
      const direct=ctx.conversationReadOrigin==='direct-operator';
      const button=globalThis[Symbol.for('assistant.galaxy.buttonRun')]?.(ctx);
      if (!(chat || direct || button) || ctx.backgroundRun || ctx.memoryFlush ||
          (ctx.inputProvenance && ctx.inputProvenance.kind!=='external_user') || ctx.inputProvenance?.sourceTool==='sessions_send')
        throw Error('Use a signed-in OpenClaw chat.');
      if (button?.stopped) throw Error('Galaxy request stopped. Report the last observed outcome.');
      if (button?.lookupBlocked) throw Error('Lookup stopped. Ask for the exact visible label before continuing.');
      if (button?.targets?.length && params?.package && !button.targets.includes(params.package))
        throw Error('App outside the requested targets. No action sent.');
      if (button && params?.action==='tap' && !params.label) {
        const match=button.match;
        if (!match || match.package!==params.package || match.x!==params.x || match.y!==params.y || Date.now()>match.until)
          throw Error('No matching control. Use find with the foreground package and exact label before tapping.');
      }
      if (button && params?.action!=='status') delete button.match;
      const swipe=button && params?.action==='swipe' && validate(params);
      if (swipe) params=voiceSwipe(button,params);
      let result;
      try { result=await dispatch(params,signal); }
      catch (error) {
        if (button && validate(params)) button.stopped={action:params.action,reason:'Galaxy control failed. The outcome is unverified.'};
        throw error;
      }
      if (button) observeAction(button,params,result.details);
      if (button && params.action==='tap' && result.details.state==='dispatched') button.tappedApp=params.package;
      if (swipe) {
        const completed=result.details.completed ?? (result.details.state==='dispatched'?1:0);
        button.swipes=(button.swipes ?? 0)+completed;
      }
      if (button && params.label) {
        if (result.details.state==='found')
          button.match={...result.details,package:params.package,until:Date.now()+10000};
        else if (['ambiguous','not_found'].includes(result.details.state)) button.lookupBlocked=true;
      }
      return result;
    },
  }),{name:'galaxy_control',optional:true});
}

export default {
  id:'galaxy-termux',
  name:'Galaxy Termux',
  register(api) {
    const dir=process.env.OPENCLAW_STATE_DIR;
    if (!dir) return;
    const binding=JSON.parse(readFileSync(join(dir,'galaxy-termux.json'),'utf8'));
    bridge(api,binding,async ()=>{
      const {callGatewayFromCli}=await import('file:///D:/AI/Assistant/runtime/node_modules/openclaw/dist/plugin-sdk/gateway-runtime.js');
      const {nodes}=await callGatewayFromCli('node.list',{
        url:'ws://127.0.0.1:18789',token:process.env.OPENCLAW_GATEWAY_TOKEN,timeout:'5000',json:true,
      },{},{progress:false,scopes:['operator.read']});
      return nodes.some(n=>n.nodeId===binding.nodeId && n.connected && n.paired && n.platform==='android');
    });
  },
};
