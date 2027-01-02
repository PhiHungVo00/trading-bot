"""Offline maker-fill sensitivity study on a single synthetic L2 tape."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from decimal import Context, Decimal, localcontext
import json
from pathlib import Path

from .orderbook import DepthError, Levels, _age_limit, _decimal, _levels, _ms, _uint, _valid_book

_SCHEMA = "tradebot.synthetic-maker.v1"
_MAX_BYTES = 4 * 1024 * 1024
_ZERO = Decimal(0)
_BPS = Decimal(10_000)
_CONTEXT = Context(prec=128)
_OPPOSITE = {"buy": "sell", "sell": "buy"}


@dataclass(frozen=True)
class Trade:
    aggressor: str
    price: Decimal
    quantity: Decimal


@dataclass(frozen=True)
class Frame:
    sequence: int
    event_ms: int
    received_ms: int
    bids: Levels
    asks: Levels
    trade: Trade | None

    def touch(self, side: str) -> tuple[Decimal, Decimal]:
        return self.bids[0] if side == "buy" else self.asks[0]

    def crosses(self, side: str, price: Decimal) -> bool:
        return price >= self.asks[0][0] if side == "buy" else price <= self.bids[0][0]


@dataclass(frozen=True)
class Order:
    side: str
    price: Decimal
    quantity: Decimal
    submit_ms: int
    cancel_ms: int | None


def _fields(value, names, label):
    if not isinstance(value, dict) or value.keys() != set(names.split()):
        raise DepthError(f"invalid {label} fields")
    return value


def _side(value):
    if value != "buy" and value != "sell":
        raise DepthError("expected a buy or sell side")
    return value


def _fee(value):
    negative = isinstance(value, str) and value.startswith("-")
    magnitude = _decimal(value[1:] if negative else value, raw=True)
    if magnitude >= _BPS:
        raise DepthError("maker fees and rebates must be less than 10000 bps in magnitude")
    return magnitude.copy_negate() if negative else magnitude


def _parse_frame(value):
    row = _fields(value, "sequence event_ms received_ms bids asks trade", "L2 frame")
    bids = _levels(row["bids"], bid=True, raw=True, cap=100)
    asks = _levels(row["asks"], bid=False, raw=True, cap=100)
    _valid_book(bids, asks)
    trade = row["trade"]
    if trade is not None:
        trade = _fields(trade, "aggressor price quantity", "signed trade")
        trade = Trade(_side(trade["aggressor"]), _decimal(trade["price"], positive=True, raw=True),
                      _decimal(trade["quantity"], positive=True, raw=True))
    return Frame(_uint(row["sequence"], "sequence"), _ms(row["event_ms"]),
                 _ms(row["received_ms"]), bids, asks, trade)


def _parse_frames(rows, max_gap_ms, max_lag_ms):
    if not isinstance(rows, list) or not 2 <= len(rows) <= 10_000:
        raise DepthError("expected 2 to 10000 L2 frames")
    frames = [_parse_frame(row) for row in rows]
    if frames[0].trade is not None or not any(frame.trade for frame in frames[1:]):
        raise DepthError("need an initial book followed by signed trade evidence")
    for frame in frames:
        if not 0 <= frame.received_ms - frame.event_ms <= max_lag_ms:
            raise DepthError("future or stale event")
    for previous, frame in zip(frames, frames[1:]):
        if (frame.sequence != previous.sequence + 1
                or not 0 < frame.event_ms - previous.event_ms <= max_gap_ms
                or not 0 < frame.received_ms - previous.received_ms <= max_gap_ms):
            raise DepthError("missing, ambiguous or out-of-order L2 frame")
    return frames


def _parse_order(value, frames):
    row = _fields(value, "side price quantity submit_ms cancel_ms", "order")
    submit = _ms(row["submit_ms"])
    cancel = None if row["cancel_ms"] is None else _ms(row["cancel_ms"])
    receipts = {frame.received_ms for frame in frames}
    if submit not in receipts or (cancel is not None and (cancel not in receipts or cancel <= submit)):
        raise DepthError("submit and later cancel decisions must follow observed frames")
    return Order(_side(row["side"]), _decimal(row["price"], positive=True, raw=True),
                 _decimal(row["quantity"], positive=True, raw=True), submit, cancel)


def replay(document):
    """Validate a synthetic tape and return base, queue and fee sensitivity reports."""
    spec = _fields(document, "schema market max_gap_ms max_lag_ms submit_latency_ms "
                   "cancel_latency_ms maker_fee_bps stress_fee_bps stress_queue order frames", "tape")
    if spec["schema"] != _SCHEMA or spec["market"] != "SYNTHETIC":
        raise DepthError("only the synthetic maker tape schema is supported")
    submit_latency = _uint(spec["submit_latency_ms"], "submit latency", maximum=60_000)
    cancel_latency = _uint(spec["cancel_latency_ms"], "cancel latency", maximum=60_000)
    frames = _parse_frames(spec["frames"], _age_limit(spec["max_gap_ms"]),
                           _age_limit(spec["max_lag_ms"]))
    order = _parse_order(spec["order"], frames)
    fee, stress_fee = _fee(spec["maker_fee_bps"]), _fee(spec["stress_fee_bps"])
    stress_queue = _decimal(spec["stress_queue"], positive=True, raw=True)
    if stress_fee <= max(fee, _ZERO):
        raise DepthError("stress fee must be positive and exceed the base fee")
    with localcontext(_CONTEXT):
        cases = {
            "base": (fee, _ZERO),
            "queue_stress": (fee, stress_queue),
            "cost_stress": (stress_fee, _ZERO),
        }
        return {
            "schema": "tradebot.synthetic-maker-report.v1",
            "paper_only": True,
            "market": spec["market"],
            "frames": len(frames),
            "order": asdict(order),
            "scenarios": {
                name: _simulate(frames, order, submit_latency, cancel_latency, bps, buffer)
                for name, (bps, buffer) in cases.items()
            },
        }


def _simulate(frames, order, submit_latency, cancel_latency, fee_bps, buffer):
    activation_due = order.submit_ms + submit_latency
    cancel_due = None if order.cancel_ms is None else order.cancel_ms + cancel_latency
    status = "pending"
    activated_ms = None
    initial_queue = None
    queue = _ZERO
    remaining = order.quantity
    fees = _ZERO
    worst_net_pnl = _ZERO
    fills = []
    previous = frames[0]
    sign = 1 if order.side == "buy" else -1
    opposite_side = _OPPOSITE[order.side]

    for frame in frames:
        if status == "resting":
            if cancel_due is not None and cancel_due <= frame.event_ms:
                status = "cancelled"
            else:
                trade = frame.trade
                was_at_touch = previous.touch(order.side)[0] == order.price
                if (frame.event_ms > activated_ms and was_at_touch and trade is not None
                        and trade.aggressor == opposite_side and trade.price == order.price):
                    fill = min(remaining, max(_ZERO, trade.quantity - queue))
                    queue = max(_ZERO, queue - trade.quantity)
                    if fill > _ZERO:
                        remaining -= fill
                        fee = fill * order.price * fee_bps / _BPS
                        fees += fee
                        fills.append({"sequence": frame.sequence, "event_ms": frame.event_ms,
                                      "received_ms": frame.received_ms, "quantity": fill,
                                      "price": order.price, "fee": fee})
                if remaining == _ZERO:
                    status = "filled"
                elif frame.crosses(order.side, order.price):
                    status = "cancelled_quote_cross"
                elif frame.touch(order.side)[0] == order.price:
                    # Disappearing depth may be a cancel. Never credit it as queue advancement.
                    queue = max(queue, frame.touch(order.side)[1] + (buffer if not was_at_touch else _ZERO))

        if status == "pending" and frame.received_ms >= activation_due:
            if cancel_due is not None and cancel_due <= frame.received_ms:
                status = "cancelled"
            elif frame.crosses(order.side, order.price):
                status = "rejected_cross"
            elif frame.touch(order.side)[0] != order.price:
                status = "rejected_off_touch"
            else:
                status = "resting"
                activated_ms = frame.received_ms
                initial_queue = queue = frame.touch(order.side)[1] + buffer

        position = sign * (order.quantity - remaining)
        mark = frame.touch(order.side)[0]
        gross_pnl = position * (mark - order.price)
        net_pnl = gross_pnl - fees
        worst_net_pnl = min(worst_net_pnl, net_pnl)
        previous = frame

    return {
        "status": status, "activated_ms": activated_ms, "initial_queue": initial_queue,
        "maker_fee_bps": fee_bps, "extra_queue": buffer, "fills": fills,
        "filled_quantity": order.quantity - remaining, "unfilled_quantity": remaining,
        "position": position, "mark_price": mark, "mark_received_ms": frames[-1].received_ms,
        "open_gross_pnl": gross_pnl, "fees": fees, "marked_net_pnl": net_pnl,
        "worst_marked_net_pnl": worst_net_pnl,
    }


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise DepthError("duplicate JSON field")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path, help="local synthetic maker tape JSON")
    args = parser.parse_args(argv)
    try:
        with args.tape.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise DepthError("synthetic tape exceeds 4 MiB")
        report = replay(json.loads(raw, object_pairs_hook=_unique_fields))
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"maker replay refused: {exc}\n")
    print(json.dumps(report, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
