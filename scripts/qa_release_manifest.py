"""Verify paper-only distribution artifacts from a frozen successful Actions run.

This local QA tool never builds, publishes, signs, installs or orders anything.
Use explicit metadata downloaded from GitHub REST and downloaded/unzipped
Windows + Android build artifacts. A candidate archive is copied byte-for-byte.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import zipfile

COMMIT = re.compile(r"[a-f0-9]{40}")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
JOBS = frozenset(("windows", "web-e2e", "android", "android-device"))
MAX_ARCHIVE = 256 * 1024**2


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate_run(run: dict, jobs: list[dict], *, repository: str, revision: str) -> int:
    if not REPOSITORY.fullmatch(repository) or not COMMIT.fullmatch(revision):
        raise ValueError("expected exact repository and full 40-character commit")
    rid = run.get("id")
    if (type(rid) is not int or rid < 1 or run.get("head_sha") != revision
            or run.get("name") != "paper-apps"
            or str(run.get("path", "")).split("@", 1)[0] != ".github/workflows/paper-apps.yml"
            or run.get("conclusion") != "success" or run.get("status") != "completed"
            or (run.get("repository") or {}).get("full_name") != repository
            or (run.get("head_repository") or {}).get("full_name") != repository):
        raise ValueError("run is not the successful paper-apps run from this exact repository/commit")
    ids = {}
    for job in jobs:
        name = job.get("name")
        if name in JOBS:
            if name in ids:
                raise ValueError("duplicate job name")
            if (job.get("run_id") != rid or job.get("head_sha") != revision
                    or job.get("status") != "completed" or job.get("conclusion") != "success"
                    or type(job.get("id")) is not int):
                raise ValueError(f"required job did not pass on the exact run: {name}")
            ids[name] = job["id"]
    if set(ids) != JOBS:
        raise ValueError(f"missing gates: {', '.join(sorted(JOBS - set(ids)))}")
    return rid


def checked_artifact(directory: Path, extension: str) -> tuple[Path, str]:
    directory = directory.resolve(strict=True)
    checks = directory / "SHA256SUMS"
    if checks.is_symlink() or not checks.is_file() or checks.stat().st_size > 8192:
        raise ValueError("missing/invalid SHA256SUMS")
    # Windows PowerShell may emit a UTF-8 BOM and CRLF; digest still compares
    # exactly the package bytes, never the outer Actions download ZIP.
    lines = checks.read_text(encoding="utf-8-sig").splitlines()
    if len(lines) != 1:
        raise ValueError("expected exactly one package checksum in this artifact")
    match = re.fullmatch(r"([A-Fa-f0-9]{64})[ \t]+\*?([A-Za-z0-9_.-]+)", lines[0].strip())
    if not match:
        raise ValueError("invalid SHA256SUMS record")
    sha, name = match[1].lower(), match[2]
    if not NAME.fullmatch(name) or not name.lower().endswith(extension):
        raise ValueError("unexpected or unsafe package filename")
    path = directory / name
    if path.is_symlink() or not path.is_file() or not 1 <= path.stat().st_size <= MAX_ARCHIVE:
        raise ValueError("missing/unsafe package")
    if digest(path) != sha:
        raise ValueError("package SHA-256 mismatch")
    return path, sha


def archive_index(archive: zipfile.ZipFile) -> set[str]:
    names = set()
    expanded = 0
    for info in archive.infolist():
        name = info.filename
        path = PurePosixPath(name)
        if (not name or "\\" in name or path.is_absolute() or ".." in path.parts
                or ":" in name or stat.S_ISLNK(info.external_attr >> 16)
                or name in names):
            raise ValueError("unsafe/duplicate archive member")
        names.add(name)
        expanded += info.file_size
        if len(names) > 10000 or expanded > MAX_ARCHIVE:
            raise ValueError("archive exceeds QA inspection limit")
    broken = archive.testzip()
    if broken is not None:
        raise ValueError("archive CRC failed")
    return names


def png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("expected PNG icon")
    return struct.unpack(">II", data[16:24])


def inspect_windows(path: Path, *, require_artwork: bool = True) -> dict:
    with zipfile.ZipFile(path) as z:
        names = archive_index(z)
        launchers = [n for n in names if PurePosixPath(n).name == "Start-Paper-Lab.cmd"]
        if len(launchers) != 1:
            raise ValueError("missing unique default launcher")
        top = str(PurePosixPath(launchers[0]).parent)
        def member(s: str) -> str:
            return f"{top}/{s}" if top != "." else s
        def read(s: str) -> bytes:
            if member(s) not in names:
                raise ValueError(f"missing Windows package member: {s}")
            return z.read(member(s))
        default = z.read(launchers[0]).decode("utf-8-sig")
        if "--worker --open" not in default or "--collect-news" in default:
            raise ValueError("default launcher must start local paper without news collection")
        opt = read("Start-Paper-Lab-with-News.cmd").decode("utf-8-sig")
        if "--worker --open --collect-news" not in opt:
            raise ValueError("opt-in news launcher is missing the explicit host flag")
        if require_artwork:
            if read("Vua Cờ Bạc.cmd").decode("utf-8-sig") != default:
                raise ValueError("branded and compatibility default launchers differ")
            if read("Vua Cờ Bạc - Tin tức.cmd").decode("utf-8-sig") != opt:
                raise ValueError("branded and compatibility opt-in launchers differ")
        if not read("runtime/python.exe").startswith(b"MZ"):
            raise ValueError("missing native embedded Windows interpreter")
        for expected in ("app/tradebot/paper_control.py", "app/tradebot/paper_supervisor.py",
                         "app/tradebot/paired_app.py", "app/tradebot/resources/paper-worker.js"):
            if member(expected) not in names:
                raise ValueError(f"missing bundled runtime/resource {expected}")
        resources = "app/tradebot/resources/"
        manifest = json.loads(read(resources + "paper.webmanifest"))
        if (manifest.get("short_name") != "Vua Cờ Bạc" or manifest.get("display") != "standalone"
                or manifest.get("start_url") != "/" or manifest.get("scope") != "/"):
            raise ValueError("unexpected PWA manifest/launch scope")
        icons = {row.get("src"): row for row in manifest.get("icons", [])}
        for size in (192, 512):
            row = icons.get(f"/icon{size}.png", {})
            if row.get("sizes") != f"{size}x{size}" or png_size(read(resources + f"paper{size}.png")) != (size, size):
                raise ValueError("manifest icon geometry or packaged resource mismatch")
            if require_artwork and size == 512 and "maskable" not in row.get("purpose","").split():
                raise ValueError("Sương Mai PWA maskable icon missing")
        artwork = {}
        if require_artwork:
            for name in ("suong-mai-hero.webp", "suong-mai-avatar.webp"):
                data = read(resources + name)
                # Full decode happens in real Chrome/Android; archive inspection
                # ensures the known resource (not a missing external image) exists.
                if len(data) < 16 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
                    raise ValueError(f"bad installed artwork {name}")
                artwork[name] = hashlib.sha256(data).hexdigest()
        return {"runtime": "embedded-windows-x64", "paper_only": True,
                "default_news_collection": False, "opt_in_news_launcher": True,
                "pwa_manifest": {"name": manifest.get("name"), "short_name": manifest.get("short_name"),
                                 "scope": manifest.get("scope"), "display": manifest.get("display"),
                                 "icons": [192,512]},
                "artwork_sha256": artwork}


def inspect_android(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        names = archive_index(z)
        needed = {"AndroidManifest.xml", "classes.dex", "resources.arsc"}
        if not needed.issubset(names):
            raise ValueError("not a built native APK")
        if not z.read("classes.dex").startswith(b"dex\n"):
            raise ValueError("Android classes.dex invalid")
        return {"runtime": "native-android-debug-webview", "paper_only": True,
                "signing_evidence": "exact APK verified by paper-apps android-device job",
                "physical_device_verified": False}


def build_manifest(*, repository: str, revision: str, run: dict, jobs: list[dict],
                   windows_dir: Path, android_dir: Path, output: Path,
                   require_artwork: bool = True) -> dict:
    rid = validate_run(run, jobs, repository=repository, revision=revision)
    win, win_sha = checked_artifact(windows_dir, ".zip")
    apk, apk_sha = checked_artifact(android_dir, ".apk")
    win_details = inspect_windows(win, require_artwork=require_artwork)
    apk_details = inspect_android(apk)
    candidate = f"qa-{revision[:12]}"
    records = [
        ("windows-x64", "Paper-Lab-Windows-x64", win, win_sha, f"Vua-Co-Bac-Windows-x64-{candidate}.zip", win_details),
        ("android-debug", "Paper-Lab-Android-debug", apk, apk_sha, f"Vua-Co-Bac-Android-debug-{candidate}.apk", apk_details),
    ]
    result = {
        "schema": "vcb.qa-distribution.v1", "candidate": candidate,
        "repository": repository, "revision": revision,
        "status": "qa-only-not-published", "paper_only": True,
        "run_id": rid, "run_url": f"https://github.com/{repository}/actions/runs/{rid}",
        "verified_on": "GitHub Actions Windows + Web + Android emulator; not owner hardware",
        "artifacts": [{"platform": plat, "actions_artifact_name": action, "build_filename": src.name,
                       "candidate_filename": dest, "size_bytes": src.stat().st_size, "sha256": sha,
                       "details": details}
                      for plat, action, src, sha, dest, details in records],
        "physical_device_verified": False, "private_vpn_verified": False, "public_release": False,
    }
    # Refuse overwrites. The caller can inspect a new candidate folder without
    # affecting a previously distributed package. No GitHub Release write.
    output.mkdir(parents=True, exist_ok=False)
    for _, _, source, sha, dest, _ in records:
        target = output / dest
        shutil.copyfile(source, target)
        if digest(target) != sha:
            raise ValueError("copy SHA-256 mismatch")
    manifest = output / "manifest.json"
    manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    listing = [(dest, sha) for _, _, _, sha, dest, _ in records]
    listing.append(("manifest.json", digest(manifest)))
    (output / "SHA256SUMS").write_text("".join(f"{sha}  {name}\n" for name, sha in listing), encoding="ascii")
    launcher = "Vua Cờ Bạc.cmd (Start-Paper-Lab.cmd alias)" if require_artwork else "Start-Paper-Lab.cmd"
    (output / "READ-ME.txt").write_text(
        f"Vua Cờ Bạc: {candidate}, paper simulation only, not a public release.\n"
        f"GitHub Actions source: {result['run_url']}\n"
        "Verify SHA256SUMS before extracting/installing. Windows x64: extract the ZIP, "
        f"run {launcher} and leave the host running. Open the local browser, pair privately.\n"
        "Android: debug APK, test only. USB adb reverse tcp:8770 tcp:8770 or your own private "
        "trusted HTTPS/VPN host; never expose the local controller to the public Internet. "
        "No real funds, no exchange keys. iOS not included.\n",
        encoding="utf-8")
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repository", required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--run", type=Path, required=True, help="GitHub REST workflow run object JSON")
    p.add_argument("--jobs", type=Path, required=True, help="GitHub REST workflow jobs object JSON")
    p.add_argument("--windows-dir", type=Path, required=True, help="extracted Windows Actions artifact")
    p.add_argument("--android-dir", type=Path, required=True, help="extracted Android Actions artifact")
    p.add_argument("--out", type=Path, required=True, help="new candidate folder, must not exist")
    p.add_argument("--baseline-no-artwork", action="store_true", help="verify older QA baseline only, never label as Sương Mai")
    a = p.parse_args(argv)
    run = json.loads(a.run.read_text(encoding="utf-8-sig"))
    jobs = json.loads(a.jobs.read_text(encoding="utf-8-sig"))
    result = build_manifest(repository=a.repository, revision=a.revision, run=run, jobs=jobs["jobs"],
                            windows_dir=a.windows_dir, android_dir=a.android_dir, output=a.out,
                            require_artwork=not a.baseline_no_artwork)
    print(result["candidate"], result["status"], result["run_url"])


if __name__ == "__main__":
    main()
