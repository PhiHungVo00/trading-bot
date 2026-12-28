"""Offline QA manifest tests. Tiny ZIPs are fixtures, not product builds."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import qa_release_manifest as m

REV = "1" * 40
REPO = "PhiHungVo00/trading-bot"


def metadata():
    run = {"id": 42, "head_sha": REV, "name": "paper-apps",
           "path": ".github/workflows/paper-apps.yml", "status": "completed",
           "conclusion": "success", "repository": {"full_name": REPO},
           "head_repository": {"full_name": REPO}}
    jobs = [{"id": i+1, "name": name,"run_id": 42,"head_sha":REV,
             "status":"completed","conclusion":"success"} for i,name in enumerate(sorted(m.JOBS))]
    return run, jobs


def make_zip(path, data):
    with zipfile.ZipFile(path,"w") as z:
        for name, content in data.items():
            z.writestr(name,content)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    (path.parent/"SHA256SUMS").write_text(f"{sha}  {path.name}\n",encoding="utf-8")
    return path


def icon(n):
    return b"\x89PNG\r\n\x1a\n"+b"\0\0\0\rIHDR"+struct.pack(">II",n,n)


def windows_content():
    p = "Paper-Lab/"
    resources = p+"app/tradebot/resources/"
    manifest = {"name":"Vua Cờ Bạc","short_name":"Vua Cờ Bạc","display":"standalone",
                "start_url":"/","scope":"/",
                "icons":[{"src":f"/icon{x}.png","sizes":f"{x}x{x}","purpose":"any maskable" if x==512 else "any"} for x in (192,512)]}
    return {
        p+"Start-Paper-Lab.cmd": "python -m tradebot.paper_control --worker --open",
        p+"Start-Paper-Lab-with-News.cmd": "python -m tradebot.paper_control --worker --open --collect-news",
        p+"Vua Cờ Bạc.cmd": "python -m tradebot.paper_control --worker --open",
        p+"Vua Cờ Bạc - Tin tức.cmd": "python -m tradebot.paper_control --worker --open --collect-news",
        p+"runtime/python.exe": b"MZ-fixture",
        p+"app/tradebot/paper_control.py": b"",
        p+"app/tradebot/paper_supervisor.py": b"",
        p+"app/tradebot/paired_app.py": b"",
        resources+"paper-worker.js": b"",
        resources+"paper.webmanifest": json.dumps(manifest),
        resources+"paper192.png": icon(192),
        resources+"paper512.png": icon(512),
        resources+"suong-mai-hero.webp": b"RIFF1234WEBPfake",
        resources+"suong-mai-avatar.webp": b"RIFF1234WEBPfake",
    }


@pytest.fixture
def packages(tmp_path):
    windows=tmp_path/"windows"; android=tmp_path/"android";windows.mkdir();android.mkdir()
    make_zip(windows/"win.zip",windows_content())
    make_zip(android/"app.apk",{"AndroidManifest.xml":b"binary fixture","classes.dex":b"dex\n000",
                               "resources.arsc":b"fixture"})
    return windows,android


def test_candidate_bytes_and_metadata(tmp_path, packages):
    w,a=packages
    run,jobs=metadata()
    out=tmp_path/"candidate"
    report=m.build_manifest(repository=REPO,revision=REV,run=run,jobs=jobs,
                            windows_dir=w,android_dir=a,output=out)
    assert report["paper_only"] and not report["public_release"]
    assert report["candidate"]=="qa-"+REV[:12]
    assert report["run_url"].endswith("/actions/runs/42")
    assert report["artifacts"][0]["details"]["default_news_collection"] is False
    assert report["artifacts"][1]["details"]["physical_device_verified"] is False
    for rec,src in zip(report["artifacts"],(w/"win.zip",a/"app.apk")):
        assert (out/rec["candidate_filename"]).read_bytes()==src.read_bytes()
        assert m.digest(out/rec["candidate_filename"])==rec["sha256"]
    assert json.loads((out/"manifest.json").read_text())==report
    with pytest.raises(FileExistsError):
        m.build_manifest(repository=REPO,revision=REV,run=run,jobs=jobs,
                         windows_dir=w,android_dir=a,output=out)


@pytest.mark.parametrize("case",["wrong-sha","wrong-repo","fork","failed","missing","job-red","duplicate","job-other-run","wrong-workflow"])
def test_reject_non_evidence(case):
    run,jobs=metadata()
    if case=="wrong-sha":run["head_sha"]="2"*40
    elif case=="wrong-repo":run["repository"]["full_name"]="someone/else"
    elif case=="fork":run["head_repository"]["full_name"]="someone/else"
    elif case=="failed":run["conclusion"]="failure"
    elif case=="missing":jobs.pop()
    elif case=="job-red":jobs[0]["conclusion"]="failure"
    elif case=="duplicate":jobs.append(jobs[0])
    elif case=="job-other-run":jobs[0]["run_id"]=43
    elif case=="wrong-workflow":run["path"]=".github/workflows/unrelated.yml"
    with pytest.raises(ValueError):m.validate_run(run,jobs,repository=REPO,revision=REV)


def test_corrupt_or_unsafe_package(tmp_path,packages):
    w,a=packages
    (w/"win.zip").write_bytes(b"tampered")
    with pytest.raises(ValueError,match="SHA-256 mismatch"):m.checked_artifact(w,".zip")
    (a/"SHA256SUMS").write_text("0"*64+"  ../app.apk\n")
    with pytest.raises(ValueError):m.checked_artifact(a,".apk")
    archive=tmp_path/"unsafe.zip"
    with zipfile.ZipFile(archive,"w") as z:z.writestr("../secret","fixture")
    with zipfile.ZipFile(archive) as z:
        with pytest.raises(ValueError,match="unsafe"):m.archive_index(z)


@pytest.mark.parametrize("failure",["news-on","missing-art","bad-icon","missing-worker","not-standalone","wrong-alias","no-maskable"])
def test_windows_package_invariants(tmp_path,failure):
    content=windows_content()
    res="Paper-Lab/app/tradebot/resources/"
    if failure=="news-on":content["Paper-Lab/Start-Paper-Lab.cmd"]+=" --collect-news"
    elif failure=="missing-art":del content[res+"suong-mai-avatar.webp"]
    elif failure=="bad-icon":content[res+"paper512.png"]=icon(192)
    elif failure=="missing-worker":del content[res+"paper-worker.js"]
    elif failure=="not-standalone":
        p=json.loads(content[res+"paper.webmanifest"]);p["display"]="browser"
        content[res+"paper.webmanifest"]=json.dumps(p)
    elif failure=="wrong-alias":
        content["Paper-Lab/Vua Cờ Bạc.cmd"]+=" --collect-news"
    elif failure=="no-maskable":
        p=json.loads(content[res+"paper.webmanifest"]);p["icons"][-1]["purpose"]="any"
        content[res+"paper.webmanifest"]=json.dumps(p)
    p=make_zip(tmp_path/"win.zip",content)
    with pytest.raises(ValueError):m.inspect_windows(p)


def test_android_not_real_apk(tmp_path):
    p=make_zip(tmp_path/"app.apk",{"AndroidManifest.xml":"bad","classes.dex":b"non-dex","resources.arsc":b""})
    with pytest.raises(ValueError,match="classes.dex"):m.inspect_android(p)
