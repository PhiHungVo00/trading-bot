"""End-to-end offline product gate via local W3C WebDriver, with no external Python dependencies.

Requires matching Chrome and chromedriver. No real market network or credentials are used.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

if os.environ.get("PAPER_QA_INSTALLED") != "1":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from tradebot import paper_control, paper_supervisor
from browser_futures_dashboard import seed

if os.environ.get("PAPER_QA_INSTALLED") == "1":
    assert Path(__file__).resolve().parents[1] not in Path(paper_control.__file__).resolve().parents

ELEM = "element-6066-11e4-a52e-4f735466cecf"


def wait(fn, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = fn()
        if result:
            return result
        time.sleep(.10)
    raise AssertionError("browser did not reach the expected state")


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    def wd(method, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        with urlopen(Request(base + path, data=body, method=method,
                             headers={"Content-Type":"application/json"}), timeout=12) as response:
            return json.load(response)["value"]
    def ready():
        try: return wd("GET","/status").get("ready")
        except OSError: return False
    with tempfile.TemporaryDirectory() as d, subprocess.Popen(
            [shutil.which("chromedriver") or "chromedriver",f"--port={port}","--allowed-ips=127.0.0.1"],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as driver:
        try:
            wait(ready)
            for width in (320,390,1280):
                options={"args":["--headless=new","--disable-gpu","--disable-dev-shm-usage",
                                 "--disable-background-networking","--disable-sync","--no-first-run"]}
                if os.environ.get("PAPER_QA_CHROME"):
                    options["binary"]=os.environ["PAPER_QA_CHROME"]
                session=wd("POST","/session",{"capabilities":{"alwaysMatch":{"browserName":"chrome",
                    "goog:chromeOptions":options}}})["sessionId"]
                prefix="/session/"+session
                def do(method,path,body=None): return wd(method,prefix+path,body)
                def js(script,*args):
                    return do("POST","/execute/sync",{"script":script,"args":args})
                def find(selector):
                    return do("POST","/element",{"using":"css selector","value":selector})[ELEM]
                def click(selector):
                    # Bring controls between the sticky tab bar and the top edge before tapping.
                    js("document.querySelector(arguments[0]).scrollIntoView({block:'center',inline:'nearest'})",selector)
                    do("POST","/element/"+find(selector)+"/click",{})
                def is_vis(selector):
                    return js("return !!document.querySelector(arguments[0])?.checkVisibility()",selector)
                root=Path(d)/str(width)
                paper_supervisor.initialize(root,{})
                codes=[]
                stale=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
                feed=Path(d)/f"news-{width}.json"
                feed.write_text(json.dumps({"schema_version":1,"generated_at":stale,"source_status":"ok",
                    "items":[{"id":name,"title":f"Synthetic fixture {name}","source":"QA fixture","url":"https://www.sec.gov/news",
                              "category":category,"symbols":[symbol],"published_at":stale,"observed_at":stale,
                              "is_synthetic":True} for name,category,symbol in
                             (("market","market","BTCUSDT"),("macro","macro","ETHUSDT"))]}))
                with paper_control.create_control(root,supervisor=paper_supervisor,port=0,announce=codes.append,news_file=feed) as server:
                    loop=threading.Thread(target=server.serve_forever,daemon=True);loop.start()
                    try:
                        do("POST","/goog/cdp/execute",{"cmd":"Emulation.setDeviceMetricsOverride",
                                                       "params":{"width":width,"height":844,"deviceScaleFactor":1,"mobile":False}})
                        do("POST","/url",{"url":f"http://127.0.0.1:{server.server_port}/"})
                        wait(lambda:is_vis("#demoPreview"));assert js("return innerWidth")==width
                        def check_narrow_header():
                            if width!=320:
                                return
                            # Ubuntu's wider DejaVu Sans is a real fallback
                            # system font. The old full badge overflowed to 334px.
                            # Exercise both languages on login, Bot and Settings.
                            js("document.body.style.fontFamily='DejaVu Sans, system-ui, sans-serif'")
                            first_language=js("return document.documentElement.lang")
                            for language in (first_language,"en" if first_language=="vi" else "vi"):
                                assert js("return document.documentElement.lang")==language
                                assert js("return document.documentElement.scrollWidth<=innerWidth")
                                for selector in ("#theme","#lang"):
                                    rect=js("const r=document.querySelector(arguments[0]).getBoundingClientRect();return [r.left,r.right,r.width,r.height]",selector)
                                    assert rect[0]>=0 and rect[1]<=width and rect[2]>=44 and rect[3]>=44,(selector,rect)
                                assert is_vis(".badge-short")
                                click("#lang")
                            js("document.body.style.removeProperty('font-family')")
                        check_narrow_header()

                        code=find("#code")
                        do("POST","/element/"+code+"/value",{"text":codes[0]})
                        click("#pairForm button");wait(lambda:is_vis("#session"));check_narrow_header()
                        click('[data-tab="settings"]');wait(lambda:is_vis("#configForm"));check_narrow_header()
                        wait(lambda:js("return document.querySelector('#newsPollStatus')?.textContent.includes('Chủ máy chưa bật')"))
                        assert not is_vis("#newsPollToggle")
                        js("const e=document.querySelector('#strategy'); e.value='trend';e.dispatchEvent(new Event('change',{bubbles:true}))")
                        click("#configForm button");wait(lambda:paper_supervisor.status(root)["config"]["strategy"]=="trend")
                        click('[data-tab="bot"]');click("#start");wait(lambda:paper_supervisor.status(root)["enabled"])
                        wait(lambda:is_vis("#stop"));click("#stop");wait(lambda:not paper_supervisor.status(root)["enabled"])
                        # Seed an isolated synthetic history through the actual paper ledger API, not a mock HTTP response.
                        seed(root/"BTCUSDT.sqlite",datetime(2026,1,1,tzinfo=timezone.utc))
                        click("#refresh");wait(lambda:is_vis("#plot svg"))
                        extent=js("return [document.documentElement.scrollWidth,innerWidth,document.documentElement.clientWidth]")
                        assert extent[0]<=extent[1], (width,extent)
                        assert js("return document.querySelector('#fresh').textContent.includes('Dữ liệu tổng hợp')")
                        click('[data-tab="watch"]');click("#allMarkets a")
                        wait(lambda:js("return location.pathname==='/market/BTCUSDT/'"))
                        click(".paper-return");wait(lambda:is_vis("#session"))
                        assert js("return location.hash==='#bot'")
                        # Same browser session, same origin, real replay via the paired API.
                        click('a[data-app-tab="lab"]')
                        wait(lambda:js("return location.pathname==='/lab/'"))
                        wait(lambda:js("return !document.querySelector('#run')?.disabled"))
                        assert js("return document.querySelector('[data-key=leverage]').value")== "1"
                        click("#quickRun")
                        wait(lambda:is_vis("#results"))
                        assert js("return document.querySelectorAll('#cards article').length") == 2
                        assert js("return document.querySelector('#runInfo').textContent.includes('DỮ LIỆU GIẢ')")
                        assert js("return document.documentElement.scrollWidth<=innerWidth")
                        click("#lang");wait(lambda:js("return document.documentElement.lang==='en'"))
                        assert js("return document.querySelector('main h1').textContent.includes('Compare strategies')")
                        assert js("return document.querySelector('#paper-app-nav [data-app-tab=lab] .paper-en').checkVisibility()")
                        click("#lang");wait(lambda:js("return document.documentElement.lang==='vi'"))
                        assert js("return document.querySelector('#paper-app-nav [data-app-tab=lab] .paper-vi').checkVisibility()")
                        if width<=680:
                            # Local setup/results and global tabs must remain separately reachable.
                            assert js("return document.querySelector('#localNav').getBoundingClientRect().bottom <= document.querySelector('#paper-app-nav').getBoundingClientRect().top + 1")
                            click("#navSetup");wait(lambda:is_vis("#dataset"))
                            click("#navResults");wait(lambda:is_vis("#results"))
                        # Actual Chromium, actually served by the installed wheel (Ubuntu)
                        # or the embedded portable interpreter (Windows), with no route mocks.
                        click("#scenarios > summary")
                        wait(lambda:js("return document.querySelector('#scenarioRun').getAttribute('aria-disabled') === 'false'"))
                        click("#scenarioRun")
                        def scenario_has(text):
                            return js("return document.querySelector('#scenarioResult').innerText.includes(arguments[0])",text)
                        wait(lambda:scenario_has("−8,985"))
                        click('[data-scenario-view="cost_stress"]');wait(lambda:scenario_has("−9,075"))
                        click('[data-scenario-view="queue_stress"]');wait(lambda:scenario_has("Không khớp"))
                        click('#scenarioChoice option[value="spot_triangle_v1"]')
                        click("#scenarioRun")
                        wait(lambda:scenario_has("+2,485511 CASH") and scenario_has("−6,479326288 CASH"))
                        assert js("return document.querySelector('#scenarioVerdict').innerText.includes('Không còn lãi')")
                        assert js("return document.documentElement.scrollWidth<=innerWidth")
                        click('#paper-app-nav [data-app-tab="news"]')
                        wait(lambda:js("return location.pathname==='/news/'"))
                        wait(lambda:js("return document.querySelector('#visibleCount')?.textContent.includes('2 / 2')"))
                        assert js("return document.querySelector('#state').textContent.includes('MẪU') && document.querySelector('#statusNote').textContent.includes('Nguồn cũ')")
                        click('#symbol option[value="BTCUSDT"]')
                        wait(lambda:js("return document.querySelector('#visibleCount').textContent.includes('1 / 2')"))
                        click("#lang");wait(lambda:js("return document.documentElement.lang==='en'"))
                        assert js("return document.querySelector('main h1').textContent.includes('Market pulse')")
                        click("#lang");wait(lambda:js("return document.documentElement.lang==='vi'"))
                        assert js("return document.querySelector('#symbol').value==='BTCUSDT'")
                        assert js("return document.documentElement.scrollWidth<=innerWidth")
                        click('#paper-app-nav [data-app-tab="bot"]');wait(lambda:is_vis("#session"))
                        click("#lang")
                        # Measure the actual active nav foreground/background at
                        # each frame through the theme switch; contrasting
                        # endpoints alone did not catch the interpolation bug.
                        contrast=js("""return (async()=>{
                            const span=document.querySelector('.tab[aria-current=page] span'),btn=span.closest('.tab');
                            const rgb=v=>v.match(/[0-9.]+/g).slice(0,3).map(Number);
                            const lin=x=>x/255<=.04045?x/255/12.92:Math.pow((x/255+.055)/1.055,2.4);
                            const lum=v=>rgb(v).map(lin).reduce((t,x,i)=>t+x*[.2126,.7152,.0722][i],0);
                            const ratio=()=>{const a=lum(getComputedStyle(span).color),b=lum(getComputedStyle(btn).backgroundColor);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
                            const ratios=[ratio()];document.querySelector('#theme').click();
                            for(let i=0;i<14;i++){await new Promise(requestAnimationFrame);ratios.push(ratio())}
                            return Math.min(...ratios)
                        })()""")
                        assert contrast>=4.5,(width,contrast)
                        assert js("return document.documentElement.lang==='en' && document.documentElement.classList.contains('dark')")
                        click('[data-tab="settings"]');assert js("return document.querySelector('#strategy').disabled")
                        click("#logout");wait(lambda:is_vis("#code"))
                        # Authentication changes the whole page height. In
                        # Android #48 Settings can scroll well below the top
                        # of the shorter pair form; the heading was clipped.
                        assert js("return scrollY<=1 && document.querySelector('#login h1').getBoundingClientRect().top>=0"), "Pair form did not return to top after logout"
                        assert not js("return !!sessionStorage.getItem('paper-session')")
                        # Enter a private page without a bearer; it must fail closed.
                        do("POST","/url",{"url":f"http://127.0.0.1:{server.server_port}/lab/"})
                        wait(lambda:is_vis("#code"))
                        assert js("return location.pathname==='/' && location.hash==='#bot'")
                        extent=js("return [document.documentElement.scrollWidth,innerWidth,document.documentElement.clientWidth]")
                        assert extent[0]<=extent[1], (width,extent)
                        print(f"PASS {width}px: paired real host, configured, ran, paused, read ledger, ran paired Lab and both offline scenarios, filtered stale News, changed preferences, revoked session")
                    finally:
                        server.shutdown();loop.join(timeout=3);do("DELETE","")
        finally:
            driver.terminate();driver.wait(timeout=6)


if __name__=="__main__":
    main()
