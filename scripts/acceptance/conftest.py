"""Test an installed artifact from a clean working directory."""

from contextlib import contextmanager
from http.client import HTTPConnection
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest

REPO = Path(__file__).resolve().parents[2]
SIZES = [(320, 800), (390, 844), (1280, 900)]

# Guard the installed server processes, including the supervisor, against non-loopback
# sockets. The browser has its own separate request guard.
SERVER_BOOTSTRAP = """
import ipaddress
import os
from pathlib import Path
import runpy
import sys

MASCOT_FILES = {'suong-mai-avatar.webp', 'suong-mai-hero.webp'}

def guard(event, args):
    if event == 'open' and os.environ.get('E2E_MISSING_MASCOT') == '1':
        filename = args[0]
        if isinstance(filename, (str, bytes)):
            path = Path(os.fsdecode(filename))
            if path.parent.parts[-2:] == ('tradebot', 'resources') and path.name in MASCOT_FILES:
                raise FileNotFoundError('Sương Mai asset omitted by the installed-artifact test')

    if event == 'socket.connect':
        address = args[1]
        host = address[0] if isinstance(address, tuple) else None
    elif event == 'socket.getaddrinfo':
        host = args[0]
    else:
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    with Path(os.environ['E2E_EXTERNAL']).open('a') as log:
        log.write('external network attempt\\n')
    raise OSError('E2E permits only numeric loopback addresses')

sys.addaudithook(guard)
module, *argv = sys.argv[1:]
sys.argv = [module, *argv]
if module == 'tradebot.paper_control':
    from tradebot import paper_control, paper_supervisor
    from types import SimpleNamespace

    # Replace just external price retrieval and pairing clock. Real HTTP,
    # supervisor scheduling, SQLite, signal engine and UI all remain active.
    from tradebot.data import INTERVALS
    from tradebot.futures_data import FuturesDataset
    from tradebot.models import Candle
    from datetime import datetime, timedelta, timezone

    class OfflineFeed:
        def __init__(self, symbol, interval, *, lookback):
            self.symbol, self.interval = symbol, interval
            self.lookback = lookback

        def poll(self):
            mode = Path(os.environ['E2E_FEED_MODE']).read_text(encoding='ascii')
            if mode == 'error':
                return SimpleNamespace(status='error', retry_in=0)
            step = INTERVALS[self.interval]
            anchor = int(Path(os.environ['E2E_FEED_TIME']).read_text(encoding='ascii'))
            end = datetime.fromtimestamp(anchor - anchor % step, timezone.utc)
            # Repeat a fixed immutable sample for restart/overlap verification.
            bars = tuple(Candle(end-timedelta(seconds=step*(self.lookback-i)),
                                100+i, 101+i, 99+i, 100+i, 10)
                         for i in range(self.lookback))
            ds = FuturesDataset(self.symbol, self.interval, bars, bars, (), 'synthetic')
            return SimpleNamespace(status='warming', retry_in=0, dataset=ds,
                                   observed_at=end+timedelta(seconds=1))
    paper_supervisor.ClosedBarFeed = OfflineFeed
    # Only test harness startup uses shortened valid poll interval; immutable
    # settings remain governed by the actual supervisor/config API.
    root = Path(argv[argv.index('--root')+1])
    if not (root / 'control.sqlite').exists():
        paper_supervisor.initialize(root, {'poll_seconds':5, 'lookback':30})
    pairing = paper_control.Pairing
    time_file = Path(os.environ['E2E_PAIR_TIME'])
    paper_control.Pairing = lambda announce: pairing(announce, lambda: int(time_file.read_text()))
    paper_control.main(argv)
else:
    runpy.run_module(module, run_name='__main__')
"""


def pytest_addoption(parser):
    parser.addoption("--wheel", type=Path, required=True)
    parser.addoption("--smoke-script", type=Path, default=REPO / "scripts/smoke_operational.py",
                     help="Use the installed wheel revision’s own operational smoke for baseline compatibility")
    parser.addoption("--chromium", type=Path)
    parser.addoption("--axe", type=Path)


@pytest.fixture(scope="session")
def installed(pytestconfig, tmp_path_factory):
    wheel = pytestconfig.getoption("--wheel").resolve(strict=True)
    root = tmp_path_factory.mktemp("installed")
    env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "WINDIR", "COMSPEC", "TEMP", "TMP")
           if key in os.environ}
    env["PIP_CONFIG_FILE"] = os.devnull
    subprocess.run([sys.executable, "-I", "-m", "venv", str(root / "venv")],
                   cwd=root, env=env, check=True, timeout=60)
    binary = root / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([binary, "-I", "-m", "pip", "--disable-pip-version-check", "install",
                    "--no-cache-dir", "--no-index", "--no-deps", wheel],
                   cwd=root, env=env, check=True, timeout=60)
    return binary, root, env


@pytest.fixture(scope="session")
def browser(pytestconfig):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        executable = pytestconfig.getoption("--chromium")
        instance = playwright.chromium.launch(
            executable_path=str(executable.resolve(strict=True)) if executable else None,
            headless=True, args=["--disable-gpu", "--disable-software-rasterizer"])
        yield instance
        instance.close()


@pytest.fixture
def open_page(browser):
    @contextmanager
    def create(origin, size):
        width, height = size
        context = browser.new_context(viewport={"width": width, "height": height},
                                      is_mobile=width < 500, has_touch=width < 500,
                                      service_workers="block")
        external = []
        errors = []

        def route(request):
            if request.request.url.startswith(origin + "/"):
                request.continue_()
            else:
                external.append(request.request.method)
                request.abort()

        context.route("**/*", route)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            yield page
        finally:
            context.close()
            assert not external, f"Browser attempted {len(external)} non-local requests"
            assert not errors, errors

    return create


@pytest.fixture
def launch(installed, tmp_path):
    python, root, env = installed

    @contextmanager
    def server(module, *args, path="/", missing_mascot=False):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        egress = tmp_path / "external-network"
        clock = tmp_path / "pairing-clock"
        clock.write_text("100", encoding="ascii")
        feed_mode = tmp_path / "feed-mode"
        feed_time = tmp_path / "feed-anchor"
        if not feed_mode.exists():
            feed_mode.write_text("healthy", encoding="ascii")
        if not feed_time.exists():
            feed_time.write_text(str(int(time.time()) - 1800), encoding="ascii")
        with (tmp_path / "server.log").open("w+", encoding="utf-8") as output:
            process = subprocess.Popen(
                [python, "-I", "-c", SERVER_BOOTSTRAP, module, *args, "--port", str(port)],
                cwd=root, env={**env, "E2E_EXTERNAL": str(egress), "E2E_PAIR_TIME": str(clock),
                     "E2E_FEED_MODE": str(feed_mode), "E2E_FEED_TIME": str(feed_time),
                     "E2E_MISSING_MASCOT": str(int(missing_mascot))},
                stdout=output, stderr=output,
            )
            try:
                deadline = time.monotonic() + 15
                while True:
                    assert process.poll() is None, f"{module} exited before startup (code {process.returncode})"
                    connection = HTTPConnection("127.0.0.1", port, timeout=1)
                    try:
                        connection.request("GET", path)
                        assert connection.getresponse().status == 200
                        break
                    except ConnectionRefusedError:
                        assert time.monotonic() < deadline, f"{module} never opened its loopback port"
                        time.sleep(.05)
                    finally:
                        connection.close()
                yield f"http://127.0.0.1:{port}", Path(output.name), clock
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                assert not egress.exists(), "Installed server attempted non-loopback network access"
                # Pairing codes are ephemeral; avoid putting them in retained artifacts.
                output.seek(0)
                remaining = [line for line in output.read().splitlines()
                             if "Pairing code" not in line and "Bearer " not in line]
                output.seek(0)
                output.write("\n".join(remaining))
                output.truncate()

    return server
