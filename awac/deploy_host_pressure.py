"""Apply the host-pressure policy to the Qwen4 controller in committed Maintenance."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import awac_deploy as a

LAUNCHER = '5C6111EDF37FBFD92AB8B31198937A8F4513D9A4E1F0D1E6528C2B52BB9F49E2'
RUNTIME = '21834281EB44F0EEC1871C481037D1452FF996B52753041A3CCAF2869BC1EBDF'
BEFORE = 'EAC9E4849CB52B3FB37A3837C7FC050FA82945CA11C65BBE9681BBE3EEF819DB'
AFTER = 'CF8F62C71F6E8E4FFCD19FD459F2AA966EB78AB6B4F1340187A0290F35EDC80B'


def project():
    module = a.code / 'residency_requests.py'
    a.check(a.host.sha(a.code / 'residency_runtime.py') == RUNTIME, 'Runtime changed')
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / module.name
        target.write_bytes(module.read_bytes())
        patch = Path(__file__).resolve().with_name('host-pressure.patch')
        subprocess.run(['git', 'apply', '--whitespace=error', patch], cwd=directory, check=True)
        return a.prepare_reviewed_controller_sources(
            [(module, target.read_bytes(), BEFORE, AFTER, 1)], LAUNCHER)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    prior, updated = project()
    print('Projected launcher', a.digest(updated[a.LIVE]), flush=True)
    if args.apply:
        a.require_mode('maintenance')
        a.deploy(prior, updated, 131072, qwen_pin=RUNTIME, maintenance_only=True)
        print('Verified maintenance after deployment')
