"""Offline tests of mark-only high-leverage sensitivity; no exchange account."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tradebot.high_leverage_stress import diagnose, main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/high_leverage_synthetic.json"


def _packet():
    return json.loads(EXAMPLE.read_text())


def _one(lev, **changes):
    p = _packet()
    p["leverage_cases"] = [lev]
    p.update(changes)
    return p


def test_frozen_stress_20_30_100_200_keep_missing_and_unquantified_outcomes():
    r = diagnose(_packet())
    assert r["venue_orders"] == 0 and r["win_rate"] is None and r["realized_net_quote"] is None
    assert not r["automatic_promotion"] and not r["measured_market_performance"]
    assert r["currency"] == "normalized-fictional-units"
    a, b, c, d = r["cases"]
    assert [x["leverage"] for x in (a, b, c, d)] == [20, 30, 100, 200]
    assert a["hypothetical_entry_notional_quote"] == 200_000
    assert b["hypothetical_entry_notional_quote"] == 300_000
    assert c["hypothetical_entry_notional_quote"] == 1_000_000
    assert d["hypothetical_entry_notional_quote"] == 2_000_000
    assert a["records"][4]["status"] == "healthy-at-sample-only"
    assert a["records"][5]["status"] == "possible-liquidation"
    assert b["records"][3]["status"] == "healthy-at-sample-only"
    assert b["records"][4]["status"] == "possible-liquidation"
    assert c["records"][1]["status"] == "possible-liquidation"
    assert c["records"][2]["status"] == "not-assessed"
    assert d["records"][0]["status"] == "rejected"
    assert d["stop_reason"] == "maintenance-and-cost-exceed-initial-margin"
    for case in r["cases"]:
        assert len(case["records"]) == 7
        assert case["records"][6]["status"] == "not-assessed"
        assert case["realized_net_quote"] is None and not case["liquidation_outcome_known"]


def test_mark_cost_and_tier_math_round_conservatively():
    p = _one(100)
    r = diagnose(p)["cases"][0]["records"][1]
    assert r["mark_notional_quote"] == 998_000 and r["unrealized_mark_pnl_quote"] == -2000
    assert r["maintenance_quote"] == 4990
    assert r["entry_cost_quote"] == 1500 and r["closing_cost_reserve_quote"] == 1497
    assert r["funding_debit_quote"] == 20
    assert r["marked_collateral_after_entry_and_funding_quote"] == 6480
    assert r["excess_over_maintenance_and_close_reserve_quote"] == -7
    # Explicitly show no assumption that the 0.2% decrease must survive: costs matter.


def test_entry_costs_and_maintenance_equal_initial_collateral_fail_closed():
    p = _one(100)
    p["terms"].update(entry_fee_bps=25, closing_fee_bps=25, slippage_bps=0)
    r = diagnose(p)["cases"][0]
    assert r["status"] == "entry-rejected"
    assert r["records"][0]["excess_over_maintenance_and_close_reserve_quote"] == 0


@pytest.mark.parametrize("field", ["mark_bps", "funding_debit_quote"])
def test_missing_mark_or_funding_latches_unknown_even_when_recovered(field):
    p = _one(20)
    p["marks"][1][field] = None
    r = diagnose(p)["cases"][0]
    assert r["records"][1]["reason"] == "missing-mark-or-funding"
    assert r["records"][2]["status"] == "not-assessed"
    assert r["realized_net_quote"] is None


def test_gap_not_backfilled_and_decreasing_funding_stops():
    p = _one(20)
    p["marks"][1]["time_ms"] += 1
    r = diagnose(p)["cases"][0]
    assert r["stop_reason"] == "gap-or-reversed-mark-time"
    assert r["records"][2]["status"] == "not-assessed"
    p = _one(20)
    p["marks"][2]["funding_debit_quote"] = 1
    r = diagnose(p)["cases"][0]
    assert r["stop_reason"] == "funding-debit-not-reconciled"


@pytest.mark.parametrize("terms", [None, {"max_leverage": None}, {"closing_fee_bps": None},
                                     {"tiers": [{"notional_cap_quote": None, "max_leverage": 200,
                                                 "maintenance_bps": 50}]}])
def test_unknown_terms_never_pass(terms):
    p = _one(20)
    p["terms"] = None if terms is None else p["terms"] | terms
    report = diagnose(p)
    assert not report["explicit_hypothetical_terms"]
    assert report["cases"][0]["status"] == "entry-rejected"


def test_arbitrary_higher_cap_is_hypothetical_and_requires_low_enough_terms():
    p = _one(500)
    assert diagnose(p)["cases"][0]["stop_reason"] == "hypothetical-cap-exceeded"
    # Invented terms solely to exercise the calculator above 200x.
    p["terms"].update(max_leverage=500, entry_fee_bps=0, closing_fee_bps=0, slippage_bps=0,
                      tiers=[{"notional_cap_quote": 6_000_000, "max_leverage": 500,
                              "maintenance_bps": 1}])
    r = diagnose(p)["cases"][0]
    assert r["records"][0]["status"] == "healthy-at-sample-only"
    assert r["records"][1]["status"] == "possible-liquidation"
    assert r["records"][1]["reason"] == "insolvent-at-mark"


def test_tier_overflow_and_leverage_changes_are_not_automatically_resized():
    p = _one(100)
    p["collateral_quote"] = 60_000
    assert diagnose(p)["cases"][0]["stop_reason"] == "position-outside-declared-tiers"
    p = _one(100)
    p["collateral_quote"] = 49_000
    p["marks"][1]["mark_bps"] = 10_500
    # At entry within declared tier but too costly at 1% maintenance; choose hypothetical low MM.
    p["terms"]["tiers"][1]["maintenance_bps"] = 50
    r = diagnose(p)["cases"][0]
    assert r["records"][0]["status"] == "healthy-at-sample-only"
    assert r["records"][1]["reason"] == "position-outside-declared-tiers"
    p = _one(30)
    p["terms"]["tiers"] = [{"notional_cap_quote": 310_000, "max_leverage": 50, "maintenance_bps": 50},
                          {"notional_cap_quote": 500_000, "max_leverage": 20, "maintenance_bps": 100}]
    p["marks"][1]["mark_bps"] = 11_000
    r = diagnose(p)["cases"][0]
    assert r["records"][1]["reason"] == "tier-leverage-limit"
    p["collateral_quote"] = 11_000
    assert diagnose(p)["cases"][0]["status"] == "entry-rejected"


def test_short_and_gap_insolvency_do_not_guess_a_liquidation_fill():
    p = _one(30, side="short")
    p["marks"][1]["mark_bps"] = 11_000
    r = diagnose(p)["cases"][0]
    assert r["records"][0]["status"] == "healthy-at-sample-only"
    breach = r["records"][1]
    assert breach["reason"] == "insolvent-at-mark"
    assert breach["margin_insolvency_warning"]
    assert breach["unrealized_mark_pnl_quote"] == -30_000
    assert r["realized_net_quote"] is None
    p["marks"] = p["marks"][:1]
    assert diagnose(p)["cases"][0]["status"] == "no-stop-at-reported-marks"


def test_bad_entry_marks_and_non_isolated_rejected():
    p = _one(20)
    p["marks"][0]["mark_bps"] = 9999
    assert diagnose(p)["cases"][0]["stop_reason"] == "entry-mark-or-funding-not-aligned"
    p["marks"][0]["mark_bps"] = 10_000
    p["marks"][0]["funding_debit_quote"] = 1
    assert diagnose(p)["cases"][0]["status"] == "entry-rejected"
    p["terms"]["margin_mode"] = "cross"
    with pytest.raises(ValueError):
        diagnose(p)


@pytest.mark.parametrize("patch", [{"kind": "venue"}, {"leverage_cases": [1001]},
                                  {"leverage_cases": [True]}, {"leverage_cases": [20,20]},
                                  {"side": "something"}, {"marks":[]}, {"leverage_cases":[]},
                                  {"collateral_quote":0}, {"cadence_ms":0}, {"key": "secret"}])
def test_bad_packet_rejected(patch):
    p = _packet() | patch
    with pytest.raises(ValueError):
        diagnose(p)


def test_bad_tier_order_and_mark_fields_rejected():
    p = _packet()
    p["terms"]["tiers"].reverse()
    with pytest.raises(ValueError):
        diagnose(p)
    p = _packet()
    p["terms"]["tiers"] = []
    with pytest.raises(ValueError):
        diagnose(p)
    p = _packet()
    p["marks"][0]["extra"] = 1
    with pytest.raises(ValueError):
        diagnose(p)
    p = _packet()
    p["marks"][0]["mark_bps"] = 0
    with pytest.raises(ValueError):
        diagnose(p)


def test_cli_real_subprocess_and_sanitized_errors(tmp_path, capsys):
    r = subprocess.run([sys.executable, "-m", "tradebot.high_leverage_stress", str(EXAMPLE)],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0 and json.loads(r.stdout) == diagnose(_packet())
    assert main([str(EXAMPLE)]) == 0
    capsys.readouterr()
    path = tmp_path / "wrong.json"
    path.write_text('{"sensitive-test-marker":1,"sensitive-test-marker":2}')
    with pytest.raises(SystemExit, match="2"):
        main([str(path)])
    captured = capsys.readouterr()
    assert not captured.out and "sensitive-test-marker" not in captured.err
    path.write_text("x" * 1_048_577)
    with pytest.raises(SystemExit, match="2"):
        main([str(path)])
    with pytest.raises(SystemExit, match="2"):
        main([str(tmp_path / "missing")])
