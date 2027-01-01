"""Read-only inventory of four frozen development studies (not a strategy gate)."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import combinations, product

from .research_catalog import read_research_catalog

FAMILIES = ("exit-policy", "entry-filter", "selective-confidence", "regime-ensemble")
OTHER_REPORTS = {
    "stability": "SMA/leverage sensitivity grid; not included in the four-family count.",
    "holdout-2026": "Earlier frozen historical evaluation (including cash); not a new holdout.",
    "winrate-validation": "Diagnostics on existing cases; do not add its rows as new trials.",
    "prospective-audit": "Re-audit of historical rows; do not add 234 as new hypotheses.",
}


def _roster(family, protocol):
    if family == "exit-policy":
        return [p["name"] for p in protocol["policies"]]
    if family == "entry-filter":
        return [protocol["reference"], *(p["identifier"] for p in protocol["candidates"])]
    if family == "selective-confidence":
        return [protocol["reference"], *protocol["candidate_ids"]]
    return protocol["policies"]


def _rows(family, study, protocol):
    roster, costs = _roster(family, protocol), protocol["cost_multipliers"]
    expected = set(product(roster, costs))
    if len(expected) != len(roster) * len(costs) or not expected:
        raise ValueError("empty or duplicate registered arms/costs")
    rows, seen = [], set()
    for case in study["pooled_cases" if family == "selective-confidence" else "cases"]:
        arm = case["candidate" if family in {"entry-filter", "selective-confidence"} else "policy"]
        key = arm, case["cost_multiplier"]
        if key in seen or key not in expected:
            raise ValueError("duplicate or unregistered case")
        seen.add(key)
        n = case["closed" if family == "selective-confidence" else "closed_trades"]
        w, losses, ties = (case[k] for k in ("wins", "losses", "break_even"))
        if not all(type(x) is int and x >= 0 for x in (n, w, losses, ties)) or w + losses + ties != n:
            raise ValueError("inconsistent outcome counts")
        rows.append(dict(arm=arm, cost=key[1], closed=n, wins=w, losses=losses, break_even=ties,
                         win_rate=w / n if n else None))
    if seen != expected:
        raise ValueError("missing registered case")
    return rows


def _span(market):
    if "first_bar_open" not in market:  # pooled report: use same digest from another source
        return None
    duration = {"1h": timedelta(hours=1), "4h": timedelta(hours=4)}[market["interval"]]
    start = datetime.fromisoformat(market["first_bar_open"])
    end = datetime.fromisoformat(market["last_bar_open"]) + duration
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("invalid input window")
    return start, end


def inventory():
    """Read checksum-verified archives; no network, orders, pool of trades or winner."""
    studies, sources = {}, {}
    fingerprints = defaultdict(set)
    specs, spans = {}, {}
    for family in FAMILIES:
        report = read_research_catalog(family)
        sources[family] = report["report"]["source_url"]
        studies[family] = {}
        for artifact in report["artifacts"]:
            if artifact["format"] != "json":  # CSV projections are not new experiments
                continue
            data = artifact["data"]
            for study in data.get("studies", [data]):
                market = study.get("market", study)
                digest = market["dataset_sha256"]
                spec = tuple(market[k] for k in ("declared_venue", "symbol", "interval"))
                if digest in studies[family] or specs.setdefault(digest, spec) != spec:
                    raise ValueError("duplicate study or inconsistent cohort")
                span = _span(market)
                if span and spans.setdefault(digest, span) != span:
                    raise ValueError("inconsistent cohort window")
                studies[family][digest] = _rows(family, study, data["protocol"])
                fingerprints[digest].add(family)

    def window(span):
        return [edge.isoformat() for edge in span] if span else None

    overlaps = []
    for a, b in combinations(sorted(specs), 2):
        if specs[a][:2] == specs[b][:2] and a in spans and b in spans:
            shared = max(spans[a][0], spans[b][0]), min(spans[a][1], spans[b][1])
            if shared[0] < shared[1]:
                overlaps.append({"inputs": [a, b], "input_intersection_utc": window(shared)})

    return {
        "schema": "paper.development-trial-inventory.v1", "classification": "exploratory_only",
        "program_wide_trial_count": None, "selection_adjusted_win_rate": None,
        "independent_prospective_observations": 0, "promotion_allowed": False,
        "sources": sources, "other_packaged_reports": OTHER_REPORTS,
        "registered_arms_per_family_including_comparators": {
            f: len({r["arm"] for cohort in c.values() for r in cohort}) for f, c in studies.items()
        },
        "cells_including_cost_scenarios": sum(len(rows) for c in studies.values() for rows in c.values()),
        "exact_input_reuse": {d: {"families": sorted(f), "venue_symbol_interval": specs[d],
                                   "input_utc_half_open": window(spans.get(d))}
                             for d, f in fingerprints.items()},
        "overlapping_input_windows_not_independent_replications": overlaps,
        "observations_by_family_and_input": studies,
    }


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2, ensure_ascii=False, allow_nan=False))
