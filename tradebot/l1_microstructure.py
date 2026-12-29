"""Offline best-quote features, not prices for execution or trading signals."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Literal


@dataclass(frozen=True)
class BookQuote:
    """Both sides from ONE atomic, post-update book message, never joined ticks.

    stream identifies venue, contract, tick/lot grid and connection epoch.
    Prices are integer ticks; quantities are integer lots. exchange_ms and
    received_ms are on a common clock. Sequence numbers alone do not prove
    event granularity. Use event only for a verified lossless event feed.
    """

    stream: str
    kind: Literal["snapshot", "event"]
    exchange_ms: int
    received_ms: int
    bid_ticks: int
    ask_ticks: int
    bid_lots: int
    ask_lots: int
    seq: int | None = None


@dataclass(frozen=True)
class Reading:
    """Exact rational prices in ticks; pressure in lots. No filled trades."""

    reason: str
    midpoint_ticks: Fraction | None = None
    weighted_mid_ticks: Fraction | None = None
    queue_imbalance: Fraction | None = None
    unchanged_quote_cost_bps: Fraction | None = None
    snapshot_pressure_lots: int | None = None
    event_ofi_lots: int | None = None


def _uint(x: object) -> bool:
    return type(x) is int and 0 <= x < 2**63


def _quote_issue(q: BookQuote | None, now: int, age: int) -> str | None:
    if not isinstance(q, BookQuote):
        return "missing_quote"
    if not isinstance(q.stream, str) or not q.stream.strip():
        return "unknown_stream"
    if q.kind not in ("snapshot", "event"):
        return "unknown_granularity"
    if q.kind == "event" and not _uint(q.seq):
        return "missing_event_sequence"
    if q.kind == "snapshot" and q.seq is not None:
        return "ambiguous_snapshot_sequence"
    if not all(_uint(n) for n in (q.exchange_ms, q.received_ms)):
        return "invalid_clock"
    if not q.exchange_ms <= q.received_ms <= now:
        return "clock_or_lookahead"
    if now - q.exchange_ms > age:
        return "stale"
    if not all(_uint(n) and n > 0 for n in (q.bid_ticks, q.ask_ticks, q.bid_lots, q.ask_lots)):
        return "invalid_price_or_size"
    if q.bid_ticks >= q.ask_ticks:
        return "locked_or_crossed"
    return None


def observe(
    current: BookQuote | None,
    *,
    asof_ms: int,
    max_age_ms: int,
    previous: BookQuote | None = None,
    fee_bps_per_side: int | None = None,
    slippage_bps_per_side: int | None = None,
) -> Reading:
    """Read one as-of transition. No history search, future label or fill.

    Cost is an explicit *same-quote*, one-lot market buy/sell illustration
    relative to midpoint, with fee and slippage allowances charged additively
    on touch notionals, no compounding. Not a bound on future execution cost.
    Omitting an allowance leaves cost unknown (never silently assumes zero).
    A diagnostic reason other than ok with all values null indicates abstention.
    """
    if not _uint(asof_ms) or not _uint(max_age_ms):
        raise ValueError("clock and age must be nonnegative integer milliseconds")
    costs = (fee_bps_per_side, slippage_bps_per_side)
    if any(x is not None and (not _uint(x) or x > 10_000) for x in costs):
        raise ValueError("supply basis points per side as integers from 0 to 10000")
    issue = _quote_issue(current, asof_ms, max_age_ms)
    if current is None or issue:
        return Reading(issue or "missing_quote")
    b, a = current.bid_ticks, current.ask_ticks
    qb, qa = current.bid_lots, current.ask_lots
    event = snapshot = None
    if previous is not None:
        issue = _quote_issue(previous, asof_ms, max_age_ms)
        if issue:
            return Reading("previous_" + issue)
        if (previous.stream, previous.kind) != (current.stream, current.kind):
            return Reading("stream_changed")
        if previous.received_ms > current.received_ms or previous.exchange_ms > current.exchange_ms:
            return Reading("out_of_order")
        if current.kind == "event" and (previous.seq is None or current.seq != previous.seq + 1):
            return Reading("event_sequence_break")
        if current.kind == "snapshot" and previous.exchange_ms == current.exchange_ms:
            return Reading("unordered_snapshot")
        # CKS signed contribution at bid minus signed contribution at ask.
        # Equality deliberately activates both terms (quantity difference).
        d = (b >= previous.bid_ticks) * qb - (b <= previous.bid_ticks) * previous.bid_lots
        d -= (a <= previous.ask_ticks) * qa - (a >= previous.ask_ticks) * previous.ask_lots
        if current.kind == "event":
            event = d
        else:
            snapshot = d
    mid = Fraction(a + b, 2)
    cost = None
    if fee_bps_per_side is not None and slippage_bps_per_side is not None:
        cost = 10_000 * (a - b) / mid + 2 * (fee_bps_per_side + slippage_bps_per_side)
    return Reading("ok", mid, Fraction(a * qb + b * qa, qa + qb),
                   Fraction(qb - qa, qb + qa), cost, snapshot, event)


def main() -> None:
    """Print one deterministic synthetic receipt; does not contact any venue."""
    old = BookQuote("synthetic:pair:grid1:epoch1", "snapshot", 100, 101, 99, 101, 4, 4)
    new = BookQuote(old.stream, "snapshot", 102, 103, 99, 101, 9, 3)
    reading = observe(new, previous=old, asof_ms=103, max_age_ms=5,
                      fee_bps_per_side=2, slippage_bps_per_side=1)
    print(json.dumps({"source": "synthetic", "units": "ticks/lots/bps", **asdict(reading)},
                     default=str, sort_keys=True))


if __name__ == "__main__":
    main()
