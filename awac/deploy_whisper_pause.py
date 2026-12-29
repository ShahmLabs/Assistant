"""Install the monitor policy between AWAC worker reservations."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.environ['AWAC_RESIDENCY_STAGE'])
from activate_native_fenced import installed as host, check, STATE

SOURCE = host.state / 'Manage-AwacGamingPressure.py'
OLD = '1d6b2d2d36256df6c1af6d06c55357941736f5dc44ae3877d61cc0b125c1bb70'
NEW = 'e107d1c8c4067b08443297445f6ae03a4f4e38ece10fa1293545136246565cd7'


def project(original):
    check(hashlib.sha256(original).hexdigest() == OLD, 'Unexpected GPU manager version')
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / SOURCE.name
        path.write_bytes(original)
        patch = Path(__file__).resolve().with_name('whisper-monitor-pause.patch')
        subprocess.run(['git', 'apply', '--whitespace=error', patch], cwd=directory, check=True)
        updated = path.read_bytes()
    check(hashlib.sha256(updated).hexdigest() == NEW, 'Unexpected pause policy')
    compile(updated, SOURCE.name, 'exec')
    return updated


def install(original, updated):
    check(ctypes.windll.shell32.IsUserAnAdmin(), 'Administrator required')
    with host.wud_lock():
        check(not (host.state / 'gaming-whispersubs-pause.json').exists(), 'Worker reservation active')
        check(SOURCE.read_bytes() == original, 'GPU manager changed')
        backup = STATE / 'rollback' / 'whisper-monitor-pause-v1'
        backup.mkdir(exist_ok=True)
        saved = backup / SOURCE.name
        if not saved.exists():
            host.create(saved, original)
        check(saved.read_bytes() == original, 'Backup mismatch')
        host.atomic(SOURCE, updated)
        if SOURCE.read_bytes() != updated:
            host.atomic(SOURCE, original)
            raise RuntimeError('Readback failed, original restored')
    print('Verified installed GPU manager and rollback copy')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    original = SOURCE.read_bytes()
    updated = project(original)
    print('WhisperSubs monitor policy verified')
    if args.apply:
        for attempt in range(60):
            try:
                install(original, updated)
                break
            except RuntimeError as error:
                if str(error) != 'WUD interlock occupied' or attempt == 59:
                    raise
                time.sleep(1)
