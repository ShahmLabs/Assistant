"""Wait for a local dependency before launching its sign-in client."""
import http.client
import json
from pathlib import Path
import subprocess
import sys
import time

CLIENTS = {
    "desktop": (18791, "/health", {"up", "busy"}, Path(__file__).with_name("desktop.vbs")),
    "bridge": (8718, "/healthz", {"ok"},
               Path(r"D:\Docker\Maintenance\Notification-ServiceAPI\Start-Bridge-Hidden.vbs")),
}


def ready(port, path, statuses):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != 200:
            return False
        data = json.loads(response.read(4096))
        return isinstance(data, dict) and str(data.get("status")) in statuses
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        connection.close()


def launch(client):
    port, path, statuses, launcher = CLIENTS[client]
    deadline = time.monotonic() + 120
    while not ready(port, path, statuses):
        if time.monotonic() >= deadline:
            # Keep the desktop available for troubleshooting. Scheduler retries the bridge.
            if client == "bridge":
                return 1
            break
        time.sleep(0.5)
    return subprocess.call([r"C:\Windows\System32\wscript.exe", "//B", "//NoLogo", launcher])


if __name__ == "__main__":
    sys.exit(launch(sys.argv[1]))
