"""Runner-only UI smoke on an Android emulator: source has no keys or exchange calls."""
from datetime import datetime, timedelta, timezone
import json
import os
import re
import select
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

# Use the installed wheel, never the checkout under this QA path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tests"))
from tradebot import paper_supervisor
from tradebot.paper_supervisor import status
from browser_futures_dashboard import seed

assert os.environ.get("PAPER_QA_INSTALLED") == "1", "Use wheel installed in a clean environment"
package = Path(paper_supervisor.__file__).resolve()
assert Path(__file__).resolve().parents[2] not in package.parents, "source checkout is not the installed wheel"


def adb(*args):
    return subprocess.check_output(["adb","shell",*args], text=True, timeout=15)


def node(pattern, *, klass=None, tries=16, bottom=False, enabled=False, clickable=False):
    nav_floor=int(re.findall(r"(?:size: )\d+x(\d+)", adb("wm","size"))[-1]) - 138 if bottom else None
    for _ in range(tries):
        try:
            adb("uiautomator","dump","/sdcard/paper-ui.xml")
            root=ET.fromstring(adb("cat","/sdcard/paper-ui.xml"))
            for item in root.iter("node"):
                titles=(item.get("text",""), item.get("content-desc",""))
                if not visible(item) or (enabled and item.get("enabled") != "true"):
                    continue
                if clickable and item.get("clickable") != "true":
                    continue
                if nav_floor is not None and list(map(int,re.findall(r"\d+",item.get("bounds",""))))[1] < nav_floor:
                    continue
                if (klass is None or item.get("class")==klass) and any(re.search(pattern,title,re.I) for title in (*titles," ".join(titles))):
                    return item
        except (ET.ParseError,subprocess.CalledProcessError,subprocess.TimeoutExpired):
            pass
        time.sleep(1)
    raise AssertionError(f"App did not show expected accessible label: {pattern}")


def visible(item):
    if item is None:
        return False
    coords = list(map(int, re.findall(r"\d+", item.get("bounds", ""))))
    return len(coords)==4 and coords[2]>coords[0] and coords[3]>coords[1]


def seek(pattern, *, klass=None, action=False, bottom_limit=640, clickable=False):
    # Touch-scroll through the actual WebView in both directions. Results may
    # auto-scroll to a panel under a sticky header; look above as well as below.
    # For buttons, only try an enabled, fully reachable control away from the
    # top/bottom bars (Lab has a second, sticky step bar).
    for direction, count in ((-1, 4),(1, 8)):
        for _ in range(count):
            try:
                found=node(pattern, klass=klass, tries=2, enabled=action, clickable=clickable)
                coords=list(map(int, re.findall(r"\d+", found.get("bounds",""))))
                center=(coords[1]+coords[3])//2
                if not action or 160 <= center <= bottom_limit:
                    return found
                # Once the target is located, don't page/fling past it. Move
                # it away from the sticky bars by a short slow touch drag,
                # then re-read the native bounds before permitting any tap.
                goal=240 if center<160 else bottom_limit-80
                start=420
                end=start+max(-200,min(200,goal-center))
                duration=850
            except AssertionError:
                start,end=(640,260) if direction>0 else (260,640)
                duration=350
            adb("input","swipe","195",str(start),"195",str(end),str(duration))
            time.sleep(.25)
    raise AssertionError(f"Cannot find a reachable Android control: {pattern}")


def tab(pattern):
    # All five tabs carry text and have a 44px+ touch zone; match the accessible
    # label, irrespective of whether the WebView exposes link or button.
    tap(node(r"^\s*(?:"+pattern+r")\s*$", bottom=True))


def tap(item):
    bounds=list(map(int,re.findall(r'\d+',item.get("bounds",""))))
    assert len(bounds)==4 and bounds[2]>bounds[0] and bounds[3]>bounds[1], "control is not visible"
    adb("input","tap",str((bounds[0]+bounds[2])//2),str((bounds[1]+bounds[3])//2))


def shot(path):
    with path.open("wb") as output:
        subprocess.run(["adb","exec-out","screencap","-p"],stdout=output,check=True)


def run():
    with tempfile.TemporaryDirectory() as d:
        fixture=Path(d)
        root=fixture/"practice"
        paper_supervisor.initialize(root,{})
        stale=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
        feed=fixture/"news.json"
        feed.write_text(json.dumps({"schema_version":1,"generated_at":stale,"source_status":"ok",
            "items":[{"id":"android-smoke","title":"Synthetic Android QA only","source":"QA fixture",
                      "url":"https://www.sec.gov/news","category":"market","symbols":["BTCUSDT"],
                      "published_at":stale,"observed_at":stale,"is_synthetic":True}]}), encoding="utf-8")
        with subprocess.Popen([sys.executable,"-m","tradebot.paper_control","--root",str(root),"--port","8770","--news-file",str(feed)],
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as p:
            paired=False
            target=Path(sys.argv[1])
            try:
                line=p.stdout.readline().rstrip()
                assert line.startswith("Pairing code")
                code=line.split(": ",1)[1]
                assert p.stdout.readline().startswith("Paper Lab:")
                subprocess.run(["adb","reverse","tcp:8770","tcp:8770"],check=True)
                adb("am","start","-n","dev.paperlab.control/.MainActivity")
                node(r"^\s*Vua Cờ Bạc\s*$")
                opening=node(r"open control center|mở trạm điều khiển")
                shot(target.with_name("android-host-launcher.png"))
                tap(opening)
                node(r"ghép nối máy chạy bot|pair your bot host")
                target=Path(sys.argv[1])
                shot(target)
                # No code is printed, written to artifacts, or present when screenshots are captured.
                tap(node(r".*",klass="android.widget.EditText"))
                # A failing adb command must not put the one-use code in a traceback.
                try:
                    entered=subprocess.run(["adb","shell","input","text",code],capture_output=True,timeout=15,check=False)
                except subprocess.TimeoutExpired:
                    raise AssertionError("Timeout typing pairing code") from None
                assert entered.returncode==0, "Could not type pairing code"
                # Submit via the actual accessible form button. Enter is
                # handled inconsistently by the WebView/IME on the emulator.
                # Hide the soft keyboard only if Android reports it showing.
                ime=adb("dumpsys","input_method")
                if re.search(r"(?:mInputShown|mIsInputViewShown)=true",ime):
                    adb("input","keyevent","4")
                tap(seek(r"^\s*(ghép nối|pair device)\s*$",klass="android.widget.Button",action=True,bottom_limit=710))
                # Pairing rotates the one-use code on the actual host; observe
                # that a new code was emitted without ever printing either.
                if not select.select([p.stdout],[],[],8)[0]:
                    raise AssertionError("Host did not accept Android pairing submission")
                assert p.stdout.readline().startswith("Pairing code"), "Missing host pairing rotation"
                start=node(r"start observing|bắt đầu quan sát")
                paired=True
                # Start only AFTER the password field and one-use code have disappeared.
                # Failure to record must never mask failures in the actual UI/SQLite checks.
                remote_clip="/sdcard/vcb-control-after-pair.mp4"
                recorder=subprocess.Popen(["adb","shell","screenrecord","--size","384x832","--bit-rate","2000000",
                                           "--time-limit","25",remote_clip],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                time.sleep(2)
                tap(start)
                stop=node(r"^\s*(pause|tạm dừng)\s*$",klass="android.widget.Button")
                assert status(root)["enabled"] is True
                time.sleep(2)
                tap(stop)
                node(r"start observing|bắt đầu quan sát")
                assert status(root)["enabled"] is False
                time.sleep(2)
                shot(target.with_name("android-control.png"))
                if recorder.poll() is None:
                    subprocess.run(["adb","shell","pkill","-INT","-x","screenrecord"],capture_output=True,check=False)
                try:
                    recorder.wait(timeout=28)
                    subprocess.run(["adb","pull",remote_clip,str(target.with_name("android-control-after-pair.mp4"))],
                                   check=True,capture_output=True,timeout=10)
                except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                    print("Optional device video not available; functional gate and screenshots are independent.")
                    recorder.terminate()

                # Seed an explicitly synthetic ledger only after both real
                # intents were proven (worker intentionally never polls data).
                seed(root/"BTCUSDT.sqlite",datetime(2026,1,1,tzinfo=timezone.utc))
                tap(seek(r"^\s*(làm mới|refresh)\s*$",klass="android.widget.Button",action=True))
                tab("Thị trường|Markets")
                # Open the real detail for the seeded market from the tab.
                click_market = seek(r"BTC\s*/\s*USDT")
                tap(click_market)
                seek(r"dữ liệu (giả lập|tổng hợp)|synthetic data")
                # Do not photograph the loading shell. The seeded real ledger
                # must expose its equity and mark-price labels after loading.
                seek(r"tổng vốn mô phỏng|total paper equity")
                seek(r"giá đánh dấu|mark price")
                time.sleep(1)
                shot(target.with_name("android-market.png"))
                tab("Chiến lược|Strategy")
                # The quick Lab uses two built-in strategies on the same
                # synthetic dataset. Scroll by touch to its actual CTA.
                tap(seek(r"chạy thử ngay|quick run|run sample", klass="android.widget.Button",action=True))
                node(r"^\s*(kết quả|results)\s*$", klass="android.widget.Button",enabled=True,tries=20)
                seek(r"(?:warmup|khởi động).*(?:dữ liệu giả|dữ liệu tổng hợp|synthetic)")
                shot(target.with_name("android-lab.png"))
                # The WebView must execute the two real paired localhost examples.
                # Use accessible, touch-reachable labels, not DOM clicks or a mocked API.
                tap(seek(r"thử kịch bản|try a scenario",action=True))
                tap(seek(r"chạy kịch bản|run scenario",klass="android.widget.Button",action=True))
                seek(r"[−-]8[,.]985")
                shot(target.with_name("android-workbench-maker.png"))
                # aria-pressed causes WebView to expose case buttons as toggles.
                # Match the exact accessible name; the changed result below, not
                # a platform-specific widget class, proves the tap took effect.
                tap(seek(r"^\s*(?:phí cao hơn|higher fees)\s*$",action=True))
                seek(r"[−-]9[,.]075")
                tap(seek(r"^\s*(?:hàng chờ dài hơn|longer queue)\s*$",action=True))
                seek(r"^\s*(?:không khớp|no fill)\s*$")
                # A closed HTML select exposes its associated label, not the
                # selected option, in the API 35 WebView. Its static label has
                # the same name; touch only the enabled, clickable control.
                tap(seek(r"^\s*(?:chọn kịch bản giả lập|choose a synthetic scenario)\s*$",
                         action=True, clickable=True))
                tap(node(r"^\s*(?:đổi qua ba cặp spot|convert through three spot pairs)\s*$"))
                tap(seek(r"chạy kịch bản|run scenario",klass="android.widget.Button",action=True))
                seek(r"\+2[,.]485511 CASH")
                seek(r"[−-]6[,.]479326288 CASH")
                seek(r"không còn lãi|positive difference disappears")
                shot(target.with_name("android-workbench-triangle.png"))
                tab("Tin tức|News")
                seek(r"mẫu kiểm thử|nguồn cũ|dữ liệu cũ|mock fixture|stale|not real news")
                seek(r"synthetic Android QA only")
                shot(target.with_name("android-news.png"))
                tab("Cài đặt|Settings")
                seek(r"thiết lập|cài đặt mô phỏng|simulation settings|chiến lược")
                shot(target.with_name("android-settings.png"))
                seek(r"chủ máy chưa bật|not provisioned")
                shot(target.with_name("android-news-disabled.png"))
                # Return across mounted pages without another pairing request.
                tab("Bot")
                node(r"bắt đầu quan sát|start observing")
                assert status(root)["enabled"] is False
                tab("Cài đặt|Settings")
                # Settings has one bottom bar, unlike the double Lab nav.
                # Actual API35 screenshot placed this fully visible button at
                # [12,629][138,674]; a 640 cut-off incorrectly skipped it.
                logout=seek(r"ngắt ghép nối|unpair", klass="android.widget.Button",action=True,bottom_limit=710)
                # Final true screen recording is after pairing and contains
                # no typed secret. Capture reset to the full pair form.
                remote_logout="/sdcard/vcb-logout.mp4"
                final_recorder=subprocess.Popen(["adb","shell","screenrecord","--size","384x832","--bit-rate","2000000",
                                           "--time-limit","20",remote_logout],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    time.sleep(1)
                    tap(logout)
                    node(r"ghép nối máy chạy bot|pair your bot host")
                    node(r"^\s*(mã ghép nối|pairing code)\s*$")
                    time.sleep(1)
                    shot(target.with_name("android-logout.png"))
                finally:
                    if final_recorder.poll() is None:
                        subprocess.run(["adb","shell","pkill","-INT","-x","screenrecord"],capture_output=True,check=False)
                    try:
                        final_recorder.wait(timeout=25)
                        subprocess.run(["adb","pull",remote_logout,str(target.with_name("android-logout.mp4"))],
                                       check=True,capture_output=True,timeout=10)
                    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
                        print("Optional logout video not available; UI checks still required.")
                        final_recorder.terminate()
                assert not (root/"news"/"headlines.sqlite").exists(), "default host unexpectedly created a news archive"
                print("Installed APK + wheel: native launch, button pairing/rotation, real SQLite start/pause, market ledger, synthetic Lab, local News, unprovisioned news panel, settings, return, revoke. No exchange orders or market network.")
            except Exception:
                # Pairing is already over; no secrets, recorded code, or debug
                # network dumps. A screenshot alone identifies UI obstructions.
                if paired:
                    shot(target.with_name("android-failure.png"))
                try:
                    adb("uiautomator","dump","/sdcard/paper-ui.xml")
                    tree=ET.fromstring(adb("cat","/sdcard/paper-ui.xml"))
                    for element in tree.iter("node"):
                        if element.attrib.get("password")=="true" or element.attrib.get("class")=="android.widget.EditText":
                            element.set("text","")
                            element.set("content-desc","")
                        elif not paired:
                            # Before pairing we allow only fixed safe labels,
                            # not input/IME or arbitrary accessible values.
                            for key in ("text","content-desc"):
                                value=element.get(key,"")
                                element.set(key,value if re.search(r"ghép nối|pair|lỗi|mã|code|không|invalid|used|host|máy chủ|kết nối",value,re.I) and len(value)<160 and not re.search(r"[A-Za-z0-9_-]{16,}",value) else "")
                    ET.ElementTree(tree).write(target.with_name("android-failure.xml"),encoding="utf-8")
                except (ET.ParseError, subprocess.SubprocessError):
                    pass
                raise
            finally:
                p.terminate()
                p.wait(timeout=10)


if __name__=="__main__":
    run()
