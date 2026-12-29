"""Regression coverage for the offline maker replay and its CLI."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tradebot.maker_replay import DepthError, main, replay

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "maker_replay_synthetic.json"


@pytest.fixture
def tape():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def base(tape):
    return replay(tape)["scenarios"]["base"]


def test_partial_fill_open_loss_and_stress(tape):
    result = replay(tape)
    assert result["paper_only"]
    scenarios = result["scenarios"]
    report = scenarios["base"]
    assert report["status"] == "cancelled"
    assert report["activated_ms"] == 1010
    assert report["initial_queue"] == 3
    assert [fill["sequence"] for fill in report["fills"]] == [5]
    assert report["position"] == report["filled_quantity"] == Decimal("1.5")
    assert report["unfilled_quantity"] == Decimal("1.5")
    assert report["mark_price"] == 94
    assert report["open_gross_pnl"] == -9
    assert report["fees"] == Decimal("-0.015")
    assert report["marked_net_pnl"] == report["worst_marked_net_pnl"] == Decimal("-8.985")
    assert scenarios["queue_stress"]["fills"] == []
    assert scenarios["queue_stress"]["marked_net_pnl"] == 0
    assert scenarios["cost_stress"]["filled_quantity"] == report["filled_quantity"]
    assert scenarios["cost_stress"]["marked_net_pnl"] == Decimal("-9.075")


def test_prefix_and_latency_prevent_same_frame_or_future_fill(tape):
    tape["order"]["cancel_ms"] = None
    prefix = deepcopy(tape)
    prefix["frames"] = prefix["frames"][:2]
    assert base(prefix)["fills"] == []
    prefix["frames"] = tape["frames"][:5]
    assert base(prefix)["fills"] == base(tape)["fills"]
    prefix["frames"][4]["event_ms"] = 1035
    prefix["frames"][4]["received_ms"] = 1045
    assert base(prefix)["fills"][0]["event_ms"] == 1035

    tape["frames"][1]["received_ms"] = 1015
    tape["frames"][2]["event_ms"] = 1015
    tape["frames"][2]["trade"]["quantity"] = "99"
    # The trade reaches the recorder after activation, but its event occurred
    # exactly at the activation boundary. It cannot advance the simulated queue.
    assert base(tape)["fills"] == []


def test_touch_cancel_and_wrong_side_do_not_advance_queue(tape):
    tape["frames"][2]["trade"]["aggressor"] = "buy"
    tape["frames"][4]["trade"]["quantity"] = "3"
    report = base(tape)
    assert report["fills"] == []
    assert report["marked_net_pnl"] == 0
    tape["frames"][4]["trade"]["quantity"] = "3.5"
    assert base(tape)["filled_quantity"] == Decimal("0.5")


def test_fill_after_cancel_request_but_not_at_effective_cancel(tape):
    tape["order"]["cancel_ms"] = 1030
    assert base(tape)["filled_quantity"] == Decimal("1.5")
    tape["cancel_latency_ms"] = 10
    assert base(tape)["filled_quantity"] == 0


def test_trade_before_cancel_deadline_can_arrive_after_deadline(tape):
    tape["order"]["cancel_ms"] = 1030
    tape["frames"][4]["received_ms"] = 1046
    assert base(tape)["filled_quantity"] == Decimal("1.5")


def test_quote_cross_cancels_remainder_without_any_fill(tape):
    tape["frames"][3]["bids"][0][0] = "98"
    tape["frames"][3]["asks"][0][0] = "100"
    report = base(tape)
    assert report["status"] == "cancelled_quote_cross"
    assert report["fills"] == []


def test_quote_away_then_back_restores_displayed_queue(tape):
    tape["frames"][3]["bids"][0] = ["99", "1"]
    tape["frames"][4]["trade"] = None
    tape["frames"][4]["bids"][0][1] = "5"
    tape["frames"][5]["trade"] = dict(aggressor="sell", price="100", quantity="6")
    report = base(tape)
    assert report["filled_quantity"] == 1
    assert report["fills"][0]["sequence"] == 6


@pytest.mark.parametrize(("price", "submit_latency", "cancel_latency", "expected"), [
    ("102", 0, 0, "rejected_cross"),
    ("101", 10, 0, "rejected_off_touch"),
    ("100", 100, 0, "pending"),
    ("100", 60, 0, "cancelled"),
])
def test_post_only_and_end_states(tape, price, submit_latency, cancel_latency, expected):
    tape["order"]["price"] = price
    tape["submit_latency_ms"] = submit_latency
    tape["cancel_latency_ms"] = cancel_latency
    report = base(tape)
    assert report["status"] == expected
    assert report["fills"] == []


def test_sell_fill_caps_size_and_marks_open_short_at_ask(tape):
    tape["order"].update(side="sell", price="102", quantity="1", cancel_ms=None)
    tape["frames"][2]["trade"] = dict(aggressor="buy", price="102", quantity="10")
    tape["frames"][-1]["asks"][0] = ["106", "1"]
    report = base(tape)
    assert report["status"] == "filled"
    assert report["position"] == -1
    assert report["open_gross_pnl"] == -4
    assert report["mark_price"] == 106
    assert report["marked_net_pnl"] == Decimal("-3.9898")


@pytest.mark.parametrize(("mutation", "error"), [
    (lambda f: f.update(market="BTCUSDT"), "only the synthetic"),
    (lambda f: f.update(schema="ohlc"), "only the synthetic"),
    (lambda f: f.update(frames=[]), "2 to 10000"),
    (lambda f: f["frames"][1].pop("trade"), "invalid L2 frame fields"),
    (lambda f: f["frames"][1].update(trade={"price": "100"}), "invalid signed trade"),
    (lambda f: f["frames"][1].update(asks=[]), "empty"),
    (lambda f: f["frames"][1].update(asks=[["100", "5"]]), "locked or crossed"),
    (lambda f: f["frames"][1].update(sequence=9), "out-of-order"),
    (lambda f: f["frames"][1].update(sequence=1), "out-of-order"),
    (lambda f: f["frames"][1].update(event_ms=1000), "out-of-order"),
    (lambda f: f["frames"][1].update(received_ms=1008), "future or stale"),
    (lambda f: f["frames"][1].update(received_ms=1021), "future or stale"),
    (lambda f: f.update(max_gap_ms=9), "out-of-order"),
    (lambda f: f["frames"][0].update(trade=f["frames"][1]["trade"]), "signed trade evidence"),
    (lambda f: [r.update(trade=None) for r in f["frames"]], "signed trade evidence"),
    (lambda f: f["order"].update(side="unknown"), "buy or sell"),
    (lambda f: f["order"].update(submit_ms=1001), "follow observed frames"),
    (lambda f: f["order"].update(cancel_ms=1000), "follow observed frames"),
    (lambda f: f.update(maker_fee_bps="-10000"), "less than 10000"),
    (lambda f: f.update(stress_fee_bps="0"), "exceed the base fee"),
])
def test_refuses_missing_or_ambiguous_evidence(tape, mutation, error):
    mutation(tape)
    with pytest.raises(DepthError, match=error):
        replay(tape)


def test_module_entrypoint():
    command = [sys.executable, "-m", "tradebot.maker_replay", str(FIXTURE)]
    result = subprocess.run(command, cwd=FIXTURE.parents[1], check=True,
                            capture_output=True, text=True)
    report = json.loads(result.stdout)
    assert report["scenarios"]["base"]["open_gross_pnl"] == "-9.0"


@pytest.mark.parametrize(("raw", "error"), [
    ('{"schema":"v1","schema":"v2"}', "duplicate JSON field"),
    ("x" * (4 * 1024 * 1024 + 1), "exceeds 4 MiB"),
    ("{", "Expecting property name"),
])
def test_cli_errors_have_no_partial_report(tmp_path, capsys, raw, error):
    source = tmp_path / "tape.json"
    source.write_text(raw, encoding="utf-8")
    with pytest.raises(SystemExit) as exit_status:
        main([str(source)])
    assert exit_status.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert error in captured.err
