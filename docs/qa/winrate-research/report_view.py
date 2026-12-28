"""Display archived research report values without recalculating or selecting strategies.

Inputs are the public development/descriptive JSONs from #55, #56, #58, renamed
as documented in README. No market access, raw candles, holdout or orders.
"""
import argparse,json
from pathlib import Path

def pct(x):return "n/a" if x is None else f"{x*100:+.2f}%"
def rate(x):return "n/a" if x is None else f"{x*100:.2f}%"
def cash(x):return "n/a" if x is None else f"{x:+.2f}"
def pf(x):return "n/a" if x is None else f"{x:.3f}"
def bounds(x):return "n/a" if x is None else f"{rate(x[0])} .. {rate(x[1])}"

def load(folder):
    d={n:json.loads((folder/(n+".json")).read_text()) for n in
       ("entry","exit-1h","exit-4h","calibration-1h","calibration-4h")}
    for r in d.values():
        assert r["exchange_orders"] is False and r["money"]=="simulated"
    for interval in ("1h","4h"):
        ex=d["exit-"+interval]
        cal=d["calibration-"+interval]
        ent=next(x for x in d["entry"]["studies"] if x["interval"]==interval)
        assert ex["market"]["dataset_sha256"]==cal["dataset_sha256"]==ent["dataset_sha256"]
        assert ex["inference"]["selection_allowed"] is False
        assert cal["selection_allowed"] is False and d["entry"]["selection_allowed"] is False
    return d

def entry_lines(study):
    print("policy                  N/win@1x      net1x    DD1x  N/win@2x      net2x")
    for label in dict.fromkeys(r["candidate"] for r in study["cases"]):
        x,y=(next(r for r in study["cases"] if r["candidate"]==label and
                   r["cost_multiplier"]==mult) for mult in (1,2))
        print(f"{label:23} {x['closed_trades']:3}/{rate(x['win_rate']):>7} "
              f"{pct(x['total_return']):>8} {rate(x['max_drawdown']):>7} "
              f"{y['closed_trades']:3}/{rate(y['win_rate']):>7} {pct(y['total_return']):>8}")

def exit_lines(ex):
    print("policy                  cost   N    win%    EV USDT     PF   net return")
    for r in ex["cases"]:
        print(f"{r['policy']:23} {r['cost_multiplier']:>3}x {r['closed_trades']:3} {rate(r['win_rate']):>7} "
              f"{cash(r['mean_net_pnl']):>10} {pf(r['profit_factor']):>7} {pct(r['net_return']):>10}")

def scene(name,d):
    if name=="scope":
        print("mode: PAPER SIMULATION / no exchange orders")
        print("All datasets: previously inspected, NOT fresh holdout")
        for interval in ("1h","4h"):
            ex=d["exit-"+interval]["market"]
            print(f"{ex['symbol']} {interval} | {ex['bars']} closed candles | {ex['funding_events_supplied']} funding")
            print("  UTC "+ex["first_bar_open"][:10]+" to "+ex["last_bar_open"][:10])
            print("  dataset SHA-256 "+ex["dataset_sha256"][:24]+"...")
        print("Three studies use identical dataset hashes.")
        print("selection_allowed = false")
    elif name=="baseline":
        x=d["calibration-1h"]["reference"]
        print(f"BTC 1h | trend {x['fast']}/{x['slow']} | leverage {x['leverage']}x | cost {x['cost_multiplier']}x")
        print(f"closed={x['closed_trades']}   wins={x['wins']}   losses={x['losses']}   win rate={rate(x['win_rate'])}")
        print(f"mean winner: +{x['average_win_quote']:.2f} USDT   mean loser: -{abs(x['average_loss_quote']):.2f} USDT")
        print(f"break-even fraction (observed payoff): {rate(x['break_even_win_fraction_non_ties'])}")
        print(f"mean net P&L/trade: {cash(x['expectancy_quote'])}   PF: {pf(x['profit_factor'])}")
        print(f"net return: {pct(x['total_return'])}   max sampled DD: {rate(x['max_drawdown'])}")
        print("Wilson 95% (IID illustration): "+bounds(x["wilson95_iid_reference"]))
    elif name in ("entry1","entry4"):
        interval="1h" if name=="entry1" else "4h"
        x=next(v for v in d["entry"]["studies"] if v["interval"]==interval)
        print(f"BTC {interval} | all entry candidates (cost 1x and 2x)")
        entry_lines(x)
        if interval=="4h":
            passed=sum(bool(v["all_development_cells_pass"]) for v in d["entry"]["screens"])
            print(f"ALL-CELL DEVELOPMENT SCREEN: {passed}/{len(d['entry']['screens'])} pass")
        else:print("1h favorable cells alone do NOT pass all-cell screening.")
    elif name in ("exit1","exit4"):
        interval="1h" if name=="exit1" else "4h"
        print(f"BTC {interval} | all exit policies (same trend 8/24, strict next open)")
        ex=d["exit-"+interval]
        exit_lines(ex)
        print("no winner selected; previously inspected data")
    elif name=="stress":
        for interval in ("1h","4h"):
            x=d["calibration-"+interval]
            rows=x["cases"];stress=[r for r in rows if r["cost_multiplier"]==2]
            negative=sum(r["total_return"]<0 for r in stress)
            print(f"BTC {interval}: {len(rows)} parameter/cost rows; stress losses {negative}/{len(stress)}")
        c=d["calibration-1h"]["reference"]
        b=c["moving_block_expectancy_scenario_quantiles"]
        print("1h no-independent-validation, bootstrap lower scenarios:")
        for block,x in b.items():
            print(f"  block {block} trades: q2.5 = {cash(x['q025'])} USDT/trade")
        returns=[r["marked_net_return"] for r in c["chronological_slices"]]
        print("1h three consecutive return slices: "+" / ".join(pct(r) for r in returns))
        print("stress, dependence and time variation are not a prediction")
    elif name=="benchmarks":
        x=d["calibration-4h"]
        print("BTC 4h | all secondary benchmark controls, normal cost")
        print("benchmark            wins/closed   win rate     net return")
        for row in x["secondary_benchmarks"]:
            r=row["base"]
            print(f"{row['name']:22} {r['wins']:3}/{r['closed_trades']:<3}    {rate(r['win_rate']):>7}  {pct(r['total_return']):>12}")
        print("4h scenario counts: "+str(len(x["cases"])))
        print(f"below 30 closed trades: {sum(r['closed_trades']<30 for r in x['cases'])}/{len(x['cases'])}")
        print("A single winning position is not reliable evidence.")
    elif name=="decision":
        entry=d["entry"]
        print(f"Entry #56: candidates passing frozen screen {sum(s['all_development_cells_pass'] for s in entry['screens'])}/{len(entry['screens'])}")
        print(f"Exit #55: {sum(len(d['exit-'+i]['cases']) for i in ('1h','4h'))} scenarios; selection_allowed = false")
        for interval in ("1h","4h"):
            c=d["calibration-"+interval]
            blocked=sum(not s["selection_allowed"] for s in c["paired_cost_screens"])
            print(f"Calibration #58 {interval}: {blocked}/{len(c['paired_cost_screens'])} screens block selection")
        print("independent_validation = false")
        print("exchange_orders = false")
        print("NO strategy promoted. Next step: separately frozen unseen data.")
    else:raise ValueError("unknown scene")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sources",type=Path,default=Path("sources"))
    p.add_argument("--scene",required=True,choices=("scope","baseline","entry1","entry4","exit1","exit4","stress","benchmarks","decision"))
    a=p.parse_args()
    scene(a.scene,load(a.sources))
