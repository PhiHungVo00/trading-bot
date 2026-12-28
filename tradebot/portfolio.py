"""Offline multi-market linear futures paper replay. No network, keys, or orders."""
from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
from fractions import Fraction
import json
from pathlib import Path
import re
import sys


SCHEMA = "tradebot.paper-portfolio.v1"
_MAX_BYTES = 4 * 1024 * 1024
_Z = Fraction(0)
_ONE = Fraction(1)
_NUM = re.compile(r"-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT", re.ASCII)


def _keys(obj, exact, label):
    if type(obj) is not dict or set(obj) != set(exact):
        raise ValueError(f"{label}: missing or unexpected fields")


def _num(v, low=0, high=None, *, positive=False):
    if type(v) not in (int, str) or not _NUM.fullmatch(str(v)):
        raise ValueError("use bounded plain decimal strings or integers (no floats)")
    n = Fraction(str(v))
    if n < low or (high is not None and n > high) or (positive and not n):
        raise ValueError("number outside allowed range")
    return n


def _fmt(n):
    # Monetary amounts terminate exactly: all inputs and lot quantities are
    # bounded fixed decimal values. Only *display* ratios may recur.
    with localcontext() as ctx:
        ctx.prec = 96
        raw = format(Decimal(n.numerator) / Decimal(n.denominator), "f")
    return raw.rstrip("0").rstrip(".") if "." in raw else raw


def _snapshot_args(o):
    _keys(o, ("schema", "initial_cash", "interval_ms", "limits", "markets", "frames"), "scenario")
    if o["schema"] != SCHEMA:
        raise ValueError("unrecognized paper portfolio schema")
    step = o["interval_ms"]
    if type(step) is not int or not 1 <= step <= 86_400_000:
        raise ValueError("invalid interval_ms")
    cash = _num(o["initial_cash"], positive=True)
    return cash, step


def _settings(lim):
    keys = ("gross_cap", "symbol_cap", "cash_reserve", "stress_budget", "max_drawdown",
            "fee_bps", "slippage_bps")
    _keys(lim, keys, "limits")
    gross, symbol, reserve, stress, dd = (_num(lim[k], high=1) for k in keys[:5])
    if not dd:
        raise ValueError("max_drawdown must be positive")
    return (min(gross, 1-reserve), symbol, stress, dd,
            _num(lim["fee_bps"], high=500) / 10_000,
            _num(lim["slippage_bps"], high=500) / 10_000)


def _market_rules(rows):
    if type(rows) is not dict or not 1 <= len(rows) <= 32:
        raise ValueError("expected 1–32 markets")
    lots, shocks = {}, {}
    for s, rule in sorted(rows.items()):
        if not _SYMBOL.fullmatch(s):
            raise ValueError("expected an uppercase USDT perpetual symbol")
        _keys(rule, ("lot_step", "stress_move"), "market")
        lots[s] = _num(rule["lot_step"], positive=True)
        shocks[s] = _num(rule["stress_move"], high=1, positive=True)
    return lots, shocks


def _frame(f, syms, step, previous):
    _keys(f, ("time_ms", "marks", "funding", "targets"), "frame")
    t = f["time_ms"]
    if (type(t) is not int or not 0 < t < 10**14 or
            (previous is not None and t != previous + step)):
        raise ValueError("gap, duplicate, or invalid frame timestamp")
    for k in ("marks", "funding", "targets"):
        _keys(f[k], syms, k)
    marks = {s: _num(f["marks"][s], positive=True) for s in syms}
    rates = {s: _num(f["funding"][s], -1, 1) for s in syms}
    targets = {s: _num(f["targets"][s], -1, 1) for s in syms}
    return t, marks, rates, targets


def _allocate(equity, old_gross, cost, weights, marks, lots, shocks, gross, single, stress):
    # N <= G*E_after and fees <= c*(oldGross + N). Reserve costs up
    # front so projected weights remain inside limits on *post-cost* equity.
    budget = max(_Z, (equity - cost * old_gross) / (1 + cost * gross))
    w = {s: max(-single, min(single, v)) for s, v in weights.items()}
    demand = sum(abs(v) for v in w.values())
    loss = sum(abs(v) * shocks[s] for s, v in w.items())
    ratio = min(_ONE, gross / demand if demand else _ONE, stress / loss if loss else _ONE)
    return {s: (1 if w[s] >= 0 else -1) * (budget * abs(w[s]) * ratio // (marks[s] * lots[s]))
            * lots[s] for s in w}


def replay(scenario):
    """Run one shared balance over synchronized marks and supplied exposure targets.

    Each frame marks the OLD holdings, pays/receives settlement, then sizes
    the PREVIOUS frame's target (last input stays pending). Fills at supplied
    marks are a model, not a claim that those prices were tradable.
    """
    equity, step = _snapshot_args(scenario)
    gross, single, stress, dd, fee, slip = _settings(scenario["limits"])
    lots, shocks = _market_rules(scenario["markets"])
    syms = tuple(lots)
    frames = scenario["frames"]
    if type(frames) is not list or not 1 <= len(frames) <= 5_000:
        raise ValueError("expected 1–5,000 synchronized frames")
    flat = dict.fromkeys(syms, _Z)
    q, prev_marks, intent = flat.copy(), flat.copy(), flat.copy()
    previous = None
    peak = equity
    total_fee = total_slip = total_funding = total_mark = worst_dd = _Z
    halted = False
    curve = []
    for f in frames:
        t, marks, rates, next_intent = _frame(f, syms, step, previous)
        moved = sum(q[s] * (marks[s] - prev_marks[s]) for s in syms)
        funding = -sum(q[s] * marks[s] * rates[s] for s in syms)
        pre = equity + moved
        equity = pre + funding
        if max(abs(pre), abs(equity)) > 10**24:
            raise ValueError("scenario exceeds supported paper wallet magnitude")
        # A later funding credit may not hide a pre-settlement breach. A
        # debit can also breach a newly reached peak. Preserve chronology.
        before_dd = max(_Z, 1 - pre / peak)
        peak = max(peak, pre)
        after_dd = max(_Z, 1 - equity / peak)
        peak = max(peak, equity)
        worst_dd = max(worst_dd, before_dd, after_dd)
        halted = halted or worst_dd >= dd
        old_gross = sum(abs(q[s]) * marks[s] for s in syms)
        new = flat.copy() if halted else _allocate(equity, old_gross, fee + slip, intent,
                                                   marks, lots, shocks, gross, single, stress)
        turnover = sum(abs(new[s] - q[s]) * marks[s] for s in syms)
        equity -= turnover * (fee + slip)
        worst_dd = max(worst_dd, 1 - equity / peak)
        if not halted and worst_dd >= dd:
            # Risk can trip on the costs of the modelled rebalance. Include
            # the cost of reducing the entire resulting portfolio as well.
            halted = True
            reduction = sum(abs(new[s]) * marks[s] for s in syms)
            equity -= reduction * (fee + slip)
            turnover += reduction
            new = flat.copy()
            worst_dd = max(worst_dd, 1 - equity / peak)
        notionals = {s: new[s] * marks[s] for s in syms}
        gross_n = sum(abs(v) for v in notionals.values())
        stress_loss = sum(abs(v) * shocks[s] for s, v in notionals.items())
        total_mark += moved
        total_funding += funding
        total_fee += turnover * fee
        total_slip += turnover * slip
        curve.append({"time_ms": t, "target_from_ms": None if halted else previous,
                      "equity": _fmt(equity), "gross_notional": _fmt(gross_n),
                      "net_notional": _fmt(sum(notionals.values())), "stress_loss": _fmt(stress_loss),
                      "unallocated": _fmt(equity-gross_n), "turnover": _fmt(turnover),
                      "fee": _fmt(turnover*fee), "slippage": _fmt(turnover*slip),
                      "mark_pnl": _fmt(moved), "funding_cashflow": _fmt(funding),
                      "quantities": {s: _fmt(new[s]) for s in syms}, "halted": halted})
        previous, q, prev_marks, intent = t, new, marks, next_intent
    return {"mode": "offline_shared_wallet_paper", "currency": "USDT", "frames": curve,
            "final_equity": _fmt(equity), "mark_pnl": _fmt(total_mark),
            "fees": _fmt(total_fee), "slippage": _fmt(total_slip), "funding": _fmt(total_funding),
            "maximum_drawdown": _fmt(worst_dd), "halted": halted,
            "unfilled_last_targets": {} if halted else {s: _fmt(intent[s]) for s in syms}}


def _pairs(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate JSON field")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path, help="local paper-portfolio scenario JSON")
    args = parser.parse_args(argv)
    try:
        with args.scenario.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("scenario exceeds 4 MiB")
        report = replay(json.loads(raw, object_pairs_hook=_pairs))
    except (ValueError, OSError, RecursionError) as exc:
        print(f"Paper portfolio rejected: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
