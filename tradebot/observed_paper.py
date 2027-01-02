"""Audit already-reconciled paper aggregates, never fetch quotes or simulate fills."""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = frozenset(
    "schema kind source_status receipt_sha256 ledger_sha256 frozen start end asof slot_seconds "
    "seen_slots exposed_slots halts roster_count positions".split()
)
POS = frozenset("id state entry valued gross fee slippage funding".split())
MIN_CLOSES = 100
MIN_DAYS = 30
DAY = 86400


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _integer(value, name, low=0):
    _require(type(value) is int and low <= value <= 2**63 - 1, f"invalid integer: {name}")
    return value


def _keys(obj, expected):
    _require(isinstance(obj, dict) and obj.keys() == expected, "missing or unknown fields")


def _measure(net):
    n = len(net)
    wins, ties = sum(x > 0 for x in net), net.count(0)
    return {
        "closed": n, "wins": wins, "ties": ties, "losses": n - wins - ties,
        "net": sum(net), "win_rate": wins / n if n else None,
        "all_won": wins == n if n else None,
        "iid95_lower_if_all_won": 0.05 ** (1 / n) if n and wins == n else None,
    }


def audit(data):
    """Summarize one frozen window; all monetary inputs are integer quote minor units."""
    _keys(data, ROOT)
    _require(data["schema"] == "toobit-local-paper-report/1", "unsupported schema")
    _require(data["kind"] in ("synthetic", "unverified-local-paper"), "unsupported evidence kind")
    _require(data["source_status"] in ("locally_reconciled", "unavailable", "unresolved_units_or_sequence"),
             "unsupported source status")
    for key in ("receipt_sha256", "ledger_sha256"):
        _require(isinstance(data[key], str) and re.fullmatch("[0-9a-f]{64}", data[key]),
                 f"invalid digest: {key}")
    for key in "frozen start end asof slot_seconds seen_slots exposed_slots halts roster_count".split():
        _integer(data[key], key)
    start, end, step = data["start"], data["end"], data["slot_seconds"]
    _require(end > start and step > 0 and (end - start) % step == 0, "unaligned observation grid")
    slots = (end - start) // step
    seen, exposed = data["seen_slots"], data["exposed_slots"]
    _require(exposed <= seen <= slots, "inconsistent coverage counts")
    _require(isinstance(data["positions"], list), "positions must be a list")
    issues = []
    if data["source_status"] != "locally_reconciled":
        issues.append("source_unavailable_or_unresolved")
    if data["frozen"] >= start:
        issues.append("not_frozen_before_start")
    if data["asof"] < end or end - start < MIN_DAYS * DAY:
        issues.append("incomplete_or_short_window")
    if seen < slots:
        issues.append("missing_slots")
    if data["halts"]:
        issues.append("reported_halt")
    if data["roster_count"] != len(data["positions"]):
        issues.append("roster_count_mismatch")
    ids = set()
    groups = {"closed": [[], []], "terminal": [[], []], "open": [[], []]}
    unmarked = 0
    intervals = []
    for row in data["positions"]:
        _keys(row, POS)
        i, state = row["id"], row["state"]
        _require(isinstance(i, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", i) and i not in ids,
                 "invalid or duplicate position ID")
        ids.add(i)
        _require(isinstance(state, str) and state in groups, "unknown position state")
        a, b = _integer(row["entry"], "entry"), _integer(row["valued"], "valued")
        _require(start <= a < b <= end and (state == "closed" or b == end),
                 "position outside window or not marked at boundary")
        intervals.append((a, b))
        fee = _integer(row["fee"], "fee") + _integer(row["slippage"], "slippage")
        funding = _integer(row["funding"], "funding", -(2**63))
        if state == "open" and row["gross"] is None:
            unmarked += 1
            continue
        gross = _integer(row["gross"], "gross", -(2**63))
        groups[state][0].append(gross - fee - funding)
        groups[state][1].append(gross - 2 * fee - funding - max(0, funding))
    opened = len(groups["open"][0]) + unmarked
    terminal = len(groups["terminal"][0])
    if opened or terminal:
        issues.append("open_or_forced_boundary_positions")
    if unmarked:
        issues.append("missing_open_mark")
    if ids and not exposed:
        issues.append("no_exposure_reported_for_positions")
    # One net position per instrument: do not inflate wins by relabelling concurrent legs.
    last_end, last_slot, measured_exposure = start, 0, 0
    for a, b in sorted(intervals):
        if a < last_end and "overlapping_positions" not in issues:
            issues.append("overlapping_positions")
        lo, hi = (a - start) // step, (b - start + step - 1) // step
        measured_exposure += max(0, hi - max(lo, last_slot))
        last_end, last_slot = max(last_end, b), max(last_slot, hi)
    if measured_exposure != exposed:
        issues.append("exposure_ledger_mismatch")
    nominal, stressed = map(_measure, groups["closed"])
    n = nominal["closed"]
    if issues:
        status = "blocked"
    elif n == 0:
        status = "no_closures"
    elif n < MIN_CLOSES or 10 * exposed < slots:
        status = "insufficient_sample_or_coverage"
    elif not (nominal["all_won"] and stressed["all_won"]):
        status = "not_perfect_after_costs"
    else:
        status = "observed_only_pending_independent_review"
    complete = not unmarked and not (set(issues) - {"open_or_forced_boundary_positions"})
    return {
        "status": status, "blockers": issues, "kind": data["kind"],
        "independent_verification": "required_not_performed", "promotion": False,
        "receipt_sha256": data["receipt_sha256"], "ledger_sha256": data["ledger_sha256"],
        "source_status": data["source_status"], "frozen": data["frozen"], "start": start, "end": end,
        "asof": data["asof"], "slot_seconds": step, "expected_slots": slots, "seen_slots": seen, "missing_slots": slots - seen,
        "exposed_slots": exposed, "position_implied_exposed_slots": measured_exposure,
        "exposure_coverage": exposed / slots, "halts": data["halts"],
        "roster_count": data["roster_count"], "reported_positions": len(ids),
        "nonterminal": {"nominal": nominal, "double_cost_same_fills": stressed},
        "open_positions": opened, "forced_terminal_positions": terminal, "unmarked": unmarked,
        "open_marked_net": None if unmarked else [sum(v) for v in groups["open"]],
        "forced_terminal_net": [sum(v) for v in groups["terminal"]],
        "ledger_net_including_marks": [
            sum(sum(v[k]) for v in groups.values()) for k in (0, 1)
        ] if complete else None,
    }


def _unique(pairs):
    obj = dict(pairs)
    _require(len(pairs) == len(obj), "duplicate JSON key")
    return obj


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path, help="private reconciled JSON; no network access")
    args = p.parse_args(argv)
    try:
        data = json.loads(args.report.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        print(json.dumps(audit(data), ensure_ascii=True, allow_nan=False, sort_keys=True))
    except (OSError, ValueError) as exc:
        print(f"invalid report: {exc}", file=sys.stderr)
        return 2
    return 0  # valid descriptive report, NOT a promotion signal


if __name__ == "__main__":
    raise SystemExit(main())
