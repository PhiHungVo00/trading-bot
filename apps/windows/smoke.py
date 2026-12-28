"""Exercise actual packaged server and worker on loopback; cash strategy, no network polls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from urllib.request import Request, urlopen


def smoke():
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [sys.executable, "-m", "tradebot.paper_control", "--root", str(Path(tmp)/"practice"), "--worker", "--port", "0"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as p:
            timer = threading.Timer(30, p.kill)
            timer.start()
            try:
                first = p.stdout.readline()
                assert first.startswith("Pairing code"), "control did not start"
                code = first.strip().split(": ")[-1]
                url = p.stdout.readline().split()[2]
                assert url.startswith("http://127.0.0.1:")
                def call(path, data=None, token=None):
                    headers = {"Origin":url.rstrip("/"),"Content-Type":"application/json"}
                    if token:
                        headers["Authorization"] = "Bearer "+token
                    req = Request(url+path, headers=headers, data=None if data is None else json.dumps(data).encode())
                    with urlopen(req, timeout=5) as r:
                        return r.read()
                assert b"Paper Lab" in call("")
                token = json.loads(call("api/pair", {"code":code}))["session"]
                state = json.loads(call("api/status", token=token))
                assert state["money"] == "simulated" and state["exchange_orders"] is False
                assert not state["enabled"] and state["configurable"]
                assert json.loads(call("api/logout", {}, token)) == {}
                print("Packaged offline Windows smoke: paired, read supervisor, verified paused, revoked session.")
            finally:
                timer.cancel()
                p.terminate()
                p.wait(timeout=12)


if __name__ == "__main__":
    smoke()
