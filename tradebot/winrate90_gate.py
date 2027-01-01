"""Prospectively registered, paper-only observed 90% win-rate research gate."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from math import fsum, isclose, sqrt
from pathlib import Path
from random import Random
from statistics import mean

from . import backtest, data, futures, futures_cli, futures_data, models, research, robustness
from .candidate_gate import canonical, digest
from .futures import FuturesConfig, run_futures
from .futures_data import FuturesDataset, load_dataset
from .market_regime import utc_timestamp
from .models import finite_number

MIN_CLOSED = 100
TARGET = .90
WILSON_FLOOR = .85
BLOCK_WIN_FLOOR = .80
MAX_DRAWDOWN = .10
MAX_ALLOCATION = .10
MAX_PROXY_EXPOSURE = .20
MIN_EXPOSURE_COVERAGE = .10
WARMUP = 30
BLOCKS = (5, 10)
REPETITIONS = 1000
SEED = 90
STRATEGIES = ("sma-8-24", "trend-8", "trend-20", "reversal-5")
PLAN_FIELDS = {"schema", "strategy", "symbol", "interval", "start", "end",
               "initial_cash", "allocation", "fee_bps", "slippage_bps"}


def protocol():
    return {
        "schema": "paper-winrate90-v1", "observed_target_both_costs": TARGET,
        "min_nonterminal_closed_both_costs": MIN_CLOSED, "wilson_one_sided_iid_reference": .95,
        "wilson_reference_floor": WILSON_FLOOR, "moving_block_lengths": BLOCKS,
        "moving_block_repetitions": REPETITIONS, "moving_block_seed": SEED,
        "moving_block_win_p05_floor": BLOCK_WIN_FLOOR, "moving_block_mean_p05_strictly_positive": True,
        "max_sampled_drawdown": MAX_DRAWDOWN, "leverage": 1, "max_entry_allocation": MAX_ALLOCATION,
        "max_sampled_gross_mark_equity_proxy": MAX_PROXY_EXPOSURE,
        "min_bar_exposure_coverage": MIN_EXPOSURE_COVERAGE, "minimum_days": 30,
        "warmup_bars": WARMUP, "fee_and_slippage_bps_minimum_each_side": 5,
        "cost_multipliers": (1, 2), "allowlisted_strategies": STRATEGIES,
        "forced_terminal_close_included": True, "terminal_closes_excluded_from_minimum": True,
        "liquidations_allowed": 0, "risk_halts_allowed": 0, "automatic_activation": False,
    }


def engine_hash():
    files = [Path(__file__), *(Path(m.__file__) for m in (
        backtest, data, futures, futures_cli, futures_data, models, research, robustness
    ))]
    return digest({p.name: p.read_text(encoding="utf-8") for p in files})


def normalize_plan(plan):
    if not isinstance(plan,dict) or plan.keys()!=PLAN_FIELDS or type(plan["schema"]) is not int or plan["schema"]!=1:
        raise ValueError("expected all schema 1 plan fields and no extras")
    if plan["strategy"] not in STRATEGIES:
        raise ValueError("strategy must be a fixed allowlisted one-position rule")
    if not isinstance(plan["symbol"],str) or not re.fullmatch(r"[A-Z0-9]{1,24}USDT",plan["symbol"]):
        raise ValueError("expected uppercase USDT linear perpetual symbol")
    interval = plan["interval"]
    if not isinstance(interval,str) or interval not in data.INTERVALS or data.INTERVALS[interval] < 60:
        raise ValueError("expected fixed interval of at least 60 seconds")
    step = data.INTERVALS[interval]
    start,end = utc_timestamp(plan["start"]),utc_timestamp(plan["end"])
    if (start.timestamp()%step or end.timestamp()%step or end-start<timedelta(days=30)
            or (end-start).total_seconds()/step+WARMUP>50_000):
        raise ValueError("require aligned fixed horizon 30+ days within 50000 bars incl warmup")
    clean = dict(plan,start=start.isoformat(),end=end.isoformat())
    for key,lo,hi in (("initial_cash",100,1_000_000),("allocation",.001,MAX_ALLOCATION),
                      ("fee_bps",5,100),("slippage_bps",5,100)):
        value=finite_number(key,plan[key])
        if not lo<=value<=hi:
            raise ValueError(f"{key} outside fixed prudent research bounds")
        clean[key]=value
    return clean


def _clock(now=None):
    stamp=datetime.now(UTC) if now is None else now
    if not isinstance(stamp,datetime) or stamp.utcoffset()!=timedelta(0):
        raise ValueError("UTC registration/evaluation clock required")
    return stamp


def _connect(path):
    db=sqlite3.connect(path,timeout=10)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS plans(
            id TEXT PRIMARY KEY, manifest TEXT NOT NULL, engine TEXT NOT NULL,
            registered_at TEXT NOT NULL, symbol TEXT NOT NULL, starts TEXT NOT NULL, ends TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS consumed(
            id TEXT PRIMARY KEY REFERENCES plans(id), dataset TEXT UNIQUE NOT NULL, consumed_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS receipts(
            id TEXT PRIMARY KEY REFERENCES consumed(id), evidence TEXT NOT NULL, report TEXT NOT NULL
        );
    """)
    return db


def register(path, plan, *, now=None):
    plan=normalize_plan(plan)
    stamp=_clock(now)
    if utc_timestamp(plan["start"]) <= stamp:
        raise ValueError("prospective evaluation must start strictly AFTER registration")
    engine=engine_hash()
    key=digest({"plan":plan,"engine":engine,"protocol":protocol()})
    with closing(_connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        overlap=db.execute("SELECT 1 FROM plans WHERE symbol=? AND starts<? AND ends>?",
                           (plan["symbol"],plan["end"],plan["start"])).fetchone()
        if overlap:
            raise ValueError("overlapping or previously registered window for this symbol")
        db.execute("INSERT INTO plans VALUES(?,?,?,?,?,?,?)",
                   (key,canonical(plan),engine,stamp.isoformat(),plan["symbol"],plan["start"],plan["end"]))
    return {"plan_id":key,"registered_at":stamp.isoformat(),"plan":plan,"protocol":protocol(),
            "engine_sha256":engine,"status":"registered_not_evaluated","automatic_activation":False}


def wilson_lower(wins,count):
    if type(wins) is not int or type(count) is not int or not 0<=wins<=count:
        raise ValueError("invalid count")
    if count < MIN_CLOSED:
        return None
    z=1.6448536269514722
    p=wins/count
    return max(0.,(p+z*z/(2*count)-z*sqrt(p*(1-p)/count+z*z/(4*count*count)))/(1+z*z/count))


def _block_scenarios(pnls,size):
    n=len(pnls)
    rng=Random(SEED)
    wins,means=[],[]
    for _ in range(REPETITIONS):
        drawn=[]
        while len(drawn)<n:
            i=rng.randrange(n-size+1)
            drawn.extend(pnls[i:i+min(size,n-len(drawn))])
        wins.append(sum(x>0 for x in drawn)/n)
        means.append(mean(drawn))
    i=int(.05*(REPETITIONS-1))
    return {"win_p05":sorted(wins)[i],"mean_net_quote_p05":sorted(means)[i]}


def trade_diagnostics(pnls, nonterminal):
    values=[finite_number("net PnL", x) for x in pnls]
    n=len(values)
    if type(nonterminal) is not int or not 0<=nonterminal<=n:
        raise ValueError("invalid nonterminal position count")
    wins=sum(x>0 for x in values)
    losses=sum(x<0 for x in values)
    sufficient=nonterminal>=MIN_CLOSED
    return {
        "closed_trades":n,"nonterminal_closed_trades":nonterminal,"terminal_closed_trades":n-nonterminal,
        "wins":wins,"losses":losses,"break_even":n-wins-losses,
        "win_rate":wins/n if n else None,"net_expectancy_quote":mean(values) if n else None,
        "net_pnl_quote":fsum(values),"worst_trade":min(values) if n else None,
        "wilson95_one_sided_iid_reference_lower":wilson_lower(wins,n) if sufficient else None,
        "block_scenarios":{str(b):_block_scenarios(values,b) for b in BLOCKS} if sufficient else None,
    }


def _summarize(dataset,result):
    """Use engine-produced complete settled PnL, including costly terminal close."""
    windows=dataset.trades[WARMUP:]
    timestamps={b.timestamp for b in windows}
    fills=defaultdict(list)
    entry=None
    pnls=[]
    nonterminal=0
    for t in result.trades:
        if t.timestamp not in timestamps:
            raise ValueError("unexpected fill outside evaluation")
        fills[t.timestamp].append(t)
        if t.action=="open" and entry is None:
            entry=t
        elif (t.action=="close" and entry is not None and t.direction==entry.direction
              and isclose(t.quantity,entry.quantity)):
            pnls.append(finite_number("net PnL",t.net_pnl))
            nonterminal+=t.reason!="terminal"
            entry=None
        else:
            raise ValueError("unmatched, pyramided or incomplete position")
    if entry is not None or result.open_direction or result.closed_trades!=len(pnls):
        raise ValueError("unclosed or omitted position")
    if not isclose(fsum(pnls),result.final_equity-result.initial_cash,rel_tol=1e-9,abs_tol=1e-7):
        raise ValueError("position PnL reconciliation failed")
    curve=result.equity_curve[WARMUP:]
    if len(curve)!=len(windows) or not curve:
        raise ValueError("missing equity coverage")
    active=0.
    exposed=entries=0
    gross_proxy=0.
    prior=result.initial_cash
    for point,mark in zip(curve,dataset.marks[WARMUP:]):
        quantity=active
        any_entry=False
        for t in fills[point.timestamp]:
            active=t.quantity if t.action=="open" else 0.
            quantity=max(quantity,active)
            any_entry|=t.action=="open"
        exposed+=quantity>0
        entries+=any_entry
        if quantity>0:
            if min(prior,point.equity)<=0:
                gross_proxy=None
            elif gross_proxy is not None:
                gross_proxy=max(gross_proxy,quantity*mark.high/min(prior,point.equity))
        prior=point.equity
    return {
        **trade_diagnostics(pnls,nonterminal),
        "total_return":result.total_return,"max_drawdown":result.max_drawdown,
        "liquidations":result.liquidations,"halt_reason":result.halt_reason,"open_positions":0,
        "initial_cash":result.initial_cash,"final_equity":result.final_equity,
        "fees_paid":result.fees_paid,"funding_net":result.funding_net,
        "evaluation_bars":len(curve),"bar_exposure_fraction":exposed/len(curve),
        "no_entry_bar_fraction":1-entries/len(curve),"flat_bar_fraction":1-exposed/len(curve),
        "max_sampled_gross_mark_equity_proxy":gross_proxy,
    }


def failures(row):
    reasons=[]
    if row["nonterminal_closed_trades"]<MIN_CLOSED:
        reasons.append("insufficient_nonterminal_closed_trades")
    if row["win_rate"] is None or row["win_rate"]<TARGET:
        reasons.append("observed_win_rate_below_target")
    if row["total_return"]<=0 or row["net_expectancy_quote"] is None or row["net_expectancy_quote"]<=0:
        reasons.append("nonpositive_return_or_expectancy")
    lower=row["wilson95_one_sided_iid_reference_lower"]
    if lower is None or lower<WILSON_FLOOR:
        reasons.append("wilson_iid_reference_below_floor_or_missing")
    blocks=row["block_scenarios"]
    if blocks is None or any(b["win_p05"]<BLOCK_WIN_FLOOR or b["mean_net_quote_p05"]<=0
                             for b in blocks.values()):
        reasons.append("adverse_block_scenario_or_missing")
    if row["liquidations"] or row["halt_reason"] or row["max_drawdown"]>MAX_DRAWDOWN:
        reasons.append("risk_liquidation_halt_or_drawdown")
    if row["open_positions"]:
        reasons.append("open_position_not_accounted")
    gross=row["max_sampled_gross_mark_equity_proxy"]
    if gross is None or gross>MAX_PROXY_EXPOSURE:
        reasons.append("gross_exposure_proxy_exceeded_or_missing")
    if row["bar_exposure_fraction"]<MIN_EXPOSURE_COVERAGE:
        reasons.append("insufficient_bar_exposure_coverage")
    return reasons


def _replay(dataset,plan,multiplier):
    cfg=FuturesConfig(initial_cash=plan["initial_cash"],leverage=1,allocation=plan["allocation"],
                      max_drawdown=MAX_DRAWDOWN,fee_bps=plan["fee_bps"]*multiplier,
                      slippage_bps=plan["slippage_bps"]*multiplier)
    if plan["strategy"]=="sma-8-24":
        target=futures_cli.trend_target(8,24)
    else:
        _,lag,side=next(c for c in research.CANDIDATES if c[0]==plan["strategy"])
        target=lambda history: research._direction(history,lag,side)
    start=utc_timestamp(plan["start"])
    result=run_futures(dataset.trades,target,cfg,marks=dataset.marks,funding=dataset.funding,
                       trade_start=start,settle_at_end=True,observation_lag=timedelta(0),observation_start=start)
    row=_summarize(dataset,result)
    return {"cost_multiplier":multiplier,"fee_bps":cfg.fee_bps,"slippage_bps":cfg.slippage_bps,
            **row,"failed_checks":failures(row)}


def evaluate(path,key,dataset: FuturesDataset,*,now=None):
    stamp=_clock(now)
    with closing(_connect(path)) as db, db:
        record=db.execute("SELECT manifest,engine,registered_at FROM plans WHERE id=?",(key,)).fetchone()
        if record is None:
            raise ValueError("unknown plan")
        manifest,engine,registered_at=record
        plan=normalize_plan(json.loads(manifest))
        if engine!=engine_hash() or key!=digest({"plan":plan,"engine":engine,"protocol":protocol()}):
            raise ValueError("frozen protocol/engine identity mismatch")
        start,end=utc_timestamp(plan["start"]),utc_timestamp(plan["end"])
        if not utc_timestamp(registered_at)<start or stamp<end:
            raise ValueError("registration must precede and evaluation follow complete prospective horizon")
        step=timedelta(seconds=data.INTERVALS[plan["interval"]])
        if (not isinstance(dataset,FuturesDataset) or dataset.venue!="binance-usdm"
                or dataset.symbol!=plan["symbol"] or dataset.interval!=plan["interval"]
                or dataset.trades[0].timestamp!=start-WARMUP*step or dataset.trades[-1].timestamp+step!=end
                or not any(start<=e.timestamp<end for e in dataset.funding)):
            raise ValueError("exact venue-declared, aligned complete dataset incl warmup and recorded evaluation funding required")
        ds_hash=robustness.dataset_hash(dataset)
        # Validate input identity before consumption; neither fills nor outcome
        # have been computed. A subsequent exception does not release reservation.
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM consumed WHERE id=? OR dataset=?",(key,ds_hash)).fetchone():
            raise ValueError("prospective plan or dataset already consumed")
        db.execute("INSERT INTO consumed VALUES(?,?,?)",(key,ds_hash,stamp.isoformat()))
    rows=[_replay(dataset,plan,cost) for cost in (1,2)]
    passed=all(not row["failed_checks"] for row in rows)
    result={
        "mode":"paper_winrate90_prospective_evaluation","money":"simulated",
        "plan_id":key,"registered_at":registered_at,"evaluated_at":stamp.isoformat(),
        "dataset_sha256":ds_hash,"declared_venue":dataset.venue,"plan":plan,"protocol":protocol(),
        "engine_sha256":engine,"cases":rows,"technical_checks_passed":passed,
        "status":"pending_external_independence_review" if passed else "blocked",
        "independent_provenance_verified":False,"accepted":False,"automatic_activation":False,
        "exchange_orders":False,
        "limitations":[
            "Local registration and one-use checks do not authenticate wall clock, external publication, venue data, or absence of a parallel ledger.",
            "Independent reviewer must verify registration and uninspected data; program cannot establish this claim or authorize trading.",
            "Wilson is one-sided IID reference only; block quantiles are conditional historical scenarios, not confidence or future probabilities.",
            "Exposure proxy uses marked highs and adjacent sample equity; OHLC cannot establish exact intrabar cap, spread, depth or fills.",
            "Even passing all technical tests does not guarantee future win rate or profit.",
        ],
    }
    result["evidence_sha256"]=digest(result)
    with closing(_connect(path)) as db, db:
        db.execute("INSERT INTO receipts VALUES(?,?,?)",(key,result["evidence_sha256"],canonical(result)))
    return result


def _audit_rows(report):
    mode=report.get("mode")
    if mode=="paper-exploratory-exit-policy":
        return [(report["market"]["interval"],r["policy"],r["cost_multiplier"],r) for r in report["cases"]]
    if mode=="paper_entry_filter_study":
        return [(s["interval"],r["candidate"],r["cost_multiplier"],r)
                for s in report["studies"] for r in s["cases"]]
    if mode=="historical_paper_diagnostics_only":
        interval=report["interval"]
        rows=[(interval,f"sma-{r['fast']}-{r['slow']}/{r['leverage']}x",r["cost_multiplier"],r)
              for r in report["cases"]]
        rows.extend((interval,b["name"],cost,b[label]) for b in report["secondary_benchmarks"]
                    for cost,label in ((1,"base"),(2,"double_cost")))
        rows.append((interval,"cash",1,report["cash_reference"]))
        return rows
    raise ValueError("unsupported historical report type")


def audit(report):
    """Development aggregate imports can never constitute prospective evidence."""
    if not isinstance(report,dict):
        raise ValueError("expected report object")
    rows=[]
    for interval,name,cost,row in _audit_rows(report):
        wins,losses,ties,n=(row[key] for key in ("wins","losses","break_even","closed_trades"))
        if any(type(x) is not int or x<0 for x in (wins,losses,ties,n)) or wins+losses+ties!=n:
            raise ValueError("inconsistent historical counts")
        point=wins/n if n else None
        net=finite_number("net return",row.get("total_return",row.get("net_return")))
        ev=row.get("net_expectancy_quote",row.get("expectancy_quote",row.get("mean_net_pnl")))
        reasons=["previously_inspected_or_unverified","no_prospective_registration",
                 "raw_settled_ledger_and_matched_cost_replay_not_verified"]
        if n<MIN_CLOSED:
            reasons.append("insufficient_total_closed_even_before_nonterminal_check")
        if point is None or point<TARGET:
            reasons.append("observed_win_rate_below_target")
        if net<=0 or ev is None or finite_number("mean net PnL",ev)<=0:
            reasons.append("nonpositive_return_or_expectancy")
        if row["liquidations"] or row["halt_reason"] or row.get("max_drawdown",row.get("max_sampled_drawdown"))>MAX_DRAWDOWN:
            reasons.append("risk_liquidation_halt_or_drawdown")
        rows.append({"interval":interval,"candidate":name,"cost_multiplier":cost,"closed_trades":n,
                     "wins":wins,"losses":losses,"break_even":ties,"win_rate":point,
                     "net_return":net,"net_expectancy_quote":ev,
                     "wilson95_iid_reference_lower_summary_only":wilson_lower(wins,n),
                     "status":"blocked","reasons":reasons})
    return {"source_mode":report["mode"],"cases":rows,"passed":0,"blocked":len(rows),
            "status":"blocked","accepted":False,"exchange_orders":False,"automatic_activation":False}


def _read(path):
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):
            raise ValueError("duplicate JSON key")
        return result
    return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    register_cmd=sub.add_parser("freeze")
    register_cmd.add_argument("--ledger",required=True,type=Path)
    register_cmd.add_argument("--manifest",required=True,type=Path)
    evaluate_cmd=sub.add_parser("evaluate")
    evaluate_cmd.add_argument("--ledger",required=True,type=Path)
    evaluate_cmd.add_argument("--plan-id",required=True)
    evaluate_cmd.add_argument("--dataset",required=True,type=Path)
    audit_cmd=sub.add_parser("audit")
    audit_cmd.add_argument("--report",required=True,type=Path,action="append")
    args=p.parse_args(argv)
    try:
        if args.action=="freeze":
            result=register(args.ledger,_read(args.manifest))
        elif args.action=="evaluate":
            result=evaluate(args.ledger,args.plan_id,load_dataset(args.dataset))
        else:
            reports=[]
            for path in args.report:
                reports.append({"input_file_sha256":sha256(path.read_bytes()).hexdigest(),**audit(_read(path))})
            result={"mode":"historical_summary_audit","reports":reports,
                    "passed":0,"blocked":sum(r["blocked"] for r in reports),"exchange_orders":False}
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:
        p.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
