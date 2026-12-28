"""Stage the resident-only AWAC update and check its pinned launcher before maintenance."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

maintenance = Path(os.environ['AWAC_RESIDENCY_STAGE'])
sys.path.insert(0, str(maintenance))
from activate_native_fenced import STATE, LIVE, prepare_reviewed_controller_sources

launcher = 'D0B1FF9479028543834B241555A826886E0131CBF15A26F30B53DA427892F3C6'
pins = {
    'runner_profile.py': '1DD56A6C0E1F2CD19D8927886414594734A65456E8399B4641B64E72FF22E626',
    'gateway.py': '86157742F5576F188164EDF4A7DF805EFFE80DD73A4B4B4285255D93599083E5',
    'native_endpoint.py': 'BA865E72D648C640DD16ED36DE6965097FC97567682FBE0BDEAE63FE9708D20D',
    'residency_control.py': '8C5E9550A4DF3ED45A17A8B50077BCFE1FDB1910EF6FFAB80C5CD95A3B7E1804',
}


gaming_pins = {
    'runner_profile.py': '4A455A3253F61FE86A3A11661A14542EC90B688C7AD4D1260339FDE6D8A4F2ED',
    'residency_transition.py': '600561F8F44B0394C830069F7AD845AC0F65477E362D9AEE414A84EFDB3AEFE7',
    'residency_runtime.py': 'A135F1B06054EEC669A3D66B56507F0E64107670DB7AAC69D34CA685C067C789',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, help='Write verified modules to a new directory')
    parser.add_argument('--gaming', action='store_true', help='Build the gaming overlay from the 256K release')
    options = parser.parse_args()
    code = STATE / 'code-direct-27b-v1'
    patch = Path(__file__).resolve().with_name('awac-resident.patch')
    with tempfile.TemporaryDirectory(dir='D:/AI/Assistant/packages') as directory:
        stage = Path(directory)
        if options.gaming:
            for name in gaming_pins:
                (stage / name).write_bytes((code / name).read_bytes())
            subprocess.run(['git', 'apply', '--whitespace=error', patch.with_name('awac-gaming.patch')],
                           cwd=stage, check=True)
            for name, pin in gaming_pins.items():
                data = (stage / name).read_bytes().replace(b'\r\n', b'\n')
                if hashlib.sha256(data).hexdigest().upper() != pin:
                    raise RuntimeError(f'Gaming candidate drift in {name}')
                (stage / name).write_bytes(data)
            if options.export:
                options.export.mkdir()
                for name in gaming_pins:
                    (options.export / name).write_bytes((stage / name).read_bytes())
            print('Verified gaming profile sources')
            return
        before = {}
        for name in pins:
            data = (code / name).read_bytes()
            before[name] = hashlib.sha256(data).hexdigest().upper()
            (stage / name).write_bytes(data)
        test = 'test_native_gateway.py'
        (stage / test).write_bytes((maintenance / 'tests' / test).read_bytes().replace(b'\r\n', b'\n'))
        subprocess.run(['git', 'apply', '--whitespace=error', patch], cwd=stage, check=True)
        # Preserve the LF-only production runner profile on Windows checkouts.
        profile = stage / 'runner_profile.py'
        profile.write_bytes(profile.read_bytes().replace(b'\r\n', b'\n'))
        sources = [(code / name, (stage / name).read_bytes(), before[name], pin, 1)
                   for name, pin in pins.items()]
        _, updated = prepare_reviewed_controller_sources(sources, launcher)
        print('Projected launcher SHA256', hashlib.sha256(updated[LIVE]).hexdigest().upper())
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (code, maintenance))))
        subprocess.run([sys.executable, '-B', '-c', """
from runner_profile import CONTEXT_4B, KV_4B, runner_arguments
assert CONTEXT_4B == {'rtx-4b': 131072, 'rtx-4b-small': 4096, 'intel-4b': 16384, 'rtx-4b-rp': 16384}
for backend, size in CONTEXT_4B.items():
    args = runner_arguments(backend, 'D:/test/server.exe', 'D:/test/weights', 'D:/test/projector',
                            12345, 'D:/test/key', size, KV_4B[backend],
                            device='Vulkan0' if backend == 'intel-4b' else 'CUDA0',
                            microbatch=64 if backend == 'rtx-4b-small' else 512)
    assert int(args[args.index('-c') + 1]) == size
print('Staged 4B contexts', CONTEXT_4B)
"""], cwd=stage, env=env, check=True)
        suite = 'test_native_gateway.NativeGatewayTests.'
        subprocess.run([sys.executable, '-B', '-m', 'unittest',
                        suite + 'test_closed_gate_and_authenticated_native_chat',
                        suite + 'test_production_relay_uses_native_auth_and_fails_closed_without_fallback'],
                       cwd=stage, env=env,
                       check=True)
        if options.export:
            options.export.mkdir()
            for name in pins:
                (options.export / name).write_bytes(updated[code / name])


if __name__ == '__main__':
    main()
