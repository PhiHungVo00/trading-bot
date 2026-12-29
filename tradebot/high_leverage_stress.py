"""Synthetic isolated-margin diagnostics; no exchange order, fill or realized P&L."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

Q = 10_000
ROOT = frozenset(("schema", "kind", "collateral_quote", "side", "leverage_cases", "terms", "cadence_ms", "marks"))
TERMS = frozenset(("margin_mode", "max_leverage", "entry_fee_bps", "closing_fee_bps", "slippage_bps", "tiers"))
TIER = frozenset(("notional_cap_quote", "max_leverage", "maintenance_bps"))
MARK = frozenset(("time_ms", "mark_bps", "funding_debit_quote"))


def _int(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError("integer outside diagnostic bounds")
    return n


def _shape(value, keys):
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError("invalid diagnostic fields")


def _ceil(n, d):
    return -(-n // d)


def _terms(terms):
    if terms is None:
        return False
    _shape(terms, TERMS)
    cap = terms["max_leverage"]
    if cap is not None:
        _int(cap, 1, 1000)
    for field in ("entry_fee_bps", "closing_fee_bps", "slippage_bps"):
        if terms[field] is not None:
            _int(terms[field], 0, 1000)
    if terms["margin_mode"] not in (None, "isolated"):
        raise ValueError("isolated synthetic model only")
    if any(terms[k] is None for k in TERMS):
        return False
    tiers = terms["tiers"]
    if not isinstance(tiers, list) or not 1 <= len(tiers) <= 100:
        raise ValueError("invalid tier count")
    last_cap, last_lev, last_mm = 0, cap, 0
    for tier in tiers:
        _shape(tier, TIER)
        if any(tier[k] is None for k in TIER):
            return False
        last_cap = _int(tier["notional_cap_quote"], last_cap + 1, 10**15)
        last_lev = _int(tier["max_leverage"], 1, last_lev)
        last_mm = _int(tier["maintenance_bps"], max(1, last_mm), Q)
    return True


def _tier(terms, value):
    for t in terms["tiers"]:
        if value <= t["notional_cap_quote"]:
            return t
    return None


def _mark(row):
    _shape(row, MARK)
    _int(row["time_ms"], 1, 2**53)
    if row["mark_bps"] is not None:
        _int(row["mark_bps"], 1, 1_000_000)
    if row["funding_debit_quote"] is not None:
        _int(row["funding_debit_quote"], 0, 10**15)


def _charges(terms, value):
    """Separate close cost and maintenance; both conservatively round upward."""
    t = _tier(terms, value)
    if t is None:
        return None
    closing = _ceil(value * (terms["closing_fee_bps"] + terms["slippage_bps"]), Q)
    mm = _ceil(value * t["maintenance_bps"], Q)
    return t, mm, closing


def _sample(terms, coll, lev, direction, entry_fee, mark, *, entry):
    """Sample mark only, not a fill or a promise that earlier unseen marks were safe."""
    n = coll * lev
    price = mark["mark_bps"]
    value = _ceil(n * price, Q)
    charges = _charges(terms, value)
    if charges is None:
        return {"status": "rejected" if entry else "unknown",
                "reason": "position-outside-declared-tiers"}
    tier, mm, closing = charges
    if lev > tier["max_leverage"]:
        return {"status": "rejected" if entry else "unknown",
                "reason": "tier-leverage-limit"}
    raw_pnl = direction * n * (price - Q) // Q
    funding = mark["funding_debit_quote"]
    equity = coll + raw_pnl - entry_fee - funding
    reserve = mm + closing
    result = {"status": "healthy-at-sample-only", "reason": None,
              "mark_bps": price, "mark_notional_quote": value,
              "maintenance_bps": tier["maintenance_bps"], "maintenance_quote": mm,
              "closing_cost_reserve_quote": closing, "entry_cost_quote": entry_fee,
              "funding_debit_quote": funding, "unrealized_mark_pnl_quote": raw_pnl,
              "marked_collateral_after_entry_and_funding_quote": equity,
              "excess_over_maintenance_and_close_reserve_quote": equity - reserve,
              "margin_insolvency_warning": equity <= 0}
    if equity <= reserve:
        result["status"] = "rejected" if entry else "possible-liquidation"
        result["reason"] = ("maintenance-and-cost-exceed-initial-margin" if entry else
                            "insolvent-at-mark" if equity <= 0 else "margin-screen-breach")
    return result


def _run(packet, terms_ok, lev):
    coll, terms = packet["collateral_quote"], packet["terms"]
    direction = 1 if packet["side"] == "long" else -1
    marks = packet["marks"]
    n = coll * lev
    result = {"leverage": lev, "hypothetical_entry_notional_quote": n,
              "isolated_collateral_quote": coll, "realized_net_quote": None, "win_rate": None,
              "liquidation_outcome_known": False, "records": []}
    stopped = None
    if not terms_ok:
        stopped = "missing-explicit-terms"
    elif lev > terms["max_leverage"]:
        stopped = "hypothetical-cap-exceeded"
    cost = _ceil(n * (terms["entry_fee_bps"] + terms["slippage_bps"]), Q) if stopped is None else None
    past_time, previous_debit = None, None
    for index, row in enumerate(marks):
        record = {"sample": index, "time_ms": row["time_ms"]}
        if stopped is not None:
            # First rejected configuration is explicit; later data do not revive it.
            record.update(status="rejected" if index == 0 else "not-assessed", reason=stopped)
        else:
            reason = None
            if row["mark_bps"] is None or row["funding_debit_quote"] is None:
                reason = "missing-mark-or-funding"
            elif index == 0:
                if row["mark_bps"] != Q or row["funding_debit_quote"] != 0:
                    reason = "entry-mark-or-funding-not-aligned"
            elif row["time_ms"] != past_time + packet["cadence_ms"]:
                reason = "gap-or-reversed-mark-time"
            elif row["funding_debit_quote"] < previous_debit:
                reason = "funding-debit-not-reconciled"
            if reason:
                record.update(status="rejected" if index == 0 else "unknown", reason=reason)
            else:
                record.update(_sample(terms, coll, lev, direction, cost, row, entry=index == 0))
            if record["status"] != "healthy-at-sample-only":
                stopped = record["reason"]
            else:
                past_time, previous_debit = row["time_ms"], row["funding_debit_quote"]
        result["records"].append(record)
    result["stop_reason"] = stopped
    result["status"] = "no-stop-at-reported-marks" if stopped is None else (
        "entry-rejected" if result["records"][0]["status"] == "rejected" else "outcome-unknown")
    return result


def diagnose(packet):
    _shape(packet, ROOT)
    if packet["schema"] != "high-leverage-stress/1" or packet["kind"] != "synthetic":
        raise ValueError("only synthetic diagnostics permitted")
    _int(packet["collateral_quote"], 1, 10**9)
    _int(packet["cadence_ms"], 1, 86_400_000)
    if packet["side"] not in ("long", "short"):
        raise ValueError("unknown synthetic side")
    leverages, marks = packet["leverage_cases"], packet["marks"]
    if not isinstance(leverages, list) or not 1 <= len(leverages) <= 100:
        raise ValueError("invalid leverage cases")
    for lev in leverages:
        _int(lev, 1, 1000)
    if len(set(leverages)) != len(leverages):
        raise ValueError("duplicate leverage cases")
    if not isinstance(marks, list) or not 1 <= len(marks) <= 1000:
        raise ValueError("invalid mark sequence length")
    for row in marks:
        _mark(row)
    terms_ok = _terms(packet["terms"])
    return {"kind": "synthetic", "schema": packet["schema"], "side": packet["side"],
            "currency": "normalized-fictional-units", "explicit_hypothetical_terms": terms_ok,
            "cases": [_run(packet, terms_ok, lev) for lev in leverages],
            "measured_market_performance": False, "automatic_promotion": False,
            "venue_orders": 0, "win_rate": None, "realized_net_quote": None}


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate diagnostic keys")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="synthetic isolated-margin case, not venue data")
    args = parser.parse_args(argv)
    try:
        with args.file.open("rb") as f:
            raw = f.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("diagnostic input exceeds cap")
        report = diagnose(json.loads(raw, object_pairs_hook=_unique))
    except (OSError, ValueError, UnicodeError, RecursionError):
        parser.exit(2, "invalid synthetic leverage diagnostic input\n")
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
