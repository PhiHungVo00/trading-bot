"""Explicit baseline, individual PR and integrated browser acceptance suites."""

import json
from pathlib import Path
import re
import subprocess
import sys
import time

from playwright.sync_api import expect
import pytest

from conftest import REPO, SIZES


def test_installed_wheel_and_persistent_paper(pytestconfig):
    subprocess.run([sys.executable, str(REPO / "scripts/smoke_operational.py"),
                    pytestconfig.getoption("--wheel").resolve()], check=True, timeout=120)


def measure(page, widths, controls):
    # innerWidth alone can grow to fit overflowing content in a mobile context.
    assert page.evaluate("document.documentElement.scrollWidth") <= widths
    for selector in controls:
        control = page.locator(selector)
        expect(control).to_be_visible()
        box = control.bounding_box()
        assert box["width"] >= 24 and box["height"] >= 24, f"Undersized target: {selector} {box}"


def axe(page, pytestconfig):
    script = pytestconfig.getoption("--axe")
    assert script is not None, "Supply --axe with the path to axe-core/axe.min.js"
    page.evaluate(script.read_text(encoding="utf-8"))
    results = page.evaluate(
        """async () => (await axe.run({runOnly: {type: 'tag',
            values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}}))
            .violations.map(v => ({id: v.id, targets: v.nodes.map(n => n.target)}))"""
    )
    assert not results, results


def keyboard_activate(page, selector):
    control = page.locator(selector)
    for _ in range(50):
        page.keyboard.press("Tab")
        if control.evaluate("(el) => el === document.activeElement"):
            break
    else:
        pytest.fail(f"Control unreachable by Tab: {selector}")
    page.keyboard.press("Enter")


def fault_and_recover(page, resource, action, bad, good):
    page.context.set_offline(True)
    try:
        action.click()
        expect(bad).to_be_visible()
    finally:
        page.context.set_offline(False)
    action.click()
    expect(good).to_be_visible()

    def unavailable(route):
        route.fulfill(status=503, json={"error": "synthetic acceptance fault"})

    page.route(resource, unavailable)
    try:
        action.click()
        expect(bad).to_be_visible()
    finally:
        page.unroute(resource, unavailable)
    action.click()
    expect(good).to_be_visible()


@pytest.mark.parametrize("size", SIZES)
def test_spot_dashboard(size, launch, open_page, pytestconfig):
    with launch("tradebot", "dashboard") as (origin, _, _), open_page(origin, size) as page:
        with page.expect_response("**/api/result") as first:
            page.goto(origin)
        assert first.value.json()["data_source"] == "synthetic_demo"
        expect(page.locator("#report")).to_be_visible()
        expect(page.locator("#source")).to_contain_text(re.compile("giả lập|tổng hợp", re.I))
        controls = ["#lang", "#refresh", "#choiceEq", "#choiceDd"]
        measure(page, size[0], controls)
        keyboard_activate(page, "#choiceDd")
        expect(page.locator("#choiceDd")).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#plot")).to_have_class(re.compile(r"\bdd\b"))
        page.locator("#choiceEq").click()
        expect(page.locator("#choiceEq")).to_have_attribute("aria-pressed", "true")
        page.locator("#lang").click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
        expect(page.locator("#source")).to_contain_text(re.compile("synthetic", re.I))
        measure(page, size[0], controls)
        fault_and_recover(page, "**/api/result", page.locator("#refresh"),
                          page.get_by_role("status").filter(has_text=re.compile("could not|unable|failed", re.I)),
                          page.locator("#report"))
        axe(page, pytestconfig)


FUTURES_FIXTURE = """
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import sys
import time
import tradebot  # Resolve the artifact before running the existing synthetic fixture.
seed = runpy.run_path(sys.argv[1])['seed']
step = timedelta(minutes=5)
epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
now = datetime.now(timezone.utc)
end = epoch + ((now - epoch) // step) * step
seed(Path(sys.argv[2]), end)
seed(Path(sys.argv[3]), end - timedelta(hours=2), cash=True)
"""


@pytest.fixture(scope="session")
def futures_ledgers(installed, tmp_path_factory):
    python, root, env = installed
    fixtures = tmp_path_factory.mktemp("futures")
    fresh, stale = fixtures / "fresh.sqlite", fixtures / "stale.sqlite"
    subprocess.run([python, "-I", "-c", FUTURES_FIXTURE, REPO / "tests/browser_futures_dashboard.py",
                    fresh, stale], cwd=root, env=env, check=True, timeout=45)
    return fresh, stale


@pytest.mark.parametrize("size", SIZES)
def test_futures_dashboard_v2(size, launch, open_page, futures_ledgers, pytestconfig):
    with launch("tradebot", "dashboard", "--futures-db", str(futures_ledgers[0])) as (origin, _, _):
        with open_page(origin, size) as page:
            with page.expect_response("**/api/result") as read:
                page.goto(origin)
            data = read.value.json()
            assert data["money"] == "simulated" and data["exchange_orders"] is False
            expect(page.locator("#report")).to_be_visible()
            expect(page.locator("#fills tr")).to_have_count(len(data["fills"]))
            expect(page.locator("#source")).to_contain_text(re.compile("giả lập|tổng hợp", re.I))
            controls = ["#refresh", "#lang", "#choose-price", "#choose-equity"]
            measure(page, size[0], controls)
            mark = page.locator("#curve-line").get_attribute("d")
            assert mark
            keyboard_activate(page, "#choose-equity")
            expect(page.locator("#choose-equity")).to_have_attribute("aria-pressed", "true")
            assert page.locator("#curve-line").get_attribute("d") not in (None, "", mark)
            page.locator("#choose-price").click()
            expect(page.locator("#choose-price")).to_have_attribute("aria-pressed", "true")
            page.locator("#lang").click()
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#source")).to_contain_text(re.compile("synthetic", re.I))
            measure(page, size[0], controls)
            fault_and_recover(page, "**/api/result", page.locator("#refresh"),
                              page.locator("#notice.error"), page.locator("#report"))
            axe(page, pytestconfig)


def test_futures_stale(launch, open_page, futures_ledgers):
    with launch("tradebot", "dashboard", "--futures-db", str(futures_ledgers[1])) as (origin, _, _):
        with open_page(origin, SIZES[1]) as page:
            page.goto(origin)
            expect(page.locator("#notice.stale")).to_be_visible()
            expect(page.locator("#empty-fills")).to_be_visible()
            expect(page.locator("#win-rate")).to_contain_text("Chưa xác định")


def click_response(page, selector, endpoint, status):
    with page.expect_response(f"**{endpoint}") as result:
        page.locator(selector).click()
    assert result.value.status == status, f"{endpoint}: expected {status}, got {result.value.status}"
    return result.value.json() if status == 200 else None


def pairing_code(log):
    codes = re.findall(r"^Pairing code .*: ([A-Za-z0-9_-]+)$",
                       log.read_text(encoding="utf-8"), re.MULTILINE)
    assert codes, "controller did not announce a pairing code"
    return codes[-1]


def wait_for_worker(page, worker_state, *, market_state=None):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = click_response(page, "#refresh", "/api/status", 200)
        if state["worker"] == worker_state and (market_state is None or state["markets"][0]["state"] == market_state):
            return
        time.sleep(.2)
    pytest.fail(f"Worker did not report {worker_state!r} with market state {market_state!r}")


@pytest.mark.parametrize("size", SIZES)
def test_controller(size, launch, open_page, tmp_path, pytestconfig):
    with launch("tradebot.paper_control", "--root", str(tmp_path / "state"), "--worker") as (origin, log, clock):
        with open_page(origin, size) as page:
            page.goto(origin)
            assert page.request.get(origin + "/api/status").status == 401
            expect(page.locator("#login")).to_be_visible()
            measure(page, size[0], ["#lang", "#code", "#pairForm button"])
            page.locator("#lang").click()
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#login")).to_contain_text("Pair your bot host")
            page.locator("#code").fill("acceptance-invalid")
            click_response(page, "#pairForm button", "/api/pair", 403)
            expect(page.locator("#msg")).to_contain_text("Invalid or used code")
            first = pairing_code(log)
            page.locator("#code").fill(first)
            with page.expect_response("**/api/status") as paired_status:
                keyboard_activate(page, "#pairForm button")
            expect(page.locator("#session")).to_be_visible()
            initial = paired_status.value.json()
            assert initial["money"] == "simulated" and initial["exchange_orders"] is False
            assert initial["enabled"] is False
            assert page.request.post(origin + "/api/pair", headers={"Origin": origin},
                                     data={"code": first}).status == 403

            page.locator("#configForm").locator("xpath=..").locator("summary").click()
            page.locator("#pairs").fill("NOT-A-MARKET")
            click_response(page, "#configForm button", "/api/config", 400)
            expect(page.locator("#msg")).to_contain_text("Invalid values")
            page.locator("#pairs").fill("BTCUSDT")
            saved = click_response(page, "#configForm button", "/api/config", 200)
            assert saved["config"]["markets"] == ["BTCUSDT"]
            expect(page.locator("#msg")).to_be_empty()
            measure(page, size[0], ["#refresh", "#start", "#stop", "#logout"])
            page.locator("#configForm").locator("xpath=..").locator("summary").click()

            started = click_response(page, "#start", "/api/session", 200)
            assert started["enabled"] is True and started["configurable"] is False
            expect(page.locator("#desired")).to_have_text("Enabled")
            refresh = page.locator("#refresh")
            expect(page.locator("#stop")).to_be_enabled()
            wait_for_worker(page, "polling", market_state="error")
            expect(page.locator("#worker")).to_have_text("Observing")
            paused = click_response(page, "#stop", "/api/session", 200)
            assert paused["enabled"] is False and paused["generation"] > started["generation"]
            assert paused["exchange_orders"] is False
            expect(page.locator("#desired")).to_have_text("Paused")
            expect(page.locator("#stop")).to_be_disabled()
            wait_for_worker(page, "idle")
            expect(page.locator("#worker")).to_have_text("Idle")
            page.context.set_offline(True)
            try:
                refresh.click()
                expect(page.locator("#msg")).to_contain_text("Connection failed")
                expect(page.locator("#desired")).to_have_text("Paused")
            finally:
                page.context.set_offline(False)
            refresh.click()
            expect(page.locator("#msg")).to_be_empty()

            token = page.evaluate("sessionStorage.getItem('paper-session')")
            assert token
            click_response(page, "#logout", "/api/logout", 200)
            expect(page.locator("#login")).to_be_visible()
            assert page.request.get(origin + "/api/status",
                                    headers={"Authorization": f"Bearer {token}"}).status == 401
            page.locator("#code").fill(pairing_code(log))
            page.locator("#pairForm button").click()
            expect(page.locator("#session")).to_be_visible()
            clock.write_text(str(100 + 8 * 3600 + 1), encoding="ascii")
            click_response(page, "#refresh", "/api/status", 401)
            expect(page.locator("#login")).to_be_visible()
            expect(page.locator("#msg")).to_contain_text("Session expired")
            axe(page, pytestconfig)


@pytest.mark.parametrize("size", SIZES)
def test_strategy_lab(size, launch, open_page, pytestconfig):
    with launch("tradebot.strategy_lab", path="/lab/") as (origin, _, _), open_page(origin, size) as page:
        page.goto(origin + "/lab/")
        run = page.locator("#run")
        expect(run).to_be_enabled()
        expect(page.locator("html")).to_have_attribute("lang", "vi")
        measure(page, size[0], ["#dataset", "#run"])
        with page.expect_response("**/lab/backtest") as response:
            keyboard_activate(page, "#run")
        assert response.value.status == 200
        expect(page.locator("#cards article")).to_have_count(2)
        expect(page.locator("#chart path")).to_have_count(2)
        with page.expect_download() as download:
            page.locator("#download").click()
        assert download.value.suggested_filename == "paper-strategy-lab.json"
        assert json.loads(Path(download.value.path()).read_text(encoding="utf-8")) == response.value.json()
        page.locator("#dataset").select_option("synthetic-spot")
        expect(page.locator("#results")).to_be_hidden()
        run.click()
        expect(page.locator("#cards article")).to_have_count(2)
        measure(page, size[0], ["#dataset", "#run", "#download"])
        fault_and_recover(page, "**/lab/backtest", run,
                          page.locator("#status").filter(has_text=re.compile("lỗi|không|failed|offline", re.I)),
                          page.locator("#results"))
        # English is part of the release contract. A pre-redesign Lab lacking its
        # switch should fail explicitly, even if its Vietnamese functions work.
        button = page.get_by_role("button", name=re.compile("English|^EN$"))
        expect(button).to_be_visible()
        button.click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
        expect(run).to_have_text(re.compile("run|simulate", re.I))
        measure(page, size[0], ["#dataset", "#run", "#download"])
        axe(page, pytestconfig)
