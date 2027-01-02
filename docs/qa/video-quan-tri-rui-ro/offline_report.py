"""Render verified summaries of the actual #99 / #100 CLIs with socket IO prohibited.
Run each mode from its corresponding exact PR checkout. No exchange requests.
"""
import argparse
import contextlib
import io
import json
import runpy
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

def audit(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto"}:
        raise RuntimeError("Network is disabled during offline QA")

def call(module, args):
    stdout = io.StringIO()
    with patch.object(sys, "argv", [module, *map(str, args)]), contextlib.redirect_stdout(stdout):
        try:
            runpy.run_module(module, run_name="__main__")
        except SystemExit as e:
            if e.code not in (None, 0):
                raise RuntimeError(f"CLI exited {e.code}") from None
    return json.loads(stdout.getvalue())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("risk", "counterexample", "futures"))
    args=parser.parse_args()
    sys.addaudithook(audit)
    with tempfile.TemporaryDirectory() as work:
        temp=Path(work)
        if args.mode in {"risk","counterexample"}:
            fixture=Path("examples/adaptive_risk_synthetic.json")
            if args.mode=="counterexample":
                p=json.loads(fixture.read_text())
                p["episodes"]=p["episodes"][:1]
                p["episodes"][0]["settlement"].update(directional_return_bps=-250,adverse_excursion_bps=250)
                fixture=temp/"counterexample.json"
                fixture.write_text(json.dumps(p))
            d=call("tradebot.adaptive_risk_study",[fixture])
            assert d["kind"]=="synthetic" and not d["measured_market_performance"] and d["venue_orders"]==0
            print("adaptive_risk_study | synthetic")
            for a in d["scenarios"]:
                print(f'{a["policy"]:>8} cost x{a["cost_multiplier"]}  net {a["net_quote"]:+,}')
                print(f'  wins {a["wins"]}/{a["closed"]}, skipped {a["abstentions"]}')
            if args.mode=="risk":
                a=d["scenarios"][2]["records"]
                print(f'volatility: {a[0]["leverage"]}x -> {a[1]["leverage"]}x')
                print(f'  notional {a[0]["notional_quote"]:,} -> {a[1]["notional_quote"]:,}')
        else:
            d=call("tradebot.futures_fixture",[temp/"local-ledgers","--leverage","2"])
            assert d["mode"]=="synthetic-accounting-fixture" and d["venue_orders"]==0
            print("futures_fixture | synthetic 2x")
            print("initial virtual VND:",f'{d["initial_virtual_vnd"]:,}')
            for name in ("nominal","double-cost","liquidation-stress"):
                a=d["cases"][name]
                print(name)
                print(f'  equity VND {a["normalized_marked_equity_vnd"]:,}')
                print(f'  closed {a["closed_trades"]}; liquidations {a["liquidations"]}')
            print("venue orders:", d["venue_orders"])
if __name__=="__main__":main()
