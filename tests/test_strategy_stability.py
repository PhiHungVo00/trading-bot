"""The sensitivity matrix must report every case and never select on returns."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from subprocess import run

import pytest

from tradebot.data import load_demo
from tradebot.futures_data import FuturesDataset, FundingEvent, save_dataset
from tradebot.models import Candle
from tradebot.strategy_stability import (
    COST_MULTIPLIERS, FAST, LEVERAGE, SLOW, WARMUP, _periods, protocol, study,
)


def dataset(prices, *, funding_rate=0):
    first = datetime(2025, 1, 1, tzinfo=timezone.utc)
    bars = [Candle(first+i*timedelta(hours=1), p,p,p,p,0) for i,p in enumerate(prices)]
    events = [FundingEvent(b.timestamp, funding_rate, b.open)
              for b in bars[8::8]]
    return FuturesDataset("TESTUSDT", "1h", bars, bars, events, "synthetic")


def test_full_matrix_with_common_signals_and_risk_budget():
    ds = dataset(list(range(100, 190))+list(range(190, 80, -1)), funding_rate=.0002)
    report = study(ds)
    cases = report["cases"]
    expected = [(f,s,l,c) for f in FAST for s in SLOW for l in LEVERAGE for c in COST_MULTIPLIERS]
    assert [(r["fast"],r["slow"],r["leverage"],r["cost_multiplier"]) for r in cases] == expected
    assert len(cases) == report["inference"]["total_predeclared_cases"] == 90
    assert report["inference"]["sensitivity_cases_excluding_reference"] == 89
    assert report["exchange_orders"] is False and report["inference"]["selection_allowed"] is False
    assert report["inference"]["p_values"] is None
    assert len(report["parameter_neighborhoods_by_leverage_and_cost"]) == 10
    assert report["reference"] == next(x for x in cases if all(
        x[k] == v for k,v in protocol()["primary_descriptive_reference"].items()))
    for f in FAST:
        for s in SLOW:
            group = [x for x in cases if (x["fast"], x["slow"]) == (f,s)]
            assert len({x["causal_target_sha256"] for x in group}) == 1
            assert group[0]["initial_entry_notional_fraction_of_cash"] < group[-1]["initial_entry_notional_fraction_of_cash"]
            for x in group:
                n = x["evaluation_bars"]
                assert n == len(ds.trades)-WARMUP
                assert x["wins"]+x["losses"]+x["break_even"] == x["closed_trades"]
                assert x["win_rate"] == (x["wins"]/x["closed_trades"] if x["closed_trades"] else None)
                assert sum(x[k] for k in ("increasing_equity_bars","decreasing_equity_bars","unchanged_equity_bars")) == n
                assert sum(r["bars"] for r in x["consecutive_subperiods"]) == n
    assert report == study(ds)


def test_risk_and_negative_results_are_retained_not_ranked():
    prices = [100+i for i in range(31)] + [140,140,50,50] + [50]*60
    report = study(dataset(prices))
    high_leverage = [x for x in report["cases"] if x["leverage"] == 10]
    assert any(x["liquidations"] == 1 and x["halt_reason"] == "liquidation" for x in high_leverage)
    assert report["summary"]["negative_return_cases"] > 0
    assert report["summary"]["insufficient_sample_cases"] == 90
    assert all("too_few_closed_trades" in x["insufficient_reasons"] for x in high_leverage)
    assert study(dataset([100]*31))["summary"]["zero_return_cases"] == 90
    for x in study(dataset([100]*31))["cases"]:
        assert x["closed_trades"] == 0 and x["win_rate"] is None
        assert x["final_equity"] == 10000 and x["sample_status"] == "insufficient_samples"
        assert "too_few_evaluation_bars" in x["insufficient_reasons"]
    assert _periods([0,0,0], 100)[1]["net_return"] is None


def test_funding_costs_change_net_equity_and_quality_status():
    base = dataset([100+(i%20)*(.1 if i//20%2 == 0 else -.1) for i in range(720)], funding_rate=.0003)
    report = study(base)
    assert any(x["funding_events_applied"] > 0 and x["funding_net"] != 0 for x in report["cases"])
    assert any(x["sample_status"] == "descriptive_sample_only" for x in report["cases"])
    assert report["market"]["dataset_sha256"] != study(dataset([100+x.close for x in base.trades]))["market"]["dataset_sha256"]
    with pytest.raises(ValueError, match="31–5000"):
        study(dataset([100]*30))
    with pytest.raises(ValueError, match="validated"):
        study(load_demo())


def test_cli_uses_local_files_and_refuses_invalid_input(tmp_path):
    path = tmp_path/"fixture.json"
    save_dataset(dataset([100]*31), path)
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable,"-B","-m","tradebot.strategy_stability","--dataset",str(path)]
    result = run(cmd,cwd=root,capture_output=True,text=True)
    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert len(parsed["input_file_sha256"]) == 64
    assert parsed["market"]["declared_venue"] == "synthetic"
    path.write_text("{}")
    invalid = run(cmd,cwd=root,capture_output=True,text=True)
    assert invalid.returncode == 2 and invalid.stdout == ""
