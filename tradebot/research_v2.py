"""Frozen two-market research protocol. Paper only; no order or private API."""
from __future__ import annotations

from argparse import ArgumentParser
from bisect import bisect_left
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from math import fsum, log, sqrt
from pathlib import Path
from statistics import mean, pstdev
import json

from .futures import FuturesConfig, run_futures
from .futures_data import FuturesDataset, load_dataset
from .research import _train_score, walk_forward

SYMBOLS = ("BTCUSDT", "ETHUSDT")
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
SPLIT = datetime(2026, 7, 1, tzinfo=timezone.utc)
END = datetime(2026, 12, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)
WARMUP = 60
# Fixed and committed before obtaining the 2026 observations.
ROSTER = ("cash", "momentum-60", "volatility-gated-momentum-60",
          "channel-55-20", "range-reversal-20", "funding-gated-momentum-60")
CONFIG = FuturesConfig(leverage=1, allocation=.10, fee_bps=5,
                       slippage_bps=5, max_drawdown=.20)
DAILY_VOL_CUTOFF = .70 / sqrt(365)
DAILY_FUNDING_LIMIT = .0005


def _sign(a, b):
    return int(a > b) - int(a < b)


def _momentum(history):
    return _sign(history[-1].close, history[-61].close) if len(history) >= 61 else 0


def _channel(history):
    """Replay signal state from closed bars, not the simulated fills.

    Break above/below prior 55-bar price channel; return to neutral on a
    contra-directional crossing of the prior 20-bar channel. A full opposite
    breakout can reverse. No intrabar stop/limit execution is assumed.
    """
    state = 0
    for i in range(55, len(history)):
        px = history[i].close
        long_window = history[i-55:i]
        short_window = long_window[-20:]
        if px > max(c.high for c in long_window):
            state = 1
        elif px < min(c.low for c in long_window):
            state = -1
        elif state == 1 and px < min(c.low for c in short_window):
            state = 0
        elif state == -1 and px > max(c.high for c in short_window):
            state = 0
    return state


def _range_reversal(history):
    """Counter-trend target: enter only beyond 2 population SD; exit at mean."""
    state = 0
    for i in range(20, len(history)):
        window = [c.close for c in history[i-20:i]]
        # Scale to prevent overflow with extreme (but valid) input prices.
        scale = max(window)
        normalized = [p / scale for p in window]
        center = mean(normalized)
        sd = pstdev(normalized)
        px = history[i].close / scale
        if sd == 0:
            state = 0
        elif px > center + 2 * sd:
            state = -1
        elif px < center - 2 * sd:
            state = 1
        elif (state == 1 and px >= center) or (state == -1 and px <= center):
            state = 0
    return state


def candidate(name, events=()):
    """Closed-day strategy factory; constant allocation, never scale after loss.

    Funding gate uses only settlements in [close-24h, close); a settlement
    exactly at the next bar open is not known to the previous close.
    This is not a market-neutral hedge or funding arbitrage.
    """
    if name not in (*ROSTER, "long-perpetual"):
        raise ValueError("unknown research candidate")
    events = tuple(events)
    timestamps = [e.timestamp for e in events]
    if any(a >= b for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError("funding events must be strictly increasing")

    def choose(history):
        if name == "cash":
            return 0
        if name == "long-perpetual":
            return 1
        if name == "channel-55-20":
            return _channel(history)
        if name == "range-reversal-20":
            return _range_reversal(history)
        side = _momentum(history)
        if not side or name == "momentum-60":
            return side
        if name == "volatility-gated-momentum-60":
            logs = [log(c.close) for c in history[-21:]]
            rms = sqrt(fsum((b-a)**2 for a,b in zip(logs,logs[1:])) / 20)
            return side if rms <= DAILY_VOL_CUTOFF else 0
        close = history[-1].timestamp + DAY
        lo, hi = bisect_left(timestamps, close-DAY), bisect_left(timestamps, close)
        if hi == lo:  # unavailable recent funding; no invented forecast
            return 0
        paid_rate = side * fsum(e.rate for e in events[lo:hi])
        return side if paid_rate <= DAILY_FUNDING_LIMIT else 0

    return choose


def _check(ds):
    if (not isinstance(ds, FuturesDataset) or ds.symbol not in SYMBOLS or
            ds.interval != "1d" or ds.trades[0].timestamp != START or
            ds.trades[-1].timestamp + DAY != END):
        raise ValueError("must use complete UTC daily BTCUSDT and ETHUSDT Jan 1–Nov 30, 2026 datasets")


def _evaluate(ds, name, start, end, cfg):
    bars = tuple(c for c in ds.trades if c.timestamp < end)
    marks = ds.marks[:len(bars)]
    events = tuple(e for e in ds.funding if e.timestamp < end)
    strategy = candidate(name, events)
    return run_futures(bars, strategy, cfg, marks=marks, funding=events,
                       trade_start=start, settle_at_end=True)


def _metrics(run, start):
    curve = [p.equity for p in run.equity_curve if p.timestamp >= start]
    # Marks include the warm-up period. Its account is entirely cash.
    return {
        "total_return": run.total_return, "final_equity": run.final_equity,
        "max_drawdown": run.max_drawdown, "closed_trades": run.closed_trades,
        "win_rate": run.win_rate, "liquidations": run.liquidations,
        "fees_paid": run.fees_paid, "funding_net": run.funding_net,
        "funding_events_applied": run.funding_events,
        "heldout_loss_days": sum(cur < prev for prev, cur in zip(
            [run.initial_cash, *curve[:-1]], curve)),
        "halt_reason": run.halt_reason,
    }


def select_on_exploration(datasets):
    """Choose one rule across both symbols by worst-market training score."""
    exploration_start = START + WARMUP * DAY
    scores = {}
    for ds in datasets:
        rows = {}
        for name in ROSTER:
            run = _evaluate(ds, name, exploration_start, SPLIT, CONFIG)
            rows[name] = {
                "score": _train_score(CONFIG.initial_cash, [p.equity for p in
                    run.equity_curve if p.timestamp >= exploration_start]),
                **_metrics(run, exploration_start)
            }
        scores[ds.symbol] = rows
    worst_market_scores = {name: min(scores[sym][name]["score"] for sym in SYMBOLS)
                          for name in ROSTER}
    # Cash is first and wins ties. No way to pick by held-out score.
    choice = max(ROSTER, key=lambda name: worst_market_scores[name])
    return scores, worst_market_scores, choice


def study(datasets):
    """Single predeclared cross-market selection and holdout; all trials public."""
    datasets = tuple(datasets)
    for ds in datasets:
        _check(ds)
    if len(datasets) != len(SYMBOLS) or {ds.symbol for ds in datasets} != set(SYMBOLS):
        raise ValueError("need one dataset for each predeclared symbol")
    datasets = sorted(datasets, key=lambda ds: SYMBOLS.index(ds.symbol))
    explorations, selection_scores, chosen = select_on_exploration(datasets)
    holdout = {}
    stress_cfg = replace(CONFIG, fee_bps=CONFIG.fee_bps*2,
                          slippage_bps=CONFIG.slippage_bps*2)
    for ds in datasets:
        fixed = {}
        for name in (*ROSTER, "long-perpetual"):
            fixed[name] = {
                **_metrics(_evaluate(ds, name, SPLIT, END, CONFIG), SPLIT),
                "double_cost": _metrics(_evaluate(ds, name, SPLIT, END, stress_cfg), SPLIT)
            }
        # Existing chronological rolling comparator, fixed prior to data fetch.
        adaptive = walk_forward(ds.trades, marks=ds.marks, funding=ds.funding,
                                train_bars=(SPLIT-START).days, test_bars=60, config=CONFIG)
        holdout[ds.symbol] = {
            "declared_venue": ds.venue, "bars": len(ds.trades),
            "funding_events_in_dataset": len(ds.funding),
            "primary_frozen_rule": fixed[chosen],
            "all_secondary_rules": fixed,
            "v1_adaptive_comparator": adaptive["oos"],
            "v1_adaptive_double_cost": adaptive["stress_double_cost"]
        }
    return {
        "protocol": "2026-frozen-cross-market-v2",
        "money": "simulated quote-currency units; not real funds",
        "start_inclusive": START.isoformat(), "end_exclusive": END.isoformat(),
        "exploration_start_inclusive": (START+WARMUP*DAY).isoformat(),
        "holdout_start_inclusive": SPLIT.isoformat(),
        "holdout_bars": (END-SPLIT).days, "risk_config": asdict(CONFIG),
        "candidate_roster": ROSTER,
        "volatility_gate_daily_rms_limit": DAILY_VOL_CUTOFF,
        "funding_gate_daily_paid_rate_limit": DAILY_FUNDING_LIMIT,
        "exploration_scores": explorations, "worst_market_scores": selection_scores,
        "frozen_primary_rule": chosen, "holdout": holdout,
        "limitations": [
            "The 2026 period was unseen by this code before committing the protocol, but is historical, not a prospective live test.",
            "Fixed binary volatility gate, NOT continuous volatility-targeted position sizing; no leverage escalation.",
            "A previously settled daily funding burden is a filter, not next funding prediction; no spot hedge.",
            "All secondary rule results are descriptive, not another opportunity to select the best performer.",
            "A historical win rate from few trades does not guarantee future performance.",
        ],
    }


def main(argv=None):
    p = ArgumentParser(description=__doc__)
    p.add_argument("--btc", type=Path, required=True)
    p.add_argument("--eth", type=Path, required=True)
    args = p.parse_args(argv)
    datasets = [load_dataset(args.btc), load_dataset(args.eth)]
    if [ds.symbol for ds in datasets] != list(SYMBOLS):
        p.error("BTC and ETH datasets must match their arguments")
    report = study(datasets)
    report["input_file_sha256"] = {ds.symbol: sha256(file.read_bytes()).hexdigest()
        for ds, file in zip(datasets, (args.btc, args.eth))}
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
