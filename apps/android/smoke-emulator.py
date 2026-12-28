"""Runner-only UI smoke on an Android emulator: source has no keys or exchange calls."""
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from tradebot.paper_supervisor import status


def adb(*args):
    return subprocess.check_output(["adb","shell",*args], text=True, timeout=15)


def node(pattern, *, klass=None, tries=16):
    for _ in range(tries):
        try:
            adb("uiautomator","dump","/sdcard/paper-ui.xml")
            root=ET.fromstring(adb("cat","/sdcard/paper-ui.xml"))
            for item in root.iter("node"):
                title=item.get("text","")+" "+item.get("content-desc","")
                if (klass is None or item.get("class")==klass) and re.search(pattern,title,re.I):
                    return item
        except (ET.ParseError,subprocess.CalledProcessError,subprocess.TimeoutExpired):
            pass
        time.sleep(1)
    raise AssertionError(f"App did not show expected accessible label: {pattern}")


def tap(item):
    bounds=list(map(int,re.findall(r'\d+',item.get("bounds",""))))
    assert len(bounds)==4 and bounds[2]>bounds[0] and bounds[3]>bounds[1], "control is not visible"
    adb("input","tap",str((bounds[0]+bounds[2])//2),str((bounds[1]+bounds[3])//2))


def shot(path):
    with path.open("wb") as output:
        subprocess.run(["adb","exec-out","screencap","-p"],stdout=output,check=True)


def run():
    with tempfile.TemporaryDirectory() as d:
        with subprocess.Popen([sys.executable,"-m","tradebot.paper_control","--root",d,"--port","8770"],
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as p:
            try:
                line=p.stdout.readline().rstrip()
                assert line.startswith("Pairing code")
                code=line.split(": ",1)[1]
                assert p.stdout.readline().startswith("Paper Lab:")
                subprocess.run(["adb","reverse","tcp:8770","tcp:8770"],check=True)
                adb("am","start","-n","dev.paperlab.control/.MainActivity")
                opening=node(r"open control center|mở trạm điều khiển")
                tap(opening)
                node(r"ghép nối máy chạy bot|pair your bot host")
                target=Path(sys.argv[1])
                shot(target)
                # No code is printed, written to artifacts, or present when screenshots are captured.
                tap(node(r".*",klass="android.widget.EditText"))
                adb("input","text",code)
                adb("input","keyevent","66")
                tap(node(r"start observing|bắt đầu quan sát"))
                stop=node(r"^\s*(pause|tạm dừng)\s*$",klass="android.widget.Button")
                assert status(Path(d))["enabled"] is True
                tap(stop)
                node(r"start observing|bắt đầu quan sát")
                assert status(Path(d))["enabled"] is False
                shot(target.with_name("android-control.png"))
                print("Installed APK: native launch, USB-forwarded WebView, one-use pairing, real SQLite start/pause. No exchange orders or market network.")
            finally:
                p.terminate()
                p.wait(timeout=10)


if __name__=="__main__":
    run()
