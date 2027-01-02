"""Explicit baseline, individual PR and integrated browser acceptance suites."""

import json
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import subprocess
import sys
import time

from playwright.sync_api import expect
import pytest

from conftest import SIZES


def test_installed_wheel_and_persistent_paper(pytestconfig):
    # Baseline capabilities must be checked by its own revision’s smoke; the
    # candidate defaults to the current (and potentially extended) smoke.
    smoke = pytestconfig.getoption("--smoke-script").resolve(strict=True)
    assert smoke.is_file(), "Operational smoke must be a regular file"
    subprocess.run([sys.executable, str(smoke),
                    pytestconfig.getoption("--wheel").resolve()], check=True, timeout=120)


def measure(page, widths, controls):
    # innerWidth alone can grow to fit overflowing content in a mobile context.
    assert page.evaluate("document.documentElement.scrollWidth") <= widths
    for selector in controls:
        control = page.locator(selector)
        expect(control).to_be_visible()
        box = control.bounding_box()
        assert box["width"] >= 44 and box["height"] >= 44, f"Undersized target: {selector} {box}"


def axe(page, pytestconfig):
    script = pytestconfig.getoption("--axe")
    assert script is not None, "Supply --axe with the path to axe-core/axe.min.js"
    raw = script.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "880970c081707360e64f34cea25ff91892f5bc95675b0776925b9709dd8a68bb", "Unexpected axe-core script; use pinned 4.10.3"
    page.evaluate(raw.decode("utf-8"))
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


def fault_and_recover(page, resource, action, bad, good, prepare=lambda: None):
    prepare()
    page.context.set_offline(True)
    try:
        action.click()
        expect(bad).to_be_visible()
    finally:
        page.context.set_offline(False)
    prepare()
    with page.expect_response(resource) as recovered:
        action.click()
    assert recovered.value.status == 200
    expect(good).to_be_visible()
    expect(bad).to_be_hidden()

    def unavailable(route):
        route.fulfill(status=503, json={"error": "synthetic acceptance fault"})

    prepare()
    page.route(resource, unavailable)
    try:
        with page.expect_response(resource) as failed:
            action.click()
        assert failed.value.status == 503
        expect(bad).to_be_visible()
    finally:
        page.unroute(resource, unavailable)
    prepare()
    with page.expect_response(resource) as recovered:
        action.click()
    assert recovered.value.status == 200
    expect(good).to_be_visible()
    expect(bad).to_be_hidden()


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
import sys
import math
from tradebot.futures import FuturesConfig
from tradebot.futures_data import FuturesDataset, FundingEvent
from tradebot.futures_paper import run_futures_paper
from tradebot.models import Candle

def seed(path, end, cash=False):
    step = timedelta(minutes=5)
    start = end-50*step
    bars, marks, funding = [], [], []
    for i in range(50):
        stamp = start+i*step
        prev = 65000 if not bars else bars[-1].close
        price = 65000+180*i+1100*math.sin(i*.43)
        high, low = max(prev,price)+100, min(prev,price)-100
        bars.append(Candle(stamp,prev,high,low,price,10))
        marks.append(Candle(stamp,prev*1.0001,high*1.0001,low*1.0001,price*1.0001,0))
        if i%8==0 and i:
            funding.append(FundingEvent(stamp+timedelta(seconds=10),.0001 if i%16 else -.0001,prev))
    def target(history):
        return 0 if cash else 1 if (len(history)//6)%2==0 else -1
    config=FuturesConfig(initial_cash=10000,allocation=.2,leverage=2,max_drawdown=.30)
    for i in range(8,51):
        cutoff=start+i*step
        ds=FuturesDataset('BTCUSDT','5m',tuple(bars[:i]),tuple(marks[:i]),
                          tuple(e for e in funding if e.timestamp<cutoff),'synthetic')
        run_futures_paper(ds,target,path,config=config,strategy_id='synthetic-e2e-fixture',
                          as_of=cutoff)

step=timedelta(minutes=5)
epoch=datetime(1970,1,1,tzinfo=timezone.utc)
end=epoch+((datetime.now(timezone.utc)-epoch)//step)*step
seed(Path(sys.argv[1]),end)
seed(Path(sys.argv[2]),end-timedelta(hours=2),cash=True)
"""

@pytest.fixture(scope="session")
def futures_ledgers(installed, tmp_path_factory):
    python, root, env = installed
    fixtures = tmp_path_factory.mktemp("futures")
    fresh, stale = fixtures / "fresh.sqlite", fixtures / "stale.sqlite"
    subprocess.run([python, "-I", "-c", FUTURES_FIXTURE, fresh, stale], cwd=root, env=env, check=True, timeout=45)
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
            # The new real OHLC price view is candles, not a fake close-only line.
            assert data["price_curve"] and all({"open","high","low","price"} <= p.keys() for p in data["price_curve"])
            expected_candles = min(60,len(data["price_curve"])) if size[0]<=620 else len(data["price_curve"])
            expect(page.locator("#candles rect")).to_have_count(expected_candles)
            expect(page.locator("#curve-line")).to_have_attribute("d", "")
            keyboard_activate(page, "#choose-equity")
            expect(page.locator("#choose-equity")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#candles rect")).to_have_count(0)
            assert page.locator("#curve-line").get_attribute("d")
            page.locator("#choose-price").click()
            expect(page.locator("#choose-price")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#candles rect")).to_have_count(expected_candles)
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


def activate(page, selector):
    control = page.locator(selector)
    if page.evaluate("navigator.maxTouchPoints > 0"):
        control.tap()
    else:
        control.click()


def click_response(page, selector, endpoint, status, method="GET"):
    with page.expect_response(lambda res: res.url.endswith(endpoint) and res.request.method == method) as result:
        activate(page, selector)
    assert result.value.status == status, f"{endpoint}: expected {status}, got {result.value.status}"
    return result.value.json() if status == 200 else None


def pairing_code(log):
    codes = re.findall(r"^Pairing code .*: ([A-Za-z0-9_-]+)$",
                       log.read_text(encoding="utf-8"), re.MULTILINE)
    assert codes, "controller did not announce a pairing code"
    return codes[-1]


def token_headers(page):
    token = page.evaluate("sessionStorage.getItem('paper-session')")
    assert token, "paired UI has no in-memory session"
    assert page.evaluate("!Object.values(localStorage).includes(sessionStorage.getItem('paper-session'))")
    assert token not in page.url
    return {"Authorization": "Bearer " + token}


def pair(page, origin, log, *, keyboard=False):
    page.locator("#code").fill(pairing_code(log))
    with page.expect_response(lambda res: res.url == origin + "/api/status") as status:
        if keyboard:
            keyboard_activate(page, "#pairForm button")
        else:
            page.locator("#pairForm button").click()
    assert status.value.status == 200
    expect(page.locator("#session")).to_be_visible()
    r = status.value.json()
    assert r["money"] == "simulated" and not r["exchange_orders"]
    token_headers(page)
    return r


def wait_worker(page, origin, predicate, label):
    # Test fixture has a validated five-second polling interval; two full
    # attempts plus scheduling margin, not a raised product timeout.
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        response = page.request.get(origin + "/api/status", headers=token_headers(page))
        assert response.status == 200
        state = response.json()
        if predicate(state):
            return state
        time.sleep(.2)
    pytest.fail("Worker did not reach " + label)


def root_tab(page, tab):
    activate(page, f'[data-tab="{tab}"]')
    expect(page.locator(f'[data-tab="{tab}"]')).to_have_attribute("aria-current", "page")


def assert_nav(page, *, mounted):
    items = page.locator("#paper-app-nav [data-app-tab]" if mounted else "#nav .tab")
    expect(items).to_have_count(5)
    for item in items.all():
        expect(item).to_be_visible()
        box = item.bounding_box()
        assert box["width"] >= 44 and box["height"] >= 44, f"Navigation tap target {box}"
    assert page.locator("[aria-current=page]").count() >= 1


def controller_error_recovery(page, origin, ledger_path, digest):
    # The host is paused and the saved synthetic ledger is populated. A failed
    # status read cannot attest that either is still current; this must be
    # visibly unknown, fail closed, and recover from a successful read only.
    expect(page.locator("#phase")).to_have_text("Paused")
    expect(page.locator("#openLedger")).to_be_visible()
    expect(page.locator("#equity")).to_contain_text("1,234")
    expect(page.locator("#ledgerMarket")).to_have_value("BTCUSDT")

    def disconnected():
        expect(page.locator("#msg")).to_contain_text("Connection failed")
        expect(page.locator("#phase")).to_have_text("Unknown")
        expect(page.locator("#worker")).to_have_text("Unknown")
        expect(page.locator("#start")).to_be_visible()
        expect(page.locator("#start")).to_be_disabled()
        expect(page.locator("#stop")).to_be_disabled()
        expect(page.locator("#ledgerMarket")).to_be_disabled()
        expect(page.locator("#ledgerState")).to_have_attribute("data-state", "error")
        expect(page.locator("#noLedger")).to_be_visible()
        expect(page.locator("#openLedger")).to_be_hidden()
        for selector in ("#equity", "#change", "#reportSource", "#reportDate", "#plot"):
            expect(page.locator(selector)).to_be_empty()
        assert page.locator("#ledgerLink").get_attribute("href") is None
        assert hashlib.sha256(ledger_path.read_bytes()).digest() == digest

    def recovered():
        status = click_response(page, "#refresh", "/api/status", 200)
        assert not status["enabled"] and not status["configurable"]
        assert status["markets"][0]["has_snapshot"]
        expect(page.locator("#msg")).to_be_empty()
        expect(page.locator("#phase")).to_have_text("Paused")
        expect(page.locator("#start")).to_be_enabled()
        expect(page.locator("#stop")).to_be_disabled()
        expect(page.locator("#ledgerMarket")).to_be_enabled()
        expect(page.locator("#ledgerMarket")).to_have_value("BTCUSDT")
        expect(page.locator("#openLedger")).to_be_visible()
        expect(page.locator("#noLedger")).to_be_hidden()
        expect(page.locator("#equity")).to_contain_text("1,234")
        expect(page.locator("#ledgerLink")).to_have_attribute("href", "/market/BTCUSDT/")
        assert hashlib.sha256(ledger_path.read_bytes()).digest() == digest

    page.context.set_offline(True)
    try:
        page.locator("#refresh").click()
        disconnected()
    finally:
        page.context.set_offline(False)
    recovered()
    def unavailable(route):
        route.fulfill(status=503, json={"error":"synthetic acceptance fault"})
    page.route("**/api/status", unavailable)
    try:
        click_response(page, "#refresh", "/api/status", 503)
        disconnected()
    finally:
        page.unroute("**/api/status", unavailable)
    recovered()
    assert page.url.startswith(origin)


@pytest.mark.parametrize("size", SIZES)
def test_controller(size, launch, open_page, tmp_path):
    state = tmp_path / "state"
    mode = tmp_path / "feed-mode"
    mode.write_text("error", encoding="ascii")
    args = ("tradebot.paper_control", "--root", str(state), "--worker")
    with launch(*args) as (origin, log, clock), open_page(origin, size) as page:
        page.goto(origin)
        for path in ("/api/status","/api/lab/catalog","/api/news","/market/BTCUSDT/result"):
            assert page.request.get(origin + path).status == 401
        expect(page.locator("#login")).to_be_visible()
        page.locator("#lang").click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
        expect(page.locator("#login")).to_contain_text("Pair")
        page.locator("#code").fill("acceptance-invalid")
        click_response(page, "#pairForm button", "/api/pair", 403, "POST")
        expect(page.locator("#msg")).to_contain_text("Invalid or used code")
        first = pairing_code(log)
        initial = pair(page, origin, log, keyboard=True)
        assert not initial["enabled"]
        token = token_headers(page)
        assert page.request.post(origin+"/api/pair", data={"code":first},
                                 headers={"Origin":origin}).status == 403
        assert page.request.post(origin+"/api/session", data={"enabled":True},
                                 headers={**token,"Origin":"https://not-local.example"}).status == 403

        root_tab(page, "settings")
        page.locator("#pairs").fill("NOT-A-MARKET")
        click_response(page, "#configForm button", "/api/config", 400, "POST")
        expect(page.locator("#msg")).to_contain_text("Invalid values")
        page.locator("#pairs").fill("BTCUSDT")
        page.locator("#capital").fill("1234")
        saved = click_response(page, "#configForm button", "/api/config", 200, "POST")
        assert saved["config"]["markets"] == ["BTCUSDT"] and saved["config"]["initial_cash"] == 1234
        expect(page.locator("#msg")).to_be_empty()
        root_tab(page, "bot")
        started = click_response(page, "#start", "/api/session", 200, "POST")
        assert started["enabled"] and not started["configurable"]
        expect(page.locator("#stop")).to_be_visible()
        wait_worker(page, origin,lambda s:s["markets"][0]["state"]=="error","feed error")
        assert not (state/"BTCUSDT.sqlite").exists()
        mode.write_text("healthy", encoding="ascii")
        healthy = wait_worker(page,origin,lambda s:s["markets"][0]["has_snapshot"],"actual ledger")
        assert healthy["markets"][0]["symbol"]=="BTCUSDT"
        # UI refresh and detail navigation must show the actual installed ledger.
        click_response(page, "#refresh", "/api/status", 200)
        expect(page.locator("#openLedger")).to_be_visible()
        expect(page.locator("#equity")).to_contain_text("1,234")
        with page.expect_response(lambda res: res.url.endswith("/market/BTCUSDT/result")) as ledger:
            page.locator("#ledgerLink").click()
        assert ledger.value.status == 200 and ledger.value.json()["money"] == "simulated"
        assert ledger.value.json()["data_source"] == "synthetic"
        assert ledger.value.json()["initial_cash"] == 1234
        assert not ledger.value.json()["exchange_orders"]
        page.locator('#paper-app-nav [data-app-tab="bot"]').click()
        expect(page.locator("#session")).to_be_visible()
        paused = click_response(page, "#stop", "/api/session", 200, "POST")
        assert not paused["enabled"] and paused["generation"] > started["generation"]
        expect(page.locator("#start")).to_be_visible()
        wait_worker(page,origin,lambda s:s["worker"]=="idle","idle")
        assert (state/"BTCUSDT.sqlite").is_file()
        digest = hashlib.sha256((state/"BTCUSDT.sqlite").read_bytes()).digest()
        controller_error_recovery(page, origin, state / "BTCUSDT.sqlite", digest)
        root_tab(page,"settings")
        expect(page.locator("#pairs")).to_be_disabled()
        old_token=token_headers(page)
        click_response(page,"#logout","/api/logout",200,"POST")
        expect(page.locator("#login")).to_be_visible()
        assert page.request.get(origin+"/api/status",headers=old_token).status==401
        pair(page,origin,log)
        clock.write_text(str(100+8*3600+1),encoding="ascii")
        assert page.request.get(origin+"/api/status",headers=token_headers(page)).status==401
        page.goto(origin+"/news/")
        expect(page.locator("#login")).to_be_visible()

    with launch(*args) as (origin,log,_), open_page(origin,size) as page:
        page.goto(origin)
        current=pair(page,origin,log)
        assert not current["enabled"] and not current["configurable"]
        assert current["config"]["initial_cash"]==1234 and current["markets"][0]["has_snapshot"]
        assert hashlib.sha256((state/"BTCUSDT.sqlite").read_bytes()).digest()==digest
        expect(page.locator("#openLedger")).to_be_visible()


def news_fixture():
    stamp=datetime.now(timezone.utc)-timedelta(seconds=2)
    rows=[{"id":"synthetic-regulation","title":"Fixture BTC <img src=x onerror=alert(1)>",
           "source":"Acceptance synthetic","url":"https://www.sec.gov/news",
           "category":"regulation","symbols":["BTCUSDT"],"published_at":stamp.isoformat(),
           "observed_at":stamp.isoformat(),"is_synthetic":True},
          {"id":"synthetic-market","title":"Fixture ETH",
           "source":"Acceptance synthetic","url":"https://ethereum.org/",
           "category":"market","symbols":["ETHUSDT"],"published_at":stamp.isoformat(),
           "observed_at":stamp.isoformat(),"is_synthetic":True}]
    obj={"schema_version":1,"generated_at":stamp.isoformat(),"source_status":"ok","items":rows}
    return json.dumps(obj)


@pytest.mark.parametrize("size", SIZES)
def test_strategy_lab(size, launch, open_page, tmp_path):
    with launch("tradebot.paper_control","--root",str(tmp_path/"lab-state")) as (origin,log,_), open_page(origin,size) as page:
        page.goto(origin+"/lab/")
        expect(page.locator("#login")).to_be_visible()
        pair(page,origin,log)
        with page.expect_response("**/api/lab/catalog") as catalog:
            page.locator('#nav [data-app-tab="lab"]').click()
        assert catalog.value.status==200
        run=page.locator("#run")
        expect(run).to_be_enabled()
        with page.expect_response("**/api/lab/backtest") as response:
            keyboard_activate(page,"#run")
        assert response.value.status==200
        expect(page.locator("#cards article")).to_have_count(2)
        expect(page.locator("#chart path")).to_have_count(2)
        with page.expect_download() as download:
            page.locator("#download").click()
        assert download.value.suggested_filename=="paper-strategy-lab.json"
        assert json.loads(Path(download.value.path()).read_text(encoding="utf-8"))==response.value.json()
        def setup():
            if size[0] <= 760 and not page.locator("#dataset").is_visible():
                page.locator("#navSetup").click()
                expect(page.locator("#dataset")).to_be_visible()
                expect(page.locator("#navSetup")).to_have_attribute("aria-current","step")
        setup()
        page.locator("#dataset").select_option("synthetic-spot")
        expect(page.locator("#results")).to_be_hidden()
        click_response(page,"#run","/api/lab/backtest",200,"POST")
        expect(page.locator("#cards article")).to_have_count(2)
        fault_and_recover(page,"**/api/lab/backtest",run,
                          page.locator("#status").filter(has_text=re.compile("lỗi|không|failed|offline",re.I)),
                          page.locator("#results"), prepare=setup)
        page.locator('#paper-app-nav [data-app-tab="bot"]').click()
        expect(page.locator("#session")).to_be_visible()
        assert page.url.startswith(origin)


@pytest.mark.parametrize("size", SIZES)
def test_news(size, launch, open_page, tmp_path):
    feed=tmp_path/"news.json"
    raw=news_fixture()
    feed.write_text(raw,encoding="utf-8")
    with launch("tradebot.paper_control","--root",str(tmp_path/"news-state"),"--news-file",str(feed)) as (origin,log,_), open_page(origin,size) as page:
        page.goto(origin+"/news/")
        expect(page.locator("#login")).to_be_visible()
        pair(page,origin,log)
        with page.expect_response("**/api/news") as response:
            page.locator('#nav [data-app-tab="news"]').click()
        assert response.value.status==200 and len(response.value.json()["items"])==2
        expect(page.locator("#items")).to_contain_text("Fixture BTC <img")
        assert page.locator("#items img").count()==0  # literal headline, no markup executed
        page.locator("#query").fill("Fixture ETH")
        expect(page.locator("#items")).to_contain_text("Fixture ETH")
        expect(page.locator("#items")).not_to_contain_text("Fixture BTC")
        page.locator("#query").fill("")
        page.locator("#category").select_option("regulation")
        expect(page.locator("#items")).to_contain_text("Fixture BTC")
        expect(page.locator("#items")).not_to_contain_text("Fixture ETH")
        page.locator("#category").select_option("")
        feed.write_text("{invalid",encoding="utf-8")
        bad=click_response(page,"#refresh","/api/news",200)
        assert bad["state"]=="error"
        expect(page.locator("#items")).not_to_contain_text("Fixture ETH")
        feed.write_text(raw,encoding="utf-8")
        good=click_response(page,"#refresh","/api/news",200)
        assert good["state"]=="ok"
        expect(page.locator("#items")).to_contain_text("Fixture ETH")
        page.locator('#paper-app-nav [data-app-tab="settings"]').click()
        expect(page.locator("#settingsPage")).to_be_visible()
        assert page.url.startswith(origin)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("view", ["login","bot","settings","lab","news"])
def test_visual_accessibility(size, view, launch, open_page, tmp_path, pytestconfig):
    with launch("tradebot.paper_control","--root",str(tmp_path/"a11y-state")) as (origin,log,_), open_page(origin,size) as page:
        page.goto(origin)
        if view=="login":
            controls=["#lang","#code","#pairForm button"]
        else:
            pair(page,origin,log)
            if view=="bot":
                controls=["#start","#refresh","#lang","#theme"]
            elif view=="settings":
                root_tab(page,"settings")
                controls=["#pairs","#strategy","#interval","#capital","#configForm button","#logout"]
            elif view=="lab":
                page.locator('#nav [data-app-tab="lab"]').click()
                expect(page.locator("#run")).to_be_enabled()
                controls=["#dataset","#run","#lang"]
            else:
                page.locator('#nav [data-app-tab="news"]').click()
                expect(page.locator("#refresh")).to_be_visible()
                controls=["#query","#category","#symbol","#refresh","#lang"]
            assert_nav(page,mounted=view in ("lab","news"))
        measure(page,size[0],controls)
        axe(page,pytestconfig)
        # The release explicitly supports Vietnamese and English, not just English nav labels.
        if view in ("lab","news"):
            toggle=page.get_by_role("button",name="Chuyển sang tiếng Anh")
            expect(toggle).to_be_visible()
            toggle.click()
            expect(page.get_by_role("button",name="Switch to Vietnamese")).to_be_visible()
        else:
            page.locator("#lang").click()
        expect(page.locator("html")).to_have_attribute("lang","en")
        if view=="lab":
            expect(page.locator("#run")).to_have_text(re.compile("run|simulate|compare",re.I))
            expect(page.get_by_role("heading",name="Compare strategies")).to_be_visible()
        elif view=="news":
            expect(page.locator("#refresh")).to_have_text(re.compile("refresh",re.I))
            expect(page.get_by_role("heading",name="Market pulse")).to_be_visible()
        measure(page,size[0],controls)
        axe(page,pytestconfig)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("view", ["lab","news"])
def test_result_accessibility(size, view, launch, open_page, tmp_path, pytestconfig):
    feed=tmp_path/"result-news.json"
    feed.write_text(news_fixture(),encoding="utf-8")
    with launch("tradebot.paper_control","--root",str(tmp_path/"result-state"),"--news-file",str(feed)) as (origin,log,_), open_page(origin,size) as page:
        page.goto(origin)
        pair(page,origin,log)
        activate(page,f'#nav [data-app-tab="{view}"]')
        if view=="lab":
            expect(page.locator("#run")).to_be_enabled()
            result=click_response(page,"#run","/api/lab/backtest",200,"POST")
            assert result
            expect(page.locator("#results")).to_be_visible()
            expect(page.locator("#cards article")).to_have_count(2)
            controls=["#download"]
            if size[0] <= 760:
                controls += ["#navSetup","#navResults"]
        else:
            expect(page.locator("#items")).to_contain_text("Fixture BTC")
            controls=["#query","#category","#symbol","#refresh","#lang"]
        measure(page,size[0],controls)
        axe(page,pytestconfig)


def sample_theme_contrast(page):
    # Record the actual computed colors across the user-triggered theme
    # switch. Endpoints can both pass while an interpolated frame is illegible.
    page.evaluate("""() => {
        const label = document.querySelector('span[data-t=bot]');
        const button = label.closest('button[data-tab=bot]');
        const sample = () => ({
            foreground: getComputedStyle(label).color,
            background: getComputedStyle(button).backgroundColor
        });
        const frames = [sample()];
        window.qaThemeFrames = new Promise(resolve => {
            document.querySelector('#theme').addEventListener('click', () => {
                frames.push(sample());
                const next = () => {
                    frames.push(sample());
                    if (frames.length < 16) requestAnimationFrame(next);
                    else resolve(frames);
                };
                requestAnimationFrame(next);
            }, {once: true});
        });
    }""")


def assert_theme_contrast(page):
    def luminance(color):
        match = re.fullmatch(r"rgba?\((\d+(?:\.\d+)?),\s*(\d+(?:\.\d+)?),\s*(\d+(?:\.\d+)?)(?:,\s*1(?:\.0+)?)?\)", color)
        assert match, f"Expected opaque computed RGB, got {color}"
        linear = []
        for component in match.groups():
            x = float(component) / 255
            linear.append(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
        return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722)))

    frames = page.evaluate("window.qaThemeFrames")
    assert len(frames) == 16
    for frame in frames:
        a, b = sorted((luminance(frame["foreground"]), luminance(frame["background"])))
        frame["ratio"] = (b + 0.05) / (a + 0.05)
    assert min(f["ratio"] for f in frames) >= 4.5, frames


@pytest.mark.parametrize("size", SIZES)
def test_controller_theme_persistence(size, launch, open_page, tmp_path, pytestconfig):
    with launch("tradebot.paper_control","--root",str(tmp_path/"theme-state")) as (origin,log,_), open_page(origin,size) as page:
        page.goto(origin)
        pair(page,origin,log)
        sample_theme_contrast(page)
        activate(page,"#theme")
        expect(page.locator("html")).to_have_class(re.compile(r"\bdark\b"))
        assert page.evaluate("localStorage.getItem('paper-look')") == "dark"
        # Do not wait for animation end before checking axe.
        axe(page,pytestconfig)
        assert_theme_contrast(page)
        page.reload()
        expect(page.locator("#session")).to_be_visible()
        expect(page.locator("html")).to_have_class(re.compile(r"\bdark\b"))
        assert page.evaluate("localStorage.getItem('paper-look')") == "dark"
        measure(page,size[0],["#start","#refresh","#lang","#theme"])
        axe(page,pytestconfig)
        sample_theme_contrast(page)
        activate(page,"#theme")
        expect(page.locator("html")).not_to_have_class(re.compile(r"\bdark\b"))
        assert page.evaluate("localStorage.getItem('paper-look')") == "light"
        axe(page,pytestconfig)
        assert_theme_contrast(page)
