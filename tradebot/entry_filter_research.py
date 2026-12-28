"""Frozen offline causal entry-filter study; never submits or authorizes orders."""
from __future__ import annotations

import json
from argparse import ArgumentParser
from dataclasses import asdict, dataclass, replace
from datetime import timedelta
from hashlib import sha256
from itertools import pairwise
from math import fsum, log, sqrt
from pathlib import Path
from random import Random

from .futures import FuturesConfig, run_futures
from .futures_cli import trend_target
from .futures_data import FuturesDataset, load_dataset
from .robustness import dataset_hash

VERSION = "tradebot.entry-filter-v1"
WARMUP = 30
MIN_BARS = 90
MIN_CLOSED = 30
MAX_BARS = 5000
MOMENTUM_BARS = 8
BOOTSTRAP_SEED = 20261228
BOOTSTRAP_DRAWS = 1000
BOOTSTRAP_BLOCK = 5
COST_MULTIPLIERS = (1, 2)
BASE = FuturesConfig(leverage=1, max_drawdown=.10)
REFERENCE = "trend8-24"


@dataclass(frozen=True)
class Candidate:
    identifier: str
    z: float
    cost_buffer: int


CANDIDATES = (
    Candidate("momentum-z05-cost1", .5, 1),
    Candidate("momentum-z05-cost2", .5, 2),
    Candidate("momentum-z10-cost1", 1., 1),
    Candidate("momentum-z10-cost2", 1., 2),
)


def protocol():
    return {
        "version": VERSION, "reference": REFERENCE, "fast": 8, "slow": 24,
        "momentum_bars": MOMENTUM_BARS, "warmup_bars": WARMUP,
        "minimum_bars": MIN_BARS, "minimum_closed": MIN_CLOSED,
        "max_dataset_bars": MAX_BARS, "base_config": asdict(BASE),
        "cost_multipliers": list(COST_MULTIPLIERS),
        "candidates": [asdict(c) for c in CANDIDATES],
        "execution": "observed-lag-strict-next-open", "lag_seconds": 0,
        "terminal_settlement": True,
        "admission": "first qualifying observation per SMA-sign epoch",
        "bootstrap": {"seed": BOOTSTRAP_SEED, "draws": BOOTSTRAP_DRAWS,
                      "block_closed_trades": BOOTSTRAP_BLOCK, "nominal_level": .95},
        "screen": [
            "incumbent and candidate >=90 evaluated bars and >=30 closed trades",
            "positive, strictly improved total return and per-close net expectancy",
            "no larger drawdown than incumbent, no liquidation or halt",
            "strictly improved win rate",
        ],
        "ranking": "minimum (return - drawdown) across all cells descending, then "
                   "minimum improvement in per-close net expectancy descending, then ID",
        "development_winner_selection": False,
    }


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


class _Admission:
    """Stateful *target* admission (not position state) for one continuous replay."""

    def __init__(self, candidate, cfg):
        self._candidate = candidate
        self._trend = trend_target(8, 24)
        self._friction = candidate.cost_buffer * 2 * (cfg.fee_bps + cfg.slippage_bps) / 10_000
        self._epoch = self._target = 0
        self.observations = self.blocked = self.admissions = 0

    def signal(self, history):
        self.observations += 1
        direction = self._trend(history)
        if direction != self._epoch:
            self._epoch = direction
            self._target = 0
        if direction == 0 or self._target:
            return self._target
        # log(price) differences avoid overflow from computing price ratios.
        closes = [log(c.close) for c in history[-(MOMENTUM_BARS + 1):]]
        changes = [b-a for a, b in pairwise(closes)]
        signed_momentum = direction * fsum(changes)
        volatility = sqrt(fsum(x*x for x in changes))
        if (volatility > 0 and signed_momentum > 0
                and signed_momentum >= self._candidate.z * volatility
                and signed_momentum >= self._friction):
            self._target = direction
            self.admissions += 1
        else:
            self.blocked += 1
        return self._target


def _percentile(values, fraction):
    data = sorted(values)
    i = fraction * (len(data) - 1)
    lo = int(i)
    hi = min(lo + 1, len(data) - 1)
    return data[lo] + (i-lo) * (data[hi]-data[lo])


def _interval(values):
    # Circular moving blocks of chronological *closed trade* net PnLs.
    # Neither iid assumptions nor a calibrated post-selection CI are claimed.
    n = len(values)
    if n < MIN_CLOSED:
        return None
    rng = Random(BOOTSTRAP_SEED)
    win_rates, means = [], []
    for _ in range(BOOTSTRAP_DRAWS):
        samples = []
        while len(samples) < n:
            start = rng.randrange(n)
            samples.extend(values[(start+j) % n] for j in range(BOOTSTRAP_BLOCK))
        samples = samples[:n]
        win_rates.append(sum(v > 0 for v in samples) / n)
        means.append(fsum(samples) / n)
    return {
        "method": "descriptive circular moving-block percentile, not post-selection inference",
        "nominal95_win_rate": [_percentile(win_rates, p) for p in (.025, .975)],
        "nominal95_mean_net_pnl": [_percentile(means, p) for p in (.025, .975)],
    }


def _slippage(fills, cfg):
    # The engine applies adverse price adjustment to opens/non-liquidated
    # closes. Invert that adjustment to recover the model's unadjusted price.
    # Liquidation records may be triggering marks, not executions.
    rate = cfg.slippage_bps / 10_000
    total = []
    for fill in fills:
        if fill.reason == "liquidation":
            continue
        sign = fill.direction if fill.action == "open" else -fill.direction
        raw = fill.price / (1 + sign * rate)
        total.append(fill.quantity * abs(fill.price - raw))
    return fsum(total)


def _case(ds, candidate, multiplier):
    cfg = replace(BASE, fee_bps=BASE.fee_bps * multiplier,
                  slippage_bps=BASE.slippage_bps * multiplier)
    start = ds.trades[WARMUP].timestamp
    admission = None if candidate is None else _Admission(candidate, cfg)
    target = trend_target(8, 24) if admission is None else admission.signal
    result = run_futures(
        ds.trades, target, cfg, marks=ds.marks, funding=ds.funding,
        trade_start=start, settle_at_end=True, observation_lag=timedelta(0),
        observation_start=start,
    )
    values = [fill.net_pnl for fill in result.trades if fill.action == "close"]
    wins = sum(v > 0 for v in values)
    losses = sum(v < 0 for v in values)
    return {
        "candidate": REFERENCE if candidate is None else candidate.identifier,
        "cost_multiplier": multiplier,
        "fee_bps": cfg.fee_bps, "slippage_bps": cfg.slippage_bps,
        "initial_cash": cfg.initial_cash, "final_equity": result.final_equity,
        "total_return": result.total_return, "max_drawdown": result.max_drawdown,
        "fees_paid": result.fees_paid, "funding_net": result.funding_net,
        "funding_events_applied": result.funding_events,
        "modeled_slippage_non_liquidation_fills": _slippage(result.trades, cfg),
        "liquidations": result.liquidations, "halt_reason": result.halt_reason,
        "entries": sum(fill.action == "open" for fill in result.trades),
        "terminal_closed": sum(fill.reason == "terminal" for fill in result.trades),
        "closed_trades": result.closed_trades, "wins": wins, "losses": losses,
        "break_even": len(values) - wins - losses, "win_rate": result.win_rate,
        "mean_net_pnl": fsum(values)/len(values) if values else None,
        "evaluation_bars": len(ds.trades) - WARMUP,
        "admission": None if admission is None else {
            "observations": admission.observations,
            "blocked_observations": admission.blocked,
            "admitted_epochs": admission.admissions,
        },
        "descriptive_bootstrap": _interval(values),
        "sample_status": ("descriptive_sample_only" if
                          len(ds.trades)-WARMUP >= MIN_BARS and len(values) >= MIN_CLOSED
                          else "insufficient_samples"),
    }


def _check(row, reference):
    reasons = []
    if (row["sample_status"] != "descriptive_sample_only"
            or reference["sample_status"] != "descriptive_sample_only"):
        reasons.append("sample_floor")
    if row["total_return"] <= max(0, reference["total_return"]):
        reasons.append("net_return")
    expectancy, base = row["mean_net_pnl"], reference["mean_net_pnl"]
    if expectancy is None or base is None or expectancy <= max(0, base):
        reasons.append("net_expectancy")
    if row["max_drawdown"] > reference["max_drawdown"]:
        reasons.append("drawdown")
    if row["liquidations"] or row["halt_reason"]:
        reasons.append("liquidation_or_halt")
    rate, base_rate = row["win_rate"], reference["win_rate"]
    if rate is None or base_rate is None or rate <= base_rate:
        reasons.append("win_rate")
    return reasons


def study(ds):
    if not isinstance(ds, FuturesDataset):
        raise TypeError("validated FuturesDataset required")
    if not WARMUP < len(ds.trades) <= MAX_BARS:
        raise ValueError("need 31–5000 complete trade and mark candles")
    rows = []
    for cost in COST_MULTIPLIERS:
        ref = _case(ds, None, cost)
        rows.append(ref)
        for candidate in CANDIDATES:
            row = _case(ds, candidate, cost)
            row["screen_failures"] = _check(row, ref)
            rows.append(row)
    return {
        "mode": "paper_only", "declared_venue": ds.venue,
        "data_status": "synthetic" if ds.venue == "synthetic" else "user_supplied_unverified",
        "research_role": "development_descriptive_only",
        "symbol": ds.symbol, "interval": ds.interval,
        "dataset_sha256": dataset_hash(ds),
        "first_bar_open": ds.trades[0].timestamp.isoformat(),
        "last_bar_open": ds.trades[-1].timestamp.isoformat(),
        "evaluation_first_bar_open": ds.trades[WARMUP].timestamp.isoformat(),
        "bars": len(ds.trades), "funding_events_supplied": len(ds.funding),
        "cases": rows,
    }


def report(datasets):
    if not datasets:
        raise ValueError("at least one validated dataset required")
    studies = [study(ds) for ds in datasets]
    if len({s["dataset_sha256"] for s in studies}) != len(studies):
        raise ValueError("duplicate dataset")
    screens = []
    for c in CANDIDATES:
        cells = [(s["dataset_sha256"], r) for s in studies for r in s["cases"]
                 if r["candidate"] == c.identifier]
        failures = [{"dataset_sha256": digest, "cost_multiplier": r["cost_multiplier"],
                     "reasons": r["screen_failures"]} for digest, r in cells
                    if r["screen_failures"]]
        screens.append({
            "candidate": c.identifier,
            "all_development_cells_pass": not failures, "failing_cells": failures,
            "worst_return_minus_drawdown": min(r["total_return"] - r["max_drawdown"]
                                             for _, r in cells),
        })
    frozen = protocol()
    return {"mode": "paper_entry_filter_study", "money": "simulated",
            "exchange_orders": False, "execution_authorized": False,
            "winner": None, "selection_allowed": False, "independent_validation": False,
            "protocol": frozen, "protocol_sha256": _digest(frozen),
            "studies": studies, "screens": screens,
            "limitations": [
                "All inputs are development/descriptive; provenance is not authenticated.",
                "Supplied datasets may overlap; no independent holdout or combined inference.",
                "Multiple correlated comparisons and prior inspection create selection bias.",
                "Nominal bootstrap ranges are descriptive; block dependence assumptions unverified.",
                "Zero closed trades has undefined win rate; sparse samples do not qualify.",
                "Slippage is modeled and excludes unpriced liquidation events; not venue fills.",
                "No candidate selection, promotion, real orders or guaranteed performance.",
            ]}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, action="append", required=True,
                        help="validated local futures JSON; repeat for each dataset")
    args = parser.parse_args(argv)
    try:
        result = report([load_dataset(p) for p in args.dataset])
    except (ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
