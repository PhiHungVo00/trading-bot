"""Offline USD-M market-condition diagnostics; never a signal or order interface."""
from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import re
import sys

from .orderbook import DepthSnapshot, estimate_taker_fill

SCHEMA = "tradebot.market-conditions.v1"
_BPS = Decimal(10000)
_NUMBER = re.compile(r"-?[0-9]{1,24}(?:\.[0-9]{1,18})?", re.ASCII)
_OBS = ("last", "mark", "index", "funding", "open_interest", "previous_open_interest", "usdt_usd")
_MAX_FILE = 1024 * 1024


def _object(x, required, optional=()):
    if not isinstance(x, dict) or set(required) - x.keys() or x.keys() - set(required) - set(optional):
        raise ValueError("missing or unexpected fields")
    return x


def _number(x, *, minimum=Decimal(0), maximum=Decimal("1e24"), positive=False):
    if type(x) is not str or _NUMBER.fullmatch(x) is None:
        raise ValueError("expected bounded fixed-point decimal string")
    d = Decimal(x)
    if d < minimum or d > maximum or (positive and d == 0):
        raise ValueError("decimal outside permitted range")
    return d


def _int(x, maximum):
    if type(x) is not int or not 1 <= x <= maximum:
        raise ValueError("integer outside permitted range")
    return x


def _timestamp(x):
    return _int(x, 10**14 - 1)


def _age(observed, received, decision):
    observed, received = _timestamp(observed), _timestamp(received)
    if not observed <= received <= decision:
        raise ValueError("future or inconsistent observation timestamp")
    return decision - observed


def _reading(x, key, decision, max_age):
    if x is None:
        return None, "missing", None
    _object(x, ("value", "observed_ms", "received_ms"))
    value = _number(x["value"], minimum=Decimal(-1) if key == "funding" else Decimal(0),
                    maximum=Decimal(1) if key == "funding" else Decimal("1e24"),
                    positive=key in ("last", "mark", "index", "usdt_usd"))
    age = _age(x["observed_ms"], x["received_ms"], decision)
    # An older OI reading is deliberately not considered current. It is only
    # accepted as a historical comparator (same asset units, max 24h old).
    limit = 86_400_000 if key in ("previous_open_interest", "funding") else max_age
    return (value, "available", age) if age <= limit else (None, "stale", age)


def _book_result(book, symbol, decision, max_age, amount, fee, fraction):
    if book is None:
        return None, "missing"
    _object(book, ("update_id", "event_ms", "transaction_ms", "received_ms", "bids", "asks"))
    snap = DepthSnapshot(symbol=symbol, **book)
    age = _age(snap.transaction_ms, snap.received_ms, decision)
    if age > max_age:
        return None, "stale"
    bid, ask = snap.bids[0][0], snap.asks[0][0]
    mid = (ask + bid) / 2
    # Symmetric band around mid. Only displayed depth: no fill promises.
    band = Decimal("0.0025") * mid
    bid_depth = sum((qty for price, qty in snap.bids if mid - price <= band), Decimal(0))
    ask_depth = sum((qty for price, qty in snap.asks if price - mid <= band), Decimal(0))
    buy, sell = [estimate_taker_fill(snap, side, amount, decision_ms=decision, fee_bps=fee,
                                     liquidity_fraction=fraction, max_age_ms=max_age)
                 for side in ("buy", "sell")]
    total = bid_depth + ask_depth
    cost = -(buy.net_quote_cashflow + sell.net_quote_cashflow) if buy.complete and sell.complete else None
    def fill(x):
        return dict(filled=x.filled, remaining=x.remaining, vwap=x.vwap,
                    notional_quote=x.notional, fee_quote=x.fee, complete=x.complete)
    return dict(age_ms=age, update_id=snap.update_id, mid=mid, spread_bps=(ask-bid)/mid*_BPS,
                visible_bid_base_25bps=bid_depth, visible_ask_base_25bps=ask_depth,
                visible_imbalance_25bps=(bid_depth-ask_depth)/total if total else None,
                buy_estimate=fill(buy), sell_estimate=fill(sell),
                same_snapshot_roundtrip_cost_quote=cost,
                same_snapshot_roundtrip_cost_bps=cost/(mid*amount)*_BPS if cost is not None else None), "available"


def _amm_result(pool, decision, max_age):
    if pool is None:
        return None, "missing"
    _object(pool, ("observed_ms", "received_ms", "reserve_in", "reserve_out", "amount_in", "fee_bps"),
            ("gas_in",))
    age = _age(pool["observed_ms"], pool["received_ms"], decision)
    ri, ro, amount = (_number(pool[x], positive=True) for x in ("reserve_in","reserve_out","amount_in"))
    fee = _number(pool["fee_bps"], maximum=Decimal("9999.999999999999999999"))
    gas = _number(pool["gas_in"]) if pool.get("gas_in") is not None else None
    if age > max_age:
        return None, "stale"
    effective = amount * (1-fee/_BPS)
    amount_out = ro * effective / (ri + effective)
    reference_out = amount * ro / ri
    # Pure curve loss disregards swap fees; all-in shortfall includes fee.
    curve_only_out = ro * amount / (ri+amount)
    return dict(age_ms=age, amount_out=amount_out, reference_out=reference_out,
                curve_only_output_shortfall_bps=(1-curve_only_out/reference_out)*_BPS,
                fee_in=amount-effective,
                fee_and_impact_shortfall_bps=(1-amount_out/reference_out)*_BPS,
                gas_in=gas,
                fee_impact_gas_shortfall_bps=(1-amount_out/((amount+gas)*ro/ri))*_BPS
                if gas is not None else None), "available"


def diagnose(packet: dict) -> dict:
    """All calculations use only bounded, already-received observations from the packet.

    Data and identity labels are declarations, not authenticated public data.
    A snapshot sweep is a scenario; this module never decides, places or fills a trade.
    """
    _object(packet, ("schema", "data_source", "symbol", "decision_ms", "quantity_base", "fee_bps",
                     "liquidity_fraction"), ("max_age_ms", "book", "observations", "amm_v2_scenario"))
    if packet["schema"] != SCHEMA or packet["data_source"] not in ("synthetic", "submitted_public"):
        raise ValueError("unsupported schema or declared data source")
    symbol = packet["symbol"]
    if type(symbol) is not str or not re.fullmatch(r"[A-Z0-9]{1,24}USDT", symbol, re.ASCII):
        raise ValueError("expected exact uppercase USDT-M perpetual symbol")
    decision = _timestamp(packet["decision_ms"])
    max_age = _int(packet.get("max_age_ms", 5000), 60000)
    qty = _number(packet["quantity_base"], positive=True)
    fee = _number(packet["fee_bps"], maximum=Decimal("9999.999999999999999999"))
    fraction = _number(packet["liquidity_fraction"], maximum=Decimal(1))
    readings = _object(packet.get("observations", {}), (), _OBS)
    values, evidence = {}, {}
    for key in _OBS:
        value, state, age = _reading(readings.get(key), key, decision, max_age)
        values[key] = value
        evidence[key] = dict(state=state, age_ms=age)
    oi, previous = values["open_interest"], values["previous_open_interest"]
    if oi is not None and previous is not None:
        if readings["previous_open_interest"]["observed_ms"] >= readings["open_interest"]["observed_ms"]:
            raise ValueError("previous OI must precede current OI")
    with localcontext() as ctx:
        ctx.prec = 128
        book, book_status = _book_result(packet.get("book"), symbol, decision, max_age, qty, fee, fraction)
        amm, amm_status = _amm_result(packet.get("amm_v2_scenario"), decision, max_age)
        mark, index, last, funding, peg = (values[x] for x in ("mark","index","last","funding","usdt_usd"))
        # Positive funding is an outflow for long, inflow for short. Not a forecast.
        hypothetical = qty*mark*funding if mark is not None and funding is not None else None
        metrics = dict(mark_index_basis_bps=(mark/index-1)*_BPS if mark is not None and index is not None else None,
                       last_index_basis_bps=(last/index-1)*_BPS if last is not None and index is not None else None,
                       last_mark_basis_bps=(last/mark-1)*_BPS if last is not None and mark is not None else None,
                       funding_last_observed_bps=funding*_BPS if funding is not None else None,
                       one_funding_scenario_long_outflow_quote=hypothetical,
                       one_funding_scenario_short_outflow_quote=-hypothetical if hypothetical is not None else None,
                       open_interest_base=oi,
                       change_open_interest_base_pct=(oi/previous-1)*100
                       if oi is not None and previous is not None and previous > 0 else None,
                       usdt_peg_deviation_bps=(peg-1)*_BPS if peg is not None else None)
    return dict(schema=SCHEMA, money="simulated", exchange_orders=False, venue="binance-usdm",
                symbol=symbol, decision_ms=decision, declared_source=packet["data_source"],
                input_authenticated=False, quantity_base=qty, fee_bps=fee, liquidity_fraction=fraction,
                metrics=metrics, observations=evidence, book_state=book_status, book=book,
                amm_v2_state=amm_status, amm_v2_scenario=amm,
                unmeasured_risks=["complete_liquidation_flow","queue_position","fill_latency",
                                  "MEV","oracle_integrity","bridge_security","venue_solvency"],
                limitations="Point-in-time cost scenarios only; no signal, opportunity ranking, or execution guarantee.")


def _pairs(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("duplicate JSON field")
        obj[key] = val
    return obj


def _read(path):
    with Path(path).open("rb") as f:
        raw = f.read(_MAX_FILE+1)
    if len(raw) > _MAX_FILE:
        raise ValueError("diagnostic packet exceeds 1 MiB")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs), hashlib.sha256(raw).hexdigest()


def _serialize(x):
    if isinstance(x, Decimal):
        return format(x, "f")
    raise TypeError("unsupported diagnostic value")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="saved point-in-time JSON observations")
    args = parser.parse_args(argv)
    try:
        payload, digest = _read(args.packet)
        print(json.dumps({**diagnose(payload), "input_sha256": digest}, default=_serialize, allow_nan=False,
                         indent=2, sort_keys=True))
    except (ValueError, TypeError, OSError, RecursionError):
        print("market diagnostics: invalid, inconsistent or unavailable input packet", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
