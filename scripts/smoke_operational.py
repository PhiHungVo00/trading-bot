"""Smoke-test an installed wheel with synthetic prices and a temporary ledger."""
import argparse
from datetime import datetime
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time


# Run the real watch entry point in a fresh process per poll. Only the feed and
# the observation clock are replaced, so all changes go through the CLI ledger.
WATCH_FIXTURE = """
from datetime import datetime
import runpy
import sys
from tradebot import cli, data

start, end = (int(value) for value in sys.argv[1:3])
observation = datetime.fromisoformat(sys.argv[3])
db = sys.argv[4]


class FixedClock:
    @staticmethod
    def now(_timezone):
        return observation


def simulated_feed(symbol, interval, _limit):
    if (symbol, interval) != ("BTCUSDT", "1h"):
        raise RuntimeError("unexpected watch market")
    return data.load_demo()[start:end]


data.fetch_candles = simulated_feed
cli.datetime = FixedClock
sys.argv[1:] = ["watch", "--strategy", "buy-and-hold", "--cycles", "1", "--db", db, "--json"]
runpy.run_module("tradebot", run_name="__main__")
"""


# Run the real mounted Control handlers from the installed wheel. Permit only
# HTTP to the ephemeral loopback server and fail on any attempt to open SQLite.
SCENARIO_FIXTURE = """
from decimal import Decimal
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
from threading import Thread


def offline(event, args):
    if (event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname")
            and (args[1][0] if event == "socket.connect" else args[0]) != "127.0.0.1"):
        raise RuntimeError("scenario attempted a non-loopback connection")
    if event == "sqlite3.connect":
        raise RuntimeError("scenario attempted to open SQLite")


sys.addaudithook(offline)
from tradebot.paper_control import create_control

codes = []
root = Path("unused-scenario-ledger")
with create_control(root, supervisor=object(), port=0, announce=codes.append) as server:
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def request(method, path, body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=4)
        try:
            connection.request(method, path, body, headers or {})
            reply = connection.getresponse()
            assert reply.getheader("Cache-Control") == "no-store"
            assert reply.getheader("Access-Control-Allow-Origin") is None
            return reply.status, reply.read()
        finally:
            connection.close()

    try:
        catalog_path = "/api/lab/scenarios"
        run_path = catalog_path + "/run"
        assert request("GET", catalog_path)[0] == 401
        headers = {"Origin": f"http://127.0.0.1:{server.server_port}", "Content-Type": "application/json"}
        status, payload = request("POST", "/api/pair", json.dumps({"code": codes[-1]}), headers)
        assert status == 200
        headers["Authorization"] = "Bearer " + json.loads(payload)["session"]
        status, payload = request("GET", "/lab/", headers=headers)
        assert status == 200 and b'"/lab/scenarios/run": "/api/lab/scenarios/run"' in payload
        status, payload = request("GET", catalog_path, headers=headers)
        assert status == 200 and json.loads(payload) == {
            "schema": "paper.lab.scenarios.v1",
            "scenarios": [
                {"id": "maker_queue_v1", "available": True, "reason": None},
                {"id": "spot_triangle_v1", "available": True, "reason": None},
            ],
        }
        for scenario_id in ("maker_queue_v1", "spot_triangle_v1"):
            body = json.dumps({"schema": "paper.lab.scenario-run.v1", "id": scenario_id})
            status, payload = request("POST", run_path, body, headers)
            assert status == 200 and len(payload) <= 32768
            report = json.loads(payload)
            assert report["id"] == scenario_id and report["schema"] == "paper.lab.scenario-result.v1"
            assert report["evidence"] == "synthetic" and report["winRate"] is None and report["actualFills"] == 0
            result = report["result"]
            if scenario_id == "maker_queue_v1":
                assert Decimal(result["base"]["filled_quantity"]) == Decimal("1.5")
                assert Decimal(result["base"]["marked_net_pnl"]) == Decimal("-8.985")
                assert Decimal(result["cost_stress"]["marked_net_pnl"]) == Decimal("-9.075")
                assert Decimal(result["queue_stress"]["filled_quantity"]) == 0
            else:
                assert Decimal(result["nominal"]["conditional_net_start"]) == Decimal("2.485511")
                assert Decimal(result["adverse"]["conditional_net_start"]) == Decimal("-6.479326288")
                assert result["verdict"] == "not_feasible_or_not_positive"
        assert request("POST", run_path, " " * 513, headers)[0] == 413
        assert request("POST", run_path, "{}", headers)[0] == 400
        assert request("POST", run_path, "{}", {**headers, "Content-Type": "text/plain"})[0] == 415
        assert request("POST", run_path, "{}", {**headers, "Origin": "https://unrelated.invalid"})[0] == 403
        assert request("GET", catalog_path + "?token=unaccepted", headers=headers)[0] == 400
        assert request("POST", "/api/logout", "{}", headers)[0] == 200
        assert request("GET", catalog_path, headers=headers)[0] == 401
        assert not root.exists()
    finally:
        server.shutdown()
        thread.join(4)
"""


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(args, root, env):
    result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True, timeout=30)
    check(result.returncode == 0, f"{Path(args[0]).name} exited {result.returncode}: {result.stderr.strip()}")
    return result.stdout


def dashboard_smoke(python, root, env):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    # Track the Python server directly so cleanup also works with Windows launchers.
    server = subprocess.Popen(
        [python, "-I", "-m", "tradebot", "dashboard", "--port", str(port)],
        cwd=root,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    def request(method, path, headers=None):
        connection = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    try:
        deadline = time.monotonic() + 10
        while True:
            if server.poll() is not None:
                raise RuntimeError(f"dashboard exited: {server.stderr.read().strip()}")
            try:
                status, headers, html = request("GET", "/")
                break
            except ConnectionRefusedError:
                if time.monotonic() >= deadline:
                    raise RuntimeError("dashboard did not start") from None
                time.sleep(0.05)

        check(status == 200 and b"/api/result" in html, "dashboard HTML unavailable")
        check(headers.get_content_type() == "text/html", "unexpected dashboard content type")
        csp = headers.get("Content-Security-Policy", "")
        check("default-src 'none'" in csp and "frame-ancestors 'none'" in csp,
              "dashboard CSP missing expected directives")
        check(headers.get("Cache-Control") == "no-store", "dashboard permits caching")
        status, headers, body = request("GET", "/api/result")
        check(status == 200 and headers.get_content_type() == "application/json",
              "dashboard JSON unavailable")
        report = json.loads(body)
        check(report["mode"] == "paper" and report["data_source"] == "synthetic_demo",
              "dashboard mislabels the synthetic result")
        check(len(report["equity_curve"]) > 0, "dashboard equity curve is empty")
        status, _, body = request("HEAD", "/api/result")
        check(status == 200 and not body, "dashboard HEAD response includes a body")
        check(request("GET", "/missing")[0] == 404, "unknown dashboard route is accepted")
        check(request("POST", "/api/result")[0] == 405, "dashboard accepts a write method")
        check(request("GET", "/api/result", {"Host": f"example.invalid:{port}"})[0] == 403,
              "dashboard accepts a non-loopback Host")
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        server.stderr.close()


def smoke(wheel, root, env):
    venv = root / "venv"
    run([sys.executable, "-I", "-m", "venv", str(venv)], root, env)
    bin_dir = venv / ("Scripts" if os.name == "nt" else "bin")
    python = str(bin_dir / ("python.exe" if os.name == "nt" else "python"))
    cli = str(bin_dir / ("tradebot.exe" if os.name == "nt" else "tradebot"))
    run([python, "-I", "-m", "pip", "--disable-pip-version-check", "install",
         "--no-input", "--no-cache-dir", "--no-index", "--no-deps", str(wheel)], root, env)

    def report(*args):
        return json.loads(run([cli, *args, "--json"], root, env))

    demo = report("demo")
    check(demo["mode"] == "backtest" and demo["data_source"] == "synthetic_demo" and demo["trades"],
          "installed demo returned an unexpected report")

    ledger = str(root / "replay.sqlite")
    paper = report("paper", "--db", ledger)
    repeat = report("paper", "--db", ledger)
    check(paper["trade_count"] > 0 and repeat["trade_count"] == paper["trade_count"]
          and repeat["processed_bars"] == 0 and repeat["final_equity"] == paper["final_equity"],
          "replaying the same synthetic candles changed the ledger")
    check(report("halt", "--db", ledger)["halted"] is True, "halt did not report success")
    check(report("status", "--db", ledger)["halted"] is True, "halt did not survive restart")
    check(report("resume", "--db", ledger)["halted"] is False, "resume did not clear halt")

    dashboard_smoke(python, root, env)
    run([python, "-I", "-c", SCENARIO_FIXTURE], root, env)

    research = json.loads(run([cli, "research-catalog"], root, env))
    check(research["schema"] == "tradebot.research-catalog.v1"
          and research["gate"]["status"] == "no_approved_candidate",
          "installed catalog did not report the packaged gate status")
    audit = json.loads(run([cli, "research-catalog", "--report", "prospective-audit"], root, env))
    audit_rows = next(artifact["data"]["rows"] for artifact in audit["artifacts"]
                      if artifact["id"] == "historical-audit")
    check(len(audit_rows) == research["gate"]["historical_audit"]["blocked"],
          "installed catalog lost historical audit rows")

    def watch(start, end, as_of):
        return json.loads(run(
            [python, "-I", "-c", WATCH_FIXTURE, str(start), str(end), as_of, str(root / "watch.sqlite")],
            root, env,
        ))

    # Use timestamps from the installed demo to keep the clock anchored to the
    # fixture if the sample data's dates ever change.
    stamps = [datetime.fromisoformat(point["timestamp"]) for point in demo["equity_curve"]]
    cutoff = stamps[4] + (stamps[5] - stamps[4]) / 2
    seeded = watch(0, 4, cutoff.isoformat())
    check(seeded["warmup_bars"] == 4 and seeded["trade_count"] == 0
          and seeded["final_equity"] == seeded["initial_cash"], "warmup generated a simulated fill")
    check(datetime.fromisoformat(seeded["activation_time"]) == cutoff,
          "watch saved the wrong activation time")
    first_close = watch(1, 5, stamps[5].isoformat())
    check(first_close["processed_bars"] == 1 and first_close["trade_count"] == 0,
          "watch filled a candle that opened before activation")
    forward = watch(3, 6, stamps[6].isoformat())
    check(forward["processed_bars"] == 1 and forward["trade_count"] == 1,
          "watch did not generate one forward simulated fill after restart")
    check(datetime.fromisoformat(forward["trades"][0]["timestamp"]) == stamps[5],
          "forward fill was not booked at the first eligible open")
    replay = watch(0, 6, stamps[7].isoformat())
    check(replay["processed_bars"] == 0 and replay["trade_count"] == 1
          and replay["activation_time"] == seeded["activation_time"],
          "watch replay moved activation time or duplicated a simulated fill")
    status = report("status", "--db", str(root / "watch.sqlite"))
    check(status["activation_time"] == seeded["activation_time"] and status["total_bars"] == 6
          and status["trade_count"] == 1,
          "a new process did not read the persisted watch state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, help="path to the wheel built from the checkout under test")
    args = parser.parse_args()
    wheel = args.wheel.resolve()
    if wheel.suffix != ".whl" or not wheel.is_file():
        parser.error("provide an existing .whl file")

    # Omit credentials, proxies, PYTHONPATH and other user settings from
    # subprocesses while retaining the operating system's execution settings.
    env = {name: os.environ[name] for name in ("PATH", "SystemRoot", "WINDIR", "COMSPEC", "TEMP", "TMP")
           if name in os.environ}
    env["PIP_CONFIG_FILE"] = os.devnull
    with tempfile.TemporaryDirectory(prefix="tradebot-smoke-") as tmp:
        smoke(wheel, Path(tmp), env)
    print("PASS: installed-wheel demo, paper restart, loopback dashboard, research catalog, offline Control scenarios, and synthetic watch restart.")


if __name__ == "__main__":
    main()
