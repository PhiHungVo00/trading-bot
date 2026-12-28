"""Fixed historical futures diagnostics. No strategy selection, orders or network."""
from __future__ import annotations

import json
from argparse import ArgumentParser
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import timedelta
from hashlib import sha256
from math import ceil, fsum, isclose, sqrt
from pathlib import Path
from random import Random
from statistics import mean

from .futures import run_futures
from .futures_cli import trend_target
from .futures_data import FuturesDataset, load_dataset
from .market_regime import Thresholds, _measure
from .models import finite_number
from .research import CANDIDATES, _direction
from .robustness import dataset_hash
from .strategy_stability import CONFIG, COST_MULTIPLIERS, FAST, LEVERAGE, MAX_BARS, MIN_CLOSED, MIN_EVALUATION, SLOW, WARMUP

VERSION = "winrate-diagnostics-v1"
BLOCKS = (3, 6)
REPETITIONS = 500
SEED = 42
REGIME = Thresholds()
REGIME_BARS = REGIME.baseline_bars + REGIME.recent_bars + 1


def protocol():
    """The full original stability roster, fixed before computing these diagnostics."""
    return {
        "version": VERSION, "fast": FAST, "slow": SLOW, "leverage": LEVERAGE,
        "cost_multipliers": COST_MULTIPLIERS, "config": asdict(CONFIG),
        "warmup_bars": WARMUP, "minimum_evaluation_bars": MIN_EVALUATION,
        "minimum_closed_trades": MIN_CLOSED, "block_trade_lengths": BLOCKS,
        "bootstrap_repetitions": REPETITIONS, "seed": SEED, "wilson_reference_level": .95,
        "entry_regime_profile": asdict(REGIME), "chronological_slices": 3,
        "reference": [8, 24, 1, 1], "cash_reference": True,
        "secondary_benchmarks": CANDIDATES[1:]+(("long-perpetual",0,1),),
        "benchmark_leverage": 1,
        "observation_lag_seconds": 0, "strictly_next_open": True, "terminal_settlement": True,
    }


def wilson_reference(wins: int, count: int):
    """IID-binomial score interval, only a reference under dependent trades."""
    if type(wins) is not int or type(count) is not int or not 0 <= wins <= count:
        raise ValueError("invalid win or sample count")
    if count < MIN_CLOSED:
        return None
    z = 1.959963984540054
    p = wins / count
    denom = 1 + z*z/count
    center = (p + z*z/(2*count))/denom
    width = z*sqrt(p*(1-p)/count + z*z/(4*count*count))/denom
    return [max(0., center-width), min(1., center+width)]


def _quantile(sorted_values, fraction):
    pos = fraction * (len(sorted_values)-1)
    lo = int(pos)
    hi = min(lo+1, len(sorted_values)-1)
    return sorted_values[lo] + (sorted_values[hi]-sorted_values[lo])*(pos-lo)


def _block_quantiles(values, length):
    """Resample consecutive net trade-PnL blocks, not individual fills."""
    rng = Random(SEED)
    n = len(values)
    scenarios = []
    for _ in range(REPETITIONS):
        drawn = []
        while len(drawn) < n:
            i = rng.randrange(n-length+1)
            drawn.extend(values[i:i+min(length,n-len(drawn))])
        scenarios.append(mean(drawn))
    ordered = sorted(scenarios)
    return {name: _quantile(ordered,p) for name,p in (("q025", .025), ("median", .5), ("q975", .975))}


def describe(pnls, *, with_blocks=False):
    """Count ties in denominator. Net PnL already includes all modeled costs."""
    values = [finite_number("closed trade PnL",v) for v in pnls]
    n = len(values)
    wins = [v for v in values if v > 0]
    losses = [v for v in values if v < 0]
    gain = mean(wins) if wins else None
    loss = -mean(losses) if losses else None
    ordered = sorted(values)
    streak, worst_streak = 0, 0
    for v in values:
        streak = streak+1 if v < 0 else 0
        worst_streak = max(streak,worst_streak)
    bands = None
    if with_blocks and n >= MIN_CLOSED:
        bands = {str(length): _block_quantiles(values,length) for length in BLOCKS}
    return {
        "closed_trades": n, "wins": len(wins), "losses": len(losses),
        "break_even": n-len(wins)-len(losses), "win_rate": len(wins)/n if n else None,
        "sample_status": "insufficient" if n < MIN_CLOSED else "descriptive_only",
        "wilson95_iid_reference": wilson_reference(len(wins),n),
        "net_pnl_quote": fsum(values), "expectancy_quote": mean(values) if n else None,
        "average_win_quote": gain, "average_loss_quote": loss,
        "break_even_win_fraction_non_ties": loss/(gain+loss) if gain and loss else None,
        "profit_factor": fsum(wins)/-fsum(losses) if losses else None,
        "worst_trade_quote": ordered[0] if n else None,
        "p05_trade_quote": _quantile(ordered,.05) if n else None,
        "mean_worst_decile_quote": mean(ordered[:ceil(n*.1)]) if n else None,
        "max_consecutive_losses": worst_streak,
        "moving_block_expectancy_scenario_quantiles": bands,
    }


def entry_regimes(dataset):
    """Describe price regime at each potential entry from strictly earlier bars."""
    values = []
    for i in range(len(dataset.trades)):
        history = dataset.trades[max(0,i-REGIME_BARS):i]
        if len(history) < REGIME_BARS or any(b.volume == 0 for b in history):
            values.append("insufficient_data")
        else:
            values.append(_measure(list(history), REGIME)[0])
    return dict(zip((b.timestamp for b in dataset.trades), values))


def summarize_run(dataset, result, regimes):
    """Attribute complete position PnL to its entry regime and exit time slice."""
    periods = dataset.trades[WARMUP:]
    timestamps = [b.timestamp for b in periods]
    by_bar = defaultdict(list)
    by_regime = defaultdict(list)
    pnl_by_close = defaultdict(list)
    all_pnls = []
    entry = None
    for fill in result.trades:
        by_bar[fill.timestamp].append(fill.action)
        if fill.action == "open" and entry is None:
            entry = fill
        elif fill.action == "close" and entry is not None and fill.direction == entry.direction:
            pnl = finite_number("net closed PnL", fill.net_pnl)
            by_regime[regimes[entry.timestamp]].append(pnl)
            pnl_by_close[fill.timestamp].append(pnl)
            all_pnls.append(pnl)
            entry = None
        else:
            raise ValueError("unmatched position open/close")
    if entry is not None or result.open_direction or result.closed_trades != len(all_pnls):
        raise ValueError("diagnostics require complete settled positions")
    if not isclose(fsum(all_pnls),result.final_equity-result.initial_cash,abs_tol=1e-7,rel_tol=1e-9):
        raise ValueError("closed PnL does not reconcile with net account")
    if any(t not in timestamps for t in by_bar):
        raise ValueError("fill outside evaluation window")
    # A bar is exposed if position carried into it OR opened in it, including
    # terminal and intrabar liquidation bars. No exact intrabar time claimed.
    active = False
    exposed = entries = 0
    for stamp in timestamps:
        actions = by_bar[stamp]
        exposed += active or "open" in actions
        entries += "open" in actions
        for action in actions:
            active = action == "open"
    curve = [p.equity for p in result.equity_curve[WARMUP:]]
    if len(curve) != len(timestamps):
        raise ValueError("equity and evaluation bars disagree")
    n = len(curve)
    cuts = (0, n//3, 2*n//3, n)
    slices = []
    for a,b in zip(cuts,cuts[1:]):
        base = curve[a-1] if a else result.initial_cash
        end = curve[b-1] if b>a else base
        pnls = [p for t in timestamps[a:b] for p in pnl_by_close[t]]
        slices.append({"bars": b-a, "first_bar_open": timestamps[a].isoformat() if b>a else None,
                       "last_bar_open": timestamps[b-1].isoformat() if b>a else None,
                       "marked_net_return": end/base-1 if b>a and base>0 else None,
                       "closed_position_diagnostics": describe(pnls)})
    return {
        **describe(all_pnls,with_blocks=True),
        "evaluation_bars": n, "no_entry_bar_fraction": (n-entries)/n,
        "flat_bar_fraction": (n-exposed)/n, "exposed_bars": exposed,
        "total_return": result.total_return, "final_equity": result.final_equity,
        "max_drawdown": result.max_drawdown, "liquidations": result.liquidations,
        "halt_reason": result.halt_reason, "fees_paid": result.fees_paid,
        "funding_net": result.funding_net,
        "entry_regimes": {key: describe(pnls) for key,pnls in sorted(by_regime.items())},
        "chronological_slices": slices,
    }


def screen(base, stress):
    """Fail-closed historical risk screen, never a live or selection gate."""
    reasons = []
    for label,row in (("base",base),("double_cost",stress)):
        if row["closed_trades"] < MIN_CLOSED or row["evaluation_bars"] < MIN_EVALUATION:
            reasons.append(label+"_insufficient_sample")
        if row["total_return"] <= 0 or (row["expectancy_quote"] is None or row["expectancy_quote"] <= 0):
            reasons.append(label+"_nonpositive_net")
        if row["liquidations"]:
            reasons.append(label+"_liquidation")
        if row["halt_reason"]:
            reasons.append(label+"_risk_halt")
        bands = row["moving_block_expectancy_scenario_quantiles"]
        if bands is not None and any(b["q025"] <= 0 for b in bands.values()):
            reasons.append(label+"_adverse_block_mean")
    reasons.append("previously_inspected_history_no_selection")
    return {"status": "blocked", "reasons": reasons, "selection_allowed": False,
            "independent_validation": False, "exchange_orders": False}


def study(dataset: FuturesDataset):
    """Re-evaluate precisely the #31 cases, no ranking or adaptive tuning."""
    if not isinstance(dataset,FuturesDataset):
        raise ValueError("validated futures dataset required")
    if not WARMUP < len(dataset.trades) <= MAX_BARS:
        raise ValueError("need 31–5000 aligned historical bars")
    regimes = entry_regimes(dataset)
    start = dataset.trades[WARMUP].timestamp

    def replay(strategy,cfg):
        result = run_futures(dataset.trades,strategy,cfg,marks=dataset.marks,
                             funding=dataset.funding,trade_start=start,settle_at_end=True,
                             observation_lag=timedelta(0),observation_start=start)
        return summarize_run(dataset,result,regimes)

    cases = []
    screens = []
    for f in FAST:
        for s in SLOW:
            for lev in LEVERAGE:
                pair = []
                for cost in COST_MULTIPLIERS:
                    cfg = replace(CONFIG,leverage=lev,fee_bps=CONFIG.fee_bps*cost,
                                  slippage_bps=CONFIG.slippage_bps*cost)
                    row = {"fast":f,"slow":s,"leverage":lev,"cost_multiplier":cost,
                           **replay(trend_target(f,s),cfg)}
                    pair.append(row)
                    cases.append(row)
                screens.append({"fast":f,"slow":s,"leverage":lev,**screen(*pair)})
    benchmarks = []
    for name,lag,direction in protocol()["secondary_benchmarks"]:
        # Prespecified existing directional/reversal rules plus hold-long.
        strategy = (lambda history: _direction(history,lag,direction)) if lag else (lambda _history: 1)
        values = []
        for cost in COST_MULTIPLIERS:
            cfg = replace(CONFIG,fee_bps=CONFIG.fee_bps*cost,slippage_bps=CONFIG.slippage_bps*cost)
            values.append(replay(strategy,cfg))
        benchmarks.append({"name":name,"base":values[0],"double_cost":values[1],
                           "screen":screen(*values)})
    return {
        "mode":"historical_paper_diagnostics_only", "money":"simulated",
        "exchange_orders":False, "selection_allowed":False, "independent_validation":False,
        "protocol":protocol(), "declared_venue":dataset.venue, "symbol":dataset.symbol,
        "interval":dataset.interval, "first_bar_open":dataset.trades[0].timestamp.isoformat(),
        "last_bar_open":dataset.trades[-1].timestamp.isoformat(),
        "evaluation_first_bar_open":start.isoformat(), "dataset_sha256":dataset_hash(dataset),
        "cash_reference":replay(lambda _history: 0,CONFIG), "cases":cases,
        "secondary_benchmarks":benchmarks,
        "reference":next(r for r in cases if (r["fast"],r["slow"],r["leverage"],r["cost_multiplier"])==(8,24,1,1)),
        "paired_cost_screens":screens,
        "limitations":[
            "Already inspected historical data and overlapping parameter cases; no winner selection or independent holdout.",
            "Wilson uses an independent Bernoulli model not established here; reference only, no strategy confidence claim.",
            "Moving-block trade PnL quantiles are conditional scenario summaries, not confidence intervals or loss probabilities.",
            "Trade order within blocks retained; dependence beyond a block, variable holding durations, sizing, future regimes and halts not recreated.",
            "Entry regime uses closed price history only, not actual spread/depth evidence. No entitlement to enter a trade.",
            "All costs and liquidation use current simulator; double fees/slippage rerun unchanged strategy, funding unchanged.",
            "Slices use close-based equity and exit-based PnL attribution, not independent trials or re-funded accounts.",
            "No-entry counts bar-level opens; flat counts no intra-bar open or carry. No exact intrabar duration.",
        ],
    }


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,required=True)
    args = parser.parse_args(argv)
    try:
        result = study(load_dataset(args.dataset))
        result["input_file_sha256"] = sha256(args.dataset.read_bytes()).hexdigest()
    except (OSError,ValueError,TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
