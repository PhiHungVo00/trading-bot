"""Local, credential-free controller for independent forward-only futures paper ledgers.

Control commands persist intent; a separate owner-run foreground worker consumes it.
No network listener, shell commands, order endpoints, or arbitrary provider URLs.
"""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import json
import math
from pathlib import Path
import sqlite3
import sys
import time
from types import SimpleNamespace

from .futures_cli import model
from .futures_data import _step, _symbol
from .futures_feed import ClosedBarFeed
from .futures_paper import LedgerInputError, run_futures_paper

SCHEMA = "tradebot.paper-supervisor.v1"
DEFAULTS = dict(markets=["BTCUSDT", "ETHUSDT"], interval="5m", strategy="cash", lookback=120,
                poll_seconds=30, fast=8, slow=24, initial_cash=10000, leverage=1, allocation=.1,
                fee_bps=5, slippage_bps=5, maintenance_margin=.005, max_drawdown=.1, event_limit=200)
_GOOD = {"warming", "updated", "unchanged"}
_WAIT = {"stale", "backoff", "error"}
_BLOCK = {"blocked", "revision", "gap"}


def validate_config(source: dict) -> dict:
    if not isinstance(source, dict) or set(source) - DEFAULTS.keys():
        raise ValueError("configuration must be an object containing only supported settings")
    c = {**DEFAULTS, **source}
    if not isinstance(c["markets"], list) or not 1 <= len(c["markets"]) <= 8:
        raise ValueError("markets must contain 1–8 USDT perpetual symbols")
    c["markets"] = [_symbol(s) for s in c["markets"]]
    if len(set(c["markets"])) != len(c["markets"]):
        raise ValueError("duplicate market")
    _step(c["interval"])
    if c["strategy"] not in ("cash", "trend", "always-long", "always-short"):
        raise ValueError("unsupported paper strategy")
    for name, low, high in (("event_limit", 10, 2000), ("lookback", 2, 500),
                            ("poll_seconds", 5, 3600), ("fast", 1, 499), ("slow", 2, 500)):
        if type(c[name]) is not int or not low <= c[name] <= high:
            raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    if c["fast"] >= c["slow"] or (c["strategy"] == "trend" and c["slow"] > c["lookback"]):
        raise ValueError("fast must be below slow; trend needs lookback >= slow")
    model(SimpleNamespace(**c))  # validate all financial/risk inputs before any network I/O
    return c


@contextmanager
def _db(root, *, create=False, readonly=False):
    path = (Path(root) / "control.sqlite").resolve()
    mode = "rwc" if create else ("ro" if readonly else "rw")
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        with db:
            yield db


def _event(db, name, value, limit):
    db.execute("INSERT INTO events(ts,symbol,state) VALUES(?,?,?)", (time.time(), name, value))
    db.execute("DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - ?", (limit,))


def initialize(root: Path, config: dict) -> dict:
    """Create a new paused session; repeated init never replaces or resets state."""
    c = validate_config(config)
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _db(root, create=True) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS session(id INTEGER PRIMARY KEY,config TEXT NOT NULL,"
                   "enabled INTEGER NOT NULL,generation INTEGER NOT NULL,worker TEXT NOT NULL,heartbeat REAL)")
        if db.execute("SELECT 1 FROM session").fetchone():
            raise ValueError("session already initialized; use a new root to change the experiment")
        # Refuse to adopt ledgers left behind by a different session.
        if any((root / f"{s}.sqlite").exists() for s in c["markets"]):
            raise ValueError("existing market ledger: choose an empty session root")
        db.execute("CREATE TABLE markets(symbol TEXT PRIMARY KEY,state TEXT,blocked INTEGER,updated REAL)")
        db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY,ts REAL,symbol TEXT,state TEXT)")
        db.execute("INSERT INTO session VALUES(1,?,0,0,'offline',NULL)", (json.dumps(c),))
        db.executemany("INSERT INTO markets VALUES(?,'waiting',0,NULL)", ((s,) for s in c["markets"]))
        _event(db, None, "initialized", c["event_limit"])
    return status(root)


def configure(root: Path, config: dict) -> dict:
    """Replace validated settings only before first activation; preserve the event log."""
    c = validate_config(config)
    with _db(root) as db:
        db.execute("BEGIN IMMEDIATE")
        s = db.execute("SELECT enabled,generation,config FROM session WHERE id=1").fetchone()
        if s["enabled"] or s["generation"] != 0:
            raise ValueError("session already activated; create a new root to change settings")
        old = json.loads(s["config"])
        if any((Path(root) / (name + ".sqlite")).exists() for name in set(old["markets"] + c["markets"])):
            raise ValueError("existing market ledger: use a different session root")
        if c != old:
            db.execute("UPDATE session SET config=? WHERE id=1", (json.dumps(c),))
            db.execute("DELETE FROM markets")
            db.executemany("INSERT INTO markets VALUES(?,'waiting',0,NULL)", ((n,) for n in c["markets"]))
            _event(db, None, "configured", c["event_limit"])
    return status(root)


def set_enabled(root: Path, enabled: bool) -> dict:
    """Atomically start/pause observation; no orders, flattening, or process spawning."""
    if type(enabled) is not bool:
        raise ValueError("enabled must be a boolean")
    with _db(root) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM session WHERE id=1").fetchone()
        if bool(row["enabled"]) != enabled:
            db.execute("UPDATE session SET enabled=?,generation=generation+1 WHERE id=1", (enabled,))
            _event(db, None, "start_requested" if enabled else "stop_requested",
                   json.loads(row["config"])["event_limit"])
    return status(root)


def status(root: Path) -> dict:
    """Bounded local view. Never creates an absent DB or guesses that a worker is alive."""
    with _db(root, readonly=True) as db:
        db.execute("BEGIN")
        s = db.execute("SELECT * FROM session WHERE id=1").fetchone()
        c = json.loads(s["config"])
        worker = s["worker"]
        if worker != "offline" and (s["heartbeat"] is None or time.time() - s["heartbeat"] > 90):
            worker = "stale"
        markets = [{**dict(r), "blocked": bool(r["blocked"]), "ledger": r["symbol"] + ".sqlite"}
                   for r in db.execute("SELECT * FROM markets ORDER BY symbol")]
        events = [dict(r) for r in db.execute("SELECT id,ts,symbol,state FROM events ORDER BY id DESC LIMIT ?",
                                             (c["event_limit"],))]
        return dict(schema=SCHEMA, money="simulated", exchange_orders=False, enabled=bool(s["enabled"]),
                    generation=s["generation"], configurable=(s["generation"] == 0 and not s["enabled"]),
                    worker=worker, heartbeat=s["heartbeat"], config=c,
                    markets=markets, events=events)


@contextmanager
def _ownership(root):
    """An independent SQLite writer lock releases on process death on Windows and POSIX."""
    with closing(sqlite3.connect(Path(root) / "worker-lock.sqlite", timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("worker lock unavailable; another worker may already be active") from exc
        yield


def _heartbeat(root, state):
    with _db(root) as db:
        db.execute("UPDATE session SET heartbeat=?,worker=? WHERE id=1", (time.time(), state))


def _record(db, c, name, state, terminal):
    db.execute("UPDATE markets SET state=?,blocked=?,updated=? WHERE symbol=?",
               (state, terminal, time.time(), name))
    _event(db, name, state, c["event_limit"])


def _cycle(root, runtime, due):
    with _db(root) as db:
        s = db.execute("SELECT enabled,generation,config FROM session WHERE id=1").fetchone()
        names = [r[0] for r in db.execute("SELECT symbol FROM markets WHERE blocked=0 ORDER BY symbol")]
    _heartbeat(root, "polling" if s["enabled"] else "idle")
    if not s["enabled"]:
        return
    c = json.loads(s["config"])
    if not runtime:
        c = validate_config(c)
        runtime["model"] = model(SimpleNamespace(**c))
        runtime["feeds"] = {n: ClosedBarFeed(n, c["interval"], lookback=c["lookback"]) for n in c["markets"]}
    for name in names:
        if time.monotonic() < due.get(name, 0):
            continue
        with _db(root, readonly=True) as db:
            if db.execute("SELECT generation FROM session WHERE id=1").fetchone()[0] != s["generation"]:
                return
        _heartbeat(root, "polling")
        retry = 0
        try:
            p = runtime["feeds"][name].poll()
            state = p.status
            retry = p.retry_in
            if not math.isfinite(retry) or not 0 <= retry <= 3600 or state not in _GOOD | _WAIT | _BLOCK:
                raise ValueError("invalid public-feed state")
        except (ValueError, RuntimeError, OSError):
            state, retry = "worker_error", 0  # never log upstream exceptions/bodies
        with _db(root) as db:
            # Serialize the epoch check and ledger commit with local pause/restart.
            # A stop that returns success can never be followed by a prior epoch's write.
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT generation FROM session WHERE id=1").fetchone()
            if row[0] != s["generation"]:
                return
            if state in _GOOD:
                try:
                    if p.dataset is None:
                        raise ValueError("missing data")
                    target, risk, identity = runtime["model"]
                    result = run_futures_paper(p.dataset, target, Path(root) / (name + ".sqlite"),
                                               config=risk, strategy_id=identity, as_of=p.observed_at,
                                               require_overlap=True)
                    if result["risk_halted"]:
                        # The ledger enforces its own risk halt. Continue observing
                        # funding/marks; never resume trading on behalf of the user.
                        state = "risk_halted"
                except LedgerInputError as exc:
                    state = exc.status if exc.status in _BLOCK else "ledger_rejected"
                except (ValueError, sqlite3.Error, OSError):
                    state = "ledger_rejected"
            _record(db, c, name, state, state in _BLOCK | {"worker_error", "ledger_rejected"})
        due[name] = time.monotonic() + max(c["poll_seconds"], retry)


def serve(root: Path, *, cycles: int = 0) -> dict:
    """Run on the ledger host; cycles bounds scheduler sweeps, not fills or network polls."""
    if type(cycles) is not int or cycles < 0:
        raise ValueError("cycles must be a nonnegative integer")
    status(root)  # reject missing / incompatible control DB before creating a lock file
    with _ownership(root):
        runtime, due = {}, {}
        n = 0
        try:
            while not cycles or n < cycles:
                _cycle(root, runtime, due)
                n += 1
                if not cycles or n < cycles:
                    time.sleep(1)
        finally:
            _heartbeat(root, "offline")
    return status(root)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True, help="trusted local directory, not network storage")
    cmd = p.add_subparsers(dest="command", required=True)
    cmd.add_parser("init").add_argument("--config", type=Path, help="JSON object; defaults to two cash markets")
    cmd.add_parser("configure").add_argument("--config", type=Path, required=True)
    for name in ("start", "stop", "status"):
        cmd.add_parser(name)
    cmd.add_parser("run").add_argument("--cycles", type=int, default=0)
    args = p.parse_args(argv)
    try:
        if args.command in ("init","configure"):
            c = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
            result = (initialize if args.command == "init" else configure)(args.root, c)
        elif args.command == "run":
            result = serve(args.root, cycles=args.cycles)
        elif args.command == "status":
            result = status(args.root)
        else:
            result = set_enabled(args.root, args.command == "start")
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, sort_keys=True))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        print("paper supervisor:", exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
