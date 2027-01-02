"""Independent assertions for the synthetic offline sizing protocol."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tradebot.adaptive_risk_study import Config, main, size, study

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/adaptive_risk_synthetic.json"


def _packet():
    return json.loads(EXAMPLE.read_text())


def _obs(**changes):
    return dict(_packet()["episodes"][0]["observation"], **changes)


def _size(policy="adaptive", equity=1_000_000, peak=1_000_000, config=None, cost=1, **changes):
    return size(config or Config(), _obs(**changes), equity, peak,
                policy=policy, cost_multiplier=cost)


def test_strong_support_is_not_a_win_probability_and_risk_is_bounded():
    fixed, adaptive = _size("fixed2"), _size()
    assert adaptive["leverage"] == 6 and fixed["leverage"] == 2
    assert adaptive["notional_quote"] > fixed["notional_quote"]
    assert adaptive["planning_loss_quote"] <= adaptive["risk_budget_quote"] == 10_000
    assert adaptive["margin_reserve_quote"] <= 100_000
    assert adaptive["notional_quote"] <= 500_000
    assert _size(config=Config(max_leverage=1))["leverage"] == 1
    for r in (fixed, adaptive):
        assert r["liquidation_screen_margin_bps"] * r["leverage"] <= 10_000
        assert "win_rate" not in r


def test_volatility_is_never_a_reason_to_raise_leverage_or_size():
    for mode in ("fixed2", "adaptive"):
        old = _size(mode)
        for v in [100, 500, 1000, 1400, 2000, 3000]:
            new = _size(mode, volatility_bps=v)
            assert new["notional_quote"] <= old["notional_quote"]
            assert new["leverage"] <= old["leverage"]
            old = new
        assert _size(mode, volatility_bps=10_000)["reason"] == "insufficient-margin-buffer"


def test_drawdown_uncertainty_costs_and_depth_reduce_exposure():
    full = _size()
    assert _size(equity=960_000)["notional_quote"] < full["notional_quote"]
    assert _size(equity=920_000)["reason"] == "drawdown-stop"
    assert _size(support_bps=6999)["notional_quote"] < full["notional_quote"]
    assert _size(regime="neutral")["leverage"] == 1
    assert _size(cost=2)["notional_quote"] <= full["notional_quote"]
    assert _size(bid_depth_quote=902)["notional_quote"] == 451
    assert _size(bid_depth_quote=1)["reason"] == "no-room-in-risk-envelope"
    assert _size(funding_debit_bps=400)["notional_quote"] < full["notional_quote"]


@pytest.mark.parametrize(("values", "reason"), [
    ({"bid_depth_quote": None}, "missing-evidence"),
    ({"fee_bps": None}, "missing-evidence"),
    ({"maintenance_bps": None}, "missing-evidence"),
    ({"depth_unit": "native_unknown"}, "unverified-depth-unit"),
    ({"event_ms": 11_000}, "future-or-reversed-observation"),
    ({"received_ms": 11_000}, "future-or-reversed-observation"),
    ({"event_ms": 1}, "stale-observation"),
    ({"direction": 0}, "weak-or-adverse-signal"),
    ({"regime": "adverse"}, "weak-or-adverse-signal"),
    ({"support_bps": 5999}, "weak-or-adverse-signal"),
])
def test_abstains_on_unknown_or_unsafe_data(values, reason):
    for mode in ("fixed2", "adaptive"):
        p = _size(mode, **values)
        assert p["reason"] == reason and p["notional_quote"] == 0 and p["leverage"] is None


def test_same_observation_decide_first_then_outcome_not_future_leak():
    original = _packet()
    changed = deepcopy(original)
    changed["episodes"][0]["settlement"]["directional_return_bps"] = -50
    result_a, result_b = study(original), study(changed)
    for a, b in zip(result_a["scenarios"], result_b["scenarios"]):
        first, second = a["records"][0], b["records"][0]
        assert first["notional_quote"] == second["notional_quote"]
        assert first["leverage"] == second["leverage"]
        assert first["net_quote"] > second["net_quote"]


def test_fixture_retains_losses_abstentions_and_fees():
    result = study(_packet())
    assert result["kind"] == "synthetic" and result["currency"] == "normalized-fictional-units"
    assert result["venue_orders"] == 0 and not result["automatic_promotion"]
    assert not result["measured_market_performance"]
    assert len(result["scenarios"]) == 4
    for case in result["scenarios"]:
        assert case["closed"] == 5 and case["abstentions"] == 4
        assert case["closed"] == case["wins"] + case["losses"] + case["ties"]
        assert case["losses"] >= 1 and case["records"][7]["net_quote"] < 0
        assert len(case["records"]) == 9 and not case["unquantified_outcome"]
        assert case["net_quote"] == sum(r["net_quote"] or 0 for r in case["records"])
        for row in case["records"]:
            if row["net_quote"] is not None:
                assert row["net_quote"] == row["gross_quote"] - row["cost_quote"]
                assert row["planning_loss_quote"] <= row["risk_budget_quote"]


def test_liquidation_possible_means_unknown_not_artificial_exit():
    p = _packet()
    p["episodes"][0]["settlement"]["adverse_excursion_bps"] = 10_000
    for case in study(p)["scenarios"]:
        assert case["unquantified_outcome"] and case["net_quote"] is None
        assert case["max_sampled_drawdown_bps"] is None and case["return_bps"] is None
        assert case["closed"] == 0 and case["win_rate"] is None
        assert case["records"][0]["reason"] == "potential-liquidation-buffer-breach"
        assert len(case["records"]) == 9
        assert case["records"][1]["reason"] == "unknown-outcome-stop"


def test_zero_closures_win_rate_is_unknown_and_ties_are_not_wins():
    p = _packet()
    for ep in p["episodes"]:
        ep["observation"]["direction"] = 0
    for case in study(p)["scenarios"]:
        assert case["closed"] == 0 and case["win_rate"] is None
        assert case["net_quote"] == 0
    p = _packet()
    p["episodes"] = p["episodes"][:1]
    p["episodes"][0]["observation"].update(fee_bps=0, slippage_bps=0, funding_debit_bps=0)
    p["episodes"][0]["settlement"]["directional_return_bps"] = 0
    for case in study(p)["scenarios"]:
        assert case["ties"] == 1 and case["wins"] == 0 and case["win_rate"] == 0


def test_risk_budget_not_a_loss_guarantee_and_drawdown_stop_latches():
    p = _packet()
    p["config"]["max_drawdown_bps"] = 100
    # The move remains below even 6x margin screen but exceeds planning loss.
    p["episodes"][0]["settlement"].update(directional_return_bps=-800,
                                           adverse_excursion_bps=800)
    for c in study(p)["scenarios"]:
        assert c["net_quote"] < -p["config"]["initial_cash"] / 100
        assert c["halt_reason"] == "drawdown-stop" and c["closed"] == 1
        assert c["records"][1]["reason"] == "drawdown-stop"


@pytest.mark.parametrize("changes", [{"max_leverage": 11}, {"max_leverage": True}, {"risk_bps": 201},
                                    {"initial_cash": 0}, {"max_drawdown_bps": 1001}])
def test_disallowed_config_bounds(changes):
    with pytest.raises(ValueError):
        Config(**(asdict(Config()) | changes))


def test_strict_fields_and_causality_reject_malformed_inputs():
    p = _packet()
    p["kind"] = "historical"
    with pytest.raises(ValueError):
        study(p)
    p = _packet()
    p["episodes"][1]["observation"]["decision_ms"] = 15000
    with pytest.raises(ValueError):
        study(p)
    p = _packet()
    p["episodes"][0]["settlement"]["settled_ms"] = p["episodes"][0]["observation"]["decision_ms"]
    with pytest.raises(ValueError):
        study(p)
    p = _packet()
    p["episodes"][0]["observation"]["future_return"] = 100
    with pytest.raises(ValueError):
        study(p)
    p = _packet()
    p["episodes"][0]["observation"]["fee_bps"] = True
    with pytest.raises(ValueError):
        study(p)
    with pytest.raises(ValueError):
        _size("invalid")


def test_high_support_can_be_wrong_and_adaptive_can_do_worse():
    # Adversarial counterexample, not an extra performance sample or tuned policy.
    p = _packet()
    p["episodes"] = p["episodes"][:1]
    p["episodes"][0]["settlement"].update(directional_return_bps=-250, adverse_excursion_bps=250)
    fixed, fixed_stress, adaptive, adaptive_stress = study(p)["scenarios"]
    assert adaptive["net_quote"] < fixed["net_quote"] < 0
    assert adaptive_stress["net_quote"] < fixed_stress["net_quote"] < 0
    assert adaptive["win_rate"] == 0 and fixed["win_rate"] == 0


def test_cli_end_to_end_rejects_duplicate_json_keys_and_bad_data(tmp_path):
    def cli(path):
        return subprocess.run([sys.executable, "-m", "tradebot.adaptive_risk_study", str(path)],
                              capture_output=True, text=True, check=False)
    ok = cli(EXAMPLE)
    assert ok.returncode == 0 and json.loads(ok.stdout) == study(_packet())
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema": 1, "schema": 2}')
    failed = cli(bad)
    assert failed.returncode == 2 and not failed.stdout and "invalid synthetic research input" in failed.stderr
    bad.write_text("x" * 1_048_577)
    assert cli(bad).returncode == 2

def test_direct_cli_covers_sanitized_input_and_output(capsys, tmp_path):
    assert main([str(EXAMPLE)]) == 0
    assert json.loads(capsys.readouterr().out) == study(_packet())
    bad = tmp_path / "invalid.json"
    bad.write_text('{"private_marker":1,"private_marker":2}')
    with pytest.raises(SystemExit, match="2"):
        main([str(bad)])
    log = capsys.readouterr()
    assert not log.out and "private_marker" not in log.err
    bad.write_text("x" * 1_048_577)
    with pytest.raises(SystemExit, match="2"):
        main([str(bad)])
    with pytest.raises(SystemExit, match="2"):
        main([str(tmp_path / "missing.json")])


def test_empty_episodes_invalid_enums_and_zero_equity():
    p = _packet()
    p["episodes"] = []
    with pytest.raises(ValueError):
        study(p)
    with pytest.raises(ValueError):
        _size(regime="unsupported")
    with pytest.raises(ValueError):
        _size(depth_unit="base")
    assert _size(equity=0)["reason"] == "drawdown-stop"
    assert _size(volatility_bps=None)["reason"] == "missing-evidence"

def test_directional_price_bounds():
    p = _packet()
    p["episodes"][0]["settlement"].update(directional_return_bps=-10_001, adverse_excursion_bps=10_001)
    with pytest.raises(ValueError):
        study(p)
    p = _packet()
    p["episodes"][0]["observation"]["direction"] = -1
    p["episodes"][0]["settlement"]["directional_return_bps"] = 10_001
    with pytest.raises(ValueError):
        study(p)
