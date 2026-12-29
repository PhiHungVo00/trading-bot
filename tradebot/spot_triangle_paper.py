"""Conservative, synthetic-only three-leg spot research. No network or order APIs."""

import argparse
import json
import re
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path


class PacketError(ValueError):
    """Malformed or ambiguous synthetic observation."""


def _obj(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise PacketError(f"expected fields: {keys}")
    return value


def _decimal(value, *, positive=False):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?", value):
        raise PacketError("expected a nonnegative decimal string, at most 12+12 digits")
    result = Fraction(value)
    if positive and not result:
        raise PacketError("expected a positive decimal string")
    return result


def _uint(value):
    if type(value) is not int or not 0 <= value <= 2**53 - 1:
        raise PacketError("expected bounded nonnegative integer milliseconds")
    return value


def _label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,19}", value):
        raise PacketError("expected asset or synthetic venue label")
    return value


def _s(value):
    # All reported quantities are finite decimals: size and prices are quantized.
    with localcontext() as ctx:
        ctx.prec = 160
        v = Decimal(value.numerator) / Decimal(value.denominator)
        return "0" if not v else format(v.normalize(), "f")


def _floor(value, step):
    return (value // step) * step


def _ceil(value, step):
    return -_floor(-value, step)


def _parse(p):
    _obj(p, "kind venue route start_amount decision_ms max_age_ms max_skew_ms "
            "leg_latency_ms participation stress_bps stress_fee_bps stress_latency_ms books")
    if p["kind"] != "synthetic-spot-triangle-v1":
        raise PacketError("only synthetic-spot-triangle-v1 packets are supported")
    venue = _label(p["venue"])
    route = p["route"]
    if not isinstance(route, list) or len(route) != 4:
        raise PacketError("route must contain four assets")
    route = [_label(a) for a in route]
    if route[0] != route[-1] or len(set(route[:3])) != 3:
        raise PacketError("route must return through three distinct assets")
    if not isinstance(p["books"], list) or len(p["books"]) != 3:
        raise PacketError("exactly three books are required")
    by_pair = {}
    for raw in p["books"]:
        _obj(raw, "venue base quote bid ask bid_size ask_size price_tick size_step "
                  "min_notional fee_bps observed_ms received_ms")
        if raw["venue"] != venue:
            raise PacketError("all books must come from the declared venue")
        key = frozenset((_label(raw["base"]), _label(raw["quote"])))
        if len(key) != 2 or key in by_pair:
            raise PacketError("duplicate or invalid pair")
        b = {k: _decimal(raw[k], positive=True) for k in
             ("bid", "ask", "bid_size", "ask_size", "price_tick", "size_step", "min_notional")}
        b.update({k: _uint(raw[k]) for k in ("observed_ms", "received_ms")})
        b.update(base=raw["base"], quote=raw["quote"], fee_bps=_decimal(raw["fee_bps"]))
        if any(b[k] % b["price_tick"] for k in ("bid", "ask")):
            raise PacketError("bid/ask is not on price tick")
        by_pair[key] = b
    try:
        books = [by_pair[frozenset(pair)] for pair in zip(route, route[1:])]
    except KeyError as exc:
        raise PacketError("missing route book") from exc
    cfg = {k: _uint(p[k]) for k in
           ("decision_ms", "max_age_ms", "max_skew_ms", "leg_latency_ms", "stress_latency_ms")}
    cfg.update({k: _decimal(p[k]) for k in ("stress_bps", "stress_fee_bps")})
    cfg.update(start_amount=_decimal(p["start_amount"], positive=True),
               participation=_decimal(p["participation"], positive=True))
    if (cfg["participation"] > 1 or cfg["stress_bps"] >= 10000
            or any(b["fee_bps"] + cfg["stress_fee_bps"] >= 10000 for b in books)):
        raise PacketError("participation must be <=1 and effective fee/price shocks <10000 bps")
    return route, books, cfg


def _wallet(balances):
    return {a: _s(v) for a, v in sorted(balances.items()) if v}


def _scenario(route, books, c, adverse):
    balances = {a: Fraction(0) for a in route[:3]}
    start = route[0]
    balances[start] = c["start_amount"]
    shock = c["stress_bps"] / 10000 if adverse else Fraction(0)
    elapsed = c["leg_latency_ms"] + (c["stress_latency_ms"] if adverse else 0)
    steps, interruptions = [], []

    def blocked(reason):
        return {"state": "blocked", "reason": reason, "steps": steps,
                "conditional_balances": _wallet(balances), "conditional_net_start": None,
                "interruptions": interruptions}

    obs = [b["observed_ms"] for b in books]
    rx = [b["received_ms"] for b in books]
    if any(o > r or r > c["decision_ms"] for o, r in zip(obs, rx)):
        return blocked("future_or_impossible_timestamp")
    if max(obs) - min(obs) > c["max_skew_ms"] or max(rx) - min(rx) > c["max_skew_ms"]:
        return blocked("unsynchronized")
    if any(b["bid"] >= b["ask"] for b in books):
        return blocked("locked_or_crossed_book")
    for i, (src, dst, b) in enumerate(zip(route, route[1:], books), 1):
        at = c["decision_ms"] + i * elapsed
        if at - b["observed_ms"] > c["max_age_ms"]:
            return blocked("stale_at_assumed_fill")
        sell = b["base"] == src
        tick, step = b["price_tick"], b["size_step"]
        price = (_floor(b["bid"] * (1 - shock), tick) if sell
                 else _ceil(b["ask"] * (1 + shock), tick))
        if price <= 0:
            return blocked("nonpositive_stressed_price")
        size = _floor(balances[src] if sell else balances[src] / price, step)
        capacity = _floor(b["bid_size" if sell else "ask_size"] * c["participation"], step)
        if not size or size * price < b["min_notional"]:
            return blocked("below_step_or_min_notional")
        if size > capacity:
            return blocked("insufficient_haircut_depth")
        fee = (b["fee_bps"] + (c["stress_fee_bps"] if adverse else 0)) / 10000

        def amounts(qty):
            spent, gross = (qty, qty * price) if sell else (qty * price, qty)
            return spent, gross * (1 - fee)

        half = _floor(size / 2, step)
        partial = balances.copy()
        paid, obtained = amounts(half)
        partial[src] -= paid
        partial[dst] += obtained
        interruptions.append({"leg": i, "no_fill_stop": _wallet(balances),
                              "partial_base_size": _s(half), "partial_stop": _wallet(partial)})
        paid, obtained = amounts(size)
        balances[src] -= paid
        balances[dst] += obtained
        steps.append({"leg": i, "from": src, "to": dst, "side": "sell_bid" if sell else "buy_ask",
                      "at_ms": at, "price": _s(price), "base_size": _s(size),
                      "capacity_base": _s(capacity), "spent": _s(paid), "received_net": _s(obtained)})
    return {"state": "conditional_completion", "reason": None, "steps": steps,
            "conditional_balances": _wallet(balances),
            "conditional_net_start": _s(balances[start] - c["start_amount"]),
            "interruptions": interruptions}


def evaluate(packet):
    """Evaluate one synthetic, same-venue route; a feasible quote is never a fill."""
    route, books, cfg = _parse(packet)
    nominal = _scenario(route, books, cfg, False)
    adverse = _scenario(route, books, cfg, True)
    positive = all(x["state"] == "conditional_completion" and Fraction(x["conditional_net_start"]) > 0
                   for x in (nominal, adverse))
    return {"mode": "offline_synthetic_only", "route": route, "start_asset": route[0],
            "start_amount": _s(cfg["start_amount"]), "nominal": nominal, "adverse": adverse,
            "verdict": "positive_under_stated_assumptions_only" if positive else "not_feasible_or_not_positive",
            "actual_fills": 0, "win_rate": None}


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise PacketError(f"duplicate key: {key}")
        obj[key] = value
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="local synthetic JSON packet, 64 KiB maximum")
    path = parser.parse_args(argv).packet
    try:
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise PacketError("packet exceeds 64 KiB")
        result = evaluate(json.loads(raw, object_pairs_hook=_unique))
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        print(f"Invalid synthetic packet: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
