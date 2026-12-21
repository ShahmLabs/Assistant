"""Stage the resident-only AWAC update and check its pinned launcher before maintenance."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

maintenance = Path(r'D:\Projects\AWAC\Maintenance\Residency')
sys.path.insert(0, str(maintenance))
from activate_native_fenced import STATE, LIVE, prepare_reviewed_controller_sources, install_reviewed_controller_sources

launcher = 'D0B1FF9479028543834B241555A826886E0131CBF15A26F30B53DA427892F3C6'
pins = {
    'gateway.py': '86157742F5576F188164EDF4A7DF805EFFE80DD73A4B4B4285255D93599083E5',
    'native_endpoint.py': 'BA865E72D648C640DD16ED36DE6965097FC97567682FBE0BDEAE63FE9708D20D',
    'residency_control.py': '8C5E9550A4DF3ED45A17A8B50077BCFE1FDB1910EF6FFAB80C5CD95A3B7E1804',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true', help='Requires AWAC Maintenance and administrator rights')
    args = parser.parse_args()
    code = STATE / 'code-direct-27b-v1'
    patch = Path(__file__).resolve().with_name('awac-resident.patch')
    with tempfile.TemporaryDirectory(dir='D:/AI/Assistant/packages') as directory:
        stage = Path(directory)
        before = {}
        for name in pins:
            data = (code / name).read_bytes()
            before[name] = hashlib.sha256(data).hexdigest().upper()
            (stage / name).write_bytes(data)
        test = 'test_native_gateway.py'
        (stage / test).write_bytes((maintenance / test).read_bytes().replace(b'\r\n', b'\n'))
        subprocess.run(['git', 'apply', '--whitespace=error', patch], cwd=stage, check=True)
        sources = [(code / name, (stage / name).read_bytes(), before[name], pin, 1)
                   for name, pin in pins.items()]
        _, updated = prepare_reviewed_controller_sources(sources, launcher)
        print('Projected launcher SHA256', hashlib.sha256(updated[LIVE]).hexdigest().upper())
        if not args.install:
            suite = 'test_native_gateway.NativeGatewayTests.'
            subprocess.run([sys.executable, '-B', '-m', 'unittest',
                            suite + 'test_closed_gate_and_authenticated_native_chat',
                            suite + 'test_production_relay_uses_native_auth_and_fails_closed_without_fallback'],
                           cwd=stage, env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (code, maintenance)))),
                           check=True)
            return
    paused = (STATE.parent / 'gaming-whispersubs-pause.json').is_file()
    print(install_reviewed_controller_sources(
        sources, launcher, 'assistant-resident-epoch',
        closed_gates={'photoprism': True, 'hevc': False, 'whisper': paused}))


if __name__ == '__main__':
    main()
