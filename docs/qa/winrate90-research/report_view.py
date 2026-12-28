"""Show actual archived 90% screen outputs. No prices, no tuning, no orders."""
import argparse,json
from collections import Counter
from pathlib import Path

def pct(x): return "undefined" if x is None else f"{x*100:.2f}%"
def ret(x): return f"{x*100:+.2f}%"
def load(path):
    d={k:json.loads((path/(k+".json")).read_text()) for k in ("selective","regime","audit")}
    assert all(r["exchange_orders"] is False for r in d.values())
    assert d["regime"]["selection_allowed"] is False and d["selective"]["selection_allowed"] is False
    assert d["regime"]["independent_validation"] is False and d["selective"]["independent_validation"] is False
    for interval in ("1h","4h"):
        assert next(s["dataset_sha256"] for s in d["regime"]["studies"] if s["interval"]==interval)==next(s["dataset_sha256"] for s in d["selective"]["studies"] if s["interval"]==interval)
    return d

def scene(name,d):
    if name=="gate":
        g=d["regime"]["protocol"]["target_gate"]
        print("90% is a TARGET, not guaranteed profitability")
        print(f"Nonterminal closed trades >= {g['nonterminal_min']} | win rate >= {pct(g['nonterminal_win_min'])}")
        print(f"Nominal one-sided Wilson lower >= {pct(g['one_sided_wilson_95_lower'])}")
        b=g["conditional_bootstrap"]
        print(f"Block lengths {b['blocks']}: p05 win >= {pct(b['win_floor'])}, mean net P&L > 0")
        print(f"Base + double friction | positive return and expectancy | PF > {g['profit_factor_strictly_above']}")
        print(f"DD <= {pct(g['max_sampled_dd'])}; exposure & coverage >= {pct(g['min_bar_exposure'])}")
        print(f"Mark notional/equity <= {pct(g['max_sampled_mark_notional_equity'])}; no liquidation/halt")
        print("Data previously inspected; full execution evidence absent; PAPER ONLY.")
    elif name=="audit":
        a=d["audit"];counts=Counter()
        rows=[]
        for group in a["reports"]:
            counts[group["source_mode"]]+=len(group["cases"])
            rows.extend(group["cases"])
        print(f"Prior historical audit: {len(rows)} rows; passed={a['passed']}   blocked={a['blocked']}")
        for mode,n in counts.items():print(f"  {mode:42} {n:>3}")
        highs=[r for r in rows if r["win_rate"] is not None and r["win_rate"]>=.9]
        print(f"Below 90% or undefined: {len(rows)-len(highs)}")
        print(f"Cases with fewer than 100 closed: {sum(r['closed_trades']<100 for r in rows)}")
        for r in highs:
            print(f"{r['interval']} {r['candidate']} cost{r['cost_multiplier']}x: {r['wins']}/{r['closed_trades']} = {pct(r['win_rate'])} -> {r['status']}")
    elif name in ("selective1","selective4"):
        interval="1h" if name=="selective1" else "4h"
        s=next(x for x in d["selective"]["studies"] if x["interval"]==interval)
        rows=s["pooled_cases"]
        print(f"BTC {interval} | selective confidence: {rows[0]['eligible_epochs']} eligible epochs")
        print("candidate                  closed1x  win1x        net1x  closed2x  win2x        net2x")
        for n in dict.fromkeys(r["candidate"] for r in rows):
            x,y=(next(r for r in rows if r["candidate"]==n and r["cost_multiplier"]==c) for c in (1,2))
            print(f"{n:26} {x['closed']:>5}  {pct(x['win_rate']):>9} {ret(x['total_return']):>8}  {y['closed']:>5}  {pct(y['win_rate']):>9} {ret(y['total_return']):>8}")
        print(f"Baseline terminal closes: {rows[0]['terminal_closed']} (included in table)")
        print("Zero closed trades = undefined win rate, NOT 100%.")
    elif name in ("regime1","regime4"):
        interval="1h" if name=="regime1" else "4h"
        s=next(x for x in d["regime"]["studies"] if x["interval"]==interval)
        print(f"BTC {interval} | regime / ensemble | nonterminal closes and win rate")
        print("policy                 cost  N    win       net       DD   coverage  Wilson LB")
        for r in s["cases"]:
            print(f"{r['policy']:22} {r['cost_multiplier']}x {r['nonterminal_closed_trades']:3} {pct(r['nonterminal_win_rate']):>9} "
                  f"{ret(r['net_return']):>8} {pct(r['max_sampled_drawdown']):>8} {pct(r['target_coverage_fraction']):>8} {pct(r['wilson95_one_sided_iid_lower']):>10}")
    elif name=="decision":
        rows=[r for s in d["regime"]["studies"] for r in s["cases"]]
        strict=[r for r in rows if r["policy"]=="strict-evidence-cash"]
        selective=[r for s in d["selective"]["studies"] for r in s["pooled_cases"] if r["candidate"]!="trend8-24"]
        print(f"Regime numerical gate passes: {sum(r['numerical_gate_passed'] for r in rows)}/{len(rows)}")
        print(f"Strict existing execution gate: {sum(r['closed_trades'] for r in strict)} trades, win undefined")
        print(f"Confidence candidates with zero trades: {sum(r['closed']==0 for r in selective)}/{len(selective)} cells")
        print(f"Prior audit: {d['audit']['blocked']} blocked; no promotion")
        print("independent_validation = false")
        print("selection_allowed = false")
        print("exchange_orders = false")
        print("Next step: independently frozen unseen data, no automatic activation.")
    else:raise ValueError("unknown scene")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sources",type=Path,default=Path("sources"))
    p.add_argument("--scene",choices=("gate","audit","selective1","selective4","regime1","regime4","decision"),required=True)
    a=p.parse_args()
    scene(a.scene,load(a.sources))
