#!/data/data/com.termux/files/usr/bin/python
import fcntl
import http.client
import json
import os
import re
import select
import shlex
import xml.etree.ElementTree as ET
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

HOST = os.environ.get("ASSISTANT_HOST", "pc.example.invalid")
RISH = Path.home() / ".local/shizuku/rish"
BLOCKED = ("moe.shizuku.privileged.api", "com.termux", "com.android.settings", "com.android.systemui",
           "com.android.permissioncontroller", "com.google.android.permissioncontroller",
           "com.android.packageinstaller", "com.google.android.packageinstaller")


def port(label):
    value = input(label + " port only: ").strip()
    if not value.isdecimal() or not 1024 <= int(value) <= 65535:
        raise SystemExit("Expected a port number from Wireless debugging.")
    return "127.0.0.1:" + str(int(value))


def connect(pair, background, key):
    if pair:
        subprocess.run(["adb", "pair", port("Pairing dialog")], check=True)
    devices = subprocess.check_output(["adb", "devices"], text=True, timeout=10)
    local = re.findall(r"^(127\.0\.0\.1:\d+)\s+device$", devices, re.M)
    if len(local) == 1 and not pair:
        return local[0]
    if background:
        # Termux's adb has no mDNS support. Only accept a port, never a host.
        service = post(key, {"op": "discovery"})
        number = service.get("port") if isinstance(service, dict) else None
        if type(number) is not int or not 1024 <= number <= 65535:
            raise ConnectionError("Waiting for local wireless debugging")
        target = "127.0.0.1:" + str(number)
    else:
        target = port("Main Wireless debugging screen, connection")
    subprocess.run(["adb", "connect", target], check=True, timeout=10, capture_output=True)
    return target


class Shizuku:
    """One private, serial command pipe per controller session."""

    def __init__(self):
        self.proc = None

    def close(self):
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc = None
            os.close(self.master)

    def __call__(self, *args):
        if self.proc is None:
            # Termux:Boot has no terminal. rish can drop stdout without a PTY.
            self.master, slave = os.openpty()
            try:
                self.proc = subprocess.Popen(
                    ["/system/bin/sh", str(RISH), "-c", "/system/bin/sh -s"],
                    cwd="/", stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=slave)
            except OSError:
                os.close(self.master)
                raise
            finally:
                os.close(slave)

        # Only execute the controller's fixed commands with quoted arguments.
        # Keep command input separate from the pipe carrying the next request.
        marker = os.urandom(16).hex()
        command = shlex.join(args) + f" </dev/null; echo {marker}$?\n"
        try:
            self.proc.stdin.write(command.encode())
            self.proc.stdin.flush()
            output = bytearray()
            deadline = time.monotonic() + 8
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([self.proc.stdout], [], [], left)[0]:
                    raise TimeoutError("Shizuku command timed out")
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                if not chunk:
                    raise ConnectionError("Shizuku disconnected")
                output.extend(chunk)
                if chunk.endswith(b"\n") and marker.encode() in output[-40:]:
                    body, _, code = output.rpartition(marker.encode())
                    if int(code):
                        raise subprocess.CalledProcessError(int(code), args)
                    return body.decode()
        except (OSError, ValueError):
            # An interrupted action may have run. Discard the pipe, never replay.
            self.close()
            raise


def available(shizuku):
    try:
        return RISH.is_file() and shizuku("id", "-u").strip() == "2000"
    except (OSError, subprocess.SubprocessError):
        return False


def transport(background, key, shizuku):
    if background and available(shizuku):
        return shizuku
    target = connect(sys.argv[1:] == ["pair"], background, key)

    def adb(*args):
        return subprocess.check_output(["adb", "-s", target, "shell", shlex.join(args)], text=True, timeout=8)

    if background and RISH.is_file():
        # Start once per boot, only over the existing paired loopback connection.
        marker = RISH.with_name("started-boot")
        boot = adb("settings", "get", "global", "boot_count").strip()
        if boot.isdecimal() and (not marker.exists() or marker.read_text() != boot):
            path = adb("pm", "path", "moe.shizuku.privileged.api").splitlines()
            if path and re.fullmatch(r"package:/data/app/[\w~=-]+/moe\.shizuku\.privileged\.api-[\w=-]+/base\.apk", path[0]):
                if " shizuku_server" not in adb("ps", "-A"):
                    starter = Path(path[0].removeprefix("package:")).with_name("lib") / "arm64/libshizuku.so"
                    try:
                        adb(str(starter))
                    except subprocess.SubprocessError:
                        return adb
                    for _ in range(5):
                        time.sleep(1)
                        if available(shizuku):
                            marker.write_text(boot)
                            return shizuku
    return adb


def controls(shell, package, keypad):
    xml = shell("uiautomator", "dump", "/proc/self/fd/1")
    root = ET.fromstring(xml[xml.index("<hierarchy"):xml.index("</hierarchy>")+12])
    nodes = []
    for node in root.iter("node"):
        if (node.get("package") != package or node.get("password") != "false"
                or node.get("enabled") != "true" or node.get("visible-to-user") == "false"):
            continue
        if node.get("class", "").endswith("EditText"):
            if not keypad or not re.fullmatch(r"[-\u2212]?\d+(?:[,.]\d+)*(?:\s+\w+)?", node.get("text", "")):
                continue
        elif node.get("clickable") != "true":
            continue
        attrs = {key: node.get(key, "") for key in ("package", "enabled", "password", "class", "clickable",
                                                    "text", "bounds", "content-desc", "resource-id")}
        nodes.append(ET.tostring(ET.Element("node", attrs), encoding="unicode"))
    return {"state": "ready", "controls": "".join(nodes)}


def execute(shell, p, expires):
    windows = shell("dumpsys", "window")
    if not all(re.search(r"(?m)^\s*" + flag + "=false$", windows)
               for flag in ("showing", "inputRestricted")):
        return {"state": "locked"}
    match = re.search(r"mCurrentFocus=Window\{[^\n}]*\su0 ([\w.]+)/", windows)
    if not match:
        return {"state": "unavailable"}
    app = match[1]
    action = p["action"]
    package = p.get("package", "")
    if action in ("status", "tap", "swipe"):
        current = re.search(r"\bcur=(\d+)x(\d+)\b", windows)
        if not current:
            return {"state": "unavailable"}
        w, h = map(int, current.groups())
    if action == "status":
        return {"state": "ready", "foreground": app, "size": f"{w}x{h}"}
    if action == "open":
        if not re.fullmatch(r"[A-Za-z]\w*(?:\.\w+)+", package, re.ASCII):
            return {"state": "failed"}
        intent = ["-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER"]
        resolved = shell("cmd", "package", "resolve-activity", "--brief", "--user", "0", *intent, "-p", package)
        component = resolved.strip().splitlines()[-1]
        if not component.startswith(package + "/") or not re.fullmatch(r"[\w.]+/[\w.$]+", component):
            return {"state": "failed"}
        cmd = ["am", "start", "-W", "--user", "0", *intent, "-n", component]
    elif action in ("home", "recents"):
        cmd = ["input", "keyevent", "HOME" if action == "home" else "APP_SWITCH"]
    elif package != app or app.startswith(BLOCKED):
        return {"state": "wrong_app"}
    elif action == "controls" and time.time()*1000 < expires:
        return controls(shell, package, p.get("keypad") is True)
    elif action == "back":
        cmd = ["input", "keyevent", "BACK"]
    elif action == "tap":
        x, y = p["x"], p["y"]
        if type(x) != int or type(y) != int or not (0 <= x < w and 0 <= y < h):
            return {"state": "out_of_bounds"}
        cmd = ["input", "tap", str(x), str(y)]
    elif action == "swipe":
        dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[p["direction"]]
        coords = [w*(2-dx)//4, h*(2-dy)//4, w*(2+dx)//4, h*(2+dy)//4]
        cmd = ["input", "swipe", *map(str, coords), "300"]
    elif action == "type" and re.fullmatch("[A-Za-z0-9 ]{1,120}", p["text"]):
        cmd = ["input", "text", p["text"].replace(" ", "%s")]
    else:
        return {"state": "failed"}
    if time.time()*1000 >= expires:
        return {"state": "unavailable"}
    result = shell(*cmd)
    if action == "open" and "Status: ok" not in result:
        return {"state": "failed"}
    return {"state": "dispatched"}


def post(key, message, conn=None):
    if conn is None:
        with closing(http.client.HTTPSConnection(HOST, 9446, timeout=60)) as discovery:
            return post(key, message, discovery)
    conn.request("POST", "/plugins/galaxy-termux/session", json.dumps(message),
                 {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    response = conn.getresponse()
    data = response.read(4097)
    if len(data) > 4096:
        raise ConnectionError("Oversized gateway response")
    if response.status == 204:
        return None
    if response.status == 410 and "id" in message:
        # The gateway discarded an expired job. Never replay its action.
        return None
    if response.status in (404, 408, 409, 429) or 500 <= response.status < 600:
        raise ConnectionError(f"Temporary gateway response: {response.status}")
    if response.status != 200:
        raise SystemExit(f"Gateway returned {response.status}. Check the session before restarting.")
    return json.loads(data)


def ensure_node(shell):
    services = shell("dumpsys", "activity", "services", "ai.openclaw.app")
    if re.search(r"ServiceRecord\{[^}]*\bu0 ai\.openclaw\.app/(?:ai\.openclaw\.app)?\.NodeForegroundService\b", services):
        return True
    status = execute(shell, {"action": "status"}, 0)
    if status.get("foreground") != "com.sec.android.app.launcher":
        return False
    shell("am", "start", "--user", "0", "-n", "ai.openclaw.app/.MainActivity")
    return True


def serve(background):
    with closing(Shizuku()) as shizuku, closing(http.client.HTTPSConnection(HOST, 9446, timeout=60)) as conn:
        poll(background, shizuku, conn)


def poll(background, shizuku, conn):
    key = (Path.home() / ".galaxy-termux.key").read_text().strip()
    shell = transport(background, key, shizuku)

    def check_transport():
        if shell("id", "-u").strip() != "2000":
            raise ConnectionError("Galaxy transport unavailable")

    model = shell("getprop", "ro.product.model").strip()
    if not model:
        raise ConnectionError("Galaxy model unavailable")
    if model != "SM-A546E":
        raise SystemExit("Expected the paired Galaxy A54.")
    print("Galaxy control running. Ctrl+C stops this session.")
    startup_deadline = time.monotonic() + 180
    waiting_for_home = background and not ensure_node(shell)
    while True:
        job = post(key, {"op": "poll"}, conn)
        if job is None:
            if background:
                # Recheck Shizuku authorization after an idle poll.
                shizuku.close()
                check_transport()
                if waiting_for_home and time.monotonic() < startup_deadline:
                    waiting_for_home = not ensure_node(shell)
            continue
        try:
            result = execute(shell, job["params"], job["expires"])
        except (ET.ParseError, subprocess.SubprocessError, KeyError, ValueError, TypeError, IndexError):
            result = {"state": "failed"}
        if job["params"]["action"] == "status":
            result["transport"] = "shizuku" if shell is shizuku else "adb"
        print(job["params"]["action"], result["state"])
        post(key, {"id": job["id"], "result": result}, conn)
        if background and result["state"] == "failed":
            check_transport()


def main():
    boot = Path.home() / ".termux/boot/galaxy"
    if sys.argv[1:] == ["start"]:
        subprocess.run(["am", "startservice", "-n", "com.termux/.app.TermuxService",
                        "-a", "com.termux.service_execute", "-d", boot.as_uri(),
                        "--ez", "com.termux.execute.background", "true"], check=True)
        return
    background = Path(sys.argv[0]) == boot
    with (Path.home() / ".galaxy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not background:
            return serve(False)
        delay = 5
        while True:
            start = time.monotonic()
            try:
                serve(True)
            except (OSError, subprocess.SubprocessError, http.client.HTTPException, ValueError):
                if time.monotonic() - start > 60:
                    delay = 5
                time.sleep(delay)
                delay = min(120, delay * 2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except (OSError, subprocess.SubprocessError, http.client.HTTPException, ValueError) as error:
        sys.exit("Session ended: " + type(error).__name__)
