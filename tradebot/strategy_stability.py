"""Frozen parameter/leverage sensitivity matrix; offline and descriptive only."""
from __future__ import annotations

import json
from argparse import ArgumentParser
from dataclasses import asdict, replace
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from statistics import median

from .backtest import _History
from .futures import FuturesConfig, run_futures
from .futures_cli import trend_target
from .futures_data import FuturesDataset, load_dataset
from .robustness import dataset_hash

VERSION = "tradebot.futures-stability-v1"
FAST = (6, 8, 10)
SLOW = (18, 24, 30)
LEVERAGE = (1, 2, 3, 5, 10)
COST_MULTIPLIERS = (1, 2)
WARMUP = 30
MIN_EVALUATION = 90    # descriptive adequacy only; not power analysis
MIN_CLOSED = 30
MAX_BARS = 5000
CONFIG = FuturesConfig(leverage=1, max_drawdown=.10)


def _digest(payload):
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def protocol():
    return {"version": VERSION, "fast": FAST, "slow": SLOW, "leverage": LEVERAGE,
            "cost_multipliers": COST_MULTIPLIERS, "base_config": asdict(CONFIG),
            "warmup_bars": WARMUP, "min_evaluation_bars": MIN_EVALUATION,
            "min_closed_trades": MIN_CLOSED, "max_dataset_bars": MAX_BARS,
            "execution": "observed-lag-strict-next-open", "observation_lag_seconds": 0,
            "terminal_settlement": True, "allocation_basis": "fraction of cash reserved for margin plus entry fee",
            "subperiod_count": 3, "primary_descriptive_reference": {
                "fast": 8, "slow": 24, "leverage": 1, "cost_multiplier": 1}}


def _target_digest(bars, fast, slow):
    history = []
    targets = []
    choose = trend_target(fast, slow)
    for bar in bars:
        history.append(bar)
        targets.append(choose(_History(history)))
    # This is the unconstrained causal signal stream, independent of fills.
    return _digest(targets)


def _periods(equity, initial):
    # Three adjacent partitions of the one continuous account, not independent
    # trials. Empty portions in tiny samples remain explicitly null.
    n = len(equity)
    cuts = (0, n // 3, 2 * n // 3, n)
    rows = []
    for a, b in zip(cuts, cuts[1:]):
        if a == b:
            rows.append({"bars": 0, "net_return": None, "drawdown": None})
            continue
        start = equity[a-1] if a else initial
        peak, dd = start, 0.
        for v in equity[a:b]:
            peak = max(peak, v)
            if peak > 0:
                dd = max(dd, (peak-v)/peak)
        rows.append({"bars": b-a,
                     "net_return": equity[b-1]/start-1 if start > 0 else None,
                     "drawdown": dd if start > 0 else None})
    return rows


def _case(ds, fast, slow, leverage, multiplier, targets_hash):
    start = ds.trades[WARMUP].timestamp
    cfg = replace(CONFIG, leverage=leverage, fee_bps=CONFIG.fee_bps*multiplier,
                  slippage_bps=CONFIG.slippage_bps*multiplier)
    run = run_futures(ds.trades, trend_target(fast, slow), cfg, marks=ds.marks,
                      funding=ds.funding, trade_start=start, settle_at_end=True,
                      observation_lag=timedelta(0), observation_start=start)
    evaluated = [p.equity for p in run.equity_curve[WARMUP:]]
    net_pnls = [t.net_pnl for t in run.trades if t.action == "close"]
    wins = sum(v > 0 for v in net_pnls)
    losses = sum(v < 0 for v in net_pnls)
    increases = sum(b > a for a, b in zip([cfg.initial_cash, *evaluated[:-1]], evaluated))
    decreases = sum(b < a for a, b in zip([cfg.initial_cash, *evaluated[:-1]], evaluated))
    reasons = []
    if len(evaluated) < MIN_EVALUATION:
        reasons.append("too_few_evaluation_bars")
    if run.closed_trades < MIN_CLOSED:
        reasons.append("too_few_closed_trades")
    return {
        "fast": fast, "slow": slow, "leverage": leverage, "cost_multiplier": multiplier,
        "causal_target_sha256": targets_hash, "fee_bps": cfg.fee_bps,
        "slippage_bps": cfg.slippage_bps, "initial_cash": cfg.initial_cash,
        "initial_entry_notional_fraction_of_cash": cfg.allocation / (1/leverage + cfg.fee_bps/10_000),
        "evaluation_bars": len(evaluated), "final_equity": run.final_equity,
        "total_return": run.total_return, "max_drawdown": run.max_drawdown,
        "fees_paid": run.fees_paid, "funding_net": run.funding_net,
        "funding_events_applied": run.funding_events, "liquidations": run.liquidations,
        "halt_reason": run.halt_reason, "closed_trades": run.closed_trades,
        "wins": wins, "losses": losses, "break_even": len(net_pnls)-wins-losses,
        "win_rate": run.win_rate, "increasing_equity_bars": increases,
        "decreasing_equity_bars": decreases,
        "unchanged_equity_bars": len(evaluated)-increases-decreases,
        "consecutive_subperiods": _periods(evaluated, cfg.initial_cash),
        # Screening threshold is not a test of significance or profitability.
        "sample_status": "insufficient_samples" if reasons else "descriptive_sample_only",
        "insufficient_reasons": reasons,
    }


def _summarize(rows):
    results = [r["total_return"] for r in rows]
    return {"cases": len(rows), "positive_return_cases": sum(v > 0 for v in results),
            "negative_return_cases": sum(v < 0 for v in results),
            "zero_return_cases": sum(v == 0 for v in results),
            "minimum_return": min(results), "median_return": median(results),
            "maximum_return": max(results), "worst_drawdown": max(r["max_drawdown"] for r in rows),
            "liquidation_cases": sum(r["liquidations"] > 0 for r in rows),
            "halted_cases": sum(r["halt_reason"] is not None for r in rows),
            "insufficient_sample_cases": sum(bool(r["insufficient_reasons"]) for r in rows)}


def study(ds: FuturesDataset) -> dict:
    """All predeclared scenarios, ordered by parameters; no data-dependent choices."""
    if not isinstance(ds, FuturesDataset):
        raise ValueError("validated FuturesDataset required")
    if not WARMUP < len(ds.trades) <= MAX_BARS:
        raise ValueError("need 31–5000 complete trade and mark candles")
    predefined = protocol()
    cases = []
    for fast in FAST:
        for slow in SLOW:
            target_digest = _target_digest(ds.trades, fast, slow)
            for leverage in LEVERAGE:
                for cost in COST_MULTIPLIERS:
                    cases.append(_case(ds, fast, slow, leverage, cost, target_digest))
    by_group = [{"leverage": lev, "cost_multiplier": cost,
                 **_summarize([r for r in cases if r["leverage"] == lev and r["cost_multiplier"] == cost])}
                for lev in LEVERAGE for cost in COST_MULTIPLIERS]
    baseline = predefined["primary_descriptive_reference"]
    reference = next(r for r in cases if all(r[k] == v for k, v in baseline.items()))
    return {
        "mode": "paper-leverage-parameter-sensitivity", "money": "simulated",
        "exchange_orders": False, "protocol": predefined, "protocol_sha256": _digest(predefined),
        "market": {"symbol": ds.symbol, "declared_venue": ds.venue, "interval": ds.interval,
                   "first_bar_open": ds.trades[0].timestamp.isoformat(),
                   "last_bar_open": ds.trades[-1].timestamp.isoformat(),
                   "evaluation_first_bar_open": ds.trades[WARMUP].timestamp.isoformat(),
                   "bars": len(ds.trades), "funding_events_supplied": len(ds.funding),
                   "dataset_sha256": dataset_hash(ds)},
        "inference": {"status": "descriptive_only", "selection_allowed": False,
                      "independent_validation": False, "total_predeclared_cases": len(cases),
                      "sensitivity_cases_excluding_reference": len(cases)-1,
                      "cases_with_insufficient_samples": sum(bool(r["insufficient_reasons"]) for r in cases),
                      "p_values": None, "confidence_intervals": None},
        "reference": reference, "summary": _summarize(cases),
        "parameter_neighborhoods_by_leverage_and_cost": by_group, "cases": cases,
        "limitations": [
            "Historical sensitivity, not independent holdout validation. No winner is selected.",
            "Cases share historical prices and correlated signals; overlapping datasets are not independent studies.",
            "No p-values or confidence intervals: assumptions for valid joint inference are not established.",
            "A fixed margin budget fraction does not fix notional; higher leverage magnifies exposure.",
            "Fill timing, fees, funding and liquidation use the simplified simulator, not actual exchange execution.",
            "Sample counts screen sparse descriptions only. No historical result guarantees profits or loss limits.",
        ],
    }


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = study(load_dataset(args.dataset))
        result["input_file_sha256"] = sha256(args.dataset.read_bytes()).hexdigest()
    except (ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
