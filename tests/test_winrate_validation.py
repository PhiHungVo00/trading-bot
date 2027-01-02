"""Historical research must not select a favorable win-rate row or hide losses."""
import json
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from subprocess import run

import pytest

from tradebot.futures import FuturesConfig, run_futures
from tradebot.futures_data import FuturesDataset, save_dataset
from tradebot.models import Candle
from tradebot.strategy_stability import WARMUP
from tradebot.winrate_validation import (
    BLOCKS, describe, entry_regimes, screen, study, summarize_run, wilson_reference,
)


def dataset(prices, volume=1):
    start = datetime(2025,1,1,tzinfo=timezone.utc)
    bars = tuple(Candle(start+timedelta(hours=i),p,p,p,p,volume) for i,p in enumerate(prices))
    return FuturesDataset("TESTUSDT","1h",bars,bars,(),"synthetic")


def test_wilson_and_trade_payoff_not_win_percentage():
    for invalid in ((-1,30),(31,30),(True,30),(3,False)):
        with pytest.raises(ValueError):
            wilson_reference(*invalid)
    assert wilson_reference(29,29) is None
    assert wilson_reference(30,30) == pytest.approx([.8864866,1])
    assert wilson_reference(0,30) == pytest.approx([0,.1135134])
    x = describe([1]*35+[-100]*5,with_blocks=True)
    assert x["win_rate"] == .875
    assert x["net_pnl_quote"] == -465
    assert x["expectancy_quote"] == -465/40
    assert x["profit_factor"] == .07
    assert x["break_even_win_fraction_non_ties"] == pytest.approx(100/101)
    assert x["worst_trade_quote"] == x["p05_trade_quote"] == x["mean_worst_decile_quote"] == -100
    assert x["max_consecutive_losses"] == 5
    assert set(x["moving_block_expectancy_scenario_quantiles"]) == set(map(str,BLOCKS))
    assert x == describe([1]*35+[-100]*5,with_blocks=True)
    assert describe([1]*30,with_blocks=True)["moving_block_expectancy_scenario_quantiles"]["6"]["q025"] == 1
    with pytest.raises(ValueError):
        describe([float("nan")])
    with pytest.raises(ValueError):
        describe([True])


def test_no_trade_and_tiny_sample_remain_explicitly_insufficient():
    x = describe([],with_blocks=True)
    for key in ("win_rate","wilson95_iid_reference","expectancy_quote","profit_factor","worst_trade_quote",
                "moving_block_expectancy_scenario_quantiles"):
        assert x[key] is None
    assert x["net_pnl_quote"] == 0
    tiny = describe([1,0,-1],with_blocks=True)
    assert tiny["sample_status"] == "insufficient" and tiny["win_rate"] == 1/3
    assert tiny["break_even"] == 1 and tiny["profit_factor"] == 1
    assert tiny["moving_block_expectancy_scenario_quantiles"] is None
    assert tiny["wilson95_iid_reference"] is None
    assert describe([1]*31)["moving_block_expectancy_scenario_quantiles"] is None


def test_screen_reports_double_cost_and_adverse_tail_or_halt():
    pos = {"evaluation_bars":100,"total_return":.01,"liquidations":0,"halt_reason":None,
           **describe([1]*30,with_blocks=True)}
    blocked = screen(pos,pos)
    assert blocked["reasons"] == ["previously_inspected_history_no_selection"]
    assert blocked["status"] == "blocked" and not blocked["selection_allowed"]
    neg = {**pos,**describe([1]*29+[-90],with_blocks=True),
           "total_return":-.02,"liquidations":1,"halt_reason":"liquidation"}
    reasons = screen(pos,neg)["reasons"]
    assert {"double_cost_nonpositive_net","double_cost_liquidation","double_cost_risk_halt",
            "double_cost_adverse_block_mean"} <= set(reasons)
    tiny = {**pos,**describe([]),"evaluation_bars":1,"total_return":0}
    assert "base_insufficient_sample" in screen(tiny,pos)["reasons"]
    assert "base_nonpositive_net" in screen(tiny,pos)["reasons"]


def test_entry_regime_uses_only_previous_bars():
    a = dataset([100+i*.1 for i in range(80)])
    b = dataset([100+i*.1 for i in range(70)]+[900]*10)
    ar,br = entry_regimes(a),entry_regimes(b)
    assert list(ar.values())[:71] == list(br.values())[:71]
    assert list(ar.values())[:61] == ["insufficient_data"]*61
    assert list(ar.values())[61] != "insufficient_data"
    assert set(entry_regimes(dataset([100]*80,0)).values()) == {"insufficient_data"}


def test_settlement_reconciliation_exposure_and_slice_assignment():
    ds = dataset([100]*40+[100+i for i in range(40)])
    start = ds.trades[WARMUP].timestamp
    cfg = FuturesConfig(leverage=1,fee_bps=5,slippage_bps=5)
    choose = lambda history: 1 if len(history) > 40 else 0
    observed = run_futures(ds.trades,choose,cfg,marks=ds.marks,trade_start=start,
                           settle_at_end=True,observation_lag=timedelta(0),observation_start=start)
    regimes = entry_regimes(ds)
    x = summarize_run(ds,observed,regimes)
    assert x["net_pnl_quote"] == pytest.approx(observed.final_equity-observed.initial_cash)
    # Signal after bar 40 closes is received at bar 41 open; strict
    # observation semantics fill only at bar 42 open.
    assert observed.trades[0].timestamp == ds.trades[42].timestamp
    assert x["closed_trades"] == 1 and x["exposed_bars"] == 38
    assert x["flat_bar_fraction"] == 12/50 and x["no_entry_bar_fraction"] == 49/50
    assert sum(y["closed_position_diagnostics"]["closed_trades"] for y in x["chronological_slices"]) == 1
    assert sum(y["closed_trades"] for y in x["entry_regimes"].values()) == 1
    with pytest.raises(ValueError,match="settled"):
        summarize_run(ds,replace(observed,open_direction=1),regimes)
    with pytest.raises(ValueError,match="unmatched"):
        summarize_run(ds,replace(observed,trades=observed.trades[1:]),regimes)
    with pytest.raises(ValueError,match="reconcile"):
        summarize_run(ds,replace(observed,final_equity=observed.final_equity+20),regimes)
    with pytest.raises(ValueError,match="equity"):
        summarize_run(ds,replace(observed,equity_curve=observed.equity_curve[:-1]),regimes)
    # No fill may be attributed outside evaluation; an early close is invalid.
    bad = replace(observed.trades[-1],timestamp=ds.trades[0].timestamp)
    with pytest.raises(ValueError,match="outside"):
        summarize_run(ds,replace(observed,trades=(observed.trades[0],bad)),regimes)


def test_full_matrix_retains_all_cases_and_cash_is_not_100_percent():
    ds = dataset([100]*31+[102,104,106,108]*12+[85,80]*18)
    report = study(ds)
    assert len(report["cases"]) == 90 and len(report["paired_cost_screens"]) == 45
    assert {(r["fast"],r["slow"],r["leverage"],r["cost_multiplier"]) for r in report["cases"]} == {
        (f,s,l,c) for f in (6,8,10) for s in (18,24,30) for l in (1,2,3,5,10) for c in (1,2)}
    cash = report["cash_reference"]
    assert cash["win_rate"] is None and cash["total_return"] == 0
    assert cash["flat_bar_fraction"] == cash["no_entry_bar_fraction"] == 1
    assert not report["selection_allowed"] and not report["independent_validation"]
    assert [b["name"] for b in report["secondary_benchmarks"]] == [
        "trend-8","trend-20","reversal-5","long-perpetual"]
    assert all(b["screen"]["status"]=="blocked" for b in report["secondary_benchmarks"])
    assert any(row["total_return"]<0 for row in report["cases"])
    assert all(row["status"] == "blocked" for row in report["paired_cost_screens"])
    for row in report["cases"]:
        assert sum(x["bars"] for x in row["chronological_slices"]) == row["evaluation_bars"]
        assert sum(x["closed_position_diagnostics"]["closed_trades"] for x in row["chronological_slices"]) == row["closed_trades"]
        assert sum(x["closed_trades"] for x in row["entry_regimes"].values()) == row["closed_trades"]
    with pytest.raises(ValueError):
        study(ds.trades)
    with pytest.raises(ValueError):
        study(dataset([100]*30))


def test_cli_roundtrip_and_invalid_file(tmp_path):
    source = tmp_path/"synthetic.json"
    save_dataset(dataset([100]*31),source)
    command = [sys.executable,"-B","-m","tradebot.winrate_validation","--dataset",str(source)]
    cwd = Path(__file__).resolve().parents[1]
    output = run(command,cwd=cwd,capture_output=True,text=True)
    assert output.returncode == 0, output.stderr
    report = json.loads(output.stdout)
    assert report["declared_venue"]=="synthetic" and len(report["input_file_sha256"])==64
    assert all(r["closed_trades"]==0 for r in report["cases"])
    assert all(b["base"]["evaluation_bars"]==1 for b in report["secondary_benchmarks"])
    assert not report["exchange_orders"]
    source.write_text("{}")
    invalid = run(command,cwd=cwd,capture_output=True,text=True)
    assert invalid.returncode==2 and invalid.stdout==""
