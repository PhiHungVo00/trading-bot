"""Exercise actual packaged server and worker on loopback; cash strategy, no network polls."""
import json
import struct
import subprocess
import sys
import tempfile
import threading
import time
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def smoke():
    with tempfile.TemporaryDirectory(prefix="paper support ") as tmp:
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
                manifest = json.loads(call("manifest.webmanifest"))
                assert manifest["name"] == manifest["short_name"] == "Vua Cờ Bạc"
                assert manifest["id"] == manifest["scope"] == manifest["start_url"] == "/"
                assert manifest["display"] == "standalone"
                assert any("maskable" in icon["purpose"].split() for icon in manifest["icons"])
                for icon in manifest["icons"]:
                    payload = call(icon["src"].lstrip("/"))
                    assert payload[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                    width, height = struct.unpack(">II", payload[16:24])
                    assert icon["sizes"] == f"{width}x{height}"
                if sys.platform == "win32" and Path(sys.executable).parent.name == "runtime":
                    launcher = Path(sys.executable).parent.parent / "Paper-Lab-Diagnostics.cmd"
                    assert launcher.is_file()
                    paper_port = int(url.split(":")[-1].strip("/"))
                    arguments = subprocess.list2cmdline([
                        str(launcher), "--root", str(Path(tmp) / "practice"),
                        "--port", str(paper_port), "--json",
                    ])
                    diagnostic = subprocess.run(
                        f'cmd.exe /d /s /c "{arguments}"',
                        cwd=tmp, capture_output=True, text=True, check=True, timeout=12,
                    )
                    assert not diagnostic.stderr
                    assert tmp not in diagnostic.stdout and code not in diagnostic.stdout
                    report = json.loads(diagnostic.stdout)
                    assert report["loopback_port"] == paper_port
                    assert report["installation"] == "Windows portable"
                    assert report["package_version"] == version("paper-spot-tradebot") != "unknown"
                    assert report["local_service"] == "listening (Paper Lab assets verified)"
                    assert report["control_sqlite"] == "ok"
                    assert report["external_network"] == "unknown (unchecked)"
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
                # Windows package contains every embedded view, not dead links.
                for route in ("lab/", "news/", "market/BTCUSDT/"):
                    page=call(route)
                    assert b'id="paper-app-nav"' in page and b"paper-session" in page
                def unauthorized(path):
                    try:
                        call(path)
                    except HTTPError as err:
                        assert err.code==401
                    else:
                        raise AssertionError("Expected paired API to reject unauthenticated request")
                unauthorized("api/lab/catalog")
                unauthorized("api/news")
                catalog=json.loads(call("api/lab/catalog",token=token))
                assert {row["id"] for row in catalog["datasets"]}=={"synthetic-spot","synthetic-futures"}
                lab=json.loads(call("api/lab/backtest",{"dataset":"synthetic-futures",
                    "strategies":[{"name":"trend","version":1},{"name":"cash","version":1}]},token))
                assert lab["exchange_orders"] is False and lab["selection_allowed"] is False
                assert lab["results"][0]["closed_trades"]>0 and lab["results"][1]["final_equity"]==10000
                assert json.loads(call("api/news",token=token))["state"]=="offline"
                news=json.loads(call("api/news/status",token=token))
                assert news["provisioned"] is False and news["enabled"] is False
                assert not (Path(tmp)/"practice"/"news"/"headlines.sqlite").exists()
                assert files("tradebot").joinpath("resources","strategy_lab.html").is_file()
                assert json.loads(call("api/logout", {}, token)) == {}
                unauthorized("api/news")
                print("Packaged offline Windows smoke: paired, read supervisor, verified paused, compared synthetic Lab, checked offline News and revoked session.")
            finally:
                timer.cancel()
                p.terminate()
                p.wait(timeout=12)


if __name__ == "__main__":
    smoke()
