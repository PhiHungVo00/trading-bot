"""Causal order, adverse price, position lifecycle, and report integrity."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tradebot.exit_policy_research import (
    BASE, FAST, SLOW, WARMUP, POLICIES, COST_MULTIPLIERS, ManagedTarget,
    _run, _metrics, _uncertainty, _atr, study,
)
from tradebot.futures import run_futures
from tradebot.futures_cli import trend_target
from tradebot.futures_data import FuturesDataset, FundingEvent, save_dataset
from tradebot.models import Candle

FIRST=datetime(2025,1,1,tzinfo=timezone.utc)
STEP=timedelta(hours=1)


def candle(i, o=100., h=101., l=99., c=100.):
    return Candle(FIRST+i*STEP,o,h,l,c,100.)


def bars(n=70):
    return [candle(i) for i in range(n)]


def fills(run,action):
    return [f for f in run.trades if f.action==action]


@pytest.mark.parametrize("side",[1,-1])
def test_both_thresholds_touched_use_adverse_reason_next_eligible_market(side):
    xs=bars(40)
    xs[31]=candle(31,100,105,95,100)
    # The target is not filled at its threshold or the coincident opening.
    gap=94 if side==1 else 106
    xs[33]=candle(33,gap,gap+1,gap-1,gap)
    run,a=_run(xs,xs,(),POLICIES[1],BASE,entry_target=lambda _:side)
    opening,=fills(run,"open")
    close,=fills(run,"close")
    assert opening.timestamp==xs[31].timestamp
    assert close.timestamp==xs[33].timestamp and close.net_pnl<0
    assert close.price==pytest.approx(gap*(1-side*BASE.slippage_bps/10_000))
    assert a.triggers[0]["reason"]=="atr_stop" and a.triggers[0]["both_hit"]
    assert a.triggers[0]["entry_atr"]==2
    assert a.triggers[0]["observation"]==xs[32].timestamp.isoformat()
    assert a.triggers[0]["eligible_open"]==xs[33].timestamp.isoformat()
    m=_metrics(run,xs,a)
    assert m["realized_exit_reasons"]=={"atr_stop":1}
    assert m["bar_exposure_fraction"]==pytest.approx(2/(len(xs)-WARMUP))
    assert m["win_rate"]==0 and m["mean_net_pnl"]<0
    assert m["profit_factor"]==0 and m["closed_trades"]==1


def test_favorable_trigger_is_not_guaranteed_profit_and_rearm_requires_raw_change():
    xs=bars(46)
    xs[31]=candle(31,100,103,99,101)
    xs[33]=candle(33,96,97,95,96)
    choose=lambda hist: 1 if len(hist)<=37 or len(hist)>38 else 0
    run,a=_run(xs,xs,(),POLICIES[1],BASE,entry_target=choose)
    assert a.triggers[0]["reason"]=="atr_target"
    first=fills(run,"close")[0]
    assert first.timestamp==xs[33].timestamp and first.net_pnl<0
    # Raw remains long on every bar until the observed neutral one at i=37.
    assert [f.timestamp for f in fills(run,"open")][:2]==[xs[31].timestamp,xs[40].timestamp]


def test_trailing_uses_previous_completed_extreme_not_same_bar_high():
    xs=bars(44)
    xs[31]=candle(31,100,110,97,109)  # original stop around 96, no breach
    xs[32]=candle(32,109,110,105,109) # previous high now gives 106 stop
    xs[34]=candle(34,103,104,102,103)
    run,a=_run(xs,xs,(),POLICIES[3],BASE,entry_target=lambda _:1)
    assert a.triggers[0]["stop_level"]==106
    assert a.triggers[0]["observation"]==xs[33].timestamp.isoformat()
    assert fills(run,"close")[0].timestamp==xs[34].timestamp
    assert fills(run,"open")[0].timestamp==xs[31].timestamp


def test_time_stop_counts_completed_held_bars_and_waits_for_eligible_open():
    xs=bars(62)
    run,a=_run(xs,xs,(),POLICIES[2],BASE,entry_target=lambda _:1)
    trigger,=a.triggers
    assert trigger["reason"]=="time_stop" and trigger["held_bars"]==24
    assert trigger["observation"]==xs[55].timestamp.isoformat()
    assert fills(run,"close")[0].timestamp==xs[56].timestamp


def test_already_scheduled_reversal_never_applies_old_exit_to_new_position():
    xs=bars(40)
    xs[31]=candle(31,100,105,95,100)
    # i=29 signals long at i=31, i=30 signals short at i=32.
    choose=lambda hist: 1 if len(hist)==30 else -1
    run,a=_run(xs,xs,(),POLICIES[1],BASE,entry_target=choose)
    assert not any(t["side"]==1 for t in a.triggers)
    assert [(f.timestamp,f.direction) for f in fills(run,"open")][:2]==[
        (xs[31].timestamp,1),(xs[32].timestamp,-1)]
    assert fills(run,"close")[0].reason=="signal"


def test_prefix_invariance_of_managed_targets_and_entry_atr():
    xs=bars(80)
    xs[31]=candle(31,100,105,95,100)
    ys=list(xs)
    for i in range(40,len(ys)):
        ys[i]=candle(i,200,300,150,210)
    for policy in POLICIES:
        aa,bb=(ManagedTarget(policy,BASE,lambda _:1) for _ in range(2))
        for i in range(29,len(xs)):
            x,y=aa(xs[:i+1]),bb(ys[:i+1])
            if i<40:
                assert x==y
                assert aa.pending==bb.pending and aa.triggers==bb.triggers
                assert _atr(xs[:i+1])==_atr(ys[:i+1])
        for t,d in aa.executions.items():
            if t<=xs[41].timestamp:
                assert bb.executions[t]==d


def test_baseline_matches_unmodified_engine_and_keeps_funding_and_costs():
    xs=[candle(i,100+(i%12),102+(i%12),98+(i%12),100+(i%12)) for i in range(120)]
    events=[FundingEvent(x.timestamp,.002,x.open) for x in xs[8::8]]
    run,a=_run(xs,xs,events,POLICIES[0],BASE)
    start=xs[WARMUP].timestamp
    baseline=run_futures(xs,trend_target(FAST,SLOW),BASE,marks=xs,funding=events,
        trade_start=start,settle_at_end=True,observation_lag=timedelta(0),observation_start=start)
    assert run==baseline and not a.triggers
    stressed,_=_run(xs,xs,events,POLICIES[0],replace(BASE,fee_bps=10,slippage_bps=10))
    assert stressed.final_equity<=run.final_equity and stressed.fees_paid>run.fees_paid
    assert run.funding_events>0 and run.funding_net!=0


def test_mark_liquidation_precedes_discretionary_trigger_and_does_not_reenter():
    xs=bars(60)
    marks=list(xs)
    marks[32]=candle(32,100,101,80,85)
    xs[31]=candle(31,100,105,95,100)
    cfg=replace(BASE,leverage=10,max_drawdown=.90)
    run,a=_run(xs,marks,(),POLICIES[1],cfg,entry_target=lambda _:1)
    assert run.liquidations==1 and run.halt_reason=="liquidation"
    close,=fills(run,"close")
    assert close.timestamp==xs[32].timestamp and close.reason=="liquidation"
    metrics=_metrics(run,xs,a)
    assert metrics["realized_exit_reasons"]=={"liquidation":1}
    assert metrics["liquidation_mark_notional"]>0 and metrics["mean_net_pnl"]<0


def test_atr_zero_skips_managed_new_entries_and_reports_no_trades():
    xs=[candle(i,100,100,100,100) for i in range(45)]
    run,a=_run(xs,xs,(),POLICIES[1],BASE,entry_target=lambda _:1)
    assert not run.trades and a.zero_atr_decisions>0
    r=_metrics(run,xs,a)
    assert r["win_rate"] is None and r["mean_net_pnl"] is None and r["profit_factor"] is None
    assert r["wilson_95_iid_illustration"] is None and r["block_bootstrap_95_conditional"] is None


def test_uncertainty_small_samples_and_bootstrap_deterministic():
    assert _uncertainty([])["wilson_95_iid_illustration"] is None
    small=_uncertainty([1]*3)
    lo,hi=small["wilson_95_iid_illustration"]
    assert .43 < lo < .45 and hi==pytest.approx(1)
    assert small["block_bootstrap_95_conditional"] is None
    p=[1.]*20+[-3.]*20
    out=_uncertainty(p)
    assert out==_uncertainty(p)
    lower,upper=out["block_bootstrap_95_conditional"]["win_rate"]
    assert 0<=lower<.5<upper<=1
    lower,upper=out["block_bootstrap_95_conditional"]["mean_net_pnl"]
    assert lower < -1 < upper


def test_all_cases_and_actual_offline_cli(tmp_path):
    xs=tuple(candle(i,100+i%12,101+i%12,99+i%12,100+i%12) for i in range(80))
    ds=FuturesDataset("TESTUSDT","1h",xs,xs,(),"synthetic")
    report=study(ds)
    assert report==study(ds) and report["exchange_orders"] is False
    assert report["inference"]["selection_allowed"] is False
    assert [(r["policy"],r["cost_multiplier"]) for r in report["cases"]]==[
        (p.name,m) for p in POLICIES for m in COST_MULTIPLIERS]
    for row in report["cases"]:
        assert row["wins"]+row["losses"]+row["break_even"]==row["closed_trades"]
        assert 0<=row["bar_exposure_fraction"]<=1
        assert row["executed_turnover_over_initial_equity"]>=0
        assert row["sample_status"]=="insufficient_closed_trades"
    path=tmp_path/"synthetic.json"
    save_dataset(ds,path)
    cmd=[sys.executable,"-B","-m","tradebot.exit_policy_research","--dataset",str(path)]
    proc=subprocess.run(cmd,cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=20)
    assert proc.returncode==0,proc.stderr
    output=json.loads(proc.stdout)
    assert output["market"]["declared_venue"]=="synthetic"
    assert len(output["input_file_sha256"])==64 and output["cases"]==report["cases"]
    path.write_text("{}")
    invalid=subprocess.run(cmd,capture_output=True,text=True,timeout=20)
    assert invalid.returncode==2 and invalid.stdout==""
    with pytest.raises(ValueError,match="31–5000"):
        study(FuturesDataset("TESTUSDT","1h",xs[:30],xs[:30],(),"synthetic"))
