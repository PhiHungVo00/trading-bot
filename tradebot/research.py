"""Deterministic chronological paper research; not a live-trading interface.

The fixed roster, tie break, selection formula and horizon are declared before
held-out evaluation. A published holdout is no longer fresh validation data.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import asdict, replace
from statistics import median

from .futures import FundingEvent, FuturesConfig, run_futures
from .models import Candle


# (name, lookback in closed bars, direction). Fixed roster; never scan the
# held-out period for a parameter set. Cash is first and wins exact ties.
CANDIDATES = (("cash", 0, 0), ("trend-8", 8, 1),
              ("trend-20", 20, 1), ("reversal-5", 5, -1))


def _direction(history, lag, sign):
    if not sign or len(history) <= lag:
        return 0
    latest, earlier = history[-1].close, history[-1 - lag].close
    return sign * ((latest > earlier) - (latest < earlier))


def _net(a, b):
    return b / a - 1 if a > 0 else None


def _drawdown(path):
    peak, worst = path[0], 0.0
    for x in path:
        peak = max(peak, x)
        if peak > 0:
            worst = max(worst, (peak - x) / peak)
    return worst


def _train_score(initial, equities):
    # Every training observation contributes; no arbitrary dropped remainder.
    n = len(equities)
    path = [initial, *equities]
    cuts = (0, n // 3, 2 * n // 3, n)
    returns = [_net(path[a], path[b]) for a, b in zip(cuts, cuts[1:])]
    if path[-1] <= 0 or any(v is None for v in returns):
        return -1e9  # ruined training account loses against cash (score 0)
    return median(returns) - _drawdown(path)


def _metrics(run):
    return {key: getattr(run, key) for key in (
        "initial_cash", "final_equity", "total_return", "max_drawdown",
        "fees_paid", "funding_net", "liquidations", "closed_trades",
        "win_rate", "halted", "halt_reason", "mark_source", "funding_events")}


def walk_forward(candles: Sequence[Candle], *, train_bars=120, test_bars=40,
                 marks: Sequence[Candle] | None = None,
                 funding: Iterable[FundingEvent] = (),
                 config: FuturesConfig | None = None) -> dict:
    """Roll a fixed training window forward; each decision applies next open.

    One continuous OOS account across all folds, with last-close settlement.
    Train candidates independently on the last train_bars observations. The
    score is the median net return over three contiguous sections of *one*
    trial, minus its peak-to-trough drawdown, in fractional units. Train
    simulations settle at window end and pay exit cost. Earlier OOS data may
    enter a later training window, as in a chronological live schedule.
    """
    if type(train_bars) is not int or train_bars < 30:
        raise ValueError("train_bars must be an integer >= 30")
    if type(test_bars) is not int or test_bars < 2:
        raise ValueError("test_bars must be an integer >= 2")
    bars = tuple(candles)
    if len(bars) < train_bars + test_bars:
        raise ValueError("need at least one full training and test window")
    if not all(isinstance(x, Candle) for x in bars):
        raise ValueError("expected Candle objects")
    times = [c.timestamp for c in bars]
    step = times[1] - times[0]
    if step.total_seconds() <= 0 or any(b - a != step for a, b in zip(times, times[1:])):
        raise ValueError("requires contiguous, fixed-interval, unique candles in order")
    mark_bars = tuple(marks) if marks is not None else None
    if mark_bars is not None and (
            len(bars) != len(mark_bars) or
            any(not isinstance(m, Candle) or m.timestamp != t for m, t in zip(mark_bars, times))):
        raise ValueError("mark candles must match trade timestamps")
    events = tuple(funding)
    event_times = [e.timestamp for e in events]
    if any(a >= b for a, b in zip(event_times, event_times[1:])):
        raise ValueError("funding timestamps must be strictly increasing")
    if any(t < times[0] or t >= times[-1] + step for t in event_times):
        raise ValueError("funding outside candle coverage")
    cfg = config if config is not None else FuturesConfig()

    def trial(start, end, signal, params, *, trade_start=None):
        lo = bisect_left(event_times, times[start])
        hi = bisect_left(event_times, times[end-1] + step)
        return run_futures(bars[start:end], signal, params,
                           marks=mark_bars[start:end] if mark_bars is not None else None,
                           funding=events[lo:hi], trade_start=trade_start,
                           settle_at_end=True)

    folds, boundaries, rules = [], [], []
    for i in range(train_bars, len(bars), test_bars):
        j = min(i + test_bars, len(bars))
        ranking = {}
        for name, lag, sign in CANDIDATES:
            def target(history, lag=lag, sign=sign):
                return _direction(history, lag, sign)
            r = trial(i - train_bars, i, target, cfg)
            ranking[name] = _train_score(cfg.initial_cash, [p.equity for p in r.equity_curve])
        winner = max(CANDIDATES, key=lambda spec: ranking[spec[0]])
        # Last training close -> target for first test open (not same-bar fill).
        boundaries.append(times[i - 1])
        rules.append(winner)
        folds.append({
            "train_start": times[i - train_bars].isoformat(), "train_last_bar": times[i-1].isoformat(),
            "test_start": times[i].isoformat(), "test_last_bar": times[j-1].isoformat(),
            "test_bars": j-i, "selected": winner[0], "train_scores": ranking,
        })

    def selector(history):
        k = bisect_right(boundaries, history[-1].timestamp) - 1
        if k < 0:
            return 0
        _, lag, sign = rules[k]
        return _direction(history, lag, sign)

    def replay(signal, params):
        return trial(0, len(bars), signal, params, trade_start=times[train_bars])

    selected = replay(selector, cfg)
    long = replay(lambda history: 1, cfg)
    cash = replay(lambda history: 0, cfg)
    stressed = replay(selector, replace(cfg, fee_bps=cfg.fee_bps*2, slippage_bps=cfg.slippage_bps*2))
    # Report held-out folds in one continuous account: no forgiveness of
    # liquidation/halt at a boundary, no free exit/entry between folds.
    by_time = {p.timestamp: p.equity for p in selected.equity_curve}
    prev = cfg.initial_cash
    for i, fold in zip(range(train_bars, len(bars), test_bars), folds):
        curve = [by_time[t] for t in times[i:i+test_bars]]
        fold["net_return"] = _net(prev, curve[-1])
        fold["max_drawdown"] = _drawdown([prev, *curve])
        prev = curve[-1]

    return {
        "method": "rolling-walk-forward-v1",
        "units": "returns, win rates and drawdowns are fractions",
        "config": asdict(cfg), "train_bars": train_bars, "test_bars": test_bars,
        "bar_interval_seconds": step.total_seconds(), "oos_bars": len(bars)-train_bars,
        "funding_events_supplied": len(events), "mark_prices_supplied": marks is not None,
        "candidate_count": len(CANDIDATES), "folds": folds, "oos": _metrics(selected),
        "benchmarks": {"cash": _metrics(cash), "long_perpetual": _metrics(long)},
        "stress_double_cost": _metrics(stressed),
        "notes": [
            "Hypothetical only; an OOS result is not a promised return.",
            "Cash and long-perpetual use the same window and risk limits. Open positions settle at the last close.",
            "Stress keeps selected rules fixed and doubles configured taker fees and slippage, not funding.",
            "Win rate uses closed trades, not the fraction of time profitable; null means no closed trades.",
            "No mark series means trade-bar proxy. No supplied funding events means no funding charged.",
        ],
    }
