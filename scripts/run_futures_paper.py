#!/usr/bin/env python3
"""Foreground convenience runner with local append-only simulation logs.

Run from repository root. Does not install a service, request keys or place orders.
Use `python -m tradebot futures status` in another terminal to inspect the ledger.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--interval", default="1m")
    ap.add_argument("--strategy", choices=("cash", "trend", "always-long", "always-short"), default="cash")
    ap.add_argument("--limit", type=int, default=1440, help="closed-bar overlap; choose larger if recovering a gap")
    ap.add_argument("--every", type=float, default=30)
    ap.add_argument("--cycles", type=int, default=0, help="0 = stay in foreground until interrupted")
    ap.add_argument("--db", type=Path, default=Path("run/futures-watch.sqlite"))
    ap.add_argument("--log", type=Path, default=Path("run/futures-watch.ndjson"))
    a = ap.parse_args(argv)
    errors = a.log.with_name(a.log.name + ".errors.log")
    if len({p.resolve() for p in (a.db, a.log, errors)}) != 3:
        ap.error("ledger and both log paths must be distinct")
    if a.db.suffix not in (".db", ".sqlite", ".sqlite3") or a.log.suffix != ".ndjson":
        ap.error("choose a .db/.sqlite/.sqlite3 ledger and .ndjson log")
    a.log.parent.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent.parent
    cmd = [sys.executable, "-u", "-m", "tradebot", "futures", "watch", "--json",
           "--symbol", a.symbol, "--interval", a.interval, "--strategy", a.strategy,
           "--limit", str(a.limit), "--every", str(a.every), "--cycles", str(a.cycles),
           "--db", str(a.db.resolve())]
    print(f"PAPER ONLY. Ledger: {a.db.resolve()}\nJSON lines: {a.log.resolve()}\nErrors: {errors.resolve()}\nCtrl+C to stop.", flush=True)
    try:
        with a.log.open("a", encoding="utf-8") as events, errors.open("a", encoding="utf-8") as stderr:
            # No shell expansion; child sees only the fixed simulator command.
            result = subprocess.run(cmd, cwd=root, stdout=events, stderr=stderr, check=False)
            return result.returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
