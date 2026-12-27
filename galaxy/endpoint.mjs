import {readFileSync} from 'node:fs';
import {galaxyPort} from './index.mjs';

const {adbPath,adbService,tailnetIp}=JSON.parse(readFileSync('D:/AI/Assistant/state/galaxy-termux.json','utf8'));
const port=await galaxyPort({adbPath,adbService,tailnetIp});
if (port) console.log(tailnetIp+':'+port);
else {
  console.error('No unique live Galaxy endpoint. Check trusted Wi-Fi, Wireless debugging and Tailscale.');
  process.exitCode=1;
}
