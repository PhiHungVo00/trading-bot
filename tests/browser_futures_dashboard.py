"""Optional browser smoke. Run separately (Playwright + Chromium required for QA)."""
from argparse import ArgumentParser
from datetime import datetime, timedelta, timezone
import os
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread

# Standalone QA script in a source checkout; no browser dependency at runtime.
if os.environ.get("PAPER_QA_INSTALLED") != "1":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from tradebot.futures import FuturesConfig
from tradebot.futures_data import FuturesDataset, FundingEvent
from tradebot.futures_dashboard import create_futures_server
from tradebot.futures_paper import run_futures_paper
from tradebot.models import Candle


def seed(path, end, *, cash=False):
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
    config = FuturesConfig(initial_cash=10_000,allocation=.2,leverage=2,max_drawdown=.30)
    # The changing target is an illustration fixture; not the real trend rule.
    identity = '{"strategy":"cash","version":1}' if cash else 'synthetic-dashboard-visual-fixture'
    for i in range(8,51):
        cutoff = start+i*step
        data = FuturesDataset('BTCUSDT','5m',tuple(bars[:i]),tuple(marks[:i]),
                              tuple(e for e in funding if e.timestamp<cutoff),'synthetic')
        report = run_futures_paper(data,target,path,config=config,strategy_id=identity,
                                   as_of=cutoff)
    return report


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--browser',type=Path,help='optional existing Chromium executable')
    parser.add_argument('--out',type=Path,help='optional screenshot output directory')
    a=parser.parse_args()
    from playwright.sync_api import sync_playwright, expect
    if a.out:a.out.mkdir(parents=True,exist_ok=True)
    now=datetime.now(timezone.utc)
    epoch=datetime(1970,1,1,tzinfo=timezone.utc)
    step=timedelta(minutes=5)
    end=epoch+((now-epoch)//step)*step
    with TemporaryDirectory() as temp:
        fresh=Path(temp)/'visual.sqlite';stale=Path(temp)/'stale.sqlite'
        result=seed(fresh,end);seed(stale,end-timedelta(hours=2),cash=True)
        with create_futures_server(fresh) as server, create_futures_server(stale) as server2:
            threads=[Thread(target=s.serve_forever,daemon=True) for s in (server,server2)]
            for thread in threads:thread.start()
            try:
                with sync_playwright() as p:
                    opts={'executable_path':str(a.browser),'args':['--disable-gpu','--disable-software-rasterizer']} if a.browser else {}
                    browser=p.chromium.launch(headless=True,**opts)
                    failures=[]
                    for width,height in [(320,800),(390,844),(1280,900)]:
                        page=browser.new_page(viewport={'width':width,'height':height},device_scale_factor=1)
                        page.on('pageerror',lambda e:failures.append(str(e)))
                        page.on('console',lambda m:failures.append(m.text) if m.type=='error' else None)
                        page.goto(f'http://127.0.0.1:{server.server_port}/')
                        page.wait_for_selector('#report',state='visible')
                        assert page.locator('#market').inner_text()=='BTCUSDT · 5m'
                        assert 'giả lập' in page.locator('#source').inner_text()
                        assert page.locator('#fills tr').count()==result['trade_count']
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
                        assert page.locator('#refresh').bounding_box()['height']>=44
                        assert page.locator("#candles rect").count() == min(120, result["total_bars"])
                        page.locator("#range30").click()
                        assert page.locator("#candles rect").count() == 30
                        page.locator("#rangeAll").click()
                        if a.out:page.screenshot(path=str(a.out/f'futures-{width}-vi.png'),full_page=True,animations='disabled')
                        page.locator('#lang').click()
                        assert page.locator('html').get_attribute('lang')=='en'
                        assert 'Synthetic data' in page.locator('#source').inner_text()
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
                        if a.out:page.screenshot(path=str(a.out/f'futures-{width}-en.png'),full_page=True,animations='disabled')
                        # Ensure controls change actual data and survive a refresh/reload.
                        assert page.locator("#candles rect").count() > 0
                        page.get_by_role("button", name="Equity", exact=True).click()
                        expect(page.locator("#chart-heading")).to_have_text("Account equity")
                        assert page.locator("#candles rect").count() == 0
                        assert len(page.locator("#curve-line").get_attribute("d"))>10
                        page.locator("#prefs-toggle").click()
                        page.get_by_role("button", name="Light theme").click()
                        page.get_by_role("button", name="Compact layout").click()
                        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                        page.keyboard.press("Escape")
                        assert not page.locator("#prefs").evaluate("(e)=>e.open")
                        page.reload()
                        expect(page.locator("#report")).to_be_visible()
                        expect(page.locator("html")).to_have_attribute("lang", "en")
                        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                        expect(page.locator("#choose-equity")).to_have_attribute("aria-pressed", "true")
                        assert page.locator("body").evaluate("(e)=>e.classList.contains('compact')")
                        page.get_by_role("link", name="Trades", exact=True).click()
                        assert page.url.endswith("#history")
                        expect(page.locator("#fills tr").first).to_be_visible()
                        page.get_by_role("link", name="Risk", exact=True).click()
                        page.get_by_text("Funding and halt details", exact=True).click()
                        expect(page.locator("#funding")).to_be_visible()
                        expect(page.locator("#sample-warning")).to_contain_text("Small sample")
                        # Side and closed P&L remain within the mobile viewport (no table swiping).
                        page.get_by_role("link", name="Trades", exact=True).click()
                        if width <= 620:
                            first = page.locator("#fills tr").first
                            for cell in (first.locator("td").nth(2),first.locator("td").nth(6)):
                                rect=cell.bounding_box()
                                assert rect["x"]>=0 and rect["x"]+rect["width"]<=width
                        page.locator('#refresh').click()
                        expect(page.locator("#refresh")).to_be_enabled()
                        page.close()
                    page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
                    page.goto(f'http://127.0.0.1:{server2.server_port}/');page.wait_for_selector('#report',state='visible')
                    assert 'dữ liệu đã cũ' in page.locator('#notice-title').inner_text()
                    assert page.locator('#empty-fills').is_visible()
                    assert 'Chưa xác định' in page.locator('#win-rate').inner_text()
                    if a.out:page.screenshot(path=str(a.out/'futures-390-stale-cash.png'),full_page=True,animations='disabled')
                    browser.close()
                    assert not failures,failures
                    print('PASS: 320/390/1280 x VI/EN, refresh, stale cash; synthetic fixtures only')
            finally:
                server.shutdown();server2.shutdown()
                for thread in threads:thread.join(timeout=5)


if __name__=='__main__':main()
