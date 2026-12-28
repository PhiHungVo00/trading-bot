"""Fixed regime/ensemble abstention comparison, offline paper research only.

No archived depth/spread/news means the original full evidence gate abstains.
OHLCV-only hypotheses deliberately remain descriptive simulations, not eligible
signals. The 90% screen is a target, never a promise or a selection mechanism.
"""
from __future__ import annotations
from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import timedelta
from hashlib import sha256
from math import ceil, fsum, sqrt
from pathlib import Path
from random import Random
from statistics import mean
import json

from .backtest import _History
from .futures import FuturesConfig, run_futures
from .futures_cli import trend_target
from .futures_data import FuturesDataset, load_dataset
from .market_regime import Thresholds, evaluate
from .research import _direction
from .robustness import dataset_hash

VERSION="tradebot.regime-ensemble-exploration.v1"
POLICIES=("trend8-24","trend-regime","trend-regime-dual","regime-switch","strict-evidence-cash")
WARMUP,MAX_BARS=72,5000
COSTS=(1,2)
THRESHOLDS=Thresholds()
BASE=FuturesConfig(leverage=1,allocation=.10,fee_bps=5,slippage_bps=5,
                   maintenance_margin=.005,max_drawdown=.10)
MIN_CLOSED=100
MIN_WIN=.90
MIN_WILSON=.85
MIN_BOOT_WIN=.80
MIN_COVERAGE=.10
MAX_EXPOSURE=.20
BLOCKS=(5,10)
BOOT_REPS,BOOT_SEED,BOOT_MIN=1000,20261228,30
SHORT_TREND=trend_target(8,24)
LONG_TREND=trend_target(24,72)


def protocol():
    return {"version":VERSION,"policies":POLICIES,"warmup":WARMUP,
            "max_bars":MAX_BARS,"thresholds":asdict(THRESHOLDS),"base_config":asdict(BASE),
            "cost_multipliers":COSTS,"observation_lag_seconds":0,"strict_next_open":True,
            "terminal_settlement":True,"raw_baseline":"trend8-24",
            "dual_confirmation":"trend8-24, trend24-72 and default-v1 trend direction agree",
            "switch":"trend-regime or existing reversal-5 on range",
            "actual_archived_execution_evidence":"absent; full gate abstains",
            "target_gate":{"nonterminal_min":MIN_CLOSED,"nonterminal_win_min":MIN_WIN,
               "one_sided_wilson_95_lower":MIN_WILSON,
               "conditional_bootstrap":{"blocks":BLOCKS,"repetitions":BOOT_REPS,
                   "seed":BOOT_SEED,"minimum_nonterminal_for_output":BOOT_MIN,
                   "quantile":.05,"win_floor":MIN_BOOT_WIN,"mean_net_pnl_floor_exclusive":0},
               "positive_total_net_return":True,"positive_mean_net_pnl":True,
               "profit_factor_strictly_above":1,"max_sampled_dd":BASE.max_drawdown,
               "max_sampled_mark_notional_equity":MAX_EXPOSURE,
               "min_bar_exposure":MIN_COVERAGE,"min_target_coverage":MIN_COVERAGE,
               "zero_liquidations_and_halts":True},"independent_holdout":False}


@dataclass(frozen=True)
class Observation:
    bar_open: object
    observable_at: object
    eligible_open: object
    regime: str
    full_gate_reasons: tuple
    targets: tuple


def observe(history,market):
    """Exactly closed-bar prefixes, with modeled close availability.

    Calling the existing *full* gate with evidence absent is intentional: no
    quote/depth, carry estimate or news is invented. Only its price regime
    label is used by the separately labeled hypothetical strategies.
    """
    if len(history)<2:
        raise ValueError("need consecutive closed bars")
    step=history[-1].timestamp-history[-2].timestamp
    if step<=timedelta(0):
        raise ValueError("nonpositive closed-bar interval")
    b=history[-1]
    required=THRESHOLDS.recent_bars+THRESHOLDS.baseline_bars+1
    rows=[{"timestamp":c.timestamp.isoformat(),"available_at":(c.timestamp+step).isoformat(),
           "open":c.open,"high":c.high,"low":c.low,"close":c.close,"volume":c.volume}
          for c in history[-required:]]
    status=evaluate({"market":market,"product":"linear_perpetual",
        "interval_seconds":int(step.total_seconds()),"bars":rows},
        as_of=b.timestamp+step,thresholds=THRESHOLDS)
    if status["decision"]!="abstain" or status["eligible_families"]:
        raise AssertionError("missing historical execution evidence must abstain")
    regime=status["regime"]
    short,long=SHORT_TREND(history),LONG_TREND(history)
    direction={"trend_up":1,"trend_down":-1}.get(regime,0)
    confirmed=direction if direction and short==direction else 0
    dual=confirmed if confirmed and long==confirmed else 0
    switching=_direction(history,5,-1) if regime=="range" else confirmed
    return Observation(b.timestamp,b.timestamp+step,b.timestamp+2*step,regime,
                      tuple(status["gate_reasons"]),(short,confirmed,dual,switching,0))


def _observations(ds):
    history=[]
    result=[]
    market=f"{ds.venue}:{ds.symbol}"
    for i,b in enumerate(ds.trades):
        history.append(b)
        if i>=WARMUP-1:
            result.append(observe(_History(history),market))
    return tuple(result)


def _wilson_lower(wins,n):
    if not n:
        return None
    z=1.6448536269514722
    p=wins/n
    return max(0., (p+z*z/(2*n)-z*sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n))


def _pctile(values,q):
    v=sorted(values)
    i=(len(v)-1)*q
    lo=int(i)
    return v[lo]+(v[min(lo+1,len(v)-1)]-v[lo])*(i-lo)


def _blocks(values):
    n=len(values)
    if n<BOOT_MIN:
        return {}
    out={}
    for block in BLOCKS:
        rng=Random(BOOT_SEED)
        wr,ev=[],[]
        for _ in range(BOOT_REPS):
            sample=[]
            for __ in range(ceil(n/block)):
                start=rng.randrange(n)
                sample.extend(values[(start+j)%n] for j in range(block))
            sample=sample[:n]
            wr.append(sum(x>0 for x in sample)/n)
            ev.append(mean(sample))
        out[str(block)]={"p05_win_rate":_pctile(wr,.05),"p05_mean_net_pnl":_pctile(ev,.05)}
    return out


def _risk(run,ds):
    """Actual fill chronology, not price-signal exposure assumptions."""
    bars=ds.trades
    events={}
    for fill in run.trades:
        events.setdefault(fill.timestamp,[]).append(fill)
    equity={x.timestamp:x.equity for x in run.equity_curve}
    qty=0.
    exposed=turnover=liquidation_notional=max_notional=0.
    for b,m in zip(bars[WARMUP:],ds.marks[WARMUP:]):
        risk=qty>0
        fills=events.get(b.timestamp,())
        for f in fills:
            if f.action=="open":
                if qty>0:
                    raise AssertionError("overlapping modeled position")
                qty=f.quantity
                turnover+=f.quantity*f.price
                risk=True
            else:
                if qty!=f.quantity:
                    raise AssertionError("unmatched modeled fill")
                qty=0.
                if f.reason=="liquidation":
                    liquidation_notional+=f.quantity*f.price
                    risk=True
                elif f.reason=="terminal":
                    turnover+=f.quantity*f.price
                    risk=True
                else:
                    # Discretionary signal/halt closes at the opening tick.
                    turnover+=f.quantity*f.price
                    risk=False
        exposed+=int(risk)
        if qty:
            eq=equity[b.timestamp]
            if eq<=0:
                raise ValueError("nonpositive equity at exposed mark")
            max_notional=max(max_notional,qty*m.close/eq)
    if qty:
        raise AssertionError("expected costed terminal settlement")
    return {"bar_exposure_fraction":exposed/(len(bars)-WARMUP),
            "max_sampled_mark_notional_equity":max_notional,
            "turnover_over_initial_equity":turnover/run.initial_cash,
            "liquidation_mark_notional":liquidation_notional}


def _gate(r):
    """All numerical gates, independent of the always-blocked promotion gate."""
    reasons=[]
    if r["nonterminal_closed_trades"]<MIN_CLOSED:reasons.append("insufficient_nonterminal_closes")
    w=r["nonterminal_win_rate"]
    if w is None or w<MIN_WIN:reasons.append("nonterminal_win_below_90_or_undefined")
    lo=r["wilson95_one_sided_iid_lower"]
    if lo is None or lo<MIN_WILSON:reasons.append("wilson_lower_below_85_or_undefined")
    for k in BLOCKS:
        b=r["nonterminal_block_scenarios"].get(str(k))
        if b is None:
            reasons.append(f"block_{k}_insufficient")
        else:
            if b["p05_win_rate"]<MIN_BOOT_WIN:reasons.append(f"block_{k}_p05_win_below_80")
            if b["p05_mean_net_pnl"]<=0:reasons.append(f"block_{k}_p05_expectancy_nonpositive")
    if r["net_return"]<=0:reasons.append("net_return_nonpositive")
    if r["mean_net_pnl"] is None or r["mean_net_pnl"]<=0:reasons.append("expectancy_nonpositive_or_undefined")
    if r["profit_factor"] is None or r["profit_factor"]<=1:reasons.append("profit_factor_not_above_one")
    if r["max_sampled_drawdown"]>BASE.max_drawdown:reasons.append("drawdown_exceeds_bound")
    if r["max_sampled_mark_notional_equity"]>MAX_EXPOSURE:reasons.append("sampled_exposure_exceeds_bound")
    if r["bar_exposure_fraction"]<MIN_COVERAGE:reasons.append("bar_exposure_below_10")
    if r["target_coverage_fraction"]<MIN_COVERAGE:reasons.append("target_coverage_below_10")
    if r["liquidations"]:reasons.append("liquidation")
    if r["halt_reason"] is not None:reasons.append("account_halt")
    return reasons


def _stats(run,ds,trace,policy_index,observed_keys):
    closes=[f for f in run.trades if f.action=="close"]
    pnls=[f.net_pnl for f in closes]
    actual=[f.net_pnl for f in closes if f.reason!="terminal"]
    n=len(pnls)
    wins=sum(x>0 for x in pnls)
    losses=sum(x<0 for x in pnls)
    gw=fsum(x for x in pnls if x>0)
    gl=-fsum(x for x in pnls if x<0)
    m=len(actual)
    mw=sum(x>0 for x in actual)
    if n!=run.closed_trades or (wins/n if n else None)!=run.win_rate:
        raise AssertionError("realized trade accounting disagrees with engine")
    # Only observations actually received by engine and with executable opens
    # inside the evaluation horizon count as candidate coverage. Post-halt
    # and final pending targets cannot manufacture coverage.
    looked=[o for o in trace if o.bar_open in observed_keys]
    eligible=[o for o in looked if ds.trades[WARMUP].timestamp<=o.eligible_open<=ds.trades[-1].timestamp]
    target_counts=Counter(o.targets[policy_index] for o in eligible)
    r={"closed_trades":n,"wins":wins,"losses":losses,"break_even":n-wins-losses,
       "all_closed_win_rate":wins/n if n else None,
       "nonterminal_closed_trades":m,"nonterminal_wins":mw,
       "nonterminal_win_rate":mw/m if m else None,
       "nonterminal_break_even":sum(x==0 for x in actual),
       "wilson95_one_sided_iid_lower":_wilson_lower(mw,m),
       "nonterminal_block_scenarios":_blocks(actual),
       "net_pnl":fsum(pnls),"mean_net_pnl":mean(pnls) if n else None,
       "profit_factor":gw/gl if gl else None,
       "profit_factor_status":"losses_observed" if gl else "no_losses_observed" if n else "no_trades",
       "net_return":run.total_return,"max_sampled_drawdown":run.max_drawdown,
       "fees_paid":run.fees_paid,"funding_net":run.funding_net,
       "funding_events_applied":run.funding_events,"liquidations":run.liquidations,
       "halt_reason":run.halt_reason,"actual_observations":len(looked),
       "eligible_open_observations":len(eligible),
       "target_observations":{"long":target_counts[1],"short":target_counts[-1],"flat":target_counts[0]},
       "target_coverage_fraction":(target_counts[1]+target_counts[-1])/(len(ds.trades)-WARMUP),
       "observed_regimes":dict(Counter(o.regime for o in looked)),
       "observed_full_gate_reasons":dict(Counter(reason for o in looked for reason in o.full_gate_reasons)),
       **_risk(run,ds)}
    reasons=_gate(r)
    r.update(numerical_gate_passed=not reasons,numerical_gate_failures=reasons,
             promotion_allowed=False,
             promotion_blockers=["previously_inspected_or_unverified_data","missing_archived_execution_evidence",
                                 "separate_independent_validation_required"])
    return r


def _run(ds,trace,policy_index,cfg):
    indexed={o.bar_open:o for o in trace}
    observed=set()
    def target(history):
        at=history[-1].timestamp
        observed.add(at)
        return indexed[at].targets[policy_index]
    start=ds.trades[WARMUP].timestamp
    run=run_futures(ds.trades,target,cfg,marks=ds.marks,funding=ds.funding,
                    trade_start=start,settle_at_end=True,observation_lag=timedelta(0),observation_start=start)
    return run,observed


def study(datasets):
    datasets=tuple(datasets)
    if not datasets or len(datasets)>8:
        raise ValueError("need 1–8 validated datasets")
    if any(not isinstance(d,FuturesDataset) or not WARMUP<len(d.trades)<=MAX_BARS for d in datasets):
        raise ValueError("need validated complete 73–5000 bar datasets")
    data_hashes=[dataset_hash(d) for d in datasets]
    if len(set(data_hashes))!=len(data_hashes):
        raise ValueError("duplicate dataset must not count as independent evidence")
    studies=[]
    for ds,digest in zip(datasets,data_hashes):
        trace=_observations(ds)
        rows=[]
        for i,policy in enumerate(POLICIES):
            for cost in COSTS:
                cfg=replace(BASE,fee_bps=BASE.fee_bps*cost,slippage_bps=BASE.slippage_bps*cost)
                run,observed=_run(ds,trace,i,cfg)
                rows.append({"policy":policy,"cost_multiplier":cost,"fee_bps":cfg.fee_bps,
                     "slippage_bps":cfg.slippage_bps,
                     "hypothesis":"strict_missing_evidence_control" if policy==POLICIES[-1] else "price_only_not_eligible",
                     **_stats(run,ds,trace,i,observed)})
        studies.append({"symbol":ds.symbol,"declared_venue":ds.venue,"interval":ds.interval,
            "dataset_sha256":digest,"first_bar_open":ds.trades[0].timestamp.isoformat(),
            "last_bar_open":ds.trades[-1].timestamp.isoformat(),"bars":len(ds.trades),
            "evaluation_bars":len(ds.trades)-WARMUP,"funding_events_supplied":len(ds.funding),
            "causal_regime_counts":dict(Counter(o.regime for o in trace)),
            "entire_trace_full_gate_abstained":True,"cases":rows})
    aggregate=[]
    for p in POLICIES:
        rows=[(s["dataset_sha256"],r) for s in studies for r in s["cases"] if r["policy"]==p]
        failed=[{"dataset_sha256":digest,"cost_multiplier":r["cost_multiplier"],
                 "reasons":r["numerical_gate_failures"]} for digest,r in rows if not r["numerical_gate_passed"]]
        aggregate.append({"policy":p,"fixed_cells":len(rows),"all_numerical_cells_pass":not failed,
                          "failed_cells":failed,"selection_allowed":False})
    p=protocol()
    return {"mode":"paper-regime-ensemble-exploratory","money":"simulated",
            "exchange_orders":False,"independent_validation":False,"selection_allowed":False,
            "winner":None,"protocol":p,"protocol_sha256":sha256(json.dumps(p,sort_keys=True,
                separators=(",",":"),allow_nan=False).encode()).hexdigest(),"studies":studies,
            "screens":aggregate,"limitations":[
                "All observed historical datasets are previously reviewed or unverified; no independent holdout.",
                "OHLCV-only regimes are hypothesis measurements. Missing archived cost/depth evidence always abstains.",
                "Availability modeled at candle close; fills on the first strict future open. Not actual venue execution.",
                "All closed net P&L includes terminal settlement; nonterminal sample and Wilson are separated.",
                "Conditional block scenarios and nominal Wilson are not validated future probabilities.",
                "90% is a target, not a guarantee. No policy is promoted or activated."]}


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,required=True,action="append")
    a=p.parse_args(argv)
    try:
        print(json.dumps(study(load_dataset(x) for x in a.dataset),ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,OSError,TypeError,OverflowError) as exc:
        p.error(str(exc))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
