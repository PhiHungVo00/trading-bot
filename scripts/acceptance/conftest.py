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

def guard(event, args):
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

    # Replace the feed and pairing clock only. HTTP, authentication, persistence,
    # the supervisor and the browser all execute the product implementation.
    class OfflineFeed:
        def __init__(self, *_args, **_kwargs):
            pass

        def poll(self):
            return SimpleNamespace(status='error', retry_in=0)

    paper_supervisor.ClosedBarFeed = OfflineFeed
    pairing = paper_control.Pairing
    time_file = Path(os.environ['E2E_PAIR_TIME'])
    paper_control.Pairing = lambda announce: pairing(announce, lambda: int(time_file.read_text()))
    paper_control.main(argv)
else:
    runpy.run_module(module, run_name='__main__')
"""


def pytest_addoption(parser):
    parser.addoption("--wheel", type=Path, required=True)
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
        instance = playwright.chromium.launch(executable_path=executable)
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
    def server(module, *args, path="/"):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        egress = tmp_path / "external-network"
        clock = tmp_path / "pairing-clock"
        clock.write_text("100", encoding="ascii")
        with (tmp_path / "server.log").open("w+", encoding="utf-8") as output:
            process = subprocess.Popen(
                [python, "-I", "-c", SERVER_BOOTSTRAP, module, *args, "--port", str(port)],
                cwd=root, env={**env, "E2E_EXTERNAL": str(egress), "E2E_PAIR_TIME": str(clock)},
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

    return server
