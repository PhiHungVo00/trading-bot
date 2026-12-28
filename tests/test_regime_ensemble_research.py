"""Closed-bar causal controls and strict 90% screen; fixtures are not performance evidence."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import subprocess
import sys
import pytest

from tradebot.futures import run_futures
from tradebot.futures_cli import trend_target
from tradebot.futures_data import FuturesDataset,FundingEvent,save_dataset
from tradebot.models import Candle
from tradebot.regime_ensemble_research import (
    BASE, POLICIES, COSTS,WARMUP,observe,study,_observations,_run,_stats,_gate,
    _blocks,_wilson_lower,
)

FIRST=datetime(2025,1,1,tzinfo=timezone.utc)
STEP=timedelta(hours=1)

def candle(i,price,volume=100):
    return Candle(FIRST+i*STEP,price,price*1.001,price*.999,price,volume)

def trend(n=120,side=1):
    return tuple(candle(i,100*(1+.002*side)**i) for i in range(n))

def range_bars(n=120):
    return tuple(candle(i,100+.5*(i%2)) for i in range(n))

def dataset(xs,marks=None,events=()):
    return FuturesDataset("TESTUSDT","1h",tuple(xs),tuple(xs if marks is None else marks),
                          tuple(events),"synthetic")


@pytest.mark.parametrize("side",[1,-1])
def test_trend_regime_confirmation_and_missing_liquidity_full_abstain(side):
    xs=trend(75,side)
    o=observe(xs,"synthetic:TESTUSDT")
    assert o.regime==("trend_up" if side>0 else "trend_down")
    assert o.targets==(side,side,side,side,0)
    assert "missing_cost_and_liquidity_evidence" in o.full_gate_reasons
    assert o.observable_at==xs[-1].timestamp+STEP
    assert o.eligible_open==xs[-1].timestamp+2*STEP


def test_range_uses_existing_reversal_only_and_shock_or_zero_volume_abstains():
    xs=range_bars(74)
    obs=observe(xs,"synthetic:TESTUSDT")
    assert obs.regime=="range" and obs.targets[1:3]==(0,0)
    assert obs.targets[3]==-1 and obs.targets[4]==0
    b=xs[-1]
    shocked=(*xs[:-1],Candle(b.timestamp,b.open,b.high*2,b.low,b.close,b.volume))
    bad=observe(shocked,"synthetic:TESTUSDT")
    assert bad.regime=="volatile" and bad.targets[1:]==(0,0,0,0)
    zero=observe((*xs[:-1],replace(b,volume=0)),"synthetic:TESTUSDT")
    assert zero.regime=="insufficient_data" and zero.targets[1:]==(0,0,0,0)
    assert "zero_volume_bar" in zero.full_gate_reasons


def test_prefix_invariance_and_no_future_signal_in_trace():
    xs=trend(100)
    ys=(*xs[:80],*(candle(i,200-(i-80)*1.5) for i in range(80,100)))
    a,b=(_observations(dataset(v)) for v in (xs,ys))
    assert a[:9]==b[:9]  # observations through index79
    assert a[0].observable_at==xs[WARMUP].timestamp
    assert a[0].eligible_open==xs[WARMUP+1].timestamp
    assert any(x.targets!=y.targets for x,y in zip(a[9:],b[9:]))


def test_real_engine_baseline_parity_and_actual_mark_exposure():
    xs=trend(120)
    ds=dataset(xs,events=(FundingEvent(xs[80].timestamp,.001,xs[80].open),))
    trace=_observations(ds)
    run,observed=_run(ds,trace,0,BASE)
    start=xs[WARMUP].timestamp
    reference=run_futures(xs,trend_target(8,24),BASE,marks=xs,funding=ds.funding,
                          trade_start=start,settle_at_end=True,
                          observation_lag=timedelta(0),observation_start=start)
    assert run==reference
    assert run.trades[0].timestamp==xs[WARMUP+1].timestamp
    out=_stats(run,ds,trace,0,observed)
    assert out["closed_trades"]==1 and out["nonterminal_closed_trades"]==0
    assert out["all_closed_win_rate"]==1 and out["nonterminal_win_rate"] is None
    assert "insufficient_nonterminal_closes" in out["numerical_gate_failures"]
    assert "nonterminal_win_below_90_or_undefined" in out["numerical_gate_failures"]
    assert out["bar_exposure_fraction"]==pytest.approx((len(xs)-WARMUP-1)/(len(xs)-WARMUP))
    assert .09 < out["max_sampled_mark_notional_equity"] < .14
    assert out["funding_events_applied"]==1 and out["funding_net"]<0
    assert not out["promotion_allowed"]


def test_full_gate_control_is_cash_even_in_obvious_trend():
    ds=dataset(trend(100))
    trace=_observations(ds)
    run,observed=_run(ds,trace,4,BASE)
    r=_stats(run,ds,trace,4,observed)
    assert not run.trades and run.final_equity==BASE.initial_cash
    assert r["all_closed_win_rate"] is None and r["nonterminal_win_rate"] is None
    assert r["target_coverage_fraction"]==r["bar_exposure_fraction"]==0
    assert r["observed_full_gate_reasons"]["missing_cost_and_liquidity_evidence"]==len(observed)
    assert not r["numerical_gate_passed"] and not r["promotion_allowed"]


def test_adverse_mark_liquidates_and_halted_targets_do_not_inflate_coverage():
    xs=trend(120)
    marks=list(xs)
    b=xs[75]
    marks[75]=Candle(b.timestamp,b.open,b.high,b.open*.6,b.open*.65,b.volume)
    ds=dataset(xs,marks)
    trace=_observations(ds)
    run,observed=_run(ds,trace,0,replace(BASE,leverage=10,max_drawdown=.9))
    r=_stats(run,ds,trace,0,observed)
    assert run.liquidations==1 and r["halt_reason"]=="liquidation"
    assert "liquidation" in r["numerical_gate_failures"] and "account_halt" in r["numerical_gate_failures"]
    assert len(observed)<len(trace)
    assert r["target_coverage_fraction"]<.1 and r["bar_exposure_fraction"]<.1
    assert r["liquidation_mark_notional"]>0


def passing_metrics():
    # Unit input fixture for checking acceptance logic, not market evidence.
    return {"nonterminal_closed_trades":100,"nonterminal_win_rate":.99,
            "wilson95_one_sided_iid_lower":.94,
            "nonterminal_block_scenarios":{"5":{"p05_win_rate":.9,"p05_mean_net_pnl":1},
                                          "10":{"p05_win_rate":.9,"p05_mean_net_pnl":1}},
            "net_return":.02,"mean_net_pnl":1,"profit_factor":2,
            "max_sampled_drawdown":.10,"max_sampled_mark_notional_equity":.20,
            "bar_exposure_fraction":.10,"target_coverage_fraction":.10,
            "liquidations":0,"halt_reason":None}


@pytest.mark.parametrize("field,bad,reason",[
    ("nonterminal_closed_trades",99,"insufficient_nonterminal_closes"),
    ("nonterminal_win_rate",.8999,"nonterminal_win_below_90_or_undefined"),
    ("nonterminal_win_rate",None,"nonterminal_win_below_90_or_undefined"),
    ("wilson95_one_sided_iid_lower",.849,"wilson_lower_below_85_or_undefined"),
    ("nonterminal_block_scenarios",{},"block_5_insufficient"),
    ("net_return",0.,"net_return_nonpositive"),
    ("mean_net_pnl",0.,"expectancy_nonpositive_or_undefined"),
    ("profit_factor",None,"profit_factor_not_above_one"),
    ("max_sampled_drawdown",.1001,"drawdown_exceeds_bound"),
    ("max_sampled_mark_notional_equity",.2001,"sampled_exposure_exceeds_bound"),
    ("bar_exposure_fraction",.0999,"bar_exposure_below_10"),
    ("target_coverage_fraction",.0999,"target_coverage_below_10"),
    ("liquidations",1,"liquidation"),
    ("halt_reason","drawdown","account_halt"),
])
def test_strict_thresholds_fail_each_condition(field,bad,reason):
    assert not _gate(passing_metrics())
    r=passing_metrics();r[field]=bad
    assert reason in _gate(r)


def test_wilson_and_blocks_do_not_turn_few_wins_or_ties_into_proof():
    assert _wilson_lower(0,0) is None
    assert _wilson_lower(1,1)<.5
    assert _wilson_lower(90,100)<.85
    assert _wilson_lower(99,100)>.85
    assert not _blocks([1]*29)
    values=[1]*90+[0]*10
    a=_blocks(values)
    assert a==_blocks(values) and set(a)=={"5","10"}
    assert all(x["p05_win_rate"]<1 for x in a.values())
    r=passing_metrics()
    r["nonterminal_block_scenarios"]["5"]={"p05_win_rate":.79,"p05_mean_net_pnl":-1}
    assert "block_5_p05_win_below_80" in _gate(r)
    assert "block_5_p05_expectancy_nonpositive" in _gate(r)


def test_all_cases_deterministic_cli_and_no_promotion(tmp_path):
    a,b=dataset(trend(90)),dataset(range_bars(90))
    report=study([a,b])
    assert report==study([a,b]) and not report["selection_allowed"] and report["winner"] is None
    assert len(report["studies"])==2
    for s in report["studies"]:
        assert s["entire_trace_full_gate_abstained"]
        assert [(r["policy"],r["cost_multiplier"]) for r in s["cases"]]==[
            (p,c) for p in POLICIES for c in COSTS]
        for r in s["cases"]:
            assert r["wins"]+r["losses"]+r["break_even"]==r["closed_trades"]
            assert sum(r["target_observations"].values())==r["eligible_open_observations"]
            assert 0<=r["target_coverage_fraction"]<=1 and 0<=r["bar_exposure_fraction"]<=1
            assert not r["promotion_allowed"] and not r["numerical_gate_passed"]
    assert all(s["fixed_cells"]==4 and not s["all_numerical_cells_pass"] for s in report["screens"])
    with pytest.raises(ValueError,match="duplicate"):
        study([a,a])
    with pytest.raises(ValueError,match="73–5000"):
        study([dataset(trend(72))])
    path=tmp_path/"fixture.json";save_dataset(a,path)
    root=Path(__file__).resolve().parents[1]
    cmd=[sys.executable,"-B","-m","tradebot.regime_ensemble_research","--dataset",str(path)]
    ok=subprocess.run(cmd,cwd=root,capture_output=True,text=True,timeout=20)
    assert ok.returncode==0,ok.stderr
    assert json.loads(ok.stdout)["studies"][0]==report["studies"][0]
    path.write_text("{}")
    fail=subprocess.run(cmd,cwd=root,capture_output=True,text=True,timeout=20)
    assert fail.returncode==2 and not fail.stdout
