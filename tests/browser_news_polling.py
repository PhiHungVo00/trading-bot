"""Optional browser E2E for the opt-in paired news worker, fixture transport only."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
import tempfile

from playwright.sync_api import expect, sync_playwright

from tradebot import paper_control, paper_supervisor
from tradebot.news_polling import NewsPolling
from tradebot.official_news import collect


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--browser",required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.browser,headless=True,args=["--no-sandbox","--disable-gpu","--disable-software-rasterizer"])
        try:
            for width in (320,390,1280):
                root=Path(tmp)/str(width);paper_supervisor.initialize(root,{})
                calls=[];collected=threading.Event();failed=threading.Event()
                offset=[0.]
                def fixture(source):
                    calls.append(source.key)
                    return f'<rss version="2.0"><channel><title>QA fixture</title><item><title>Synthetic test {source.key}</title><link>{source.url}</link></item></channel></rss>'.encode()
                def scan(db,out,*,may_fetch):
                    if failed.is_set():
                        raise OSError("QA publication failure")
                    result=collect(db,out,fetcher=fixture,clock=lambda:datetime.now(timezone.utc),may_fetch=may_fetch)
                    collected.set()
                    return result
                poller=NewsPolling(root,collector=scan,enabled=False,clock=lambda:time.monotonic()+offset[0])
                codes=[]
                poller.start()
                with paper_control.create_control(root,supervisor=paper_supervisor,port=0,announce=codes.append,news_poller=poller) as server:
                    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
                    page=browser.new_page(viewport={"width":width,"height":844})
                    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                    try:
                        page.goto(f"http://127.0.0.1:{server.server_port}/")
                        page.locator("#code").fill(codes[0])
                        page.locator("#pairForm button").click()
                        expect(page.locator("#session")).to_be_visible()
                        page.locator('[data-tab="settings"]').click()
                        expect(page.locator("#newsPollToggle")).to_have_text("Bật cập nhật")
                        assert not calls
                        page.locator("#newsPollToggle").click()
                        expect(page.locator("#newsPollToggle")).to_have_text("Tạm dừng cập nhật")
                        assert collected.wait(5)
                        # Status refresh timer is a read only operation.
                        page.locator("#newsPollRefresh").click()
                        expect(page.locator("#newsPollStatus")).to_contain_text("Lần gần nhất",timeout=20000)
                        assert len(calls)==3
                        page.locator("#newsPollToggle").click()
                        expect(page.locator("#newsPollToggle")).to_have_text("Bật cập nhật")
                        page.locator("#newsPollToggle").click()
                        expect(page.locator("#newsPollToggle")).to_have_text("Tạm dừng cập nhật")
                        assert len(calls)==3 and poller.status()["next_in_seconds"]>0
                        page.locator('a[data-app-tab="news"]').click()
                        expect(page.locator("#visibleCount")).to_contain_text("3 / 3")
                        expect(page.locator("#state")).to_contain_text("MẪU")
                        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                        # Next cycle fails before publishing a replacement.
                        # Keep the old synthetic rows but mark all of them stale.
                        old_stamp=page.locator("#freshness").text_content()
                        failed.set();offset[0]+=300
                        assert poller.step()
                        page.locator("#refresh").click()
                        expect(page.locator("#state")).to_contain_text("Dữ liệu cũ")
                        expect(page.locator("#statusNote")).to_contain_text("Lần thu thất bại gần nhất:")
                        expect(page.locator("#items")).to_contain_text("Nguồn cũ")
                        expect(page.locator("#riskState")).to_have_text("Lỗi")
                        expect(page.locator("#visibleCount")).to_contain_text("3 / 3")
                        expect(page.locator("#freshness")).to_have_text(old_stamp)
                        assert poller.status()["last_source_status"]=="error" and len(calls)==3
                        page.locator("#lang").click()
                        expect(page.locator("#state")).to_contain_text("Stale data")
                        expect(page.locator("#statusNote")).to_contain_text("Last failed collection:")
                        page.locator("#lang").click()
                        page.locator('#paper-app-nav [data-app-tab="settings"]').click()
                        expect(page.locator("#newsPollToggle")).to_have_text("Tạm dừng cập nhật")
                        page.locator("#lang").click()
                        expect(page.locator("#newsPollToggle")).to_have_text("Pause updates")
                        assert not errors,errors
                        print(f"PASS {width}px: paired settings opt in/pause/resume; fixture collector→SQLite→snapshot→News, cooldown retained")
                    finally:
                        page.close();server.shutdown();t.join(4);poller.close()
        finally:browser.close()


if __name__=="__main__":main()
