"""Build the pinned Node-only OpenClaw tar for npm ci. No source files are changed."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from urllib.request import urlopen

version = "2026.12.16"
expected = "mhLE3PUWgGa3Uemsh3ZMEGFV382XaVJAp+ithRkh4kGlp7Rc8fkNzsQ3JOP7PquJGr8n/bcGkNoicWlB/mnQXw=="
folder = Path(__file__).resolve().parent
source = folder / f"openclaw-{version}.tgz"
target = folder / f"openclaw-{version}-node.tar"

if sys.argv[1:]:
    if len(sys.argv) != 3 or sys.argv[1] != "--check-installed":
        raise SystemExit("Usage: build-node.py [--check-installed DIRECTORY]")
    runtime = Path(sys.argv[2]).resolve()
    for name in ("package.json", "package-lock.json"):
        if (runtime / name).read_bytes() != (folder / name).read_bytes():
            raise SystemExit(f"Different {name}. Review the dependency change.")
    locked = json.loads((folder / "package-lock.json").read_bytes())["packages"]
    installed = json.loads((runtime / "node_modules/.package-lock.json").read_bytes())["packages"]
    for key, package in installed.items():
        if key not in locked or any(package.get(k) != locked[key].get(k) for k in ("version", "integrity", "resolved")):
            raise SystemExit(f"Installed package differs from lockfile: {key}")
    with (runtime / target.name).open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha512").digest()
    if "sha512-" + base64.b64encode(digest).decode() != locked["node_modules/openclaw"]["integrity"]:
        raise SystemExit("OpenClaw archive differs from lockfile")
    subprocess.run(["npm.cmd", "ls", "--all", "--offline", "--ignore-scripts", "--logs-max=0"],
                   cwd=runtime, stdout=subprocess.DEVNULL, check=True)
    print("Dependency tree matches. Skip rebuilding the archive and running npm ci.")
    raise SystemExit(0)

if not source.exists():
    with urlopen(f"https://registry.npmjs.org/openclaw/-/{source.name}", timeout=90) as response:
        data = response.read()
else:
    data = source.read_bytes()
if hashlib.sha512(data).digest() != base64.b64decode(expected):
    raise SystemExit("OpenClaw release integrity mismatch")

# This deployment runs Node, which invokes the system npm. Only Bun needs the bundled CLI.
with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as upstream, tarfile.open(target, "w") as output:
    for item in upstream:
        if item.name.startswith(("package/skills/gog/", "package/skills/himalaya/")):
            continue
        content = upstream.extractfile(item)
        if item.name == "package/package.json":
            manifest = content.read()
            dependency = b'    "npm": "12.2.1",\n'
            if manifest.count(dependency) != 1:
                raise SystemExit("Unexpected OpenClaw manifest")
            manifest = manifest.replace(dependency, b"")
            item.size = len(manifest)
            content = io.BytesIO(manifest)
        output.addfile(item, content)
