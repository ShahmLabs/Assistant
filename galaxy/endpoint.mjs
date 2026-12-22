import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {advertisedPort} from './index.mjs';

const {adbPath,adbService,tailnetIp}=JSON.parse(readFileSync('D:/AI/Assistant/state/galaxy-termux.json','utf8'));
const records=execFileSync(adbPath,['mdns','services'],{windowsHide:true,timeout:5000,encoding:'utf8'});
const port=await advertisedPort(records,adbService,tailnetIp);
if (port) console.log(tailnetIp+':'+port);
else {
  console.error('No unique live Galaxy endpoint. Check trusted Wi-Fi, Wireless debugging and Tailscale.');
  process.exitCode=1;
}
