"""Install/launch/uninstall this PWA from the actual Windows QA package.

Runner-only QA (Chrome and Playwright dev dependency). This creates an OS app
in a disposable Chrome profile and then uninstalls it. Do NOT run on the owner's
normal machine/profile. Host stays loopback and paper-only, no worker or RSS.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Timer

from playwright.sync_api import sync_playwright, expect, Error as PlaywrightError


def chrome_path(value: Path | None) -> Path:
    if value:
        return value.resolve(strict=True)
    candidates = [Path(os.environ.get("PROGRAMFILES","C:/Program Files"))/"Google/Chrome/Application/chrome.exe",
                  Path(os.environ.get("PROGRAMFILES(X86)","C:/Program Files (x86)"))/"Google/Chrome/Application/chrome.exe"]
    for executable in candidates:
        if executable.is_file():
            return executable
    raise ValueError("full Chrome executable not found")


def inspect_page(session, expression: str):
    """Read a known browser state; no page eval(), CSP bypass or app changes."""
    reply=session.send("Runtime.evaluate",{
        "expression":expression, "returnByValue":True, "awaitPromise":True,
        "allowUnsafeEvalBlockedByCSP":False,
    })
    assert "exceptionDetails" not in reply,"browser could not read the requested QA state"
    return reply["result"].get("value")


def run(portable: Path, chrome: Path, out: Path, *, revision: str,
        run_id: int, headless: bool=False) -> dict:
    if not re.fullmatch(r"[a-f0-9]{40}",revision) or run_id<1:
        raise ValueError("expected a frozen build commit and Actions run")
    runtime=(portable/"runtime"/"python.exe").resolve(strict=True)
    out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory() as td:
        root=Path(td)
        host=subprocess.Popen([str(runtime),"-m","tradebot.paper_control","--root",str(root/"practice"),
                               "--port","0"],cwd=portable,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,text=True)
        startup=Timer(30,host.kill)
        startup.start()
        try:
            # A fresh disposable state directory; no real portfolio or keys.
            first=host.stdout.readline().strip()
            assert first.startswith("Pairing code"),"packaged host did not start"
            code=first.split(": ",1)[1]
            banner=host.stdout.readline().strip()
            assert banner.startswith("Paper Lab: "),"packaged host URL missing"
            url=banner.split()[2]
            assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/",url)
            startup.cancel()
            # Chromium exposes OS PWA lifecycle methods on a browser CDP
            # session over its private pipe, not the localhost debug socket.
            # A persistent, fresh profile enables actual installation; no
            # automation connection is exposed on the network.
            # https://chromium.googlesource.com/chromium/src/+/HEAD/chrome/browser/web_applications/docs/cdp-integration.md
            with sync_playwright() as pw:
                context=pw.chromium.launch_persistent_context(
                    user_data_dir=root/"chrome-profile", executable_path=str(chrome),
                    headless=headless, chromium_sandbox=True, no_viewport=True,
                    args=["--disable-background-networking","--disable-sync"],
                )
                browser=context.browser
                assert browser is not None,"persistent Chrome did not expose a browser CDP session"
                controller=browser.new_browser_cdp_session()
                print(f"Windows Chrome {browser.version}; fresh persistent profile; private CDP pipe",flush=True)
                page=context.pages[0] if context.pages else context.new_page()
                installed=False
                try:
                    page.goto(url)
                    cdp=context.new_cdp_session(page)
                    # Do not use wait_for_function: its injected JS eval can
                    # be rejected by the product's restrictive script-src.
                    for _ in range(100):
                        if inspect_page(cdp,"!!navigator.serviceWorker?.controller"):
                            break
                        page.wait_for_timeout(100)
                    else:
                        raise AssertionError("service worker did not control the page")
                    manifest=cdp.send("Page.getAppManifest")
                    assert not manifest["errors"],"browser manifest parse errors"
                    parsed=manifest["manifest"]
                    mid=parsed["id"]
                    assert mid==url and parsed["display"]=="kStandalone"
                    assert parsed["name"]=="Vua Cờ Bạc" and parsed["scope"]==url
                    assert not cdp.send("Page.getInstallabilityErrors")["installabilityErrors"]
                    # Full browser image decode, not just file extension/header.
                    assets=inspect_page(cdp,"""(async () => {
                       const paths=['/icon192.png','/icon512.png','/art/suong-mai-hero.webp','/art/suong-mai-avatar.webp'];
                       return await Promise.all(paths.map(async path => {
                         const img=new Image();img.src=path;await img.decode();
                         return {path,width:img.naturalWidth,height:img.naturalHeight};
                       }));
                    })()""")
                    assert all(a["width"]>0 and a["height"]>0 for a in assets)
                    assert [(a["width"],a["height"]) for a in assets[:2]]==[(192,192),(512,512)]
                    # This is a real Chrome OS integration command. No fallback
                    # to --app=, a CSS screenshot or installability-only claim.
                    controller.send("PWA.install",{"manifestId":mid,"installUrlOrBundleUrl":url})
                    installed=True
                    # Explicitly choose Chrome's user-facing "open in window" setting
                    # for this newly installed app on the disposable Windows profile.
                    # Never emulate the display-mode media feature.
                    controller.send("PWA.getOsAppState",{"manifestId":mid})
                    controller.send("PWA.changeAppUserSettings",{"manifestId":mid,"displayMode":"standalone"})
                    launch_source_window=controller.send("Browser.getWindowForTarget",{"targetId":cdp.send("Target.getTargetInfo")["targetInfo"]["targetId"]})["windowId"]
                    target=controller.send("PWA.launch",{"manifestId":mid})["targetId"]
                    info=controller.send("Target.getTargetInfo",{"targetId":target})["targetInfo"]
                    app_window=controller.send("Browser.getWindowForTarget",{"targetId":target})["windowId"]
                    assert app_window!=launch_source_window,"PWA reused the original normal browser window"
                    print(f"Installed in OS; launch target type={info['type']}; waiting for same target",flush=True)
                    app=None
                    seen=set()
                    for _ in range(80):
                        for candidate in context.pages:
                            probe=context.new_cdp_session(candidate)
                            try:
                                cid=probe.send("Target.getTargetInfo")["targetInfo"]["targetId"]
                                # Recent Chromium returns the TAB target from launch;
                                # Playwright represents the PAGE child with a different ID.
                                # Match the actual OS app window, never the source browser.
                                wid=controller.send("Browser.getWindowForTarget",{"targetId":cid})["windowId"]
                                if wid!=app_window:
                                    continue
                                mode=inspect_page(probe,"""['standalone','browser','minimal-ui','fullscreen','window-controls-overlay']
                                      .find(m=>matchMedia('(display-mode: '+m+')').matches)||'unknown'""")
                            finally:
                                probe.detach()
                            seen.add(mode)
                            if candidate.url.startswith(url) and mode=="standalone":
                                app=candidate
                                break
                        if app:
                            break
                        page.wait_for_timeout(250)
                    assert app is not None,f"Launched target did not report real standalone display; observed={sorted(seen)}"
                    app.wait_for_selector("#code",state="visible")
                    # Screenshot before entering the temporary code, then only
                    # after pairing/revocation. No code or tokens in artifacts.
                    app.screenshot(path=str(out/"installed-pwa-pair.png"))
                    try:
                        app.locator("#code").fill(code)
                        app.locator("#pairForm button").click()
                    except PlaywrightError:
                        raise AssertionError("Could not submit disposable pairing code") from None
                    expect(app.locator("#session")).to_be_visible()
                    app.locator("#start").click()
                    expect(app.locator("#stop")).to_be_visible()
                    app.locator("#stop").click()
                    expect(app.locator("#start")).to_be_visible()
                    app.locator('[data-tab=settings]').click()
                    expect(app.locator("#newsPollStatus")).to_contain_text("Chủ máy chưa bật")
                    expect(app.locator("#newsPollToggle")).to_be_hidden()
                    app.screenshot(path=str(out/"installed-pwa-settings.png"))
                    app.locator("#logout").click()
                    expect(app.locator("#code")).to_be_visible()
                    app_cdp=context.new_cdp_session(app)
                    assert inspect_page(app_cdp,"scrollY<=1 && document.querySelector('#login h1').getBoundingClientRect().top>=0")
                    assert not inspect_page(app_cdp,"!!sessionStorage.getItem('paper-session')")
                    app.screenshot(path=str(out/"installed-pwa-logout.png"))
                    assert not (root/"practice"/"news"/"headlines.sqlite").exists()
                    result={"revision":revision,"paper_apps_run_id":run_id,"os_install":True,
                            "standalone_launch":True,"distinct_os_window":True,"installed_pwa_pair_start_pause_logout":True,
                            "default_news_collection":False,"paper_only":True,"decoded_assets":assets,
                            "physical_owner_device":False,"chrome":browser.version,
                            "evidence":"temporary Windows Chrome profile against verified portable host"}
                finally:
                    try:
                        if installed:
                            controller.send("PWA.uninstall",{"manifestId":mid})
                    finally:
                        context.close()
            (out/"pwa-qa.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
            return result
        finally:
            startup.cancel()
            if host.poll() is None:
                host.terminate()
                host.wait(timeout=12)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--portable",type=Path,required=True,help="verified extracted Windows portable directory")
    p.add_argument("--chrome",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--revision",required=True)
    p.add_argument("--run-id",type=int,required=True)
    p.add_argument("--headless",action="store_true",help="diagnostic only if full Chrome supports OS PWA actions")
    p.add_argument("--disposable-runner",action="store_true",required=True,help="acknowledge real install into temporary QA profile")
    a=p.parse_args(argv)
    if os.name!="nt":
        raise SystemExit("This OS-install gate is for disposable Windows runners, not the owner or cloud Linux.")
    print(json.dumps(run(a.portable.resolve(strict=True),chrome_path(a.chrome),a.out,
                         revision=a.revision,run_id=a.run_id,headless=a.headless),ensure_ascii=True))


if __name__=="__main__":
    main()
