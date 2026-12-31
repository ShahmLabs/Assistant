"""Create one local Assistant push monitor using a private interactive Kuma login."""
from getpass import getpass
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

from uptime_kuma_api import MonitorType, UptimeKumaApi

URL = 'http://127.0.0.1:4301'
NAME = 'Assistant • OpenClaw and AWAC'
STATE = Path(r'D:\AI\Assistant\state\kuma.url')


def configure(api):
    matches = [m for m in api.get_monitors() if m['name'] == NAME]
    if matches:
        if len(matches) != 1 or matches[0]['type'] != MonitorType.PUSH:
            raise RuntimeError('Monitor name conflict')
        monitor_id = matches[0]['id']
    else:
        if STATE.exists():
            raise RuntimeError('Existing push configuration needs review')
        result = api.add_monitor(type=MonitorType.PUSH, name=NAME, interval=420,
                                 pushToken=secrets.token_hex(16), notificationIDList={})
        monitor_id = result['monitorID']
    row = api.get_monitor(monitor_id)
    token = row.get('pushToken') or ''
    if (row['name'] != NAME or row['type'] != MonitorType.PUSH or not row['active']
            or row['interval'] != 420 or not re.fullmatch('[A-Za-z0-9_-]+', token)):
        raise RuntimeError('Monitor readback failed')
    endpoint = f'{URL}/api/push/{token}'
    if not STATE.exists():
        with STATE.open('x', encoding='ascii') as f:
            f.write(endpoint)
    if STATE.read_text(encoding='ascii').strip() != endpoint:
        raise RuntimeError('Existing push configuration differs')
    return monitor_id


def main():
    if not sys.stdin.isatty():
        raise RuntimeError('Local interactive console required')
    print('Local Uptime Kuma sign-in for the Assistant monitor. Credentials are not saved.')
    user = input('Kuma username: ')
    password = getpass('Password: ')
    otp = getpass('Authenticator code if enabled (otherwise Enter): ')
    api = UptimeKumaApi(URL, timeout=30)
    try:
        api.login(user, password, otp)
        del password, otp
        monitor_id = configure(api)
        print(f'Verified monitor {monitor_id}. Checking delivery...')
        subprocess.run([r'C:\Program Files\PowerShell\7\pwsh.exe', '-NoProfile', '-NonInteractive', '-File',
                        str(Path(__file__).with_name('health.ps1')), '-Monitor'], check=True, timeout=100,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(6):
            beats = api.get_monitor_beats(monitor_id, 1)
            if any(b.get('msg') == 'Assistant ready' and b.get('status') == 1 for b in beats):
                print('Kuma confirmed the Assistant heartbeat.')
                return
            time.sleep(2)
        raise RuntimeError('Healthy heartbeat not confirmed')
    finally:
        api.disconnect()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Library exceptions may include private connection details.
        print('Setup did not complete.', type(error).__name__)
        sys.exit(1)
