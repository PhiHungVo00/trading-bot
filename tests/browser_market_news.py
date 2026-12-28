"""Optional Chromium smoke: explicitly labelled fixtures, local UI only."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from tradebot.market_news_ui import create_server


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--axe",type=Path,help="optional local axe.min.js for accessibility checks")
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    now=datetime.now(timezone.utc)
    def stamp(seconds=0):
        return (now+timedelta(seconds=seconds)).isoformat()
    rows=[
        {"id":"qa-1","title":"MẪU GIAO DIỆN — Thông báo cập nhật giao thức","source":"Nguồn mẫu kiểm thử",
         "url":"https://www.sec.gov/news","category":"protocol","symbols":["BTCUSDT"],
         "published_at":stamp(-900),"observed_at":stamp(-20),"is_synthetic":True},
        {"id":"qa-2","title":"MẪU GIAO DIỆN — Lịch công bố dữ liệu kinh tế","source":"Nguồn mẫu kiểm thử",
         "url":"https://www.federalreserve.gov/newsevents.htm","category":"macro","symbols":[],
         "scope":"broad_market","published_at":stamp(-1800),"observed_at":stamp(-15),
         "event_at":stamp(3600),"expires_at":stamp(7200),"is_synthetic":True},
    ]
    fixture=args.out/"explicit-qa-fixture.json"
    def write(status="ok",items=rows):
        fixture.write_text(json.dumps({"schema_version":1,"generated_at":stamp(),"source_status":status,"items":items}))
    write()
    with create_server(fixture,port=0) as server,sync_playwright() as p:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        browser=p.chromium.launch(executable_path=args.browser,headless=True)
        url=f"http://127.0.0.1:{server.server_address[1]}/news/"
        try:
            for width in (320,390,1280):
                page=browser.new_page(viewport={"width":width,"height":850},bypass_csp=bool(args.axe))
                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(url);page.locator("#items article").first.wait_for()
                assert page.locator("#items article").count()==2
                assert page.locator("#state").inner_text()=="MẪU KIỂM THỬ · KHÔNG TIN THẬT"
                assert page.locator("#items img").count()==0
                assert page.locator("#items a").count()==0
                page.locator("#lang").click()
                assert page.locator("h1").inner_text()=="Market pulse"
                assert page.locator("#state").inner_text()=="TEST FIXTURE · NOT REAL NEWS"
                assert "Published:" in page.locator("#items").inner_text()
                assert rows[0]["title"] in page.locator("#items").inner_text()
                if args.axe:
                    page.add_script_tag(path=str(args.axe))
                    assert not page.evaluate("async()=> (await axe.run()).violations")
                page.locator("#lang").click()
                assert page.locator("h1").inner_text()=="Nhịp thị trường"
                if args.axe:
                    assert not page.evaluate("async()=> (await axe.run()).violations")
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.screenshot(path=str(args.out/f"news-fixture-{width}.png"),full_page=True)
                page.select_option("#symbol","BTCUSDT")
                assert page.locator("#items article").count()==1
                page.select_option("#symbol","")
                page.select_option("#category","macro")
                assert page.locator("#items article").count()==1
                page.locator("#query").fill("No matching content")
                assert page.locator("#items article").count()==0
                page.locator("#query").fill("");page.select_option("#category","")
                # The following is only a routing fixture and not screenshotted.
                write(items=[{**rows[0],"is_synthetic":False,"title":"QA LINK FIXTURE — NOT ACTUAL NEWS"}])
                page.locator("#refresh").click()
                page.locator("#items a").wait_for()
                assert page.locator("#items a").get_attribute("href")=="https://www.sec.gov/news"
                assert page.locator("#items a").get_attribute("rel")=="noopener noreferrer"
                write(items=[{**rows[0],"title":"MẪU QA <img src=x onerror=alert(1)>"}])
                page.locator("#refresh").click()
                page.get_by_text("MẪU QA <img src=x onerror=alert(1)>",exact=True).wait_for()
                assert page.locator("#items img").count()==0
                fixture.write_text("{")
                page.locator("#refresh").click()
                page.get_by_text("Không đọc được nguồn",exact=True).wait_for()
                assert page.locator("#items article").count()==0
                page.locator("#lang").click()
                assert page.locator("#state").inner_text()=="Source unavailable"
                if args.axe:
                    assert not page.evaluate("async()=> (await axe.run()).violations")
                page.locator("#lang").click()
                page.screenshot(path=str(args.out/f"news-error-{width}.png"),full_page=True)
                write("stale")
                page.locator("#refresh").click();page.locator("#items article").first.wait_for()
                assert page.locator("#statusNote").inner_text().startswith("Đọc tệp")
                assert "Nguồn cũ" in page.locator("#statusNote").inner_text()
                assert not errors,errors
                write();page.close()
                print(width,"filter, safe links, refresh, labelled fixtures, stale/error, no overflow")
        finally:
            browser.close();server.shutdown();thread.join()


if __name__=="__main__":
    main()
