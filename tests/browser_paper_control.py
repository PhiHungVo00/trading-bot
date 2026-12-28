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
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tradebot import paper_control, paper_supervisor
from browser_futures_dashboard import seed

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
                with paper_control.create_control(root,supervisor=paper_supervisor,port=0,announce=codes.append) as server:
                    loop=threading.Thread(target=server.serve_forever,daemon=True);loop.start()
                    try:
                        do("POST","/goog/cdp/execute",{"cmd":"Emulation.setDeviceMetricsOverride",
                                                       "params":{"width":width,"height":844,"deviceScaleFactor":1,"mobile":False}})
                        do("POST","/url",{"url":f"http://127.0.0.1:{server.server_port}/"})
                        wait(lambda:is_vis("#demoPreview"));assert js("return innerWidth")==width
                        code=find("#code")
                        do("POST","/element/"+code+"/value",{"text":codes[0]})
                        click("#pairForm button");wait(lambda:is_vis("#session"))
                        click('[data-tab="settings"]');wait(lambda:is_vis("#configForm"))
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
                        click("#lang");click("#theme");assert js("return document.documentElement.lang==='en' && document.documentElement.classList.contains('dark')")
                        click('[data-tab="settings"]');assert js("return document.querySelector('#strategy').disabled")
                        click("#logout");wait(lambda:is_vis("#code"))
                        assert not js("return !!sessionStorage.getItem('paper-session')")
                        extent=js("return [document.documentElement.scrollWidth,innerWidth,document.documentElement.clientWidth]")
                        assert extent[0]<=extent[1], (width,extent)
                        print(f"PASS {width}px: paired real host, configured, ran, paused, read synthetic ledger, changed preferences, revoked session")
                    finally:
                        server.shutdown();loop.join(timeout=3);do("DELETE","")
        finally:
            driver.terminate();driver.wait(timeout=6)


if __name__=="__main__":
    main()
