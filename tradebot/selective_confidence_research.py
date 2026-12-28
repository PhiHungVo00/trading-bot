"""Preregistered selective-confidence paper replay; never authorizes orders."""
from __future__ import annotations

import json
from argparse import ArgumentParser
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import pairwise
from math import fsum, log, sqrt
from pathlib import Path
from random import Random

from .backtest import _History
from .futures import FuturesConfig, run_futures
from .futures_cli import trend_target
from .futures_data import FuturesDataset, load_dataset
from .robustness import dataset_hash

VERSION = "tradebot.selective-confidence-v1"
BASE = FuturesConfig(leverage=1, max_drawdown=.10)
FAMILIES = ("momentum", "momentum-volatility")
THRESHOLDS = (.7, .9)
COSTS = (1, 2)
TRAIN_MIN, CAL_MIN = 6, 8
MIN_CLOSED, MIN_COVERAGE = 100, .10
TARGET = .90
WARMUP = 30
BINS = ("[0,.5)", "[.5,.7)", "[.7,.9)", "[.9,1]")
BOOTSTRAP_SEED = 20261228
BOOTSTRAP_DRAWS = 1000
BLOCKS = (3, 8)
MOMENTUM = ("disagree", "weak", "strong")


def protocol():
    return {
        "version": VERSION, "candidate_ids": [f"{f}-{int(t*100)}" for f in FAMILIES for t in THRESHOLDS],
        "reference": "trend8-24", "base": asdict(BASE), "cost_multipliers": list(COSTS),
        "folds": "[30,40%)/[40%,60%)/[60%,80%); [30,60%)/[60%,80%)/[80%,100%)",
        "warmup_bars": 30, "dataset_bars_min_max": [100,5000],
        "features": "8-bar signed log momentum/RMS, fixed Z bins 0/1; optional RMS split 0.005",
        "train_min": TRAIN_MIN, "calibration_min": CAL_MIN,
        "calibration_bins": list(BINS), "smoothing": "Beta(1,1)",
        "target": TARGET, "min_closed": MIN_CLOSED, "min_coverage": MIN_COVERAGE,
        "execution": "observed-lag-strict-next-open", "lag_seconds": 0,
        "terminal": "exclude training/calibration, include test",
        "bootstrap": {"seed": BOOTSTRAP_SEED, "draws": BOOTSTRAP_DRAWS, "blocks": list(BLOCKS)},
        "selection_allowed": False,
    }


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _bucket(history, direction):
    prices = [log(c.close) for c in history[-9:]]
    changes = [b-a for a,b in pairwise(prices)]
    norm = sqrt(fsum(x*x for x in changes))
    z = direction * fsum(changes) / norm if norm else 0.
    momentum = "disagree" if z <= 0 else "weak" if z < 1 else "strong"
    volatility = "high" if norm/sqrt(8) >= .005 else "low"
    return momentum, volatility


def _pbin(p):
    return BINS[0] if p < .5 else BINS[1] if p < .7 else BINS[2] if p < .9 else BINS[3]


def _key(family, feature):
    return feature[0] if family == "momentum" else ":".join(feature)


def _freq(groups, keys, minimum):
    result = {}
    for key in keys:
        labels = groups.get(key, [])
        n, wins = len(labels), sum(labels)
        result[key] = {"n": n, "wins": wins,
                       "p": (wins+1)/(n+2) if n >= minimum else None}
    return result


@dataclass(frozen=True)
class _Model:
    family: str
    training: dict
    calibration: dict
    cal_without_training_support: int

    def probability(self, feature):
        p = self.training[_key(self.family, feature)]["p"]
        return None if p is None else self.calibration[_pbin(p)]["p"]


def _fit(family, train, cal):
    keys = MOMENTUM if family == "momentum" else tuple(
        f"{m}:{v}" for m in MOMENTUM for v in ("low","high"))
    train_groups = {}
    for feature, win in train:
        train_groups.setdefault(_key(family,feature), []).append(win)
    trained = _freq(train_groups,keys,TRAIN_MIN)
    cal_groups = {}
    unsupported = 0
    for feature,win in cal:
        p = trained[_key(family,feature)]["p"]
        if p is None:
            unsupported += 1
        else:
            cal_groups.setdefault(_pbin(p),[]).append(win)
    return _Model(family,trained,_freq(cal_groups,BINS,CAL_MIN),unsupported)


@dataclass(frozen=True)
class _Opportunity:
    observed: datetime
    executable: datetime
    direction: int
    feature: tuple[str,str]
    probability: float | None
    decision: str


class _EpochSignal:
    """One decision per SMA sign epoch; model is frozen during test."""
    def __init__(self, step, model=None, threshold=0.):
        self._step = step
        self._model = model
        self._threshold = threshold
        self._trend = trend_target(8,24)
        self._epoch = self._target = 0
        self.opportunities = []

    def signal(self, history):
        direction = self._trend(history)
        if direction == self._epoch:
            return self._target
        self._epoch = direction
        self._target = 0
        if not direction:
            return 0
        feature = _bucket(history,direction)
        if self._model is None:
            probability, decision = None, "accept"
        else:
            probability = self._model.probability(feature)
            decision = ("unsupported" if probability is None else
                        "accept" if probability >= self._threshold else "below_threshold")
        if decision == "accept":
            self._target = direction
        observation = history[-1].timestamp + self._step
        self.opportunities.append(_Opportunity(
            observation,observation+self._step,direction,feature,probability,decision))
        return self._target


def _stage(ds,start,end,cfg,model=None,threshold=0.):
    bars = list(ds.trades[:end])
    step = bars[1].timestamp-bars[0].timestamp
    cut = bars[-1].timestamp+step
    # Audit every potential observed epoch, including after a simulator halt
    # and events whose eligible execution would be beyond this window.
    scan = _EpochSignal(step,model,threshold)
    history = bars[:start-1]
    for bar in bars[start-1:]:
        history.append(bar)
        scan.signal(_History(history))
    actual = _EpochSignal(step,model,threshold)
    result = run_futures(bars,actual.signal,cfg,marks=ds.marks[:end],
                         funding=[e for e in ds.funding if e.timestamp < cut],
                         trade_start=bars[start].timestamp,
                         observation_start=bars[start].timestamp,
                         observation_lag=timedelta(0),settle_at_end=True)
    if actual.opportunities != scan.opportunities[:len(actual.opportunities)]:
        raise RuntimeError("causal opportunity audit disagrees with simulator")
    return result,scan.opportunities,cut


def _labels(result,opportunities):
    """Only realized, naturally closed, prior-window labels; terminal excluded."""
    by_open = {o.executable:o for o in opportunities if o.decision == "accept"}
    feature = None
    values = []
    for fill in result.trades:
        if fill.action == "open":
            op = by_open.get(fill.timestamp)
            if op is None or op.direction != fill.direction:
                raise RuntimeError("fill has no causal observed opportunity")
            feature = op.feature
        else:
            if feature is None:
                raise RuntimeError("close has no preceding open")
            if fill.reason != "terminal":
                values.append((feature,fill.net_pnl > 0))
            feature = None
    return values


def _slip(result,cfg):
    rate = cfg.slippage_bps/10000
    return fsum(fill.quantity*abs(fill.price-fill.price/(1 + rate*(
        fill.direction if fill.action == "open" else -fill.direction)))
        for fill in result.trades if fill.reason != "liquidation")


def _counts(result,opportunities,cut,cfg):
    eligible = [o for o in opportunities if o.executable < cut]
    admitted = sum(o.decision == "accept" for o in eligible)
    entries = sum(t.action == "open" for t in result.trades)
    if entries > admitted:
        raise RuntimeError("unaccounted entry")
    values = [t.net_pnl for t in result.trades if t.action == "close"]
    wins = sum(v > 0 for v in values)
    losses = sum(v < 0 for v in values)
    return {
        "observed_epochs":len(opportunities), "eligible_epochs":len(eligible),
        "boundary_unexecutable_epochs":len(opportunities)-len(eligible),
        "boundary_accepted_epochs":sum(o.executable>=cut and o.decision=="accept" for o in opportunities),
        "unsupported":sum(o.decision=="unsupported" for o in eligible),
        "below_threshold":sum(o.decision=="below_threshold" for o in eligible),
        "accepted_eligible":admitted, "accepted_eligible_unfilled":admitted-entries,
        "entries":entries, "closed":len(values), "wins":wins,"losses":losses,
        "break_even":len(values)-wins-losses,
        "terminal_closed":sum(t.reason=="terminal" for t in result.trades),
        "open_positions":int(result.open_direction != 0),
        "net_pnl":fsum(values), "starting_cash":cfg.initial_cash,
        "total_return":result.total_return,"max_drawdown":result.max_drawdown,
        "fees":result.fees_paid,"funding_net":result.funding_net,
        "slippage_non_liquidation_fills":_slip(result,cfg),
        "funding_events":result.funding_events,
        "liquidations":result.liquidations,"halted":int(result.halted),
        "halt_reason":result.halt_reason,
    },values


def _wilson(wins,n):
    if not n:
        return None
    z=1.959963984540054
    p=wins/n
    center=(p+z*z/(2*n))/(1+z*z/n)
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [max(0.,center-half),min(1.,center+half)]


def _block_sensitivity(fold_values):
    n=sum(map(len,fold_values))
    if n < 30:
        return None
    result={}
    for size in BLOCKS:
        rng=Random(BOOTSTRAP_SEED)
        rates=[]
        for _ in range(BOOTSTRAP_DRAWS):
            wins=0
            for values in fold_values:
                k=len(values)
                if not k:
                    continue
                sampled=[]
                while len(sampled)<k:
                    a=rng.randrange(k)
                    sampled.extend(values[(a+j)%k] for j in range(size))
                wins+=sum(v>0 for v in sampled[:k])
            rates.append(wins/n)
        rates.sort()
        result[str(size)]=[rates[int(.025*(len(rates)-1))],rates[int(.975*(len(rates)-1))]]
    return result


_SUM_FIELDS=("observed_epochs","eligible_epochs","boundary_unexecutable_epochs",
             "boundary_accepted_epochs","unsupported","below_threshold","accepted_eligible",
             "accepted_eligible_unfilled","entries","closed","wins","losses","break_even",
             "terminal_closed","open_positions","starting_cash","net_pnl","fees","funding_net",
             "slippage_non_liquidation_fills","funding_events","liquidations","halted")


def _pool(rows,fold_values):
    out={k:sum(r[k] for r in rows) for k in _SUM_FIELDS}
    n=out["closed"]
    denom=out["eligible_epochs"]
    out.update(wins=out["wins"],
               win_rate=out["wins"]/n if n else None,
               mean_net_pnl=out["net_pnl"]/n if n else None,
               total_return=out["net_pnl"]/out["starting_cash"],
               acceptance_coverage=out["accepted_eligible"]/denom if denom else None,
               realized_coverage=out["entries"]/denom if denom else None,
               max_drawdown=max(r["max_drawdown"] for r in rows),
               wilson_nominal95_iid_diagnostic=_wilson(out["wins"],n),
               block_nominal95_sensitivity=_block_sensitivity(fold_values))
    failures=[]
    if n<MIN_CLOSED:
        failures.append("closed_trade_floor")
    if out["win_rate"] is None or out["win_rate"]<TARGET:
        failures.append("win_rate_target")
    if out["wilson_nominal95_iid_diagnostic"] is None or out["wilson_nominal95_iid_diagnostic"][0]<TARGET:
        failures.append("wilson_lower_target")
    if out["realized_coverage"] is None or out["realized_coverage"]<MIN_COVERAGE:
        failures.append("coverage_floor")
    if out["total_return"]<=0 or out["mean_net_pnl"] is None or out["mean_net_pnl"]<=0:
        failures.append("net_expectancy_return")
    if out["max_drawdown"]>BASE.max_drawdown:
        failures.append("drawdown")
    if out["liquidations"] or out["halted"] or out["open_positions"]:
        failures.append("liquidation_halt_or_residual")
    out["gate_failures"]=failures
    return out


def study(ds):
    if not isinstance(ds,FuturesDataset):
        raise TypeError("validated FuturesDataset required")
    n=len(ds.trades)
    if not 100<=n<=5000:
        raise ValueError("need 100–5000 complete trade and mark candles")
    a,b,c=2*n//5,3*n//5,4*n//5
    folds=[]
    collected={}
    for train_end,cal_end,test_end in ((a,b,c),(b,c,n)):
        tr,tr_op,tr_cut=_stage(ds,WARMUP,train_end,BASE)
        ca,ca_op,ca_cut=_stage(ds,train_end,cal_end,BASE)
        train=_labels(tr,tr_op)
        cal=_labels(ca,ca_op)
        tr_metrics,_=_counts(tr,tr_op,tr_cut,BASE)
        ca_metrics,_=_counts(ca,ca_op,ca_cut,BASE)
        models={f:_fit(f,train,cal) for f in FAMILIES}
        settings=[("trend8-24",None,0.)]+[
            (f"{f}-{int(t*100)}",models[f],t) for f in FAMILIES for t in THRESHOLDS]
        cases=[]
        for cost in COSTS:
            cfg=replace(BASE,fee_bps=BASE.fee_bps*cost,slippage_bps=BASE.slippage_bps*cost)
            for name,model,threshold in settings:
                replay,opps,cut=_stage(ds,cal_end,test_end,cfg,model,threshold)
                metrics,values=_counts(replay,opps,cut,cfg)
                cases.append({"candidate":name,"cost_multiplier":cost,**metrics})
                bag=collected.setdefault((name,cost),([],[]))
                bag[0].append(metrics)
                bag[1].append(values)
        folds.append({
            "train_indices":[WARMUP,train_end],"calibration_indices":[train_end,cal_end],
            "test_indices":[cal_end,test_end],"test_first_open":ds.trades[cal_end].timestamp.isoformat(),
            "test_last_open":ds.trades[test_end-1].timestamp.isoformat(),
            "train_baseline":tr_metrics,"calibration_baseline":ca_metrics,
            "train_natural_labels":len(train),"calibration_natural_labels":len(cal),
            "models":{f:asdict(m) for f,m in models.items()},"test_cases":cases,
        })
    summaries=[{"candidate":name,"cost_multiplier":cost,**_pool(*values)}
               for (name,cost),values in collected.items()]
    candidates=[{"candidate":name,"all_cost_cells_pass":all(
        not r["gate_failures"] for r in summaries if r["candidate"]==name)}
        for name in protocol()["candidate_ids"]]
    return {"declared_venue":ds.venue,"symbol":ds.symbol,"interval":ds.interval,
            "dataset_sha256":dataset_hash(ds),"bars":n,
            "data_status":"synthetic" if ds.venue=="synthetic" else "user_supplied_unverified",
            "research_role":"development_descriptive_only","folds":folds,
            "pooled_cases":summaries,"candidate_gates":candidates}


def report(datasets):
    if not datasets:
        raise ValueError("at least one dataset required")
    rows=[study(ds) for ds in datasets]
    if len({r["dataset_sha256"] for r in rows})!=len(rows):
        raise ValueError("duplicate dataset")
    frozen=protocol()
    return {"mode":"paper_selective_confidence_study","money":"simulated",
            "execution_authorized":False,"exchange_orders":False,"winner":None,
            "selection_allowed":False,"independent_validation":False,
            "protocol":frozen,"protocol_sha256":_digest(frozen),"studies":rows,
            "limitations":[
                "Exploratory previously inspected, overlapping price histories; no independent holdout.",
                "Chronological folds precommitted; no retuning, winner selection or promotion.",
                "Calibrated bucket frequencies are sparse empirical estimates, not proven future probabilities.",
                "Wilson iid diagnostic and block sensitivities are nominal and not post-selection confidence.",
                "Separate fold virtual accounts; terminal exits included in test denominators.",
                "Abstention cannot count as a win; no closed trades means undefined win rate.",
                "Slippage excludes unpriced liquidation marks and cannot simulate actual exchange fills.",
            ]}


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,action="append",required=True)
    args=parser.parse_args(argv)
    try:
        result=report([load_dataset(p) for p in args.dataset])
    except (ValueError,TypeError,OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
