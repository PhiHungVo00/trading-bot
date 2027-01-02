"""Command-line interface. Trading operations in this program are local simulations."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def _strategy_args(p):
    p.add_argument("--strategy", choices=("buy-and-hold", "sma", "rsi"), default="sma")
    for key in ("fast", "slow", "period"):
        p.add_argument("--" + key, type=int)
    for key in ("oversold", "overbought"):
        p.add_argument("--" + key, type=float)
    p.add_argument("--initial-cash", type=float, default=10000)
    p.add_argument("--fee-bps", type=float, default=10, help="fee in basis points per fill")
    p.add_argument("--slippage-bps", type=float, default=5, help="adverse price adjustment, basis points")
    p.add_argument("--allocation", type=float, default=0.25, help="maximum entry allocation as a fraction")


def _json_arg(p):
    p.add_argument("--json", action="store_true", help="print the full machine-readable result")


def _db_arg(p, default="run/paper.sqlite"):
    p.add_argument("--db", type=Path, default=Path(default), help="ledger path; use one file per experiment")


def _market_args(p):
    p.add_argument("--symbol", default="BTCUSDT")
    p.add_argument("--interval", default="1h")
    p.add_argument("--limit", type=int, default=100)


def parser():
    p = argparse.ArgumentParser(prog="tradebot", description="Spot & futures research simulator. No real orders or deposits.")
    cmd = p.add_subparsers(dest="cmd", required=True)
    for name, desc in (
        ("demo", "offline backtest with synthetic candles"),
        ("backtest", "backtest chronological OHLCV data"),
        ("paper", "simulate fills in a persistent SQLite ledger"),
        ("watch", "poll public candles and update the paper ledger; Ctrl+C to stop"),
        ("dashboard", "serve a read-only dashboard on loopback"),
    ):
        q = cmd.add_parser(name, help=desc)
        _strategy_args(q)
        if name not in ("demo", "watch"):
            q.add_argument("--csv", type=Path, help="input candles; defaults to the offline demo")
        if name != "dashboard":
            _json_arg(q)
        if name in ("paper", "watch"):
            _db_arg(q, "run/watch.sqlite" if name == "watch" else "run/paper.sqlite")
            q.add_argument("--max-drawdown", type=float, help="fractional paper halt threshold, e.g. 0.1")
        if name == "paper":
            q.add_argument("--interval-seconds", type=int, help="CSV cadence, required for a one-bar CSV")
            q.add_argument("--symbol", help="ledger market label (required for custom CSV)")
        if name == "watch":
            _market_args(q)
            q.add_argument("--every", type=float, default=60, help="seconds between polls (minimum 5)")
            q.add_argument("--cycles", type=int, default=0, help="0 = until interrupted, otherwise number of polls")
        if name == "dashboard":
            q.add_argument("--port", type=int, default=8765)
            q.add_argument("--futures-db", type=Path, help="view an existing paper futures ledger, read-only")
    q = cmd.add_parser("fetch", help="download public market candles to a new CSV (no account)")
    _market_args(q)
    q.add_argument("--out", type=Path, required=True)
    for name, desc in (("status", "read a local ledger"), ("halt", "pause simulated fills"), ("resume", "resume simulated fills")):
        q = cmd.add_parser(name, help=desc)
        _db_arg(q)
        _json_arg(q)
    q = cmd.add_parser("research-catalog", help="read archived paper research or the prospective gate")
    q.add_argument("--report", metavar="ID", help="show all archived data for a catalog report ID")
    from .experiment_runner import register as register_experiment
    register_experiment(cmd)
    from .futures_cli import register
    register(cmd)
    return p


def _report(result, emit_json):
    if emit_json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, default=str))
        return
    print("PAPER SIMULATION · no real orders")
    for key, value in result.items():
        if value is None or isinstance(value, (dict, list, tuple)):
            continue
        if isinstance(value, float):
            if key in {"total_return", "max_drawdown", "win_rate", "oos_win_rate", "long_benchmark_return", "double_cost_return"}:
                value = f"{value:.2%}"
            else:
                value = format(value, ",.6f").rstrip("0").rstrip(".")
        print(f"{key:22} {value}")


def _reject_legacy_forward_ledger(path):
    # Inspect only the existing ledger's metadata before a watch fetch. A
    # forward v1 account has no trustworthy receipt times to migrate; do not
    # read its fills, reset the file, or fetch data that cannot be recorded.
    if not path.is_file():
        return
    from .paper import _APP_ID
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)) as db:
        db.execute("BEGIN")
        if (db.execute("PRAGMA application_id").fetchone()[0] != _APP_ID or
                db.execute("PRAGMA user_version").fetchone()[0] != 1):
            return
        row = db.execute("SELECT config FROM paper_account WHERE id=1").fetchone()
        if row is None:
            raise ValueError("missing local paper ledger configuration")
        config = json.loads(row[0])
        if not isinstance(config, dict):
            raise ValueError("invalid local paper ledger configuration")
        if config.get("forward_only") is True:
            raise ValueError("legacy forward ledger has no receipt timestamps; preserve it and use a new paper database")


def _execute(a):
    if a.cmd == "research-catalog":
        from .research_catalog import read_research_catalog
        return _report(read_research_catalog(a.report), True)
    if a.cmd == "experiment":
        from .experiment_runner import execute
        return execute(a, _report)
    if a.cmd == "dashboard" and a.futures_db is not None:
        from .futures_dashboard import serve_futures_dashboard
        if a.csv is not None:
            raise ValueError("--futures-db cannot be combined with --csv")
        if not 1 <= a.port <= 65535:
            raise ValueError("invalid port")
        serve_futures_dashboard(a.futures_db, host="127.0.0.1", port=a.port)
        return
    if a.cmd == "futures":
        if a.futures_mode in ("watch", "status", "halt", "resume"):
            from .futures_watch_cli import execute
            execute(a, _report)
        else:
            from .futures_cli import execute
            _report(execute(a), a.json)
        return
    from .data import INTERVALS, fetch_candles, load_csv, load_demo, save_csv
    if a.cmd == "fetch":
        if a.out.exists():
            raise ValueError(f"output already exists: {a.out}; choose a new file")
        candles = fetch_candles(a.symbol, a.interval, a.limit)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        save_csv(candles, a.out)
        print(f"Saved {len(candles)} candles to {a.out}")
        return

    if a.cmd in ("status", "halt", "resume"):
        from .paper import paper_status, set_kill_switch
        if not a.db.is_file():
            raise ValueError("ledger does not exist; start with 'tradebot paper'")
        res = paper_status(a.db) if a.cmd == "status" else set_kill_switch(a.db, a.cmd == "halt")
        _report(res, a.json)
        return

    from .strategy import make_strategy
    opts = {k: getattr(a, k) for k in ("fast", "slow", "period", "oversold", "overbought") if getattr(a, k) is not None}
    strategy = make_strategy(a.strategy, **opts)
    config = dict(initial_cash=a.initial_cash, fee_bps=a.fee_bps, slippage_bps=a.slippage_bps, allocation=a.allocation)
    if a.cmd in ("paper", "watch"):
        from .paper import run_paper
        normalized = asdict(strategy)
        a.db.parent.mkdir(parents=True, exist_ok=True)
        if a.cmd == "paper" and a.csv and not a.symbol:
            raise ValueError("pass --symbol for an external CSV to label the ledger")
        symbol = (a.symbol or "DEMO").strip().upper()
        if a.cmd == "watch" and (not math.isfinite(a.every) or a.every < 5 or a.cycles < 0):
            raise ValueError("--every must be >= 5 seconds and --cycles must be >= 0")
        if a.cmd == "watch" and a.interval not in INTERVALS:
            raise ValueError("unsupported interval; use " + ", ".join(INTERVALS))
        iteration = 0
        while True:
            if a.cmd == "watch":
                _reject_legacy_forward_ledger(a.db)
            candles = (fetch_candles(symbol, a.interval, a.limit) if a.cmd == "watch"
                       else (load_csv(a.csv, interval_seconds=a.interval_seconds) if a.csv else load_demo()))
            as_of = datetime.now(timezone.utc)  # first completed observation arrived
            identity = {"name": a.strategy, "params": normalized, "feed": ("public:" + a.interval if a.cmd == "watch" else ("csv" if a.csv else "demo"))}
            strategy_id = json.dumps(identity, sort_keys=True, separators=(",", ":"))
            # Cold watch starts with history for indicators, not retrospective fills.
            timing = dict(interval_seconds=INTERVALS[a.interval], warmup=True, as_of=as_of) if a.cmd == "watch" else {}
            if a.cmd == "paper":
                cadence = a.interval_seconds if a.csv else 3600
                if a.interval_seconds is not None and not a.csv:
                    raise ValueError("--interval-seconds applies to a custom CSV")
                if cadence is None:
                    if len(candles) < 2:
                        raise ValueError("pass --interval-seconds for a one-bar CSV")
                    seconds = (candles[1].timestamp - candles[0].timestamp).total_seconds()
                    if not seconds.is_integer():
                        raise ValueError("paper ledger requires whole-second cadence")
                    cadence = int(seconds)
                timing["interval_seconds"] = cadence
            result = run_paper(candles, strategy, a.db, symbol=symbol, strategy_id=strategy_id,
                               max_drawdown=a.max_drawdown, **config, **timing)
            result = {**result, "data_source": "public_closed_candles" if a.cmd == "watch" else ("user_csv" if a.csv else "synthetic_demo")}
            _report(result, a.json)
            sys.stdout.flush()
            iteration += 1
            if a.cmd != "watch" or (a.cycles and iteration >= a.cycles):
                return
            time.sleep(a.every)

    from .backtest import BacktestConfig, run_backtest
    candles = load_csv(a.csv) if getattr(a, "csv", None) else load_demo()
    result = run_backtest(candles, strategy, BacktestConfig(**config)).to_dict()
    result.update(mode="backtest", data_source="user_csv" if getattr(a, "csv", None) else "synthetic_demo")
    if a.cmd == "dashboard":
        from .dashboard import serve_dashboard
        if not 1 <= a.port <= 65535:
            raise ValueError("invalid port")
        print(f"Read-only paper dashboard: http://127.0.0.1:{a.port}/ (Ctrl+C to stop)", flush=True)
        serve_dashboard(result=result, host="127.0.0.1", port=a.port)
    else:
        _report(result, a.json)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        _execute(args)
    except KeyboardInterrupt:
        return 130
    except (ValueError, TypeError, OSError, RuntimeError, sqlite3.Error) as exc:
        print(f"tradebot: {exc}", file=sys.stderr)
        return 2
    return 0
