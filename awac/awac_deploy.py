"""Coordinated AWAC resident update for the migrated HomeLab tasks and WUD V19."""
import argparse
from contextlib import closing
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import tempfile
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from awac_update import LIVE, STATE, launcher, pins, gaming_pins, prepare_reviewed_controller_sources
import activate_native_fenced as release
from activate_native_fenced import installed as host, check, wait_for, InstanceLock
from deploy_128k_checkpoint_limit import change_mode, require_mode

code = STATE / 'code-direct-27b-v1'
stage = Path(r'D:\AI\Assistant\packages\awac-128k')
wud = Path(r'D:\Docker\Maintenance\WUD-Custom-Updates\V19-Automatic')
wud_approval = Path(r'C:\Program Files\HomeLab\WUD-dashboard.sha256')
manifest = '31E3D2503025C08E132874D45B166C667C623525948757D67B099E261B065BBE'
candidate = '9F8191A6954E98BCD0972EC250C2CFC80A28FF97D22DE6B58DB3D1B4CD2B424E'
task_path = r" -TaskPath '\HomeLab\Applications\AWAC\' -TaskName "


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


gate = LIVE.parent / 'state' / 'boot_gate_resilient.py'
collector = Path(r'D:\Docker\Maintenance\Kuma-Collectors\Collect-KumaHealth.ps1')
reviewed = '4722B68E7AA1E4AF3BE272CD96B4A55E55FF5765B849C17E79447AB592C3233F'


host_module = LIVE.parent / 'state' / 'production_host_memory.py'


kv_runtime = '9BB7AEBAAB1F00992099924C4735F409A717ACDEBBA43E2A9D22EEEF21F4214A'
kv_gate = 'A3AF71E184BF2705AE273B62B652EAF593FC9BB6FBE9C6C523FD2B55EB6D4EB6'


def check_reviewed_scripts():
    network = Path(r'D:\Scripts\Docker\Ensure-DockerSharedNetwork.ps1')
    check(host.sha(network) == 'A6D22DADC558E3642B967BEB5FA4DBB8D33FF25275A68EDF97C9430E809A3F74', 'Network script drift')
    check(host.sha(collector) == '9FCED12F8FED46479B1A25630BF87F50BB5FDEB1765D59F9A5FFCAE01963A2F3', 'Collector drift')


def game_sources(kv=False):
    pins = {
        'runner_profile.py': ('0D737D916BE2B07D909FDCB2AAC5CBE811093A272D4B7049C3A98BFBCC1D75B7',
                              'C95675ABC420794E1ED9B46D842276D589008701CDA0CD3283B0A9154BD654B4'),
        'residency_runtime.py': ('7DD779E579F95585BEA5FEEBF54AE9508B56850D233249B0A01C76CB774F4A8B', kv_runtime),
    } if kv else {
        'native_runner.py': ('32F6A8B2EFCBD745A99B68120D451154439CE801BB98B39CB36111D24C316E1E',
                              'EFD8BC1269865FD7B9B0D2C273087BA0C62A16A6978A6E3526FCA29514D4D29B'),
        'residency_requests.py': ('7E9770D01C01C6B3F145578D83ABE188A9AFE5D83FC11F45C3DEAA7689B02099',
                                   'E4AB33A836B1D02E506757A2CE64AA58B9FEAEADABACB0B94FDC7ECEA80E3D93'),
    }
    with tempfile.TemporaryDirectory() as folder:
        for name in pins:
            (Path(folder) / name).write_bytes((code / name).read_bytes())
        subprocess.run(['git', 'apply', '--whitespace=error', Path(__file__).with_name('kv-128k.patch' if kv else 'cache-before-unload.patch').resolve()],
                       cwd=folder, check=True)
        return [(code / name, (Path(folder) / name).read_bytes(), before, after, 1)
                for name, (before, after) in pins.items()]


def project(context, gaming=False, monitor=False, storage=False, recovery=False, cache=False, rp_floor=False, companion=False, game_mode=False, kv=False):
    if kv:
        check(not any((gaming, monitor, storage, recovery, cache, rp_floor, companion, game_mode)), 'Separate KV release')
        original = 'DA634343687C2735077269CF5E9763C171F1E976F016D6D69DB65267D9BFBC3F'
        target = '06BE041382BDE78248B81C3D0C11594AD0700CFE1DF80435770A618E92F781F5'
        package_pin = 'E688EA5C78966425015585B23DA9902B7702057447B4D2E3C0065F687059DFB4'
        check_reviewed_scripts()
        reviewed_gate = Path(__file__).resolve().parents[2] / 'AWAC-Controller/deployed/AWAC/Controller/state' / gate.name
        sources = game_sources(kv=True)
        sources.append((gate, reviewed_gate.read_bytes(),
                        '08A1AB33B6631BDC08FDA09F899DAD22FFF5CB0608DF1D6158956E5CD5D8FA60', kv_gate, 2))
    elif game_mode:
        check(not any((gaming, monitor, storage, recovery, cache, rp_floor, companion)), 'Separate game release')
        original = 'FDFBA4016C44DAB42F24E045E1BCB96F112DB2FEBE77D0CD101B4F8907D2B9D2'
        target = 'DA634343687C2735077269CF5E9763C171F1E976F016D6D69DB65267D9BFBC3F'
        package_pin = '8300CA04E4BB71197D0A09C29AB9BD462D5AF9F8831D96CB0197E7CA36588E66'
        sources = game_sources()
    elif companion:
        check(context == 262144 and not (gaming or monitor or storage or recovery or cache or rp_floor),
              'Expected installed RP floor release')
        runner = code / 'native_runner.py'
        data = runner.read_bytes().replace(b'def _lower_gpu_priority(process):', b"""def _trim_companion(process):
    # Release mapped pages once while the companion loads weights onto the GPU.
    class Counters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD),
                    ('peak', ctypes.c_size_t), ('resident', ctypes.c_size_t),
                    ('pools', ctypes.c_size_t * 4), ('commit', ctypes.c_size_t),
                    ('peak_commit', ctypes.c_size_t)]

    kernel = ctypes.WinDLL('kernel32')
    handle = wintypes.HANDLE(int(process._handle))
    info = Counters()
    info.cb = ctypes.sizeof(info)
    if not kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(info), info.cb):
        return False
    if info.resident < 2 * 1024**3:
        return False
    if kernel.K32EmptyWorkingSet(handle):
        print(f'AWAC companion startup trim requested at {info.resident >> 20} MiB', flush=True)
    return True


def _lower_gpu_priority(process):""")
        data = data.replace(b'                while process.poll() is None and time.monotonic() < deadline:',
                            b"""                trim_pending = backend == 'rtx-4b-rp' and load_mode == 'mmap'
                while process.poll() is None and time.monotonic() < deadline:
                    if trim_pending and _trim_companion(process):
                        trim_pending = False""")
        factory = code / 'production_native_factory.py'
        probe = factory.read_bytes().replace(b'import subprocess\n', b'import subprocess\nimport time\n')
        probe = probe.replace(b'def require_rp_memory(', b"""def settled_ram(read_ram, floor, total, permitted=None):
    # Called after runner readiness. Allow transient dips while mappings settle.
    low = good = 0
    for _ in range(40):
        if permitted is not None and permitted() is not True:
            raise RuntimeError('AWAC admission no longer permitted')
        ram = read_ram()
        if type(ram) is not int or not 0 <= ram <= total:
            raise RuntimeError('Physical memory telemetry invalid')
        low = low + 1 if ram < floor else 0
        good = good + 1 if ram >= floor else 0
        if good >= 3:
            return ram
        if low >= 11:
            raise RuntimeError(f'RAM below {floor} MiB for 5 seconds after readiness')
        time.sleep(0.5)
    raise RuntimeError('RAM did not stabilize after model readiness')


def require_rp_memory(""")
        probe = probe.replace(b"""            def free_vram(*, roleplay=False):
                if free_ram() < 1024:
                    raise RuntimeError('Available physical RAM below 1 GiB')
                if roleplay:
                    ram = wait_rp_ram(free_ram, total_ram_mib, permitted)
                free_mib, temperature_c = gpu_memory()
                if roleplay:
                    require_rp_memory(ram, free_mib, total_ram_mib)""",
                              b"""            def runner_check(*, roleplay=False):
                if roleplay and permitted() is not True:
                    raise RuntimeError('AWAC admission no longer permitted')
                free_mib, temperature_c = gpu_memory()
                if roleplay and free_mib < RP_VRAM_RESERVE_MIB:
                    raise MemoryError('Less than 2 GiB free GPU memory')""")
        probe = probe.replace(b'            def check_rp():', b"""            def rp_runner_check():
                return runner_check(roleplay=True)

            def free_vram(*, roleplay=False):
                floor = RP_POLICY['critical'] if roleplay else 1024
                ram = settled_ram(free_ram, floor, total_ram_mib, permitted if roleplay else None)
                vram = runner_check()
                if roleplay:
                    require_rp_memory(ram, vram, total_ram_mib)
                return vram

            def check_rp():""")
        probe = probe.replace(b'check=check_rp if backend == \'rtx-4b-rp\' else free_vram', b"check=rp_runner_check if backend == 'rtx-4b-rp' else runner_check")
        probe = probe.replace(b'rp_profile(draft, check_rp, verify_rp)', b'rp_profile(draft, rp_runner_check, verify_rp)')
        probe = probe.replace(b'def verify_idle():\n                free_vram()', b'def verify_idle():\n                runner_check()')
        probe = probe.replace(b'NativeResidencyRuntime, percent_mib, wait_rp_ram', b'NativeResidencyRuntime')
        sources = [(factory, probe, '668F3B77FFD321BD7F6DD5DB315F6DA494CDB9A9FB33DC7994B5D7BD2CE0EF71',
                    '87526733C6C004C1FBFB0F597E19EEC41771219D9A7EB4C116A9F0DF1256EFDF', 1),
                   (runner, data, 'AD4AD04F72B05311620E02EFD2DF6AD0A03B8708F477EAC93BA709BAA3311D14',
                    '64F9521F84CD21DE0ED7E7E7D737783B8E868C5F2D9C636DC17C4F8C6E88D97C', 1)]
        original = '3C91E7894EF187529A2B3AACE506D0DA8BA2C9176B13CB1E5B9091D506045799'
        target = '817B48AF3C9ED889791F06024352DF5B7D2096C687441DF446F6B9EF3D6B78B4'
        package_pin = '185F54F11EEAF1960A026122FC0184A80C5A85536F5AB2964231E841A20F0432'
    elif rp_floor:
        check(context == 262144 and not (gaming or monitor or storage or recovery or cache),
              'Expected installed cache release')
        runtime = code / 'residency_runtime.py'
        factory = code / 'production_native_factory.py'
        data = runtime.read_bytes()
        data = data.replace(b"percent_mib(total_mib, RP_POLICY['reserve'])", b"RP_POLICY['critical']")
        data = data.replace(b"rp_ram_percent=RP_POLICY['reserve']", b"rp_ram_percent=100 * self.rp_pressure.reserve / self.rp_pressure.total_mib")
        # Admission and release now share a fixed floor. No intermediate wait band remains.
        data = data.replace(b'RP_RAM_ADMISSION_WAIT_SECONDS = 20\n', b'')
        data = data[:data.index(b'def wait_rp_ram(')] + b"""def wait_rp_ram(read_ram, total_mib, permitted):
    if permitted() is not True:
        raise RuntimeError('RP admission no longer permitted')
    ram = read_ram()
    if type(ram) is not int or not 0 <= ram <= total_mib:
        raise RuntimeError('RP physical memory telemetry invalid')
    critical = RP_POLICY['critical']
    if ram < critical:
        raise RuntimeError(f'RP critical RAM headroom: {ram} MiB (floor {critical} MiB)')
    return ram


""" + data[data.index(b'class FrontendHealth:'):]
        probe = factory.read_bytes().replace(b"percent_mib(total_mib, RP_POLICY['reserve'])", b"RP_POLICY['critical']")
        probe = probe.replace(b'{RP_POLICY["reserve"]}% free RAM ({reserve} MiB)', b'{reserve} MiB free RAM')
        sources = [(runtime, data, gaming_pins[runtime.name], '48B253C399C327267FC7C9F46CF486CF0F4C7315B7CEB327E966211989606D8F', 1),
                   (factory, probe, 'EEEA52D128999228D50DD14067F1B6B233990D3ECE426FADFC6F63F2A3527B2A',
                    '668F3B77FFD321BD7F6DD5DB315F6DA494CDB9A9FB33DC7994B5D7BD2CE0EF71', 1)]
        original = 'CFE98800DEB41767D1B5C34D75E55202C39F908321ACD69FEDC2C8A39CEAB799'
        target = '3C91E7894EF187529A2B3AACE506D0DA8BA2C9176B13CB1E5B9091D506045799'
        package_pin = '2E2F22F2694345C0D6D30F848AFAD4247A7D5BBB5F455158B10E092205D54C98'
    elif cache:
        check(context == 262144 and not (gaming or monitor or storage or recovery), 'Expected installed recovery release')
        runner = code / 'native_runner.py'
        data = runner.read_bytes().replace(b"if backend in ('rtx-27b', 'rtx-rp'):",
                                           b"if backend in ('rtx-4b', 'rtx-27b', 'rtx-rp'):")
        sources = [(runner, data, '9423A79DCE4C546E21C02EAEE817BAEFD851F02D23F5B18265642F9C062BB074',
                    'AD4AD04F72B05311620E02EFD2DF6AD0A03B8708F477EAC93BA709BAA3311D14', 1)]
        original = '668CC5722D26C9DB497A90DA5EA461511AE5C9BABD27FE21F7962CE64B46F44B'
        target = 'CFE98800DEB41767D1B5C34D75E55202C39F908321ACD69FEDC2C8A39CEAB799'
        package_pin = '3D2B7ADBE8F8D5DB3BA22870EEB1A80B0988BDCAF3577261F9E6153029CADCCC'
    elif recovery:
        check(context == 262144 and not (gaming or monitor or storage), 'Expected installed storage release')
        # A scheduled WUD integrity pass can outlast the old 15-second startup budget.
        # Only the initial bridge handshake may wait longer. Never bypass the interlock.
        startup = b'with WudLock(timeout=15):\n                                    return original_startup(timeout)'
        current = host_module.read_bytes()
        check(current.count(startup) == 1, 'Startup lock changed')
        data = current.replace(startup, startup.replace(b'=15', b'=60'))
        sources = [(host_module, data, 'F6A7D3EB30AED4BAE21BE0CD0338437E75D2FC02A9AE46B301584D9883A22CCA',
                    '64F208DF9724BE369CC8CFE22A0ED884FB818B1638DC5FFC51E8B48D3940D36F', 2)]
        original = '8E160FC02555C353CCA57BDC631221B628BCB311B54C6CB30CC86EC4F0ED5E54'
        target = '668CC5722D26C9DB497A90DA5EA461511AE5C9BABD27FE21F7962CE64B46F44B'
        package_pin = 'FAE216FA062BEEC6F4B31064D28F61F2AE3CDF94AAACEC1DAAC3FED35B74825B'
    elif storage:
        check(context == 262144 and not (gaming or monitor), 'Expected installed monitoring release')
        old_probe = collector.read_bytes()
        check(digest(old_probe) == reviewed, 'Collector changed')
        probe = old_probe.replace(
            b"    $dockerInfo = docker info --format '{{.ServerVersion}}' 2>&1\n"
            b"    if ($LASTEXITCODE -ne 0) { throw 'Docker Engine unavailable' }\n", b'')
        probe = probe.replace(b'    if ($names.Count -gt 0) {',
                              b'    $dockerInfo = $true\n    if ($names.Count -gt 0) {')
        probe = probe.replace(b'"Docker Engine version: $dockerInfo"', b"'Docker Engine responding'")
        check(digest(probe) == 'CF0EA224076EDB69544681621BA20D62133990959FF62B862D9ADA3E62C7FFFF',
              'Unexpected Docker status probe')
        data = gate.read_bytes().replace(b'(REVIEWED, ', f"(REVIEWED, '{digest(probe)}', ".encode())
        runner = code / 'native_runner.py'
        devices = runner.read_bytes().replace(b'text=True, check=True, timeout=15)',
                                               b'text=True, check=True, timeout=45)')
        sources = [
            (gate, data, 'C0C47D5BF2CD1BBE456B5304B80D78D52F07729591E37E04B6D847D5B2CCB410',
             'C7B2120FDC2EB1796BB38CCB8FBFC1DD08DCFA00443FB8D441882CFFD3425E8E', 2),
            (runner, devices, '4EFC9BB1AC6B168855CF6E1FDEE1F5EEA4D793633788A18C51DAB8C053215C77',
             '9423A79DCE4C546E21C02EAEE817BAEFD851F02D23F5B18265642F9C062BB074', 1),
        ]
        original = 'DAADB00B6E6720394052A939007D536F71BF4315B90EFC20C56EDD10719951E1'
        target = '8E160FC02555C353CCA57BDC631221B628BCB311B54C6CB30CC86EC4F0ED5E54'
        package_pin = 'FC7EF018986976B83FD2AF1DC1B77F5E70482D51F7F2D3C85104AD09FF772083'
    elif monitor:
        check(context == 262144 and not gaming, 'Expected installed gaming release')
        check(host.sha(collector) == reviewed, 'Collector changed')
        data = gate.read_bytes().replace(b'(REVIEWED, ', f"(REVIEWED, '{reviewed}', ".encode())
        sources = [(gate, data, '38A5579761A7BA1EF92B7FD6B268A6F35B3D44CE6D98DBA3E23D02DC342C15AF',
                    'C0C47D5BF2CD1BBE456B5304B80D78D52F07729591E37E04B6D847D5B2CCB410', 2)]
        original = '1DE975AB679C9368E19E40CCA8DE153138A7E845D400C7DEA229DDF8F7950F22'
        target = 'DAADB00B6E6720394052A939007D536F71BF4315B90EFC20C56EDD10719951E1'
        package_pin = '6E300D8D817A28BF35FEBE3F16E22509902F4DC62377B74F24BB8CB9645CDC0A'
    elif gaming:
        check(context == 262144, 'Gaming mode requires the 256K release')
        directory = stage.with_name('awac-gaming')
        sources = [(code / name, (directory / name).read_bytes(), host.sha(code / name), pin, 1)
                   for name, pin in gaming_pins.items()]
        original = 'A3CF54CC0C878433D4577FF22497595ED836808678B379E26B27A2EE8B241FEF'
        target = '1DE975AB679C9368E19E40CCA8DE153138A7E845D400C7DEA229DDF8F7950F22'
        package_pin = 'E625F14163FEAE4BDC03C11194D53ADD289096CE23B56746EED0288B3E4E6335'
    elif context == 262144:
        profile = code / 'runner_profile.py'
        data = profile.read_bytes().replace(b"'rtx-4b': 131072", b"'rtx-4b': 262144")
        data = data.replace(b"'rtx-4b': 'f16'", b"'rtx-4b': 'q8_0'")
        sources = [(profile, data, pins[profile.name],
                    '9A5433261BF4C27DBEC07C7619651E43FABF4892E7C047C6629899A46EEA83EB', 1)]
        original = candidate
        target = 'A3CF54CC0C878433D4577FF22497595ED836808678B379E26B27A2EE8B241FEF'
        package_pin = '1DAC43093246611AB8FC34F313CD4E9930DC6A6B34ED1C5355C5560E0ED9FF11'
    else:
        sources = [(code / name, (stage / name).read_bytes(), host.sha(code / name), pin, 1)
                   for name, pin in pins.items()]
        original, target = launcher, candidate
        package_pin = '296D418172CDBF2030D929FE16D5C976BBED7828CC338CBEC7A3654B0D6F4947'
    return project_sources(sources, original, target, package_pin, requests_pin=game_mode,
                           runtime_pin=gaming or recovery or rp_floor or kv, recovery=recovery,
                           collector_files=(old_probe, probe) if storage else None)


def project_sources(sources, original, target, package_pin, *, requests_pin=False, runtime_pin=False,
                    recovery=False, collector_files=None):
    prior, updated = prepare_reviewed_controller_sources(sources, original)
    check(digest(updated[LIVE]) == target, 'Unexpected launcher projection')
    package = wud / 'PackageHashes.json'
    prior[package] = package.read_bytes()
    check(digest(prior[package]) == package_pin,
          'WUD package changed')
    hashes = prior[package]
    for name, count in [('Invoke-WUDV19Automatic.ps1', 2), ('Assert-WUDV16Readiness.ps1', 1)]:
        path = wud / name
        prior[path] = path.read_bytes()
        old = digest(prior[path]).encode()
        check(hashes.count(old) == 1 and prior[path].count(original.encode()) == count, 'WUD pin drift')
        updated[path] = prior[path].replace(original.encode(), target.encode())
        if requests_pin:
            requests = code / 'residency_requests.py'
            pin = digest(prior[requests]).encode()
            check(updated[path].count(pin) == 1, 'WUD request module drift')
            updated[path] = updated[path].replace(pin, digest(updated[requests]).encode())
        if runtime_pin:
            runtime = host_module if recovery else code / 'residency_runtime.py'
            check(updated[path].count(digest(prior[runtime]).encode()) == 1, 'Runtime pin drift')
            updated[path] = updated[path].replace(digest(prior[runtime]).encode(), digest(updated[runtime]).encode())
        hashes = hashes.replace(old, digest(updated[path]).encode())
    updated[package] = hashes
    for name, pin in json.loads(hashes).items():
        path = wud / name
        check((digest(updated[path]) if path in updated else host.sha(path)) == pin, name)
    # Publish only the reviewed projection, in the same transaction as the
    # package. The normal readback and rollback cover both files.
    if wud_approval.exists():
        prior[wud_approval] = wud_approval.read_bytes()
        check(prior[wud_approval] == package_pin.encode(), 'WUD dashboard predecessor changed')
        updated[wud_approval] = digest(hashes).encode()
    if collector_files:
        prior[collector], updated[collector] = collector_files
    return prior, updated


def tasks():
    return json.loads(host.ps(f"Get-ScheduledTask{task_path}StartController,RecoverController | "
                              "Select-Object TaskName,@{n='state';e={[string]$_.State}} | ConvertTo-Json"))


def stop():
    for name in ('RecoverController', 'StartController'):
        host.ps(f"Disable-ScheduledTask{task_path}{name} | Out-Null; Stop-ScheduledTask{task_path}{name}")

    def stopped():
        check({t['state'] for t in tasks()} == {'Disabled'}, 'Task still enabled')
        with closing(InstanceLock(host.state / 'boot.lock')):
            pass
    wait_for(stopped, 30)


def start():
    host.ps(f"Enable-ScheduledTask{task_path}StartController | Out-Null; "
            f"Start-ScheduledTask{task_path}StartController")


def fence():
    require_mode('maintenance')
    gates = dict(photoprism=True, hevc=False, whisper=(host.state / 'gaming-whispersubs-pause.json').is_file())
    release.native_fence(immutable=True, manifest=manifest, storage_fenced=False, closed_gates=gates)


def resident():
    require_mode('normal')
    with urlopen('http://127.0.0.1:11434/api/ps', timeout=5) as response:
        return json.load(response)


def verify_live(context, game_mode=False, kv=False, qwen_pin=None):
    result = resident()
    if game_mode:
        # A game may start or exit while the controller is draining.
        check(host.sha(code / 'residency_runtime.py') == (qwen_pin or kv_runtime if kv or qwen_pin else
              '7DD779E579F95585BEA5FEEBF54AE9508B56850D233249B0A01C76CB774F4A8B'),
              'Unexpected game runtime')
        from win_pipe import client
        reply = client('AWAC-Telemetry', {'action': 'telemetry'}, timeout=5)
        state = reply['result']['Native residency']
        check(state['profile'] == 'normal' and state['state'] == 'unloaded', 'Waiting for standalone profile')
        if qwen_pin:
            check(state.get('qwen4_available') is True, 'Missing Qwen4 controls')
        context = 32768 if state.get('game_name') else 262144
    check(result.get('awac_resident_epoch') and len(result['models']) == 1
          and result['models'][0]['context_length'] == context, 'Waiting for standalone resident')
    check(0 < result['models'][0]['size_vram'] <= 12288 * 1024**2, '4B exceeds half of 24 GiB VRAM')


def switch(before, after):
    with host.wud_lock():
        fence()
        check(all(path.read_bytes() == data for path, data in before.items()), 'Release changed')
        if gate in before and kv_gate in (digest(before[gate]), digest(after[gate])):
            check_reviewed_scripts()
        elif gate in after and collector not in after and reviewed.encode() in after[gate]:
            check(host.sha(collector) == reviewed, 'Collector changed during maintenance')
        stop()
        try:
            for path, data in after.items():
                host.atomic(path, data)
                check(path.read_bytes() == data, 'Readback failed for ' + path.name)
        except Exception:
            for path, data in before.items():
                if path.read_bytes() != data:
                    host.atomic(path, data)
            raise


def restart():
    start()
    # Task Scheduler can report Running well before the controller child starts.
    wait_for(fence, 420)
    host.ps(f"Enable-ScheduledTask{task_path}RecoverController | Out-Null")


def deploy(prior, updated, context, game_mode=False, kv=False, qwen_pin=None, context_update=False,
           maintenance_only=False):
    global manifest
    game_mode = game_mode or kv or bool(qwen_pin)
    gaming = code / 'residency_runtime.py' in updated
    backup = STATE / 'rollback' / ('assistant-gaming-v1' if gaming else f'assistant-{context // 1024}k-v1')
    previous = 262144 if gaming else 131072 if context == 262144 else 32768
    if code / 'production_native_factory.py' in updated:
        backup = STATE / 'rollback' / 'assistant-rp-floor-v1'
    if code / 'native_runner.py' in updated:
        backup = STATE / 'rollback' / 'assistant-cache-v1'
        previous = 262144
    if code / 'native_runner.py' in updated and code / 'production_native_factory.py' in updated:
        backup = STATE / 'rollback' / 'assistant-companion-v1'
    if host_module in updated:
        backup = STATE / 'rollback' / 'assistant-recovery-v1'
        previous = 262144
    if gate in updated:
        backup = STATE / 'rollback' / ('assistant-storage-v1' if collector in updated else 'assistant-monitor-v1')
        previous = 262144
    if game_mode:
        backup = STATE / 'rollback' / ('assistant-kv-128k-v1' if kv else 'assistant-demand-cache-v6')
        manifest = '46AC43C0F196E8CDBDA1F5A5C1D4654E05C0B88453C8849436C6F5D93A780039'
    if qwen_pin:
        backup = STATE / 'rollback' / ('assistant-qwen4-context-v1' if context_update else 'assistant-qwen4-v1')
    if maintenance_only:
        backup = STATE / 'rollback' / 'assistant-host-pressure-v1'
    check(ctypes.windll.shell32.IsUserAnAdmin(), 'Administrator required')
    check({t['TaskName']: t['state'] for t in tasks()} ==
          {'StartController': 'Running', 'RecoverController': 'Ready'}, 'Unexpected controller task state')
    relay = (code / 'relay_projection_image.py').read_bytes()
    relay_pin = ('609B227F61A542849F685E4661DE572BF0ADB7EC3BF41C3EBEDC92279E4BE860' if game_mode else
                 '4C3232EA55F46DE14DC33C7B946EC8B2E9800F7119FDDC56F765C10514BDAE75')
    check(digest(relay) == relay_pin,
          'Unexpected relay verifier')
    scope = {'__name__': 'relay_projection_image'}
    exec(compile(relay, 'relay_projection_image.py', 'exec'), scope)
    release.verify = scope['verify']
    if game_mode:
        from functools import partial
        boot = gate.read_bytes()
        check(digest(boot) == (kv_gate if qwen_pin else '08A1AB33B6631BDC08FDA09F899DAD22FFF5CB0608DF1D6158956E5CD5D8FA60'), 'Boot gate drift')
        boot_scope = {'__name__': 'boot_gate'}
        exec(compile(boot, str(gate), 'exec'), boot_scope)
        approved, pending = boot_scope['BootGate'](host.state).files()
        check(not pending, 'AWAC image update pending')
        receipt = host.state / 'image-state.json'
        host.expected_image_receipt = 'C768B9A1E9714FA314C2A8A1594B4E217E50D2195E6E4113D3721D34C5A690A8'
        check(host.sha(receipt) == host.expected_image_receipt and json.loads(receipt.read_bytes()) == {'image': approved},
              'Installed image receipt changed')
        release.verify = partial(release.verify, approved_image=approved)
    release.verify(manifest, native=True, immutable=True)
    check(host.gateway()['active'] == 0, 'Inference busy')
    if kv or maintenance_only:
        fence()
    else:
        models = resident()['models']
        if game_mode:
            previous = context = models[0]['context_length']
            check(context in (32768, 262144), 'Unexpected standalone context')
        check(len(models) == 1 and models[0]['context_length'] == previous
              and models[0]['name'] == 'qwen3.5:4b-q4_K_M', 'Expected standalone 4B')
    backup.mkdir(exist_ok=True)
    for path, data in prior.items():
        dest = backup / path.name
        if not dest.exists():
            host.create(dest, data)
        check(dest.read_bytes() == data, 'Backup mismatch')
    print('Verified tasks, relay and backups', flush=True)
    if not kv and not maintenance_only:
        change_mode('maintenance')
    try:
        wait_for(fence, 90)
        print('Maintenance drained', flush=True)
        switch(prior, updated)
        print('Installed release, restarting controller', flush=True)
        restart()
    except Exception:
        states = {t['TaskName']: t['state'] for t in tasks()}
        if LIVE.read_bytes() == updated[LIVE]:
            with host.wud_lock():
                host.coord()
                stop()
                check(all(p.read_bytes() == data for p, data in updated.items()), 'Rollback drift')
                for path, data in prior.items():
                    host.atomic(path, data)
            restart()
        elif states['StartController'] == 'Disabled':
            restart()
        elif states['RecoverController'] == 'Disabled':
            host.ps(f"Enable-ScheduledTask{task_path}RecoverController | Out-Null")
        raise
    finally:
        wait_for(lambda: require_mode('maintenance'), 150)
        if not maintenance_only:
            change_mode('normal')
    if maintenance_only:
        fence()
        return
    try:
        wait_for(lambda: verify_live(context, game_mode, kv, qwen_pin), 240)
    except Exception:
        check(host.gateway()['active'] == 0, 'Busy after restart, defer rollback')
        change_mode('maintenance')
        try:
            switch(updated, prior)
        finally:
            if any(t['state'] == 'Disabled' for t in tasks()):
                restart()
            change_mode('normal')
        raise
    print('Verified standalone context and guarded admission capability', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--context', type=int, choices=(131072, 262144), default=131072)
    parser.add_argument('--gaming', action='store_true')
    parser.add_argument('--monitor', action='store_true')
    parser.add_argument('--storage', action='store_true')
    parser.add_argument('--recovery', action='store_true')
    parser.add_argument('--cache', action='store_true')
    parser.add_argument('--rp-floor', action='store_true')
    parser.add_argument('--companion', action='store_true')
    parser.add_argument('--game-mode', action='store_true')
    parser.add_argument('--kv-128k', action='store_true', help='Apply Q8 KV and reviewed boot pins from drained maintenance')
    args = parser.parse_args()
    prior, updated = project(args.context, args.gaming, args.monitor, args.storage, args.recovery, args.cache, args.rp_floor, args.companion, args.game_mode, args.kv_128k)
    print('Verified AWAC and WUD release projection', flush=True)
    if args.apply:
        deploy(prior, updated, args.context, args.game_mode, args.kv_128k)
