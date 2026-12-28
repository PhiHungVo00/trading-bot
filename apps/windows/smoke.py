"""Exercise actual packaged server and worker on loopback; cash strategy, no network polls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import Request, urlopen


def smoke():
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [sys.executable, "-m", "tradebot.paper_control", "--root", str(Path(tmp)/"practice"), "--worker", "--port", "0"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as p:
            timer = threading.Timer(30, p.kill)
            timer.start()
            try:
                first = p.stdout.readline()
                assert first.startswith("Pairing code"), "control did not start"
                code = first.strip().split(": ")[-1]
                banner = p.stdout.readline()
                assert banner.startswith("Paper Lab: "), "no usable controller URL; see child stderr"
                url = banner.split()[2]
                assert url.startswith("http://127.0.0.1:")
                def call(path, data=None, token=None):
                    headers = {"Origin":url.rstrip("/"),"Content-Type":"application/json"}
                    if token:
                        headers["Authorization"] = "Bearer "+token
                    req = Request(url+path, headers=headers, data=None if data is None else json.dumps(data).encode())
                    with urlopen(req, timeout=5) as r:
                        return r.read()
                assert "Vua Cờ Bạc".encode() in call("")
                token = json.loads(call("api/pair", {"code":code}))["session"]
                state = json.loads(call("api/status", token=token))
                assert state["money"] == "simulated" and state["exchange_orders"] is False
                assert not state["enabled"] and state["configurable"]
                for _ in range(30):
                    if state["worker"] == "idle":
                        break
                    time.sleep(0.2)
                    state = json.loads(call("api/status", token=token))
                assert state["worker"] == "idle", "controller opened but worker failed to start"
                assert json.loads(call("api/logout", {}, token)) == {}
                print("Packaged offline Windows smoke: paired, read supervisor, verified paused, revoked session.")
            finally:
                timer.cancel()
                p.terminate()
                p.wait(timeout=12)


if __name__ == "__main__":
    smoke()
