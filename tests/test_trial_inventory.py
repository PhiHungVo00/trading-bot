"""Selection bias tests; synthetic examples are not market performance claims."""
import json
import subprocess
import sys
from itertools import product

import pytest

from tradebot.trial_inventory import _rows, inventory


def synthetic(arms):
    return {"policies": list(arms), "cost_multipliers": [1]}, {"cases": [
        dict(policy=arm, cost_multiplier=1, wins=w, losses=n-w, break_even=0, closed_trades=n)
        for arm, (w, n) in arms.items()
    ]}


def test_best_of_many_pure_guesses_stays_descriptive():
    # Imagine registering every length-5 binary forecast before five fair coin flips.
    # All forecasts see the SAME realized path. One scores 100% on *every* path.
    paths = list(product((0, 1), repeat=5))
    for actual in paths:
        arms = {str(p): (sum(v == y for v, y in zip(p, actual)), 5) for p in paths}
        arms.update(cash=(0, 0), abstained=(0, 0))
        protocol, study = synthetic(arms)
        rows = _rows("regime-ensemble", study, protocol)
        assert len(rows) == 34
        scores = [r["wins"] for r in rows if r["closed"]]
        assert min(scores) == 0 and max(scores) == 5
        assert sum(r["wins"] for r in rows) == 80  # 80 of 160 guesses, not a new sample
        assert [r["win_rate"] for r in rows if not r["closed"]] == [None, None]


@pytest.mark.parametrize("damage", ["drop", "repeat", "unregistered", "negative", "sum", "roster"])
def test_do_not_drop_failures_or_count_rows_twice(damage):
    p, s = synthetic({"A": (4, 5), "B": (0, 5)})
    if damage == "drop":
        s["cases"].pop()
    elif damage == "repeat":
        s["cases"].append(s["cases"][0])
    elif damage == "unregistered":
        s["cases"][0]["policy"] = "C"
    elif damage == "negative":
        s["cases"][0]["losses"] = -1
    elif damage == "sum":
        s["cases"][0]["wins"] = 5
    else:
        p["policies"].append("A")
    with pytest.raises(ValueError):
        _rows("regime-ensemble", s, p)


def test_packaged_inventory_including_correlated_inputs_and_cash():
    d = inventory()
    assert list(d["registered_arms_per_family_including_comparators"].values()) == [4, 5, 5, 5]
    assert d["cells_including_cost_scenarios"] == 76
    assert len(d["exact_input_reuse"]) == 2
    assert all(len(x["families"]) == 4 for x in d["exact_input_reuse"].values())
    assert len(d["overlapping_input_windows_not_independent_replications"]) == 1
    assert not d["promotion_allowed"] and d["independent_prospective_observations"] == 0
    assert d["selection_adjusted_win_rate"] is None and d["program_wide_trial_count"] is None
    rows = [r for c in d["observations_by_family_and_input"].values() for cells in c.values() for r in cells]
    assert any(r["losses"] for r in rows)
    assert any(r["arm"] == "strict-evidence-cash" and r["win_rate"] is None for r in rows)


def test_module_entry_point_is_offline_json():
    result = subprocess.run([sys.executable, "-m", "tradebot.trial_inventory"],
                            check=True, capture_output=True, text=True)
    assert json.loads(result.stdout)["classification"] == "exploratory_only"
