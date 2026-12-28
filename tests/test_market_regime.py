"""Deterministic point-in-time scenarios with synthetic market data."""
import copy
import json
import math
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from tradebot.market_regime import Thresholds, evaluate
from tradebot.market_regime_cli import main

_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
_STEP = timedelta(hours=1)
_AS_OF = _START + 61 * _STEP
_MARKET = "synthetic:COIN-USD"


def synthetic_snapshot(kind="up", *, product="spot"):
    recent = {
        "up": [20] * 12,
        "down": [-20] * 12,
        "range": [12, -12] * 6,
        "volatile": [120, -120] * 6,
        "uncertain": [28, -6] * 6,
    }[kind]
    moves = [0] + [12, -12] * 24 + recent
    bars = []
    close = 100.0
    for index, move in enumerate(moves):
        opened = _START + index * _STEP
        previous = close
        close *= math.exp(move / 10_000)
        bars.append({
            "timestamp": opened.isoformat(),
            "available_at": (opened + _STEP).isoformat(),
            "open": previous,
            "high": max(previous, close) * 1.004,
            "low": min(previous, close) * 0.996,
            "close": close,
            "volume": 1000,
        })
    return {
        "market": _MARKET,
        "product": product,
        "interval_seconds": 3600,
        "bars": bars,
        "evidence": {
            "market": _MARKET,
            "observed_at": (_AS_OF - timedelta(seconds=15)).isoformat(),
            "available_at": (_AS_OF - timedelta(seconds=10)).isoformat(),
            "spread_bps": 4,
            "taker_fee_bps_per_side": 5,
            "slippage_bps_per_side": 2,
            "paper_notional_quote": 100,
            "bid_depth_quote": 22000,
            "ask_depth_quote": 15000,
        },
    }


@pytest.mark.parametrize(("kind", "regime", "family"), [
    ("up", "trend_up", "trend_following"),
    ("down", "trend_down", "trend_following"),
    ("range", "range", "range_reversion"),
    ("volatile", "volatile", None),
    ("uncertain", "uncertain", None),
])
def test_classification_and_strategy_eligibility(kind, regime, family):
    result = evaluate(synthetic_snapshot(kind), as_of=_AS_OF)
    assert result["mode"] == "paper_research_only"
    assert result["regime"] == regime
    assert result["eligible_families"] == ([family] if family else [])
    assert result["decision"] == ("eligible_for_research" if family else "abstain")
    for name, decision in result["families"].items():
        assert decision["eligible"] == (name == family)
        assert bool(decision["reasons"]) == (name != family)


def test_intrabar_shock_takes_priority_over_trend():
    data = synthetic_snapshot()
    data["bars"][-1]["high"] *= 1.15
    result = evaluate(data, as_of=_AS_OF)
    assert result["regime"] == "volatile"
    assert "volatility_abstention" in result["gate_reasons"]


def test_changes_to_future_suffix_do_not_affect_any_earlier_decision():
    data = synthetic_snapshot()
    for index in range(12):
        future = dict(data["bars"][-1])
        future["timestamp"] = (_AS_OF + index * _STEP).isoformat()
        future["available_at"] = (_AS_OF + (index + 1) * _STEP).isoformat()
        data["bars"].append(future)
    changed = copy.deepcopy(data)
    for bar in changed["bars"][61:]:
        bar["close"] *= 14
        bar["volume"] = None
        bar["available_at"] = "ignored until the bar can close"
    for offset in (-2, -1, 0):
        cutoff = _AS_OF + offset * _STEP
        assert evaluate(data, as_of=cutoff) == evaluate(changed, as_of=cutoff)
    assert evaluate(data, as_of=_AS_OF) == evaluate(synthetic_snapshot(), as_of=_AS_OF)


def test_late_bar_is_ignored_until_available():
    data = synthetic_snapshot()
    data["bars"][-1]["available_at"] = (_AS_OF + timedelta(seconds=5)).isoformat()
    result = evaluate(data, as_of=_AS_OF)
    assert result["regime"] == "insufficient_data"
    assert "stale_closed_bars" in result["gate_reasons"]
    assert evaluate(data, as_of=_AS_OF + timedelta(seconds=5))["regime"] == "trend_up"


@pytest.mark.parametrize(("change", "reason"), [
    (lambda bars: bars.pop(0), "not_enough_closed_bars"),
    (lambda bars: bars.insert(3, bars[3]), "duplicate_or_out_of_order_bars"),
    (lambda bars: bars[5].update(timestamp=(_START + 5 * _STEP + timedelta(seconds=1)).isoformat(),
                                 available_at=(_START + 6 * _STEP + timedelta(seconds=1)).isoformat()),
     "missing_or_irregular_bars"),
    (lambda bars: bars[-1].update(close=math.nan), "invalid_ohlcv"),
    (lambda bars: bars[-1].update(volume=0), "zero_volume_bar"),
    (lambda bars: bars[-1].update(available_at=bars[-1]["timestamp"]), "bar_available_before_close"),
    (lambda bars: bars[-1].update(timestamp="2026-01-01T12:00:00"), "invalid_bar_timing"),
])
def test_bad_history_abstains(change, reason):
    data = synthetic_snapshot()
    change(data["bars"])
    decision = evaluate(data, as_of=_AS_OF)
    assert decision["regime"] == "insufficient_data"
    assert decision["decision"] == "abstain"
    assert reason in decision["gate_reasons"]


@pytest.mark.parametrize(("changes", "reason"), [
    ({"market": "different:COIN-USD"}, "evidence_market_mismatch"),
    ({"ask_depth_quote": 9000}, "depth_too_thin"),
    ({"spread_bps": 25}, "spread_too_wide"),
    ({"taker_fee_bps_per_side": 100}, "round_trip_cost_too_high"),
    ({"slippage_bps_per_side": 15}, "range_too_small_relative_to_cost"),
    ({"taker_fee_bps_per_side": -1}, "invalid_cost_or_liquidity_evidence"),
    ({"slippage_bps_per_side": 0}, "invalid_cost_or_liquidity_evidence"),
    ({"bid_depth_quote": math.inf}, "invalid_cost_or_liquidity_evidence"),
    ({"observed_at": (_AS_OF - timedelta(seconds=61)).isoformat()},
     "stale_cost_and_liquidity_evidence"),
    ({"observed_at": (_AS_OF - timedelta(seconds=9)).isoformat()}, "invalid_evidence_timing"),
])
def test_evidence_requirements_are_fail_closed(changes, reason):
    data = synthetic_snapshot()
    data["evidence"].update(changes)
    result = evaluate(data, as_of=_AS_OF)
    assert result["regime"] == "trend_up"
    assert result["decision"] == "abstain"
    assert reason in result["families"]["trend_following"]["reasons"]


def test_future_cost_and_depth_snapshot_matches_missing_evidence():
    data = synthetic_snapshot()
    evidence = data.pop("evidence")
    missing = evaluate(data, as_of=_AS_OF)
    data["evidence"] = evidence
    evidence["available_at"] = (_AS_OF + timedelta(seconds=1)).isoformat()
    evidence["bid_depth_quote"] = "ignored"
    assert evaluate(data, as_of=_AS_OF) == missing
    assert missing["gate_reasons"] == ["missing_cost_and_liquidity_evidence"]


def test_perpetual_requires_adverse_funding_estimate():
    data = synthetic_snapshot(product="linear_perpetual")
    assert evaluate(data, as_of=_AS_OF)["gate_reasons"] == ["missing_funding_cost_evidence"]
    data["evidence"]["funding_bps_round_trip"] = 10
    result = evaluate(data, as_of=_AS_OF)
    assert result["decision"] == "eligible_for_research"
    assert result["metrics"]["round_trip_cost_bps"] == 28
    data["evidence"]["funding_bps_round_trip"] = 60
    assert "round_trip_cost_too_high" in evaluate(data, as_of=_AS_OF)["gate_reasons"]


@pytest.mark.parametrize("overrides", [
    {"schema_version": 2},
    {"profile": " "},
    {"recent_bars": 16, "baseline_bars": 24},
    {"trend_move_bps": 80},
    {"volatility_floor_bps": 90, "volatility_ceiling_bps": 80},
    {"recent_bars": 1},
    {"baseline_bars": 23},
    {"max_depth_fraction": 1},
    {"max_spread_bps": 100},
    {"max_round_trip_bps": 1000},
    {"min_range_to_cost": 1},
    {"max_evidence_age_seconds": 1000},
    {"shock_bps": 1500},
    {"volatility_ceiling_bps": math.nan},
])
def test_threshold_schema_has_hard_bounds(overrides):
    with pytest.raises(ValueError):
        Thresholds(**overrides)


def test_cli_outputs_versioned_json_and_rejects_invalid_config(tmp_path):
    snapshot = tmp_path / "market.json"
    config = tmp_path / "thresholds.json"
    snapshot.write_text(json.dumps(synthetic_snapshot()), encoding="utf-8")
    config.write_text(json.dumps({"schema_version": 1, "profile": "stricter-v1",
                                  "max_round_trip_bps": 17}), encoding="utf-8")
    command = [sys.executable, "-m", "tradebot.market_regime_cli", "--input", str(snapshot),
               "--as-of", _AS_OF.isoformat(), "--thresholds", str(config)]
    run = subprocess.run(command, capture_output=True, text=True, check=True)
    result = json.loads(run.stdout)
    assert result["policy_version"] == 1
    assert result["thresholds"]["profile"] == "stricter-v1"
    assert result["decision"] == "abstain"
    assert result["gate_reasons"] == ["round_trip_cost_too_high"]
    config.write_text('{"profile": "custom"}', encoding="utf-8")
    invalid = subprocess.run(command, capture_output=True, text=True)
    assert invalid.returncode == 2
    assert "schema_version" in invalid.stderr
    assert invalid.stdout == ""


@pytest.mark.parametrize(("input_data", "message"), [
    ([], "snapshot must be an object"),
    ({"market": ""}, "market must identify"),
    ({"market": _MARKET, "product": "inverse_perpetual"}, "product must be"),
    ({"market": _MARKET, "product": "spot", "interval_seconds": True}, "interval_seconds must be"),
    ({"market": _MARKET, "product": "spot", "interval_seconds": 3600}, "bars must be an array"),
])
def test_invalid_snapshot_envelope(input_data, message):
    with pytest.raises(ValueError, match=message):
        evaluate(input_data, as_of=_AS_OF)


def test_naive_cutoff_refused():
    with pytest.raises(ValueError, match="timezone-aware"):
        evaluate(synthetic_snapshot(), as_of=_AS_OF.replace(tzinfo=None))


def test_cli_rejects_duplicate_json_keys(tmp_path, capsys):
    snapshot = tmp_path / "market.json"
    snapshot.write_text('{"market": "a", "market": "b"}', encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(snapshot), "--as-of", _AS_OF.isoformat()])
    assert exc.value.code == 2
    capture = capsys.readouterr()
    assert "duplicate JSON object key" in capture.err
    assert capture.out == ""


def test_cli_produces_default_abstention_for_absent_history(tmp_path, capsys):
    snapshot = tmp_path / "market.json"
    snapshot.write_text(json.dumps({"market": _MARKET, "product": "spot",
                                    "interval_seconds": 3600, "bars": []}), encoding="utf-8")
    main(["--input", str(snapshot), "--as-of", _AS_OF.isoformat()])
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == "abstain"
    assert result["gate_reasons"] == ["not_enough_closed_bars", "missing_cost_and_liquidity_evidence"]
