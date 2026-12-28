"""Independent, paper-only falsification tools; never submit orders."""
from __future__ import annotations

from argparse import ArgumentParser
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from hashlib import sha256
from math import expm1, isfinite, log
from pathlib import Path
from random import Random
import json

from .backtest import _History
from .data import INTERVALS
from .futures import FuturesConfig, run_futures
from .futures_data import FuturesDataset, load_dataset
from .models import Candle, finite_number

VERSION = "robustness-v1"
Factory = Callable[[FuturesDataset], Callable]
QUANTILES = (.05, .25, .50, .75, .95)


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")
    return sha256(data).hexdigest()


def dataset_hash(dataset: FuturesDataset) -> str:
    """Hash canonical typed input, including timestamps, mark/funding and venue.

    This is a reproducibility identifier, not authentication of the provider.
    """
    def bars(rows):
        return [[c.timestamp.isoformat(), c.open, c.high, c.low, c.close, c.volume]
                for c in rows]
    return _digest(dict(symbol=dataset.symbol, venue=dataset.venue,
                        interval=dataset.interval, trades=bars(dataset.trades),
                        marks=bars(dataset.marks),
                        funding=[[e.timestamp.isoformat(), e.rate, e.mark_price]
                                 for e in dataset.funding]))


def _slice(ds, first, stop):
    a = ds.trades[first].timestamp
    b = ds.trades[stop-1].timestamp + timedelta(seconds=INTERVALS[ds.interval])
    return replace(ds, trades=ds.trades[first:stop], marks=ds.marks[first:stop],
                   funding=tuple(e for e in ds.funding if a <= e.timestamp < b))


def _mutation(ds, cutoff):
    """Alter only observations at/after the first not-yet-known bar open.

    Provider timestamps, interval, and metadata stay fixed. OHLC within each
    row stays valid. Mutation is deliberately not a plausible market sample.
    """
    start = ds.trades[cutoff].timestamp

    def bars(rows):
        out = list(rows[:cutoff])
        for i, bar in enumerate(rows[cutoff:]):
            factor = 1.75 if i % 2 == 0 else .55
            out.append(Candle(bar.timestamp, bar.open*factor, bar.high*factor,
                              bar.low*factor, bar.close*factor, bar.volume*factor))
        return tuple(out)

    return replace(ds, trades=bars(ds.trades), marks=bars(ds.marks),
                   funding=tuple(e if e.timestamp < start else replace(
                       e, rate=(-e.rate if e.rate else .000123),
                       mark_price=e.mark_price * 1.25) for e in ds.funding))


def _signals(dataset, factory, stop=None):
    strategy = factory(dataset)
    decide = getattr(strategy, "signal", strategy)
    if not callable(decide):
        raise ValueError("factory must return a callable or strategy with signal()")
    bars = dataset.trades if stop is None else dataset.trades[:stop]
    targets, history = [], []
    for candle in bars:
        history.append(candle)
        result = decide(_History(history))  # same read-only prefix as simulator
        if type(result) is not int or result not in (-1, 0, 1):
            raise ValueError("target must be integer -1, 0 or +1")
        targets.append(result)
    return targets


def _count_diffs(reference, actual):
    bad = [i for i,(a,b) in enumerate(zip(reference, actual)) if a != b]
    if len(reference) != len(actual):
        raise ValueError("signal streams must have the same length")
    return len(bad), bad[0] if bad else None


def _checkpoint_lengths(n, max_checks):
    if n < 2:
        return []
    k = min(n-1, max_checks)
    if k == 1:
        return [n-1]
    return [1+i*(n-2)//(k-1) for i in range(k)]


def audit_causality(dataset: FuturesDataset, factory: Factory, *,
                    max_checks=12, startup_lengths=(20, 60, 120)) -> dict:
    """Falsify temporal independence and diagnose truncated startup history.

    A fresh factory must construct the same named rule from the supplied
    observations every time; it must not reuse global or mutable prior state.
    Check all *targets* through each sampled cutoff, not only the final target.
    The prefix run truncates both prices and settlements, the mutation changes
    future price/mark/funding values while preserving timestamps. Both are
    compared against a complete-data reference at identical timestamps.
    Startup only compares the final target after rebuilding from trailing
    history. A difference may be legitimate state/warm-up dependence, but
    marks an operational risk if history is discarded.
    """
    if not isinstance(dataset, FuturesDataset):
        raise ValueError("validated FuturesDataset required")
    if type(max_checks) is not int or not 1 <= max_checks <= 64:
        raise ValueError("max_checks must be an integer in [1,64]")
    lengths = tuple(startup_lengths)
    if not lengths or len(lengths) > 16 or any(type(n) is not int or n < 1 for n in lengths):
        raise ValueError("provide one to sixteen positive integer startup lengths")
    lengths = sorted(set(lengths))
    cutoffs = _checkpoint_lengths(len(dataset.trades), max_checks)
    reference = _signals(dataset, factory)
    rows = []
    startup = {length: {"observations": 0, "different_targets": 0,
                        "first_difference": None} for length in lengths}
    for cutoff in cutoffs:
        d = _slice(dataset, 0, cutoff)
        baseline = reference[:cutoff]
        prefix = _signals(d, factory)
        altered = _signals(_mutation(dataset, cutoff), factory, stop=cutoff)
        np, ip = _count_diffs(baseline, prefix)
        nm, im = _count_diffs(baseline, altered)
        rows.append({
            "last_known_bar": d.trades[-1].timestamp.isoformat(), "prefix_bars": cutoff,
            "prefix_target_differences": np, "mutated_suffix_target_differences": nm,
            "first_prefix_difference": None if ip is None else d.trades[ip].timestamp.isoformat(),
            "first_mutation_difference": None if im is None else d.trades[im].timestamp.isoformat(),
        })
        for length in lengths:
            if cutoff <= length:
                continue  # no genuinely shorter history to compare
            target = _signals(_slice(dataset, cutoff-length, cutoff), factory)[-1]
            current = startup[length]
            current["observations"] += 1
            if target != baseline[-1]:
                current["different_targets"] += 1
                if current["first_difference"] is None:
                    current["first_difference"] = rows[-1]["last_known_bar"]
    differences = any(r["prefix_target_differences"] or
                      r["mutated_suffix_target_differences"] for r in rows)
    return {
        "status": ("insufficient_data" if not rows else
                   "differences_detected" if differences else "no_sampled_differences"),
        "sampled_cutoffs": rows, "distinct_reference_targets": sorted(set(reference)),
        "startup_sensitivity": [
            {"startup_bars_including_decision_bar": n, **result,
             "status": ("insufficient_data" if not result["observations"] else
                        "sensitive" if result["different_targets"] else "no_sampled_differences")}
            for n, result in startup.items()],
        "limitations": [
            "Only sampled cutoffs tested; unchanged targets do not prove absence of all leakage.",
            "Factory may capture data externally; this is not a sandbox or strategy certification.",
            "Startup differences can be legitimate state dependence; identify required history before discarding it.",
        ],
    }



# Rather than wrap the end to the first observation, sample from the complete
# range of overlapping same-length blocks. Truncate only the last drawn block.
def _sample_logs(values, block_bars, rng):
    n, drawn = len(values), 0
    while drawn < n:
        first = rng.randrange(n-block_bars+1)
        count = min(block_bars, n-drawn)
        yield from values[first:first+count]
        drawn += count


def _path_metrics(log_returns):
    wealth_log, peak, dd = 0., 0., 0.
    for value in log_returns:
        wealth_log += value
        peak = max(peak, wealth_log)
        dd = max(dd, -expm1(wealth_log - peak))
    try:
        total = expm1(wealth_log)
    except OverflowError as exc:
        raise ValueError("resampling exceeds finite numeric range") from exc
    if not isfinite(total):
        raise ValueError("resampling exceeds finite numeric range")
    return total, dd


def _percentiles(values):
    ordered = sorted(values)
    out = {}
    for p in QUANTILES:
        index = p*(len(ordered)-1)
        lo = int(index)
        hi = min(lo+1, len(ordered)-1)
        out[str(int(100*p))] = ordered[lo]*(1-index+lo) + ordered[hi]*(index-lo)
    return out


def bootstrap_equity(initial, equity: Sequence[float], *, closed_trades,
                     block_bars=10, repetitions=500, seed=42,
                     minimum_closed_trades=10, drawdown_threshold=.20) -> dict:
    """Conditional moving-block resampling of *net equity multipliers*.

    Price, fills, fees, funding and mark movements are already combined in
    each observed net equity change. We never separately shuffle costs or
    rerun strategy execution against resampled synthetic markets. Local order
    and joint effects stay intact within each block; transitions, path-
    dependent sizing, halt persistence, and cross-symbol risk do not.
    Quantiles are empirical simulated scenario summaries, not confidence
    intervals, p-values, loss probabilities, or forecasts.
    """
    if type(block_bars) is not int or block_bars < 1:
        raise ValueError("block_bars must be a positive integer")
    if type(repetitions) is not int or not 100 <= repetitions <= 2000:
        raise ValueError("repetitions must be an integer in [100,2000]")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("seed must be an unsigned 64-bit integer")
    if type(closed_trades) is not int or closed_trades < 0:
        raise ValueError("closed_trades must be a nonnegative integer")
    if type(minimum_closed_trades) is not int or minimum_closed_trades < 1:
        raise ValueError("minimum_closed_trades must be positive")
    threshold = finite_number("drawdown_threshold", drawdown_threshold)
    if not 0 < threshold <= 1:
        raise ValueError("drawdown_threshold must be a fraction in (0,1]")
    path = [finite_number("equity", v) for v in [initial, *equity]]
    if path[0] <= 0 or any(v < 0 for v in path):
        raise ValueError("initial equity must be positive and observations nonnegative")
    if any(a == 0 and b != 0 for a,b in zip(path,path[1:])):
        raise ValueError("a ruined account cannot acquire unexplained equity")
    reasons = []
    n = len(path)-1
    if n < max(30,5*block_bars):
        reasons.append("need_at_least_30_bars_and_5_block_lengths")
    if closed_trades < minimum_closed_trades:
        reasons.append("too_few_closed_trades")
    if len(set(path)) < 2:
        reasons.append("no_equity_variation")
    if 0 in path:
        reasons.append("zero_equity_log_return_undefined")
    observed_dd = 0.
    peak = path[0]
    for x in path[1:]:
        peak = max(peak, x)
        observed_dd = max(observed_dd, (peak-x)/peak)
    obs = path[-1]/path[0]-1
    if not isfinite(obs):
        raise ValueError("observed return exceeds numeric range")
    base = {
        "status": "insufficient_data" if reasons else "conditional_scenarios_only",
        "reasons": reasons, "observed_return": obs,
        "observed_max_drawdown": observed_dd, "observations": n,
        "closed_trades": closed_trades, "block_bars": block_bars,
        "minimum_nonoverlapping_blocks": 5, "repetitions_requested": repetitions,
        "minimum_closed_trades": minimum_closed_trades, "seed": seed,
        "input_equity_sha256": _digest(path),
        "drawdown_threshold": threshold, "return_quantiles": None,
        "max_drawdown_quantiles": None, "scenario_negative_return_fraction": None,
        "scenario_drawdown_at_or_above_threshold_fraction": None,
        "scenarios_run": 0,
    }
    if reasons:
        return base
    values = [log(b)-log(a) for a,b in zip(path,path[1:])]
    rng = Random(seed)
    metrics = [_path_metrics(_sample_logs(values, block_bars, rng))
               for _ in range(repetitions)]
    rets, dds = zip(*metrics)
    return {**base, "return_quantiles": _percentiles(rets),
            "max_drawdown_quantiles": _percentiles(dds),
            "scenario_negative_return_fraction": sum(v < 0 for v in rets)/repetitions,
            "scenario_drawdown_at_or_above_threshold_fraction":
                sum(v >= threshold for v in dds)/repetitions,
            "scenarios_run": repetitions}


def robustness_report(dataset: FuturesDataset, factory: Factory, *,
                      strategy_id: str, config=None, trade_start: datetime | None = None,
                      max_checks=12, startup_lengths=(20,60,120), block_bars=10,
                      repetitions=500, seed=42, minimum_closed_trades=10) -> dict:
    """Single fixed strategy and config; no tuning, selection or live orders."""
    if not isinstance(strategy_id,str) or not strategy_id.strip():
        raise ValueError("strategy_id must identify the fixed rule/version")
    cfg = FuturesConfig() if config is None else config
    if not isinstance(cfg,FuturesConfig):
        raise ValueError("expected FuturesConfig")
    stamps = [c.timestamp for c in dataset.trades]
    if trade_start is not None and trade_start not in stamps:
        raise ValueError("trade_start must equal an existing aware bar timestamp")
    start = stamps[0] if trade_start is None else trade_start
    assumptions = dict(version=VERSION,strategy_id=strategy_id, config=asdict(cfg),
                       trade_start=start.isoformat(), max_checks=max_checks,
                       startup_lengths=tuple(startup_lengths), block_bars=block_bars,
                       repetitions=repetitions, seed=seed,
                       minimum_closed_trades=minimum_closed_trades)
    audit = audit_causality(dataset,factory,max_checks=max_checks,
                            startup_lengths=assumptions["startup_lengths"])
    common = {"method": VERSION, "declared_venue": dataset.venue, "symbol": dataset.symbol,
              "interval": dataset.interval, "money": "simulated", "assumptions": assumptions,
              "data_sha256": dataset_hash(dataset), "config_sha256": _digest(assumptions),
              "causality_check": audit}
    if audit["status"] != "no_sampled_differences":
        return {**common, "observed": None, "conditional_equity_resampling": None,
                "limitations": ["Simulation skipped: sampled causality diagnostics found differences or insufficient data.",
                                "No claim of return or robustness is justified."]}
    result = run_futures(dataset.trades,factory(dataset),cfg,marks=dataset.marks,
                         funding=dataset.funding,trade_start=start,settle_at_end=True)
    path = [p.equity for p in result.equity_curve if p.timestamp >= start]
    stress = bootstrap_equity(cfg.initial_cash,path,closed_trades=result.closed_trades,
                             block_bars=block_bars,repetitions=repetitions,seed=seed,
                             minimum_closed_trades=minimum_closed_trades,
                             drawdown_threshold=cfg.max_drawdown)
    return {
        **common, "observed": {
            k: getattr(result,k) for k in ("total_return","max_drawdown","closed_trades",
               "win_rate","liquidations","fees_paid","funding_net","halt_reason")},
        "conditional_equity_resampling": stress,
        "limitations": [
            "Diagnostic only. Historical observations or mutated paths never constitute return guarantees.",
            "Net-equity resampling cannot preserve trade state, liquidation or halt effects across block joins; it does not estimate future returns.",
            "A causal audit difference invalidates strategy trust; the observed and resampled metrics are not usable as evidence of edge.",
            "No tuning or selecting a strategy was performed. Repeated inspection of historical holdouts is not fresh validation.",
            "The configured minimum counts are screening thresholds, not statistical sample-size guarantees.",
            "Dataset hashes identify inputs, not provider authenticity; config hash identifies settings, not strategy implementation code.",
        ],
    }


def main(argv=None):
    p = ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,required=True)
    p.add_argument("--strategy",choices=("trend-8-24","cash","daily-momentum-60",
                                         "daily-funding-gated-momentum-60"),
                   default="trend-8-24")
    p.add_argument("--trade-start",help="evaluate only at/after this existing UTC bar")
    args = p.parse_args(argv)
    d = load_dataset(args.dataset)
    if args.strategy.startswith("daily-") and d.interval != "1d":
        p.error("daily research rule needs UTC daily bars")
    from .futures_cli import trend_target
    from .research_v2 import candidate
    def factory(ds):
        if args.strategy == "trend-8-24":
            return trend_target(8,24)
        if args.strategy == "cash":
            return lambda _: 0
        return candidate(args.strategy.removeprefix("daily-"),ds.funding)
    start = datetime.fromisoformat(args.trade_start) if args.trade_start else None
    report = robustness_report(d,factory,strategy_id=args.strategy,trade_start=start)
    report["dataset_file_sha256"] = sha256(args.dataset.read_bytes()).hexdigest()
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
