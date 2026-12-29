"""Project the Qwen4 coding mode, then install only with an explicit --apply."""
import argparse
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import awac_deploy as a
from awac_deploy import check, digest

ROOT = Path(__file__).resolve().parent
PINS = json.loads((ROOT / 'qwen4-pins.json').read_bytes())
RUNTIME = 'runtime-qwen4-b13791'
DESKTOP = Path(r'C:\Program Files\HomeLab\AWAC\Desktop')


def project(bundle, context_update=False):
    pins = json.loads((ROOT / 'qwen4-context.json').read_bytes()) if context_update else PINS
    patch = 'qwen4-context.patch' if context_update else 'qwen4.patch'
    sources = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in pins['modules']:
            data = (a.code / name).read_bytes()
            (Path(tmp) / name).write_bytes(data.replace(b'\r\n', b'\n'))
        subprocess.run(['git', 'apply', '--whitespace=error', ROOT / patch], cwd=tmp, check=True)
        for name, (old, new) in pins['modules'].items():
            path = a.code / name
            data = (Path(tmp) / name).read_bytes()
            if b'\r\n' in path.read_bytes():
                data = data.replace(b'\n', b'\r\n')
            sources.append((path, data, old, new, 1))
    prior, updated = a.project_sources(
        sources, pins.get('prior', '06BE041382BDE78248B81C3D0C11594AD0700CFE1DF80435770A618E92F781F5'), pins['launcher'],
        pins.get('package', 'A0181B6CCE62ABE5630A049DADDA37BCC0BB38126DB326617727BA5C914C6EDD'), requests_pin=True, runtime_pin=True)
    desktop = pins.get('desktop') or {
        'AWAC.dll': ('0285DE2CE581F631251DC3AA473EF08891F96790819894196F46AD0FAB4362FD',
         '46584A058361EBD24AED228773E0D3204062627A573F9DD90505B93417AD7BFA'),
        'Client/bridge.py': ('A66BA9C6FA1EBBC4A9A518F173C36C2BC108944DFC657B54189698B093C99ADC',
         'F429637ADCD1E027F0026436ED777E7904F6672139100176E91C75C7DC32E13B'),
    }
    for name, (old, new) in desktop.items():
        path = DESKTOP / name
        prior[path], updated[path] = path.read_bytes(), (bundle / 'desktop' / name).read_bytes()
        check(digest(prior[path]) == old and digest(updated[path]) == new, 'Dashboard drift: ' + name)
    return prior, updated


def runtime_files(bundle, install):
    source, dest = bundle / RUNTIME, a.STATE / RUNTIME
    inventory = (source / 'inventory.json').read_bytes()
    check(digest(inventory) == PINS['inventory'], 'Unexpected Qwen4 inventory')
    for name, expected in {**json.loads(inventory), 'inventory.json': PINS['inventory']}.items():
        data = (source / name).read_bytes()
        check(digest(data) == expected, name)
        if install:
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                a.host.create(path, data)
            check(a.host.sha(path) == expected, name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--context-update', action='store_true')
    args = parser.parse_args()
    pins = json.loads((ROOT / 'qwen4-context.json').read_bytes()) if args.context_update else PINS
    prior, updated = project(args.bundle, args.context_update)
    if args.apply:
        check(ctypes.windll.shell32.IsUserAnAdmin(), 'Administrator required')
        check(a.host.ps("if (Get-Process AWAC -ErrorAction SilentlyContinue) { 'open' } else { 'closed' }").strip() == 'closed',
              'Exit the AWAC desktop application before installing')
    runtime_files(a.STATE if args.context_update else args.bundle, args.apply and not args.context_update)
    print('Verified Qwen4 release, runtime, desktop and WUD pins', flush=True)
    if args.apply:
        a.deploy(prior, updated, 131072, context_update=args.context_update, qwen_pin=pins['modules']['residency_runtime.py'][1])
