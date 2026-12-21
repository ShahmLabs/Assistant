#!/data/data/com.termux/files/usr/bin/python
import http.client
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HOST = "pc.example.invalid"
BLOCKED = ("com.termux", "com.android.settings", "com.android.systemui",
           "com.android.permissioncontroller", "com.google.android.permissioncontroller",
           "com.android.packageinstaller", "com.google.android.packageinstaller")


def port(label):
    value = input(label + " port only: ").strip()
    if not value.isdecimal() or not 1024 <= int(value) <= 65535:
        raise SystemExit("Expected a port number from Wireless debugging.")
    return "127.0.0.1:" + str(int(value))


def connect(pair):
    if pair:
        subprocess.run(["adb", "pair", port("Pairing dialog")], check=True)
    devices = subprocess.check_output(["adb", "devices"], text=True)
    local = re.findall(r"^(127\.0\.0\.1:\d+)\s+device$", devices, re.M)
    if len(local) == 1 and not pair:
        return local[0]
    target = port("Main Wireless debugging screen, connection")
    subprocess.run(["adb", "connect", target], check=True, timeout=10)
    return target


def execute(shell, p, expires):
    policy = shell("dumpsys", "window", "policy")
    if not all(re.search(r"(?m)^\s*" + flag + "=false$", policy)
               for flag in ("showing", "inputRestricted")):
        return {"state": "locked"}
    windows = shell("dumpsys", "window")
    match = re.search(r"mCurrentFocus=Window\{[^\n}]*\su0 ([\w.]+)/", windows)
    if not match:
        return {"state": "unavailable"}
    app = match[1]
    action = p["action"]
    package = p.get("package", "")
    if action in ("status", "tap", "swipe"):
        w, h = map(int, re.findall(r"(\d+)x(\d+)", shell("wm", "size"))[-1])
        if re.search(r"mCurrentRotation=ROTATION_(90|270)\b", windows):
            w, h = h, w
    if action == "status":
        return {"state": "ready", "foreground": app, "size": f"{w}x{h}"}
    if action == "open":
        if not re.fullmatch(r"[A-Za-z]\w*(?:\.\w+)+", package, re.ASCII):
            return {"state": "failed"}
        component = shell("cmd", "package", "resolve-activity", "--brief", "--user", "0",
                          "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER",
                          "-p", package).strip().splitlines()[-1]
        if not re.fullmatch(re.escape(package) + r"/[\w.]+", component, re.ASCII):
            return {"state": "unavailable"}
        cmd = ["am", "start", "-W", "--user", "0", "-n", component]
    elif action in ("home", "recents"):
        cmd = ["input", "keyevent", "HOME" if action == "home" else "APP_SWITCH"]
    elif package != app or app.startswith(BLOCKED):
        return {"state": "wrong_app"}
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


def post(key, message):
    conn = http.client.HTTPSConnection(HOST, 9446, timeout=60)
    try:
        conn.request("POST", "/plugins/galaxy-termux/session", json.dumps(message),
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status == 204:
            return None
        if response.status != 200:
            raise SystemExit(f"Gateway returned {response.status}. Check the session before restarting.")
        return json.loads(response.read(4096))
    finally:
        conn.close()


def main():
    key = (Path.home() / ".galaxy-termux.key").read_text().strip()
    target = connect(sys.argv[1:] == ["pair"])

    def shell(*args):
        return subprocess.check_output(["adb", "-s", target, "shell", *args], text=True, timeout=5)

    if shell("getprop", "ro.product.model").strip() != "SM-A546E":
        raise SystemExit("Expected the paired Galaxy A54.")
    print("Galaxy control running. Ctrl+C stops this session.")
    while True:
        job = post(key, {"op": "poll"})
        if job is None:
            continue
        try:
            result = execute(shell, job["params"], job["expires"])
        except (subprocess.SubprocessError, KeyError, ValueError, TypeError, IndexError):
            result = {"state": "failed"}
        print(job["params"]["action"], result["state"])
        post(key, {"id": job["id"], "result": result})


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except (OSError, subprocess.SubprocessError, http.client.HTTPException, ValueError) as error:
        sys.exit("Session ended: " + type(error).__name__)
