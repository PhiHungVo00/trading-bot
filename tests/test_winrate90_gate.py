"""A high observed win rate is not permission, independent evidence or profit."""
import json
import sqlite3
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import run

import pytest

from tradebot import winrate90_gate as gate
from tradebot.futures import FuturesConfig, run_futures
from tradebot.futures_data import FundingEvent, FuturesDataset, save_dataset
from tradebot.models import Candle

START=datetime(2027,1,2,tzinfo=UTC)
END=START+timedelta(days=30)
REGISTERED=START-timedelta(days=1)


def plan(**kw):
    return {"schema":1,"strategy":"sma-8-24","symbol":"BTCUSDT","interval":"1h",
            "start":START.isoformat(),"end":END.isoformat(),"initial_cash":10000,
            "allocation":.1,"fee_bps":5,"slippage_bps":5,**kw}


def dataset(*,symbol="BTCUSDT",venue="binance-usdm",count=750):
    # Synthetic test fixture only: venue label tests schema validation, not
    # authenticity. This never establishes an actual independent dataset.
    bars=[]
    for i in range(count):
        p=100+(i%40 if i//40%2==0 else 40-i%40)
        bars.append(Candle(START+timedelta(hours=i-30),p,p,p,p,1))
    events=[FundingEvent(b.timestamp,.0001,b.close) for b in bars[::8]]
    return FuturesDataset(symbol,"1h",bars,bars,events,venue)


def row(pnls,nonterminal=None,**kw):
    return {**gate.trade_diagnostics(pnls,len(pnls) if nonterminal is None else nonterminal),
            "total_return":sum(pnls)/10000,"max_drawdown":.05,"liquidations":0,
            "halt_reason":None,"open_positions":0,"max_sampled_gross_mark_equity_proxy":.1,
            "bar_exposure_fraction":.2,**kw}


def test_target_and_dependence_are_distinct_from_net():
    tiny=row([1]*9+[-1])
    assert tiny["win_rate"]==.9
    assert tiny["wilson95_one_sided_iid_reference_lower"] is None
    assert tiny["block_scenarios"] is None
    assert "insufficient_nonterminal_closed_trades" in gate.failures(tiny)
    high_negative=row([1]*90+[-20]*10)
    assert high_negative["win_rate"]==.9
    assert high_negative["net_expectancy_quote"]==-1.1
    assert .83<high_negative["wilson95_one_sided_iid_reference_lower"]<.85
    assert {"nonpositive_return_or_expectancy","adverse_block_scenario_or_missing",
            "wilson_iid_reference_below_floor_or_missing"}<=set(gate.failures(high_negative))
    assert high_negative["block_scenarios"]==row([1]*90+[-20]*10)["block_scenarios"]
    positive=row([1]*100)
    assert gate.failures(positive)==[]
    assert positive["wilson95_one_sided_iid_reference_lower"]>.95
    assert all(x["win_p05"]==1 and x["mean_net_quote_p05"]==1 for x in positive["block_scenarios"].values())
    assert "insufficient_nonterminal_closed_trades" in gate.failures(row([1]*100,99))
    terminal_loss=row([1]*100+[-150],100)
    assert terminal_loss["terminal_closed_trades"]==1 and terminal_loss["closed_trades"]==101
    assert "nonpositive_return_or_expectancy" in gate.failures(terminal_loss)
    assert row([1,0,-1])["win_rate"]==pytest.approx(1/3)
    assert row([])["win_rate"] is None
    assert "observed_win_rate_below_target" in gate.failures(row([]))
    for pair in ((101,100),(-1,1),(True,100)):
        with pytest.raises(ValueError):
            gate.wilson_lower(*pair)
    assert gate.wilson_lower(0,100)==0
    with pytest.raises(ValueError):
        gate.trade_diagnostics([1],2)
    with pytest.raises(ValueError):
        gate.trade_diagnostics([float("nan")],1)


def test_risk_cannot_be_concealed_by_high_win_rate():
    r=row([1]*100,liquidations=1,halt_reason="liquidation",max_drawdown=.3,
          open_positions=1,max_sampled_gross_mark_equity_proxy=.3,bar_exposure_fraction=.01)
    assert {"risk_liquidation_halt_or_drawdown","open_position_not_accounted",
            "gross_exposure_proxy_exceeded_or_missing","insufficient_bar_exposure_coverage"}==set(gate.failures(r))
    assert "gross_exposure_proxy_exceeded_or_missing" in gate.failures(row([1]*100,max_sampled_gross_mark_equity_proxy=None))
    assert "risk_liquidation_halt_or_drawdown" in gate.failures(row([1]*100,max_drawdown=.101))


@pytest.mark.parametrize("changes",[
    {"schema":True},{"unknown":1},{"strategy":"martingale"},{"symbol":"btcusdt"},
    {"symbol":None},{"interval":"1s"},{"interval":[]},{"allocation":.1001},{"initial_cash":0},
    {"fee_bps":0},{"slippage_bps":False},{"start":START.replace(minute=1).isoformat()},
    {"end":(START+timedelta(days=1)).isoformat()},
    {"end":(START+timedelta(days=3000)).isoformat()},
])
def test_reject_invalid_or_concealed_risk_plans(changes):
    with pytest.raises(ValueError):
        gate.normalize_plan(plan(**changes))


def test_preregistration_overlap_and_one_use(tmp_path):
    ledger=tmp_path/"gate.sqlite"
    with pytest.raises(ValueError,match="AFTER"):
        gate.register(ledger,plan(),now=START)
    registration=gate.register(ledger,plan(),now=REGISTERED)
    key=registration["plan_id"]
    assert len(key)==64 and registration["status"]=="registered_not_evaluated"
    with pytest.raises(ValueError,match="overlapping"):
        gate.register(ledger,plan(interval="4h"),now=REGISTERED)
    # Adjacent future periods are allowed; no overlap with same symbol.
    gate.register(ledger,plan(start=END.isoformat(),end=(END+timedelta(days=30)).isoformat()),now=REGISTERED)
    with pytest.raises(ValueError,match="unknown"):
        gate.evaluate(ledger,"unknown",dataset(),now=END)
    with pytest.raises(ValueError,match="complete prospective"):
        gate.evaluate(ledger,key,dataset(),now=START)
    for ds in (dataset(symbol="ETHUSDT"),dataset(venue="synthetic"),dataset(count=749)):
        with pytest.raises(ValueError,match="exact venue"):
            gate.evaluate(ledger,key,ds,now=END)
    result=gate.evaluate(ledger,key,dataset(),now=END)
    assert result["status"]=="blocked" and result["accepted"] is False
    assert not result["exchange_orders"] and not result["automatic_activation"]
    assert [r["cost_multiplier"] for r in result["cases"]]==[1,2]
    assert result["cases"][1]["fee_bps"]==10
    assert len(result["evidence_sha256"])==64
    with sqlite3.connect(ledger) as db:
        saved=db.execute("SELECT evidence,report FROM receipts").fetchone()
    assert saved[0]==result["evidence_sha256"] and json.loads(saved[1])==json.loads(gate.canonical(result))
    with pytest.raises(ValueError,match="already consumed"):
        gate.evaluate(ledger,key,dataset(),now=END)


def test_replay_exception_consumes_and_engine_change_blocks(tmp_path,monkeypatch):
    ledger=tmp_path/"gate.sqlite"
    key=gate.register(ledger,plan(strategy="reversal-5"),now=REGISTERED)["plan_id"]
    original_engine=gate.engine_hash
    monkeypatch.setattr(gate,"engine_hash",lambda:"modified")
    with pytest.raises(ValueError,match="identity"):
        gate.evaluate(ledger,key,dataset(),now=END)
    monkeypatch.setattr(gate,"engine_hash",original_engine)
    def reject(*args,**kw):
        raise ValueError("simulator fault")
    monkeypatch.setattr(gate,"_replay",reject)
    with pytest.raises(ValueError,match="fault"):
        gate.evaluate(ledger,key,dataset(),now=END)
    with pytest.raises(ValueError,match="consumed"):
        gate.evaluate(ledger,key,dataset(),now=END)


def test_external_independence_still_required_if_technical_rows_pass(tmp_path,monkeypatch):
    ledger=tmp_path/"gate.sqlite"
    key=gate.register(ledger,plan(),now=REGISTERED)["plan_id"]
    monkeypatch.setattr(gate,"_replay",lambda *args: {"failed_checks":[]})
    # A mocked favorable technical result must NEVER imply external provenance
    # or authorization. This is not a real positive strategy backtest.
    r=gate.evaluate(ledger,key,dataset(),now=END)
    assert r["technical_checks_passed"] and r["status"]=="pending_external_independence_review"
    assert not r["accepted"] and not r["independent_provenance_verified"] and not r["automatic_activation"]


def test_real_settlement_and_exposure_reconciliation():
    ds=dataset()
    cfg=FuturesConfig(leverage=1,allocation=.1,max_drawdown=.1)
    result=run_futures(ds.trades,lambda _:1,cfg,marks=ds.marks,funding=ds.funding,
                       trade_start=START,settle_at_end=True,observation_lag=timedelta(0),observation_start=START)
    r=gate._summarize(ds,result)
    assert r["terminal_closed_trades"]==1 and r["nonterminal_closed_trades"]==0
    assert r["net_pnl_quote"]==pytest.approx(result.final_equity-result.initial_cash)
    assert r["bar_exposure_fraction"]>.99 and r["no_entry_bar_fraction"]>.99
    assert .09<r["max_sampled_gross_mark_equity_proxy"]<=.2
    with pytest.raises(ValueError,match="unclosed"):
        gate._summarize(ds,replace(result,open_direction=1))
    with pytest.raises(ValueError,match="unmatched"):
        gate._summarize(ds,replace(result,trades=result.trades[1:]))
    with pytest.raises(ValueError,match="reconciliation"):
        gate._summarize(ds,replace(result,final_equity=result.final_equity+10))
    with pytest.raises(ValueError,match="coverage"):
        gate._summarize(ds,replace(result,equity_curve=result.equity_curve[:-1]))
    early=replace(result.trades[0],timestamp=ds.trades[0].timestamp)
    with pytest.raises(ValueError,match="outside"):
        gate._summarize(ds,replace(result,trades=(early,*result.trades[1:])))
    # The non-SMA allowlisted existing research path must also run.
    r2=gate._replay(ds,gate.normalize_plan(plan(strategy="reversal-5")),2)
    assert r2["cost_multiplier"]==2 and r2["liquidations"]==0


def summaries():
    base={"wins":90,"losses":10,"break_even":0,"closed_trades":100,"total_return":-.01,
          "expectancy_quote":-1,"liquidations":0,"halt_reason":None,"max_drawdown":.06}
    exitreport={"mode":"paper-exploratory-exit-policy","market":{"interval":"1h"},
                "cases":[{"policy":"ref","cost_multiplier":1,**base}]}
    entryreport={"mode":"paper_entry_filter_study","studies":[{"interval":"1h",
                "cases":[{"candidate":"ref","cost_multiplier":1,**base,"wins":9,"losses":1,"closed_trades":10}]}]}
    calibration={"mode":"historical_paper_diagnostics_only","interval":"1h",
                 "cases":[{"fast":8,"slow":24,"leverage":1,"cost_multiplier":1,**base}],
                 "secondary_benchmarks":[{"name":"bench","base":base,"double_cost":base}],
                 "cash_reference":{**base,"wins":0,"losses":0,"closed_trades":0,"total_return":0,"expectancy_quote":None}}
    return [exitreport,entryreport,calibration]


def test_existing_reports_never_promote_and_cli_import(tmp_path):
    for report,num in zip(summaries(),(1,1,4)):
        r=gate.audit(report)
        assert r["blocked"]==num and r["passed"]==0
        assert all("no_prospective_registration" in x["reasons"] for x in r["cases"])
    neg=gate.audit(summaries()[0])["cases"][0]
    assert "nonpositive_return_or_expectancy" in neg["reasons"]
    assert "observed_win_rate_below_target" not in neg["reasons"]
    # Forged perfect historical report still no approval.
    old=summaries()[0]
    old["cases"][0].update(wins=100,losses=0,total_return=.1,expectancy_quote=10,halt_reason="drawdown")
    blocked=gate.audit(old)["cases"][0]
    assert "previously_inspected_or_unverified" in blocked["reasons"]
    assert "risk_liquidation_halt_or_drawdown" in blocked["reasons"]
    assert gate.audit(old)["accepted"] is False
    old["cases"][0]["wins"]=101
    with pytest.raises(ValueError):
        gate.audit(old)
    for v in ([],{"mode":"made_up"}):
        with pytest.raises(ValueError):
            gate.audit(v)
    path=tmp_path/"report.json"
    path.write_text(json.dumps(summaries()[0]))
    root=Path(__file__).resolve().parents[1]
    cmd=[sys.executable,"-B","-m","tradebot.winrate90_gate","audit","--report",str(path)]
    out=run(cmd,cwd=root,capture_output=True,text=True)
    assert out.returncode==0,out.stderr
    assert json.loads(out.stdout)["blocked"]==1
    path.write_text('{"mode":1,"mode":2}')
    out=run(cmd,cwd=root,capture_output=True,text=True)
    assert out.returncode==2
    source=tmp_path/"fixture.json"
    save_dataset(dataset(),source)
    # CLI freeze must use actual clock, not a caller-supplied timestamp.
    start=(datetime.now(UTC)+timedelta(days=2)).replace(minute=0,second=0,microsecond=0)
    manifest=tmp_path/"plan.json"
    manifest.write_text(json.dumps(plan(start=start.isoformat(),end=(start+timedelta(days=30)).isoformat())))
    ledger=tmp_path/"cli.sqlite"
    common=[sys.executable,"-B","-m","tradebot.winrate90_gate"]
    out=run(common+["freeze","--ledger",str(ledger),"--manifest",str(manifest)],cwd=root,capture_output=True,text=True)
    assert out.returncode==0,out.stderr
    key=json.loads(out.stdout)["plan_id"]
    out=run(common+["evaluate","--ledger",str(ledger),"--dataset",str(source),"--plan-id",key],
            cwd=root,capture_output=True,text=True)
    assert out.returncode==2 and "complete prospective horizon" in out.stderr
