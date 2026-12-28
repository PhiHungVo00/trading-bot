"""Runner-only UI smoke on an Android emulator: source has no keys or exchange calls."""
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path


def adb(*args):
    return subprocess.check_output(["adb","shell",*args], text=True, timeout=15)


def node(pattern, *, tries=16):
    for _ in range(tries):
        try:
            adb("uiautomator","dump","/sdcard/paper-ui.xml")
            root=ET.fromstring(adb("cat","/sdcard/paper-ui.xml"))
            for item in root.iter("node"):
                title=item.get("text","")+" "+item.get("content-desc","")
                if re.search(pattern,title,re.I):
                    return item
        except (ET.ParseError,subprocess.CalledProcessError,subprocess.TimeoutExpired):
            pass
        time.sleep(1)
    raise AssertionError(f"App did not show expected accessible label: {pattern}")


def run():
    with tempfile.TemporaryDirectory() as d:
        with subprocess.Popen([sys.executable,"-m","tradebot.paper_control","--root",d,"--port","8770"],
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as p:
            try:
                assert p.stdout.readline().startswith("Pairing code")
                assert p.stdout.readline().startswith("Paper Lab:")
                subprocess.run(["adb","reverse","tcp:8770","tcp:8770"],check=True)
                adb("am","start","-n","dev.paperlab.control/.MainActivity")
                opening=node(r"open control center|mở trạm điều khiển")
                bounds=list(map(int,re.findall(r'\d+',opening.get("bounds",""))))
                adb("input","tap",str((bounds[0]+bounds[2])//2),str((bounds[1]+bounds[3])//2))
                node(r"ghép nối máy chạy bot|pair your bot host")
                print("Installed APK opened the genuine native screen and the USB-forwarded web pairing screen. No orders or network feed.")
                with Path(sys.argv[1]).open("wb") as shot:
                    subprocess.run(["adb","exec-out","screencap","-p"],stdout=shot,check=True)
            finally:
                p.terminate()
                p.wait(timeout=10)


if __name__=="__main__":
    run()
