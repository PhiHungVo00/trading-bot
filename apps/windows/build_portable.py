"""Assemble a relocatable Windows x64 Paper Lab bundle from an authenticated PSF archive.

Input is public python-3.14.11-embed-amd64.zip; all non-application files retain PSF licenses.
The official Windows package checksum is pinned; this program never runs downloaded code.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[2]
DIGEST = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
URL = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
LAUNCH = """@echo off
setlocal
title Vua Co Bac - paper simulation only
cd /d "%~dp0"
"runtime\\python.exe" -m tradebot.paper_control --worker --open
if errorlevel 1 pause
"""

DIAGNOSTICS = """@echo off
setlocal
if not exist "%~dp0runtime\\python.exe" goto incomplete
if not exist "%~dp0app\\tradebot\\diagnostics.py" goto incomplete
"%~dp0runtime\\python.exe" -B -m tradebot.diagnostics %*
set "diagnostics_exit=%errorlevel%"
if "%~1"=="" pause
exit /b %diagnostics_exit%

:incomplete
echo Extract the full Paper Lab ZIP, then run diagnostics again. 1>&2
if "%~1"=="" pause
exit /b 2
"""


def build(source, output):
    if hashlib.sha256(source.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("PSF runtime hash mismatch; refusing to package")
    if not (ROOT / "tradebot/paper_supervisor.py").is_file():
        raise ValueError("full Paper Lab source requires the paper supervisor")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    name, version = project["name"], project["version"]
    metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n"
    dist_info = f"{name.replace('-', '_')}-{version}.dist-info"
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as runtime, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as out:
        for f in runtime.namelist():
            if not f.endswith("/"):
                data = runtime.read(f)
                if f == "python314._pth":
                    data = b"python314.zip\r\n.\r\n../app\r\n"
                out.writestr("Paper-Lab/runtime/" + f, data)
        for src in sorted((ROOT / "tradebot").rglob("*")):
            if src.is_file() and "__pycache__" not in src.parts and src.suffix in {".py",".csv",".png",".js",".webmanifest",".html",".svg",".webp"}:
                out.write(src, "Paper-Lab/app/" + src.relative_to(ROOT).as_posix())
        out.writestr(f"Paper-Lab/app/{dist_info}/METADATA", metadata)
        news_launch = LAUNCH.replace("--worker --open", "--worker --open --collect-news")
        for filename, command in (
            ("Vua Cờ Bạc.cmd", LAUNCH),
            ("Vua Cờ Bạc - Tin tức.cmd", news_launch),
            ("Start-Paper-Lab.cmd", LAUNCH),
            ("Paper-Lab-Diagnostics.cmd", DIAGNOSTICS),
            ("Start-Paper-Lab-with-News.cmd", news_launch),
        ):
            out.writestr("Paper-Lab/" + filename, command.replace("\n", "\r\n"))
        out.write(ROOT/"docs"/"PAPER_LAB_APPS.md","Paper-Lab/READ-ME.md")
        out.write(ROOT/"docs"/"PAIRED_NEWS_AUTO.md","Paper-Lab/PAIRED_NEWS_AUTO.md")
    return hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path, help=URL)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    print(build(a.runtime, a.output), a.output.name)
