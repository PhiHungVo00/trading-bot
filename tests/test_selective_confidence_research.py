"""Frozen confidence buckets, support, chronology, complete test accounting and CLI."""
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import run

import pytest

from tradebot.backtest import _History
from tradebot.futures_data import FundingEvent, FuturesDataset, save_dataset
from tradebot.models import Candle
from tradebot.selective_confidence_research import (
    BASE,
    BINS,
    FAMILIES,
    _block_sensitivity,
    _bucket,
    _counts,
    _EpochSignal,
    _fit,
    _labels,
    _pbin,
    _pool,
    _stage,
    _wilson,
    main,
    protocol,
    report,
    study,
)


def ds(prices,venue="synthetic"):
    t=datetime(2025,1,1,tzinfo=UTC)
    bars=[Candle(t+i*timedelta(hours=1),p,p,p,p,0) for i,p in enumerate(prices)]
    events=[FundingEvent(b.timestamp,.0001,b.open) for b in bars[8::8]]
    return FuturesDataset("TESTUSDT","1h",bars,bars,events,venue)


def test_training_and_calibration_support_are_separate_and_smoothing_applied():
    strong=("strong","high")
    weak=("weak","high")
    rare=("disagree","low")
    train=[(strong,True)]*20+[(weak,False)]*7+[(rare,True)]*5
    cal=[(strong,True)]*10+[(weak,True)]*7+[(rare,True)]*20
    model=_fit("momentum",train,cal)
    assert model.training["strong"]["p"]==pytest.approx(21/22)
    assert model.calibration[BINS[3]]["p"]==pytest.approx(11/12)
    assert model.probability(strong)==pytest.approx(11/12)
    assert model.probability(weak) is None  # calibration only seven despite all wins
    assert model.probability(rare) is None  # training below floor despite calibration 20 wins
    assert model.cal_without_training_support==20
    vol=_fit("momentum-volatility",train,cal)
    assert vol.probability(("strong","low")) is None
    for boundary,index in ((.49,0),(.5,1),(.7,2),(.9,3)):
        assert _pbin(boundary)==BINS[index]


def test_epoch_acceptance_is_once_and_features_ignore_future():
    rise=list(range(100,140))
    rising=ds(rise).trades
    feature=_bucket(rising,1)
    assert feature[0]=="strong"
    model=_fit("momentum",[(feature,True)]*20,[(feature,True)]*10)
    s=_EpochSignal(timedelta(hours=1),model,.9)
    assert s.signal(_History(list(rising)))==1
    assert s.signal(ds(rise+[140,141]).trades)==1
    assert len(s.opportunities)==1
    o=s.opportunities[0]
    assert o.executable-o.observed==timedelta(hours=1)
    assert o.observed-rising[-1].timestamp==timedelta(hours=1)
    assert s.signal(ds([100]*40).trades)==0
    stronger_down=list(range(150,110,-1))
    rolling=_EpochSignal(timedelta(hours=1),model,.9)
    assert rolling.signal(ds(stronger_down).trades)==-1
    unsupported=_fit("momentum",[],[])
    abstain=_EpochSignal(timedelta(hours=1),unsupported,.7)
    assert abstain.signal(rising)==0
    assert abstain.signal(ds(rise+[150]).trades)==0
    assert len(abstain.opportunities)==1 and abstain.opportunities[0].decision=="unsupported"
    low=_fit("momentum",[(feature,True)]*20,[(feature,False)]*10)
    rejected=_EpochSignal(timedelta(hours=1),low,.7)
    assert rejected.signal(rising)==0
    assert rejected.opportunities[0].decision=="below_threshold"
    assert _bucket(ds([100]*40).trades,1)==("disagree","low")


def test_boundary_terminal_labels_excluded_but_test_counts_every_close():
    data=ds(list(range(100,250)))
    out,opps,cut=_stage(data,30,100,BASE)
    assert len(opps)==1
    assert out.closed_trades==1 and out.trades[-1].reason=="terminal"
    assert _labels(out,opps)==[]
    metrics,values=_counts(out,opps,cut,BASE)
    assert metrics["closed"]==metrics["entries"]==metrics["terminal_closed"]==1
    assert metrics["net_pnl"]==pytest.approx(out.final_equity-BASE.initial_cash)
    assert metrics["fees"]>0 and metrics["slippage_non_liquidation_fills"]>0
    assert len(values)==1
    # Only allowable opportunity is beyond this short test stage's last opening.
    tiny,ops,boundary=_stage(data,30,31,BASE)
    counts,_=_counts(tiny,ops,boundary,BASE)
    assert counts["boundary_unexecutable_epochs"]==counts["boundary_accepted_epochs"]==1
    assert counts["eligible_epochs"]==counts["entries"]==0


def test_fixed_walk_forward_models_do_not_read_calibration_or_test_future():
    prices=[100+(i%20)*(.3 if i//20%2==0 else -.3) for i in range(600)]
    original=study(ds(prices))
    a,b,c=240,360,480
    assert original["folds"][0]["train_indices"]==[30,a]
    assert original["folds"][0]["calibration_indices"]==[a,b]
    assert original["folds"][0]["test_indices"]==[b,c]
    mutated=prices[:b]+[200+(i%5)*10 for i in range(len(prices)-b)]
    changed=study(ds(mutated))
    f0,f1=original["folds"][0],changed["folds"][0]
    assert f0["models"]==f1["models"]
    assert f0["train_baseline"]==f1["train_baseline"]
    assert f0["calibration_baseline"]==f1["calibration_baseline"]
    assert f0["test_cases"]!=f1["test_cases"]
    # Altering only second test window cannot change either prior-fold report
    # or the second fold's locked training/calibration frequencies.
    tail_changed=study(ds(prices[:c]+[500+(i%7)*4 for i in range(len(prices)-c)]))
    assert original["folds"][0]==tail_changed["folds"][0]
    assert original["folds"][1]["models"]==tail_changed["folds"][1]["models"]
    for fold in original["folds"]:
        assert fold["train_natural_labels"]+fold["train_baseline"]["terminal_closed"]==fold["train_baseline"]["closed"]
        assert fold["calibration_natural_labels"]+fold["calibration_baseline"]["terminal_closed"]==fold["calibration_baseline"]["closed"]


def test_all_cases_and_cost_coverage_denominators():
    prices=[100+(i%15)*(.1 if i//15%2==0 else -.1) for i in range(1100)]
    dataset=ds(prices)
    r=report([dataset])
    assert r["selection_allowed"] is r["execution_authorized"] is r["exchange_orders"] is False
    assert r["winner"] is None and not r["independent_validation"]
    assert r["studies"][0]["data_status"]=="synthetic"
    assert len(r["protocol_sha256"])==64
    st=r["studies"][0]
    expected=[(name,cost) for cost in (1,2) for name in ["trend8-24",*protocol()["candidate_ids"]]]
    for fold in st["folds"]:
        assert [(x["candidate"],x["cost_multiplier"]) for x in fold["test_cases"]]==expected
        assert set(fold["models"])==set(FAMILIES)
        # identical pre-frozen choices for nominal and stress even if risk
        # limits mean different actual fill counts.
        for low,high in zip(fold["test_cases"][:5],fold["test_cases"][5:]):
            assert all(low[k]==high[k] for k in (
                "accepted_eligible","unsupported","below_threshold","eligible_epochs"))
    assert [(x["candidate"],x["cost_multiplier"]) for x in st["pooled_cases"]]==expected
    for row in st["pooled_cases"]:
        assert row["eligible_epochs"]==row["accepted_eligible"]+row["unsupported"]+row["below_threshold"]
        assert row["accepted_eligible"]==row["entries"]+row["accepted_eligible_unfilled"]
        assert row["wins"]+row["losses"]+row["break_even"]==row["closed"]
        assert row["entries"]==row["closed"]+row["open_positions"]
        assert row["observed_epochs"]==row["eligible_epochs"]+row["boundary_unexecutable_epochs"]
        if not row["closed"]:
            assert row["win_rate"] is None and row["wilson_nominal95_iid_diagnostic"] is None
            assert "win_rate_target" in row["gate_failures"]
    assert report([dataset])==r


def test_diagnostics_and_gate_cannot_pass_by_abstaining():
    assert _wilson(0,0) is None
    assert _wilson(100,100)[0]>.9
    assert _block_sensitivity([[1]*29]) is None
    assert _block_sensitivity([[1]*15,[1]*15])=={"3":[1,1],"8":[1,1]}
    assert all(v[0]<=v[1] for v in _block_sensitivity([[1,-1]*30,[]]).values())
    empty=study(ds([100]*100))["pooled_cases"]
    assert all(r["win_rate"] is None and r["realized_coverage"] is None for r in empty)
    data=ds(list(range(100,230)))
    res,ops,cut=_stage(data,30,100,BASE)
    metrics,vals=_counts(res,ops,cut,BASE)
    assert "closed_trade_floor" in _pool([metrics],[vals])["gate_failures"]
    mocked={**metrics,"closed":100,"wins":100,"losses":0,"eligible_epochs":100,
            "entries":100,"accepted_eligible":100,"net_pnl":100,"max_drawdown":.02}
    assert _pool([mocked],[[1]*100])["gate_failures"]==[]
    bad={**mocked,"max_drawdown":.5,"halted":1}
    assert {"drawdown","liquidation_halt_or_residual"}<=set(_pool([bad],[[1]*100])["gate_failures"])


def test_validation_and_cli(tmp_path,capsys):
    data=ds([100]*100,"custom")
    assert study(data)["data_status"]=="user_supplied_unverified"
    with pytest.raises(ValueError,match="duplicate"):
        report([data,data])
    with pytest.raises(ValueError,match="at least one"):
        report([])
    with pytest.raises(TypeError,match="validated"):
        study(data.trades)
    with pytest.raises(ValueError,match="100–5000"):
        study(ds([100]*99))
    p=tmp_path/"input.json"
    save_dataset(ds([100]*100),p)
    repo=Path(__file__).resolve().parents[1]
    cmd=[sys.executable,"-B","-m","tradebot.selective_confidence_research","--dataset",str(p)]
    completed=run(cmd,check=True,cwd=repo,capture_output=True,text=True)
    assert json.loads(completed.stdout)["studies"][0]["data_status"]=="synthetic"
    assert main(["--dataset",str(p)])==0
    assert json.loads(capsys.readouterr().out)["winner"] is None
    p.write_text("{}")
    with pytest.raises(SystemExit) as error:
        main(["--dataset",str(p)])
    assert error.value.code==2


def test_supported_model_replay_enters_at_strict_next_open_and_counts_terminal():
    data=ds(list(range(100,250)))
    feature=_bucket(data.trades[:30],1)
    model=_fit("momentum",[(feature,True)]*20,[(feature,True)]*10)
    out,opps,cut=_stage(data,30,100,BASE,model,.9)
    counts,_=_counts(out,opps,cut,BASE)
    assert counts["entries"]==counts["closed"]==1
    assert out.trades[0].timestamp==data.trades[31].timestamp
    assert opps[0].observed==data.trades[30].timestamp
    assert counts["terminal_closed"]==1
    assert counts["unsupported"]==counts["accepted_eligible_unfilled"]==0
