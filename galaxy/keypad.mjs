import {execFile} from 'node:child_process';
import {promisify} from 'node:util';

const symbols={'×':'*','÷':'/','−':'-','AC':'C'};

export function keypad(xml,pkg) {
  const keys=new Map(), values=[];
  for (const [node] of xml.matchAll(/<node\s[^>]*>/g)) {
    const attr=Object.fromEntries(Array.from(node.matchAll(/ ([\w-]+)="([^"]*)"/g),m=>[m[1],m[2]]));
    if (attr.package!==pkg || attr.enabled!=='true' || attr.password==='true') continue;
    const text=attr.text?.trim();
    const number=text?.match(/^([-−]?\d+(?:[,.]\d+)*)(?:\s+[\p{L} ]+)?$/u);
    if (/EditText$/.test(attr.class) && number) values.push(number[1]);
    if (attr.clickable!=='true' || !/Button$/.test(attr.class)) continue;
    const key=symbols[text]??text;
    const bounds=attr.bounds?.match(/^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$/);
    if (!bounds || !/^[0-9C=+*/-]$/.test(key)) continue;
    const [,l,t,r,b]=bounds.map(Number);
    keys.set(key,keys.has(key)?null:{x:(l+r)>>1,y:(t+b)>>1});
  }
  if (![...'0123456789+C='].every(k=>keys.get(k))) throw Error('No unambiguous calculator keypad in front.');
  return {keys,display:values.length===1?values[0]:undefined};
}

export function locate(xml,pkg,label) {
  const normalize=s=>s.trim().normalize('NFC').toLowerCase();
  const wanted=normalize(label??'');
  const controls=new Set();
  const words=s=>normalize(s).match(/[\p{L}\p{N}]+/gu) ?? [];
  const terms=words(wanted);
  const matches=[[],[],[]];
  for (const [node] of xml.matchAll(/<node\s[^>]*>/g)) {
    const attr=Object.fromEntries(Array.from(node.matchAll(/ ([\w-]+)="([^"]*)"/g),m=>[m[1],m[2]]));
    if (attr.package!==pkg || attr.enabled!=='true' || attr.password!=='false' || attr['visible-to-user']==='false') continue;
    const clickable=attr.clickable==='true';
    const labels=[attr['content-desc'],/EditText$/.test(attr.class)?null:attr.text]
      .filter(Boolean).map(s=>s.replaceAll('&amp;','&').replaceAll('&quot;','"').trim()).filter(Boolean);
    if (clickable && !labels.length && attr['resource-id']?.includes('/'))
      labels.push(attr['resource-id'].split('/').at(-1));
    const exact=labels.some(s=>normalize(s)===wanted);
    if (wanted && !exact) {
      if (!clickable || !terms.length) continue;
      const id=words((attr['resource-id']??'').split('/').at(-1));
      if (!terms.every(t=>id.includes(t)) ||
          !labels.some(s=>(' '+words(s).join(' ')+' ').includes(' '+terms.join(' ')+' '))) continue;
    }
    const bounds=attr.bounds?.match(/^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$/);
    if (!bounds) continue;
    const [,l,t,r,b]=bounds.map(Number);
    if (r<=l || b<=t) continue;
    if (!wanted) {
      const name=labels.find(s=>s.length<=80 && !/[\x00-\x1f]/.test(s));
      if (clickable && name && controls.size<32) controls.add(name);
      continue;
    }
    matches[exact ? (clickable ? 0 : 1) : 2].push({state:'found',x:Math.floor((l+r)/2),y:Math.floor((t+b)/2)});
  }
  if (!wanted) return {state:'controls',labels:[...controls]};
  const best=matches.find(group=>group.length);
  if (!best) return {state:'not_found'};
  return best.length===1 ? best[0] : {state:'ambiguous'};
}

export async function screenAction({package:pkg,action,expression,label},binding,discover,send,signal) {
  const check=async()=>{
    const status=await send({action:'status'});
    if (status.state!=='ready' || status.foreground!==pkg) throw Error('Unlock the phone and bring the requested app to the foreground.');
    return status.size;
  };
  const size=await check();
  const adb=async(...args)=>(await promisify(execFile)(binding.adbPath,args,
    {windowsHide:true,timeout:7500,signal,maxBuffer:2*1024*1024})).stdout;
  const port=await discover(await adb('mdns','services'),binding.adbService,binding.tailnetIp);
  if (!port) throw Error('No verified Wireless debugging endpoint.');
  const target=binding.tailnetIp+':'+port;
  await adb('connect',target);
  const serial=(await adb('-s',target,'shell','getprop','ro.serialno')).trim();
  if (!serial || !binding.adbService.startsWith('adb-'+serial+'-')) throw Error('Galaxy identity mismatch.');
  // Keep the hierarchy in memory. Only return matches for the verified foreground app.
  const dump=()=>adb('-s',target,'exec-out','uiautomator','dump','/dev/tty').catch(()=>{throw Error('Screen inspection unavailable.');});
  if (action==='find' || action==='tap') {
    const result=locate(await dump(),pkg,label);
    if (await check()!==size) throw Error('Screen changed during lookup.');
    if (action==='tap' && result.state==='found') {
      signal?.throwIfAborted();
      return send({action:'tap',package:pkg,x:result.x,y:result.y});
    }
    return result;
  }
  const read=async()=>keypad(await dump(),pkg);
  const {keys}=await read();
  const buttons=[...'C'+expression.replaceAll(' ','')+'='].map(k=>keys.get(k));
  if (buttons.some(p=>!p) || await check()!==size) throw Error('Calculator layout unavailable or changed.');
  for (const point of buttons) {
    signal?.throwIfAborted();
    const result=await send({action:'tap',package:pkg,...point});
    if (result.state!=='dispatched') throw Error('Calculator input interrupted. Do not replay.');
  }
  const {display}=await read();
  return display ? {state:'verified',display} : {state:'dispatched',display:'unconfirmed'};
}
