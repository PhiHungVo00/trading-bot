"""Read-only support report for the paired Paper Lab host."""
from __future__ import annotations

import argparse
from contextlib import closing
import errno
from http.client import HTTPConnection, HTTPException
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
import json
from pathlib import Path
import re
import sqlite3
from stat import S_ISREG
import sys
import time

from .market_news_ui import read_news
from .paper_control import DEFAULT_PORT, default_root


HELP = "check local Paper Lab installation and support status"
PWA_ASSETS = {
    "/manifest.webmanifest": "paper.webmanifest",
    "/sw.js": "paper-worker.js",
    "/icon192.png": "paper192.png",
    "/icon512.png": "paper512.png",
}


def release_version():
    try:
        value = version("paper-spot-tradebot")
    except PackageNotFoundError:
        return "unknown"
    # Accept the release number used by this distribution, never arbitrary metadata.
    return value if re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", value) else "unknown"


def packaged_pwa():
    resources = files("tradebot").joinpath("resources")
    assets = {}
    try:
        for route, name in PWA_ASSETS.items():
            assets[route] = resources.joinpath(name).read_bytes()
        manifest = json.loads(assets["/manifest.webmanifest"])
        if manifest["display"] != "standalone" or manifest["start_url"] != "/":
            return "invalid", "unknown", {}
        value = manifest.get("version")
        revision = "unversioned" if value is None else "unknown"
        if type(value) is str and re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", value):
            revision = value
    except FileNotFoundError:
        return "missing", "unknown", {}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return "invalid", "unknown", {}
    return "present", revision, assets


def loopback_service(port, assets):
    # Direct HTTP on IPv4 loopback. No proxy, redirects, private endpoints,
    # cookies, authorization, or response values in the report.
    with closing(HTTPConnection("127.0.0.1", port, timeout=0.5)) as connection:
        try:
            connection.connect()
        except OSError as exc:
            refused = (errno.ECONNREFUSED, getattr(errno, "WSAECONNREFUSED", errno.ECONNREFUSED))
            return "not listening" if exc.errno in refused else "unknown"
        if not assets:
            return "listening (Paper Lab unverified)"
        try:
            for route, expected in assets.items():
                connection.request("GET", route)
                with connection.getresponse() as response:
                    if response.status != 200 or response.read(len(expected) + 1) != expected:
                        return "listening (Paper Lab unverified)"
        except (HTTPException, OSError):
            return "listening (Paper Lab unverified)"
    return "listening (Paper Lab assets verified)"


def sqlite_integrity(path):
    try:
        if not S_ISREG(path.stat().st_mode):
            return "unavailable"
        with path.open("rb") as stream:
            header = stream.read(20)
        if len(header) < 20 or header[:16] != b"SQLite format 3\0":
            return "corrupt"
        # Read-only WAL connections can initialize shared-memory sidecars.
        # Leave WAL files to the running app, even when a sidecar already exists.
        if 2 in header[18:20]:
            return "unverified (WAL mode)"
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.25)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            deadline = time.monotonic() + 2
            db.set_progress_handler(lambda: time.monotonic() > deadline, 1000)
            result = db.execute("PRAGMA quick_check(1)").fetchone()
    except FileNotFoundError:
        return "missing"
    except sqlite3.Error as exc:
        code = getattr(exc, "sqlite_errorcode", 0) & 0xff
        return {
            sqlite3.SQLITE_BUSY: "locked",
            sqlite3.SQLITE_LOCKED: "locked",
            sqlite3.SQLITE_CORRUPT: "corrupt",
            sqlite3.SQLITE_NOTADB: "corrupt",
            sqlite3.SQLITE_INTERRUPT: "unverified (time limit)",
            sqlite3.SQLITE_READONLY: "unverified (recovery required)",
        }.get(code, "unavailable")
    except OSError:
        return "unavailable"
    # SQLite can include record details in error rows. Return a fixed label.
    return "ok" if result == ("ok",) else "corrupt"


def local_news(root, feed, stale_after):
    if feed is None:
        folder = root / "news"
        try:
            (folder / "incomplete-poll.json").stat()
        except FileNotFoundError:
            pass
        except OSError:
            return {"state": "unavailable", "generated_at": None}
        else:
            return {"state": "incomplete poll", "generated_at": None}
        feed = folder / "feed.json"
    try:
        if not S_ISREG(feed.stat().st_mode):
            return {"state": "unavailable", "generated_at": None}
    except FileNotFoundError:
        return {"state": "offline", "generated_at": None}
    except OSError:
        return {"state": "unavailable", "generated_at": None}
    snapshot = read_news(feed, stale_after=stale_after)
    return {"state": snapshot["state"], "generated_at": snapshot["generated_at"]}


def report(root, port, feed, stale_after, portable):
    pwa, revision, assets = packaged_pwa()
    return {
        "mode": "paper simulation only",
        "installation": "Windows portable" if portable else "local Python",
        "package_version": release_version(),
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "loopback_port": port,
        "local_service": loopback_service(port, assets),
        "control_sqlite": sqlite_integrity(root / "control.sqlite"),
        "pwa_assets": pwa,
        "manifest_version": revision,
        "browser_installability": "unverified (check in browser)",
        "news_snapshot": local_news(root, feed, stale_after),
        "external_network": "unknown (unchecked)",
    }


class SupportParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse errors often echo raw command-line input.
        self.exit(2, "Invalid diagnostics options. Run with --help for usage.\n")


def main(argv=None, *, prog="python -m tradebot.diagnostics"):
    parser = SupportParser(prog=prog, description=HELP)
    parser.add_argument("--root", type=Path, help="same local data directory as the app")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="same loopback port as the app")
    parser.add_argument("--news-file", type=Path, help="same custom local snapshot as the app, if supplied")
    parser.add_argument("--news-stale-after", type=int, default=600, metavar="SECONDS",
                        help="same freshness threshold as the app")
    parser.add_argument("--json", action="store_true", help="print a machine-readable report")
    args = parser.parse_args(argv)
    if not (1 <= args.port <= 65535 and 60 <= args.news_stale_after <= 86400):
        parser.error("option out of range")
    try:
        root = default_root() if args.root is None else args.root
        selected_paths = (root,) if args.news_file is None else (root, args.news_file)
        if any(path.anchor.startswith("\\\\") for path in selected_paths):
            parser.error("Windows network paths are unsupported")
        portable = sys.platform == "win32" and Path(sys.executable).parent.name == "runtime"
        data = report(root, args.port, args.news_file, args.news_stale_after, portable)
    except (OSError, RuntimeError, ValueError):
        print("Diagnostics unavailable. Check that you selected a readable local directory.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    for key, value in data.items():
        if key == "news_snapshot":
            value = value["state"] + (f" ({value['generated_at']})" if value["generated_at"] else "")
        print(f"{key.replace('_', ' ').capitalize():24} {value}")
    print()
    if portable:
        print("Extract the full ZIP and run Start-Paper-Lab.cmd from the extracted folder.")
    else:
        print("Use Python 3.11+ and run python -m tradebot.paper_control --open to start the controller.")
    print("If you use a custom data directory or port, pass the same options to diagnostics.")
    print("If the controller is reachable, check the install option in Edge or Chrome.")
    print("For Android pairing, see the USB or private HTTPS instructions in the app guide.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
