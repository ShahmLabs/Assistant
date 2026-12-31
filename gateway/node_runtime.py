"""Keep the OpenClaw runtime identifiable without changing the system Node installation."""
import filecmp
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory


def gateway_node(directory, source=Path('C:/Program Files/nodejs/node.exe')):
    target = directory / 'HomeLink.OpenClaw.exe'
    try:
        if target.is_file() and filecmp.cmp(source, target, shallow=False):
            return target
        directory.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory) as staging:
            candidate = Path(staging) / target.name
            shutil.copyfile(source, candidate)
            if filecmp.cmp(source, candidate, shallow=False):
                candidate.replace(target)
                return target
    except OSError:
        pass
    return source
