"""Offline paired Bot overview regression via W3C WebDriver and actual SQLite.

Run with matching Chrome and chromedriver (PAPER_QA_CHROME/PATH as in
browser_paper_control.py). PAPER_QA_INSTALLED=1 verifies the installed wheel.
--fixtures-only checks the real synthetic ledger scenarios without a browser.
No worker, venue request, credential, live order or demo exchange order is used.
Faults are confined to the loopback test server and explicitly synthetic ledgers.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest import mock

if os.environ.get("PAPER_QA_INSTALLED") != "1":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tradebot import paper_control, paper_supervisor
from tradebot.futures import FuturesConfig
from tradebot.futures_dashboard import read_futures_snapshot
from tradebot.futures_data import FuturesDataset
from tradebot.futures_paper import run_futures_paper
from tradebot.models import Candle

from browser_paper_control import ELEM, wait

if os.environ.get("PAPER_QA_INSTALLED") == "1":
    assert Path(__file__).resolve().parents[1] not in Path(paper_control.__file__).resolve().parents

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT", "LINKUSDT")
FIRST = datetime(2026, 1, 1, tzinfo=timezone.utc)
STEP = timedelta(minutes=5)
METRICS = ("equity", "change", "metricReturn", "metricDrawdown",
           "metricClosed", "metricWinRate", "metricEvidence")


def seed_market(root, symbol, end, slope):
    """12 explicit test bars, one naturally closed long or zero cash trades."""
    start = end - 12 * STEP
    candles = tuple(Candle(start + i * STEP, 100 + slope*i*2,
                           100 + slope*i*2, 100 + slope*i*2,
                           100 + slope*i*2, 20) for i in range(12))
    config = FuturesConfig(initial_cash=10_000, allocation=.1,
                           leverage=1, max_drawdown=.10)

    def target(history):
        return 1 if slope and len(history) < 8 else 0

    path = root / (symbol + ".sqlite")
    for stop in range(3, 13):
        data = FuturesDataset(symbol, "5m", candles[:stop], candles[:stop], (), "synthetic")
        run_futures_paper(data, target, path, config=config,
                          strategy_id="synthetic-ui-fixture", as_of=start+stop*STEP)
    return read_futures_snapshot(path)


def seed_fixtures(root):
    now = datetime.now(timezone.utc)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    recent = epoch + ((now - epoch) // STEP) * STEP
    snapshots = {
        "BTCUSDT": seed_market(root, "BTCUSDT", FIRST, 1),
        "ETHUSDT": seed_market(root, "ETHUSDT", FIRST, -1),
        "SOLUSDT": seed_market(root, "SOLUSDT", recent, 0),
        "ADAUSDT": seed_market(root, "ADAUSDT", recent+timedelta(hours=1), 0),
    }
    win, lose, cash, future = (snapshots[s] for s in SYMBOLS[:4])
    assert win["net_pnl"] > 0 and win["closed_net_pnl"] > 0
    assert lose["net_pnl"] < 0 and lose["closed_net_pnl"] < 0
    assert win["closed_trades"] == lose["closed_trades"] == 1
    assert win["trade_count"] == lose["trade_count"] == 2
    assert win["win_rate"] == 1 and lose["win_rate"] == 0
    assert cash["equity"] == cash["initial_cash"] == 10_000
    assert cash["net_pnl"] == cash["max_drawdown"] == cash["closed_trades"] == 0
    assert cash["win_rate"] is None
    assert win["freshness"] == lose["freshness"] == "stale"
    assert cash["freshness"] == "recent" and future["freshness"] == "clock-anomaly"
    assert all(snap["data_source"] == "synthetic" and snap["exchange_orders"] is False
               for snap in snapshots.values())
    assert not (root / "LINKUSDT.sqlite").exists()
    return snapshots


def verify_fixtures():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        paper_supervisor.initialize(root, {"markets": list(SYMBOLS)})
        snapshots = seed_fixtures(root)
        # Read-only fingerprints: retrieving a display snapshot must not mutate.
        originals = {symbol: (root / (symbol + ".sqlite")).read_bytes() for symbol in snapshots}
        codes = []
        with paper_control.create_control(root, supervisor=paper_supervisor, port=0, announce=codes.append) as server:
            loop = threading.Thread(target=server.serve_forever, daemon=True)
            loop.start()
            base = f"http://127.0.0.1:{server.server_port}"

            def call(path, data=None, token=None):
                headers = {"Origin": base, "Content-Type": "application/json"}
                if token:
                    headers["Authorization"] = "Bearer " + token
                body = None if data is None else json.dumps(data).encode()
                request = Request(base + path, data=body, headers=headers)
                try:
                    with urlopen(request, timeout=4) as response:
                        return response.status, json.load(response)
                except HTTPError as error:
                    return error.code, None

            try:
                assert call("/api/status")[0] == 401
                status, pairing = call("/api/pair", {"code": codes[0]})
                assert status == 200
                token = pairing["session"]
                status, state = call("/api/status", token=token)
                assert status == 200 and not state["enabled"] and state["worker"] == "offline"
                assert state["exchange_orders"] is False and state["money"] == "simulated"
                assert {row["symbol"]: row["has_snapshot"] for row in state["markets"]} == {
                    symbol: symbol in snapshots for symbol in SYMBOLS}
                for symbol, expected in snapshots.items():
                    status, observed = call(f"/market/{symbol}/result", token=token)
                    assert status == 200
                    for key in ("symbol", "money", "exchange_orders", "data_source", "equity", "net_pnl",
                                "closed_net_pnl", "closed_trades", "trade_count", "win_rate",
                                "max_drawdown", "total_return", "last_bar_close", "last_observation"):
                        assert observed[key] == expected[key], (symbol, key)
                    assert (root / (symbol + ".sqlite")).read_bytes() == originals[symbol]
                assert call("/market/LINKUSDT/result", token=token)[0] == 503
                assert not (root / "LINKUSDT.sqlite").exists()
                assert call("/api/logout", {}, token)[0] == 200
                assert call("/api/status", token=token)[0] == 401
            finally:
                server.shutdown()
                loop.join(timeout=3)
    print("PASS real synthetic fixture + paired HTTP contract: win, loss, cash, clock anomaly, missing ledger")


def run_view(width, do, work):
    def js(script, *args):
        return do("POST", "/execute/sync", {"script": script, "args": args})

    def find(selector):
        return do("POST", "/element", {"using": "css selector", "value": selector})[ELEM]

    def visible(selector):
        return js("return !!document.querySelector(arguments[0])?.checkVisibility()", selector)

    def click(selector):
        js("document.querySelector(arguments[0]).scrollIntoView({block:'center',inline:'nearest'})", selector)
        do("POST", "/element/" + find(selector) + "/click", {})

    def value(selector):
        return js("return document.querySelector(arguments[0])?.textContent.trim()", selector)

    def phase():
        return js("return document.querySelector('#ledgerState')?.dataset.state")

    def chosen(symbol):
        return js("return document.querySelector('#ledgerMarket')?.value",) == symbol

    def choose(symbol, expected=None):
        click('#ledgerMarket option[value="' + symbol + '"]')
        wait(lambda: chosen(symbol))
        if expected:
            wait(lambda: phase() == expected)

    def no_values(expected):
        wait(lambda: phase() == expected)
        assert not visible("#openLedger")
        for key in METRICS:
            assert value("#" + key) == "", (expected, key, value("#" + key))
        assert not js("return !!document.querySelector('#plot svg')")
        assert js("return !document.querySelector('#ledgerLink').hasAttribute('href')")
        assert value("#reportSource") == value("#reportDate") == ""

    def format_num(n):
        return js("""return new Intl.NumberFormat(document.documentElement.lang==='vi'?'vi-VN':'en-US',
                  {maximumFractionDigits:2}).format(arguments[0])""", n)

    def fmt_pct(n):
        return js("""return new Intl.NumberFormat(document.documentElement.lang==='vi'?'vi-VN':'en-US',
                  {style:'percent',maximumFractionDigits:2}).format(arguments[0])""", n)

    def verify_display(symbol, snap, expected):
        wait(lambda: chosen(symbol) and phase() == expected and visible("#plot svg"))
        assert value("#chartSymbol") == symbol
        assert js("return document.querySelector('#ledgerLink').pathname") == "/market/" + symbol + "/"
        assert value("#equity") == format_num(snap["equity"])
        pnl = snap["net_pnl"]
        assert value("#change") == ("+" if pnl > 0 else "") + format_num(pnl) + " USDT"
        assert value("#metricReturn") == fmt_pct(snap["total_return"])
        assert value("#metricDrawdown") == fmt_pct(snap["max_drawdown"])
        assert value("#metricClosed") == str(snap["closed_trades"])
        lang = js("return document.documentElement.lang")
        if snap["win_rate"] is None:
            assert value("#metricWinRate") == ("Chưa xác định" if lang == "vi" else "Not established")
            assert "chưa xác định" in value("#metricEvidence") if lang == "vi" else "undefined" in value("#metricEvidence")
        else:
            assert value("#metricWinRate") == fmt_pct(snap["win_rate"])
            assert "100" in value("#metricEvidence")
            assert ("không chứng minh" if lang == "vi" else "not proof") in value("#metricEvidence")
        assert ("Dữ liệu tổng hợp" if lang == "vi" else "Synthetic data") in value("#reportSource")
        assert ("không phải bằng chứng" if lang == "vi" else "not evidence") in value("#metricEvidence")
        date_text = value("#reportDate")
        for key in ("last_bar_close", "last_observation"):
            exact = snap[key][:19].replace("T", " ") + " UTC"
            assert exact in date_text, (date_text, exact)
        assert js("return document.documentElement.scrollWidth <= innerWidth")
        assert js("return document.querySelector('#plot svg').getAttribute('role')==='img'")
        assert js("return !!document.querySelector('#plot svg').getAttribute('aria-label')")

    root = work / str(width)
    paper_supervisor.initialize(root, {"markets": list(SYMBOLS)})
    codes = []
    fault = {"status": False, "read": None, "null": None, "near": None, "delay": None}
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def checked_status(path):
        if fault["status"]:
            raise OSError("deliberate isolated QA status outage")
        return paper_supervisor.status(path)

    def checked_read(path):
        symbol = Path(path).stem
        if fault["read"] == symbol:
            raise OSError("deliberate isolated QA ledger outage")
        snapshot = read_futures_snapshot(path)
        if fault["null"] == symbol:
            # Deliberate malformed API response, not a valid ledger snapshot.
            return {**snapshot, "equity": None, "net_pnl": None, "total_return": None,
                    "max_drawdown": None, "closed_trades": None, "win_rate": 1.0}
        if fault["near"] == symbol:
            # Display-only precision fixture, not a claim about a sampled strategy.
            return {**snapshot, "closed_trades": 100_000, "trade_count": 200_000,
                    "win_rate": .99999}
        if fault["delay"] == symbol:
            entered.set()
            if not release.wait(5):
                raise OSError("QA delayed read was not released")
            finished.set()
        return snapshot

    backend = SimpleNamespace(status=checked_status, set_enabled=paper_supervisor.set_enabled,
                              configure=paper_supervisor.configure)
    with mock.patch.object(paper_control, "read_futures_snapshot", side_effect=checked_read):
        with paper_control.create_control(root, supervisor=backend, port=0, announce=codes.append) as server:
            loop = threading.Thread(target=server.serve_forever, daemon=True)
            loop.start()
            try:
                do("POST", "/goog/cdp/execute", {"cmd": "Emulation.setDeviceMetricsOverride",
                   "params": {"width": width, "height": 844, "deviceScaleFactor": 1, "mobile": False}})
                do("POST", "/url", {"url": f"http://127.0.0.1:{server.server_port}/"})
                wait(lambda: visible("#code"))
                do("POST", "/element/" + find("#code") + "/value", {"text": codes[0]})
                click("#pairForm button")
                wait(lambda: visible("#session"))
                no_values("waiting")
                assert set(js("return [...document.querySelector('#ledgerMarket').options].map(o=>o.value)")) == set(SYMBOLS)
                assert js("return !!document.querySelector('label[for=ledgerMarket]').textContent.trim()")
                assert js("return document.querySelector('#ledgerState').getAttribute('role')==='status' && "
                          "document.querySelector('#ledgerState').getAttribute('aria-live')==='polite'")
                assert js("return document.querySelector('#ledgerMarket').getBoundingClientRect().height>=44")
                assert js("return document.documentElement.scrollWidth<=innerWidth")
                assert value("#worker") == "Chưa chạy"
                # Real request state, deliberately no worker: never imply observation is running.
                click("#start")
                wait(lambda: paper_supervisor.status(root)["enabled"] and visible("#stop"))
                assert value("#phase") == "Đã yêu cầu chạy" and value("#worker") == "Chưa chạy"
                click("#stop")
                wait(lambda: not paper_supervisor.status(root)["enabled"] and visible("#start"))
                assert value("#worker") == "Chưa chạy"
                snaps = seed_fixtures(root)
                click("#refresh")
                # Selected missing ledger stays missing until the operator chooses another.
                wait(lambda: phase() in ("waiting", "stale", "ready", "clock-anomaly"))
                choose("BTCUSDT", "stale")
                verify_display("BTCUSDT", snaps["BTCUSDT"], "stale")
                choose("ETHUSDT", "stale")
                verify_display("ETHUSDT", snaps["ETHUSDT"], "stale")
                choose("SOLUSDT", "ready")
                verify_display("SOLUSDT", snaps["SOLUSDT"], "ready")
                choose("LINKUSDT", "waiting")
                no_values("waiting")
                assert value("#chartSymbol") == "LINKUSDT"
                choose("ADAUSDT", "clock-anomaly")
                verify_display("ADAUSDT", snaps["ADAUSDT"], "clock-anomaly")

                click("#lang")
                wait(lambda: js("return document.documentElement.lang==='en'"))
                verify_display("ADAUSDT", snaps["ADAUSDT"], "clock-anomaly")
                click("#theme")
                assert js("return document.documentElement.classList.contains('dark')")
                assert js("return document.documentElement.scrollWidth<=innerWidth")
                assert visible("#refresh") and visible("#start") and visible("#ledgerMarket")

                if width == 390:
                    # Late network reply for one market cannot overwrite another.
                    # Wait for the old real snapshot request to reach the server, switch,
                    # release it, wait for the resource timing and verify the new ledger.
                    count = js("return performance.getEntriesByName(location.origin+'/market/BTCUSDT/result').length")
                    fault["delay"] = "BTCUSDT"
                    choose("BTCUSDT")
                    assert entered.wait(4), "did not see the delayed local read"
                    no_values("loading")
                    choose("ETHUSDT", "stale")
                    verify_display("ETHUSDT", snaps["ETHUSDT"], "stale")
                    fault["delay"] = None
                    release.set()
                    assert finished.wait(4), "old snapshot did not finish"
                    wait(lambda: js("return performance.getEntriesByName(location.origin+'/market/BTCUSDT/result').length") > count)
                    verify_display("ETHUSDT", snaps["ETHUSDT"], "stale")

                    # A selected ledger's HTTP 503 must erase all old display values.
                    fault["read"] = "ETHUSDT"
                    click("#refresh")
                    no_values("error")
                    assert chosen("ETHUSDT")
                    fault["read"] = None
                    click("#refresh")
                    verify_display("ETHUSDT", snaps["ETHUSDT"], "stale")

                    # Malformed numeric data stays unknown, even if the response
                    # contains a tempting 100% win value without a valid count.
                    fault["null"] = "BTCUSDT"
                    choose("BTCUSDT", "stale")
                    wait(lambda: value("#metricWinRate") == "Not established" and value("#metricClosed") == "—")
                    for key in ("equity", "change", "metricReturn", "metricDrawdown"):
                        assert value("#" + key) == "—", (key, value("#" + key))
                    fault["null"] = None
                    click("#refresh")
                    verify_display("BTCUSDT", snaps["BTCUSDT"], "stale")

                    # A same-market delayed refresh retains the previous real
                    # record and link focus, with a distinct refreshing/stale label.
                    # Programmatic click exercises the same refresh handler as the
                    # button while keeping the keyboard focus on the ledger link.
                    entered.clear()
                    finished.clear()
                    release.clear()
                    fault["delay"] = "BTCUSDT"
                    before = {key: value("#" + key) for key in METRICS}
                    before_href = js("return document.querySelector('#ledgerLink').getAttribute('href')")
                    count = js("return performance.getEntriesByName(location.origin+'/market/BTCUSDT/result').length")
                    js("document.querySelector('#ledgerLink').focus();document.querySelector('#refresh').click()")
                    assert entered.wait(4), "did not see the same-market refresh"
                    wait(lambda: phase() == "refreshing")
                    assert js("return document.querySelector('#ledgerState').dataset.freshness") == "stale"
                    assert "Refreshing" in value("#fresh") and "previous record" in value("#fresh")
                    assert visible("#openLedger")
                    assert all(value("#" + key) == text for key, text in before.items())
                    assert js("return document.querySelector('#ledgerLink').getAttribute('href')") == before_href
                    assert js("return document.activeElement.id") == "ledgerLink"
                    fault["delay"] = None
                    release.set()
                    assert finished.wait(4), "same-market snapshot did not finish"
                    wait(lambda: js("return performance.getEntriesByName(location.origin+'/market/BTCUSDT/result').length") > count)
                    verify_display("BTCUSDT", snaps["BTCUSDT"], "stale")

                    # Values just below the research aspiration must never round
                    # up to 100%; deliberately altered synthetic response only.
                    fault["near"] = "ETHUSDT"
                    choose("ETHUSDT", "stale")
                    wait(lambda: value("#metricWinRate") == "<100%")
                    assert "not proof" in value("#metricEvidence")
                    fault["near"] = None
                    choose("BTCUSDT", "stale")
                    verify_display("BTCUSDT", snaps["BTCUSDT"], "stale")

                    # Host status poll fails. The user cannot mistake old state
                    # or metrics for an active/valid snapshot.
                    fault["status"] = True
                    click("#refresh")
                    no_values("error")
                    assert value("#phase") == value("#worker") == "Unknown"
                    assert js("return document.querySelector('#start').disabled && document.querySelector('#ledgerMarket').disabled")
                    fault["status"] = False
                    click("#refresh")
                    verify_display("BTCUSDT", snaps["BTCUSDT"], "stale")

                # All product fetches remain local on the test host; the
                # source is a fixture, not evidence from a remote market.
                assert js("""return performance.getEntriesByType('resource')
                          .every(e => e.name.startsWith(location.origin+'/'))""")
                # Both old navigation and logout remain functional.
                click('[data-tab="watch"]')
                wait(lambda: visible("#allMarkets"))
                click('[data-tab="bot"]')
                wait(lambda: visible("#ledgerMarket"))
                click('[data-tab="settings"]')
                wait(lambda: visible("#configForm"))
                click("#logout")
                wait(lambda: visible("#code"))
                no_values("unavailable")
                assert not js("return !!sessionStorage.getItem('paper-session')")
                print(f"PASS {width}px: selected real synthetic ledger, closed positions/ratio, freshness/provenance, no stale/missing values, controls")
            finally:
                release.set()
                server.shutdown()
                loop.join(timeout=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-only", action="store_true")
    args = parser.parse_args()
    if args.fixtures_only:
        verify_fixtures()
        return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"

    def wd(method, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        with urlopen(Request(base+path, data=body, method=method,
                             headers={"Content-Type": "application/json"}), timeout=12) as response:
            return json.load(response)["value"]

    def ready():
        try:
            return wd("GET", "/status").get("ready")
        except OSError:
            return False

    with tempfile.TemporaryDirectory() as d, subprocess.Popen(
            [shutil.which("chromedriver") or "chromedriver", f"--port={port}", "--allowed-ips=127.0.0.1"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as driver:
        try:
            wait(ready)
            for width in (320, 390, 1280):
                opts = {"args": ["--headless=new", "--disable-gpu", "--disable-dev-shm-usage",
                                 "--disable-background-networking", "--disable-sync", "--no-first-run"]}
                if os.environ.get("PAPER_QA_CHROME"):
                    opts["binary"] = os.environ["PAPER_QA_CHROME"]
                session = wd("POST", "/session", {"capabilities": {"alwaysMatch": {
                    "browserName": "chrome", "goog:chromeOptions": opts}}})["sessionId"]
                prefix = "/session/" + session

                def do(method, path, body=None):
                    return wd(method, prefix + path, body)

                try:
                    run_view(width, do, Path(d))
                finally:
                    do("DELETE", "")
        finally:
            driver.terminate()
            driver.wait(timeout=6)


if __name__ == "__main__":
    main()
