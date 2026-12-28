"""Exploratory offline exit-policy replay; no orders, optimization, or recommendation.

Use the existing cost/funding/liquidation account. Managed target logic sees only
closed trade candles, mirrors predictable scheduled entries, and never substitutes
a threshold price for an executable fill. See WINRATE_EXIT_RESEARCH_PROTOCOL.md.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
from math import ceil, fsum, sqrt
from pathlib import Path
from random import Random
from statistics import mean
import json

from .futures import FuturesConfig, run_futures
from .futures_cli import trend_target
from .futures_data import FuturesDataset, load_dataset
from .robustness import dataset_hash

VERSION = "tradebot.exit-policy-exploration.v1"
FAST, SLOW, WARMUP = 8, 24, 30
ATR_BARS, MAX_BARS, MIN_TRADES = 14, 5000, 30
COST_MULTIPLIERS = (1, 2)
BLOCK_LENGTH, BOOT_COUNT, BOOT_SEED = 5, 1000, 20261228
BASE = FuturesConfig(leverage=1, allocation=.10, fee_bps=5, slippage_bps=5,
                     maintenance_margin=.005, max_drawdown=.10)


@dataclass(frozen=True)
class ExitPolicy:
    name: str
    stop_atr: float | None = None
    target_atr: float | None = None
    trail_atr: float | None = None
    max_bars: int | None = None


POLICIES = (
    ExitPolicy("signal-only"),
    ExitPolicy("atr-small-target", 1.5, 1.0),
    ExitPolicy("atr-balanced-time", 1.5, 1.5, max_bars=24),
    ExitPolicy("atr-trailing-time", 2.0, trail_atr=2., max_bars=24),
)


def protocol():
    return {"version": VERSION, "entry": {"strategy":"trend","fast":FAST,"slow":SLOW},
            "warmup_bars": WARMUP, "atr_bars": ATR_BARS, "atr_estimator":"arithmetic_true_range",
            "max_bars": MAX_BARS, "config": asdict(BASE), "cost_multipliers": COST_MULTIPLIERS,
            "policies": [asdict(p) for p in POLICIES],
            "min_closed_trades": MIN_TRADES,
            "wilson_level": .95, "bootstrap": {"block_length":BLOCK_LENGTH,"resamples":BOOT_COUNT,
                                                "seed":BOOT_SEED, "percentiles":[.025,.975]},
            "execution": "observed-lag-strict-next-open", "observation_lag_seconds": 0,
            "same_bar_stop_and_target": "stop-precedes-target; market exit at eligible future open",
            "trailing": "previously completed bars only; update after trigger",
            "rearm": "raw trend must change/neutralize after managed exit",
            "terminal": "costed settlement at fixed data boundary"}


def _atr(history):
    if len(history) < ATR_BARS + 1:
        return None
    w = history[-(ATR_BARS + 1):]
    return fsum(max(b.high-b.low, abs(b.high-a.close), abs(b.low-a.close))
                / ATR_BARS for a,b in zip(w,w[1:]))


@dataclass(frozen=True)
class _Decision:
    target: int
    atr: float | None
    reason: str


@dataclass
class _ShadowPosition:
    side: int
    entry: float
    atr: float | None
    favorable: float
    age: int = 0


class ManagedTarget:
    """Decision-only adapter for run_futures's strict-lag observation mode.

    A decision is queued at t+2*step. The callback at that future completed
    bar can mirror the entry at its known open, including slippage, without
    seeing a future bar. Actual account risk is solely the engine's job:
    after halt/liquidation its callback is no longer invoked.
    """

    def __init__(self, policy, config, entry_target=None):
        self.policy, self.config = policy, config
        self.entry_target = trend_target(FAST,SLOW) if entry_target is None else entry_target
        self.pending = {}
        self.executions = {}
        self.shadow_opens = {}
        self.position = None
        self.blocked = 0
        self.last_bar = None
        self.triggers = []
        self.zero_atr_decisions = 0

    @property
    def side(self):
        return self.position.side if self.position is not None else 0

    def _apply_open(self, bar):
        choice = self.pending.pop(bar.timestamp,None)
        if choice is None:
            return
        if self.side == choice.target:
            return
        self.position = None
        if choice.target:
            entry=bar.open*(1 + choice.target*self.config.slippage_bps/10_000)
            if self.policy.stop_atr is not None and not (choice.atr is not None and choice.atr>0):
                raise AssertionError("managed entry without a pre-decision ATR")
            self.position=_ShadowPosition(choice.target,entry,choice.atr,entry)
            self.shadow_opens[bar.timestamp]=(choice.target,entry)

    def _observe_position(self, bar):
        """Check against the pre-bar levels, then update ratchet for later bars."""
        p, policy = self.position, self.policy
        if p is None:
            return None
        p.age += 1
        if policy.stop_atr is None:
            return None
        assert p.atr is not None and p.atr > 0
        stop=p.entry-p.side*policy.stop_atr*p.atr
        if policy.trail_atr is not None:
            trail=p.favorable-p.side*policy.trail_atr*p.atr
            stop=max(stop,trail) if p.side>0 else min(stop,trail)
        target=None if policy.target_atr is None else p.entry+p.side*policy.target_atr*p.atr
        adverse=bar.low<=stop if p.side>0 else bar.high>=stop
        favorable=target is not None and (bar.high>=target if p.side>0 else bar.low<=target)
        # The OHLC path is unknown; adverse trigger precedes favorable, and
        # BOTH defer the trade to the identical future executable market open.
        reason=("atr_stop" if adverse else "atr_target" if favorable else
                "time_stop" if policy.max_bars is not None and p.age>=policy.max_bars else None)
        p.favorable=max(p.favorable,bar.high) if p.side>0 else min(p.favorable,bar.low)
        return None if reason is None else (reason, stop, target, bool(adverse and favorable))

    def __call__(self, history):
        if len(history)<2:
            raise ValueError("managed targets require a closed, fixed-duration history")
        b=history[-1]
        step=b.timestamp-history[-2].timestamp
        if step<=timedelta(0) or self.last_bar is not None and b.timestamp-self.last_bar!=step:
            raise ValueError("managed target observations must be consecutive")
        self.last_bar=b.timestamp
        self._apply_open(b)
        trigger=self._observe_position(b)
        raw=self.entry_target(history)
        if type(raw) is not int or raw not in (-1,0,1):
            raise ValueError("raw target must be -1, 0 or 1")
        if self.blocked and raw!=self.blocked:
            self.blocked=0
        wanted=0 if self.blocked and raw==self.blocked else raw
        reason="signal"
        # A prior decision due at the intervening open may already replace
        # this position. Never apply an exit from the old trade to a new one.
        intervening=self.pending.get(b.timestamp+step)
        next_side=self.side if intervening is None else intervening.target
        if trigger is not None and wanted and wanted==self.side==next_side:
            reason,stop,target,both=trigger
            self.blocked=self.side
            wanted=0
            self.triggers.append({"observation":(b.timestamp+step).isoformat(),
                                  "eligible_open":(b.timestamp+2*step).isoformat(),
                                  "side":self.side,"reason":reason,"entry":self.position.entry,
                                  "entry_atr":self.position.atr,"stop_level":stop,"target_level":target,
                                  "held_bars":self.position.age,"both_hit":both})
        atr=_atr(history)
        if (wanted and wanted!=next_side and self.policy.stop_atr is not None
                and (atr is None or atr<=0)):
            wanted=0
            reason="atr_unavailable"
            self.zero_atr_decisions+=1
        eligible=b.timestamp+2*step
        choice=_Decision(wanted,atr,reason)
        self.pending[eligible]=choice
        self.executions[eligible]=choice
        return wanted

    def verify(self, trades):
        # The engine may halt during a bar and stop invoking callbacks.
        # Every actual entry through the last observation must match the
        # adapter's shadow (same side and slippage-adjusted opening price).
        actual={f.timestamp:(f.direction,f.price) for f in trades
                if f.action=="open" and self.last_bar is not None and f.timestamp<=self.last_bar}
        if actual!=self.shadow_opens:
            raise AssertionError("managed target state diverges from futures account")


def _wilson(wins,n):
    if not n:
        return None
    z=1.959963984540054
    p=wins/n
    div=1+z*z/n
    center=(p+z*z/(2*n))/div
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/div
    return [max(0.,center-half), min(1.,center+half)]


def _percentile(values,p):
    v=sorted(values)
    i=(len(v)-1)*p
    lo=int(i)
    hi=min(lo+1,len(v)-1)
    return v[lo]+(v[hi]-v[lo])*(i-lo)


def _uncertainty(pnls):
    n=len(pnls)
    out={"wilson_95_iid_illustration":_wilson(sum(x>0 for x in pnls),n),
         "block_bootstrap_95_conditional":None}
    if n<MIN_TRADES:
        return out
    rng=Random(BOOT_SEED)
    rates,expectancy=[],[]
    for _ in range(BOOT_COUNT):
        sample=[]
        for __ in range(ceil(n/BLOCK_LENGTH)):
            start=rng.randrange(n)
            sample.extend(pnls[(start+j)%n] for j in range(BLOCK_LENGTH))
        sample=sample[:n]
        rates.append(sum(x>0 for x in sample)/n)
        expectancy.append(mean(sample))
    out["block_bootstrap_95_conditional"]={
        "win_rate":[_percentile(rates,p) for p in (.025,.975)],
        "mean_net_pnl":[_percentile(expectancy,p) for p in (.025,.975)]}
    return out


def _metrics(run, bars, adapter):
    indices={b.timestamp:i for i,b in enumerate(bars)}
    opened=None
    trades=[]
    exposed=set()
    turnover=liquidation_notional=0.
    reasons=Counter()
    for fill in run.trades:
        if fill.action=="open":
            if opened is not None:
                raise AssertionError("multiple simultaneous positions")
            opened=fill
            turnover+=fill.price*fill.quantity
            continue
        if opened is None or opened.direction!=fill.direction or fill.net_pnl is None:
            raise AssertionError("unmatched futures position")
        reason=fill.reason
        decision=adapter.executions.get(fill.timestamp)
        if reason=="signal" and decision is not None:
            reason=decision.reason
        reasons[reason]+=1
        n=opened.price*opened.quantity
        held_end=indices[fill.timestamp]+int(fill.reason in ("terminal","liquidation"))
        held_start=indices[opened.timestamp]
        exposed.update(range(held_start,held_end))
        trades.append((fill.net_pnl,fill.net_pnl/n,reason))
        if fill.reason=="liquidation":
            liquidation_notional+=fill.price*fill.quantity
        else:
            turnover+=fill.price*fill.quantity
        opened=None
    if opened is not None:
        raise AssertionError("known terminal boundary must settle all positions")
    pnls=[r[0] for r in trades]
    n=len(trades)
    positive=fsum(v for v in pnls if v>0)
    negative=-fsum(v for v in pnls if v<0)
    wins=sum(v>0 for v in pnls)
    losses=sum(v<0 for v in pnls)
    if n!=run.closed_trades or (wins/n if n else None)!=run.win_rate:
        raise AssertionError("reported realized trade counts disagree with engine")
    return {"final_equity":run.final_equity,"net_return":run.total_return,
            "max_sampled_drawdown":run.max_drawdown,"fees":run.fees_paid,
            "funding_net":run.funding_net,"funding_events_applied":run.funding_events,
            "liquidations":run.liquidations,"halt_reason":run.halt_reason,
            "closed_trades":n,"wins":wins,"losses":losses,"break_even":n-wins-losses,
            "win_rate":run.win_rate,"mean_net_pnl":mean(pnls) if n else None,
            "mean_net_entry_notional_return":mean(r[1] for r in trades) if n else None,
            "profit_factor":positive/negative if negative else None,
            "profit_factor_status":"observed_losses" if negative else "no_losses_observed" if n else "no_trades",
            "gross_net_winnings":positive,"gross_net_losses":negative,
            "bar_exposure_fraction":len(exposed)/(len(bars)-WARMUP),
            "executed_turnover_over_initial_equity":turnover/run.initial_cash,
            "liquidation_mark_notional":liquidation_notional,
            "realized_exit_reasons":dict(reasons),
            "scheduled_managed_triggers":dict(Counter(r["reason"] for r in adapter.triggers)),
            "ambiguous_both_hit_triggers":sum(r["both_hit"] for r in adapter.triggers),
            "zero_atr_decisions":adapter.zero_atr_decisions,
            "sample_status":"exploratory_sample_only" if n>=MIN_TRADES else "insufficient_closed_trades",
            **_uncertainty(pnls)}


def _run(bars, marks, events, policy, cfg, *, entry_target=None):
    adapter=ManagedTarget(policy,cfg,entry_target=entry_target)
    start=bars[WARMUP].timestamp
    run=run_futures(bars,adapter,cfg,marks=marks,funding=events,
                    trade_start=start, settle_at_end=True,
                    observation_lag=timedelta(0),observation_start=start)
    adapter.verify(run.trades)
    return run,adapter


def study(ds):
    if not isinstance(ds,FuturesDataset) or not WARMUP<len(ds.trades)<=MAX_BARS:
        raise ValueError("need validated trade/mark dataset with 31–5000 complete bars")
    p=protocol()
    rows=[]
    for policy in POLICIES:
        for multiplier in COST_MULTIPLIERS:
            cfg=replace(BASE,fee_bps=BASE.fee_bps*multiplier,slippage_bps=BASE.slippage_bps*multiplier)
            run,adapter=_run(ds.trades,ds.marks,ds.funding,policy,cfg)
            rows.append({"policy":policy.name,"cost_multiplier":multiplier,
                         "fee_bps":cfg.fee_bps,"slippage_bps":cfg.slippage_bps,
                         **_metrics(run,ds.trades,adapter)})
    return {"mode":"paper-exploratory-exit-policy","money":"simulated","exchange_orders":False,
            "protocol":p,"protocol_sha256":sha256(json.dumps(p,sort_keys=True,separators=(",",":"),
                                                              allow_nan=False).encode()).hexdigest(),
            "market":{"symbol":ds.symbol,"declared_venue":ds.venue,"interval":ds.interval,
                      "bars":len(ds.trades),"evaluation_bars":len(ds.trades)-WARMUP,
                      "first_bar_open":ds.trades[0].timestamp.isoformat(),
                      "last_bar_open":ds.trades[-1].timestamp.isoformat(),
                      "dataset_sha256":dataset_hash(ds),"funding_events_supplied":len(ds.funding)},
            "inference":{"status":"exploratory_only","previously_inspected_or_unverified":True,
                         "independent_holdout":False,"selection_allowed":False,
                         "actual_trading_authorized":False},
            "cases":rows,
            "limitations":["All configurations reported; no best candidate is selected.",
                           "Nominal Wilson intervals assume independent wins; trades are not IID.",
                           "Fixed-block bootstrap quantifies conditional in-sample uncertainty only.",
                           "Input metadata cannot authenticate the origin; synthetic tests are not evidence.",
                           "Adverse next-open fills/funding/maintenance are modeled, not venue execution.",
                           "No historical result guarantees win rate, profit, or limits losses."]}


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        result=study(load_dataset(args.dataset))
        result["input_file_sha256"]=sha256(args.dataset.read_bytes()).hexdigest()
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError,TypeError,OSError,OverflowError) as exc:
        parser.error(str(exc))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
