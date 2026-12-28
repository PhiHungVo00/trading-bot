"""Paper-only perpetual futures command group. No account or order endpoints here."""
from __future__ import annotations

from datetime import datetime
from math import fsum
from pathlib import Path


def _model_options(p, *, default_strategy="trend"):
    p.add_argument("--strategy", choices=("trend", "always-long", "always-short", "cash"), default=default_strategy)
    p.add_argument("--fast", type=int, default=8, help="fast average for trend (closed bars)")
    p.add_argument("--slow", type=int, default=24, help="slow average for trend (closed bars)")
    p.add_argument("--initial-cash", type=float, default=10_000, help="simulated quote currency units, not VND")
    p.add_argument("--leverage", type=float, default=2)
    p.add_argument("--allocation", type=float, default=.10, help="fractional allocation, e.g. 0.1")
    p.add_argument("--fee-bps", type=float, default=5, help="one-way fee, basis points")
    p.add_argument("--slippage-bps", type=float, default=5, help="adverse adjustment per fill, basis points")
    p.add_argument("--maintenance-margin", type=float, default=.005, help="simplified maintenance margin fraction")
    p.add_argument("--max-drawdown", type=float, default=.20, help="halt fraction; not a guaranteed loss cap")


def register(commands):
    group = commands.add_parser("futures", help="paper-only linear perpetuals; research, never live orders")
    modes = group.add_subparsers(dest="futures_mode", required=True)
    for mode, desc in [("demo", "offline synthetic perpetual example"), ("backtest", "replay a saved perpetual dataset")]:
        p = modes.add_parser(mode, help=desc)
        if mode == "backtest":
            p.add_argument("--dataset", type=Path, required=True)
        _model_options(p)
        p.add_argument("--json", action="store_true")
    p = modes.add_parser("fetch", help="download public trade, mark and funding data for one perpetual")
    p.add_argument("--symbol", default="BTCUSDT")
    p.add_argument("--interval", default="1h")
    p.add_argument("--limit", type=int, default=240)
    p.add_argument("--start", help="first fully closed candle at a timezone-aware ISO8601 timestamp")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--json", action="store_true")
    p = modes.add_parser("research", help="chronological out-of-sample comparison; no real orders")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--dataset", type=Path)
    group.add_argument("--synthetic", action="store_true", help="exercise the pipeline, not evidence of returns")
    p.add_argument("--train-bars", type=int, required=True)
    p.add_argument("--test-bars", type=int, required=True)
    p.add_argument("--json", action="store_true", help="include all per-fold details; recommended")
    from .futures_watch_cli import register as register_watch
    register_watch(modes, _model_options)
    return modes


def trend_target(fast: int, slow: int):
    """Return *target* direction, not a spot buy/sell event. No future bars."""
    if not (isinstance(fast, int) and isinstance(slow, int) and 0 < fast < slow <= 10000):
        raise ValueError("trend needs 0 < fast < slow <= 10000")

    def choose(history):
        if len(history) < slow:
            return 0
        window = [c.close for c in history[-slow:]]
        # Compare disjoint averages: sign is that of SMA(fast) - SMA(slow).
        scale = max(window)
        latest = fsum(v / scale for v in window[-fast:]) / fast
        earlier = fsum(v / scale for v in window[:-fast]) / (slow - fast)
        return int(latest > earlier) - int(latest < earlier)

    return choose


def synthetic_inputs():
    from .data import load_demo
    from .futures import FundingEvent
    bars = list(load_demo())
    # At the bar open, before decisions. Rates are invented, NOT market data.
    events = [FundingEvent(c.timestamp, .0001 if i % 16 == 0 else -.0001, c.open)
              for i, c in enumerate(bars) if i > 0 and i % 8 == 0]
    return bars, bars, events


def _read_dataset(path):
    from .futures_data import load_dataset
    ds = load_dataset(path)
    # The schema validates values; it cannot authenticate the source of a file.
    ctx = dict(data_source="user_supplied_dataset", declared_venue=ds.venue,
               symbol=ds.symbol, interval=ds.interval, money="simulated")
    return ds.trades, ds.marks, ds.funding, ctx


def _fetch(a):
    from .futures_data import fetch_futures, save_dataset
    if a.out.exists():
        raise ValueError(f"output already exists: {a.out}; choose a new file")
    start = datetime.fromisoformat(a.start) if a.start is not None else None
    if start is not None and start.utcoffset() is None:
        raise ValueError("--start must include UTC or an explicit offset")
    ds = fetch_futures(a.symbol, a.interval, a.limit, start=start)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    save_dataset(ds, a.out)
    return dict(mode="futures_public_fetch", venue=ds.venue, symbol=ds.symbol, interval=ds.interval,
                bars=len(ds.trades), funding_events=len(ds.funding), output=str(a.out))


def execute(a):
    from .futures import run_futures
    if a.futures_mode == "fetch":
        return _fetch(a)
    if a.futures_mode == "demo" or (a.futures_mode == "research" and a.synthetic):
        bars, marks, events = synthetic_inputs()
        context = dict(data_source="synthetic_demo", symbol="DEMO", money="simulated", venue="none")
    elif a.futures_mode in ("backtest", "research"):
        bars, marks, events, context = _read_dataset(a.dataset)
    else:
        raise ValueError("unknown futures mode")
    if a.futures_mode == "research":
        from .research import walk_forward
        research = walk_forward(bars, train_bars=a.train_bars, test_bars=a.test_bars,
                                marks=marks, funding=events)
        return {**research, **context, "mode": "futures_walk_forward", "bars": len(bars),
                "total_return": research["oos"]["total_return"],
                "max_drawdown": research["oos"]["max_drawdown"],
                "oos_closed_trades": research["oos"]["closed_trades"],
                "oos_win_rate": research["oos"]["win_rate"],
                "long_benchmark_return": research["benchmarks"]["long_perpetual"]["total_return"],
                "double_cost_return": research["stress_double_cost"]["total_return"]}
    target, cfg, _ = model(a)
    result = run_futures(bars, target, cfg, funding=events, marks=marks)
    return {**result.to_dict(), **context, "mode": "futures_backtest", "strategy": a.strategy,
            "bars": len(bars), "funding_event_count": len(events)}


def model(a):
    """Shared explicit simulator configuration and versioned target rules."""
    import json
    from .futures import FuturesConfig
    cfg = FuturesConfig(initial_cash=a.initial_cash, leverage=a.leverage, allocation=a.allocation,
                        fee_bps=a.fee_bps, slippage_bps=a.slippage_bps,
                        maintenance_margin=a.maintenance_margin, max_drawdown=a.max_drawdown)
    direction = {"always-long": 1, "always-short": -1, "cash": 0}.get(a.strategy)
    target = trend_target(a.fast, a.slow) if direction is None else lambda _: direction
    # Do not bind irrelevant trend parameters for the fixed cash/long/short controls.
    identity = {"strategy": a.strategy, "version": 1}
    if a.strategy == "trend":
        identity.update(fast=a.fast, slow=a.slow)
    return target, cfg, json.dumps(identity, sort_keys=True, separators=(",", ":"))
