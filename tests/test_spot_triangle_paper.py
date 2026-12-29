"""Offline contract and process-level checks for synchronized three-leg spot."""
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from tradebot.spot_triangle_paper import PacketError, evaluate, main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "spot_triangle_synthetic.json"


@pytest.fixture
def packet():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_side_fee_stress_and_dust(packet):
    report = evaluate(packet)
    nominal, stressed = report["nominal"], report["adverse"]
    assert [s["side"] for s in nominal["steps"]] == ["buy_ask", "buy_ask", "sell_bid"]
    assert nominal["steps"][0]["received_net"] == "99.9"
    assert nominal["steps"][1]["received_net"] == "49.90005"
    assert nominal["steps"][2]["base_size"] == "49.9"
    assert Fraction(nominal["conditional_net_start"]) == Fraction("2.485511")
    assert nominal["conditional_balances"]["BETA"] == "0.00005"
    assert Fraction(stressed["conditional_net_start"]) < 0
    assert report["verdict"] == "not_feasible_or_not_positive"
    assert report["win_rate"] is None and report["actual_fills"] == 0


def test_reverse_route_not_inverse_of_gross_midpoint(packet):
    packet["route"] = ["CASH", "BETA", "ALPHA", "CASH"]
    report = evaluate(packet)["nominal"]
    assert [s["side"] for s in report["steps"]] == ["buy_ask", "sell_bid", "sell_bid"]
    assert Fraction(report["conditional_net_start"]) < 0


def test_positive_is_only_conditional_and_no_fill_is_possible(packet):
    packet["books"][2].update(bid="21", ask="21.03")
    out = evaluate(packet)
    assert out["verdict"] == "positive_under_stated_assumptions_only"
    assert not out["actual_fills"] and out["win_rate"] is None
    halt = out["nominal"]["interruptions"]
    assert halt[0]["no_fill_stop"] == {"CASH": "1000"}
    assert halt[1]["no_fill_stop"] == {"ALPHA": "99.9"}
    assert halt[0]["partial_stop"] == {"ALPHA": "49.95", "CASH": "500"}
    assert "BETA" in halt[2]["no_fill_stop"]  # no guaranteed reversal at a quoted price


@pytest.mark.parametrize(("patch", "reason"), [
    ({"bid": "2.01"}, "locked_or_crossed_book"),
    ({"bid": "2"}, "locked_or_crossed_book"),
    ({"observed_ms": 9999}, "future_or_impossible_timestamp"),
    ({"received_ms": 1021}, "future_or_impossible_timestamp"),
    ({"observed_ms": 985}, "unsynchronized"),
    ({"received_ms": 997, "observed_ms": 997}, "unsynchronized"),
    ({"min_notional": "1000"}, "below_step_or_min_notional"),
    ({"size_step": "200"}, "below_step_or_min_notional"),
    ({"ask_size": "80"}, "insufficient_haircut_depth"),
])
def test_rejects_bad_execution_assumptions(packet, patch, reason):
    packet["books"][1].update(patch)
    out = evaluate(packet)
    assert out["nominal"]["reason"] == reason
    assert out["nominal"]["conditional_net_start"] is None
    assert out["verdict"] == "not_feasible_or_not_positive"


def test_stress_clock_can_expire_leg_three_without_future_quotes(packet):
    packet.update(max_age_ms=80)
    report = evaluate(packet)
    assert len(report["nominal"]["steps"]) == 3
    assert report["adverse"]["reason"] == "stale_at_assumed_fill"
    assert len(report["adverse"]["steps"]) == 2
    assert report["adverse"]["conditional_balances"] != {"CASH": "1000"}


def test_stress_ticks_round_against_traveller(packet):
    steps = evaluate(packet)["adverse"]["steps"]
    assert [s["price"] for s in steps] == ["10.01", "2.01", "20.08"]


def test_capacity_uses_correct_side_and_preserves_earlier_inventory(packet):
    packet["books"][2].update(bid_size="49.9", ask_size="99999")
    n = evaluate(packet)["nominal"]
    assert n["reason"] == "insufficient_haircut_depth"
    assert n["conditional_balances"] == {"BETA": "49.90005"}


def test_start_dust_not_lost_intermediate_dust_not_counted(packet):
    packet.update(start_amount="1000.00004")
    out = evaluate(packet)["nominal"]
    assert out["conditional_net_start"] == "2.485511"
    assert Fraction(out["conditional_balances"]["CASH"]) == Fraction("1002.485551")


@pytest.mark.parametrize(("field", "value"), [
    ("fee_bps", "9999"), ("ask", "2.0001"), ("bid", "-1"), ("min_notional", 3),
    ("ask_size", "NaN"), ("venue", "OTHER"), ("base", "CASH"), ("observed_ms", True),
])
def test_invalid_quote_schema(packet, field, value):
    packet["books"][1][field] = value
    with pytest.raises(PacketError):
        evaluate(packet)


@pytest.mark.parametrize(("field", "value"), [
    ("kind", "live"), ("participation", "1.01"), ("max_skew_ms", -1), ("stress_bps", "10000"),
    ("route", ["CASH", "ABC", "ZZZ", "Q"]), ("route", ["CASH", "ABC", "Q", "CASH"]),
    ("books", []), ("route", "ABC"), ("start_amount", "0"),
])
def test_invalid_packet_schema(packet, field, value):
    packet[field] = value
    with pytest.raises(PacketError):
        evaluate(packet)


def test_stressed_zero_price_not_a_fill(packet):
    packet["stress_bps"] = "9999"
    packet["books"][0].update(min_notional="0.0001")
    packet["books"][1].update(min_notional="0.0001")
    assert evaluate(packet)["adverse"]["reason"] == "nonpositive_stressed_price"


def test_cli_actual_entrypoint_and_bad_input(tmp_path, capsys):
    actual = subprocess.run([sys.executable, "-m", "tradebot.spot_triangle_paper", str(EXAMPLE)],
                            cwd=ROOT, capture_output=True, text=True, check=True)
    assert json.loads(actual.stdout)["nominal"]["conditional_net_start"] == "2.485511"
    bad = tmp_path / "bad.json"
    for contents in [b'{"a":1,"a":2}', b" " * 65537, b"{}", b"\xff"]:
        bad.write_bytes(contents)
        assert main([str(bad)]) == 2
        assert "Invalid synthetic packet" in capsys.readouterr().err
    assert main([str(tmp_path / "no.json")]) == 2

def test_nominal_friction_turns_gross_gain_into_loss(packet):
    packet["books"][2].update(bid="20.03", ask="20.06")
    result = evaluate(packet)
    assert Fraction("20.03") / (10 * 2) > 1  # idealized gross cross-rate
    assert Fraction(result["nominal"]["conditional_net_start"]) < 0
    assert result["verdict"] == "not_feasible_or_not_positive"


def test_unsorted_books_use_identity_not_array_position(packet):
    before = evaluate(packet)
    packet["books"].reverse()
    assert evaluate(packet) == before


def test_zero_observable_skew_rejects_different_timestamp(packet):
    packet["max_skew_ms"] = 0
    assert evaluate(packet)["nominal"]["reason"] == "unsynchronized"
