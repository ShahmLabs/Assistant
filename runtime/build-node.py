"""Build the pinned Node-only OpenClaw tar for npm ci. No source files are changed."""
import base64
import hashlib
import io
from pathlib import Path
import tarfile
from urllib.request import urlopen

version = "2026.12.16"
expected = "mhLE3PUWgGa3Uemsh3ZMEGFV382XaVJAp+ithRkh4kGlp7Rc8fkNzsQ3JOP7PquJGr8n/bcGkNoicWlB/mnQXw=="
folder = Path(__file__).resolve().parent
source = folder / f"openclaw-{version}.tgz"
target = folder / f"openclaw-{version}-node.tar"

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
