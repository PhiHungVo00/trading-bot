"""Print the actual synthetic and historical review evidence, without networking."""
import argparse
import csv
import json
from pathlib import Path


def show_sample(path):
    doc = json.loads(path.read_text())
    result = doc["ledger"]
    print(f"Source: {doc['data_source']}   |   Instrument: {result['symbol']}")
    print(f"Bars: {doc['total_bars']}   |   Fills: {result['trade_count']}   |   Closed: {result['closed_trades']}")
    print(f"Virtual USDT: {result['initial_cash']:.2f} -> {result['final_equity']:.2f}")
    print(f"Return: {result['total_return']:+.2%}   |   Max drawdown: {result['max_drawdown']:.2%}")
    print(f"Exchange orders: {doc['exchange_orders']}   |   Network used: {doc['network_used']}")


def show_portfolio(path):
    result = json.loads(path.read_text())
    print(f"Mode: {result['mode']}")
    print(f"Gross: {result['frames'][1]['gross_notional']}   |   Net: {result['frames'][1]['net_notional']} USDT")
    print(f"Mark P&L: {result['mark_pnl']}   |   Funding: {result['funding']} USDT")
    print(f"Fees: {result['fees']}   |   Slippage: {result['slippage']} USDT")
    print(f"Final virtual equity: {result['final_equity']} USDT")


def show_summary(path):
    summary = json.loads(path.read_text())
    market, total = summary["market"], summary["summary"]
    print(f"{market['symbol']} | {market['interval']} | {market['bars']} closed bars")
    print(f"From {market['first_bar_open'][:16]}Z to {market['last_bar_open'][:16]}Z")
    print(f"Cases: {total['cases']}   |   Positive: {total['positive_return_cases']}   |   Negative: {total['negative_return_cases']}")
    print(f"Risk halts: {total['halted_cases']}   |   Liquidation scenarios: {total['liquidation_cases']}")
    print(f"Median return: {total['median_return']:+.2%}   |   Worst drawdown: {total['worst_drawdown']:.2%}")
    print("Descriptive only   |   Independent validation: False")


def show_table(path):
    with path.open(newline="") as stream:
        cases = [r for r in csv.DictReader(stream)
                 if r["fast"] == "8" and r["slow"] == "24" and r["cost_multiplier"] == "1"]
    assert sorted(int(r["leverage"]) for r in cases) == [1, 2, 3, 5, 10]
    print("SMA8/24  | base cost: 5bps fee + 5bps slip")
    print(f"{'LEV':>4}  {'RETURN':>10}  {'MAX DD':>9}  {'LIQ.':>5}  {'HALT':<12}")
    for r in sorted(cases, key=lambda r: int(r["leverage"])):
        print(f"{r['leverage']:>3}x  {float(r['total_return']):>+10.2%}  {float(r['max_drawdown']):>9.2%}  {r['liquidations']:>5}  {r['halt_reason'] or '-':<12}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("sample", "portfolio", "summary", "table"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    {"sample": show_sample, "portfolio": show_portfolio, "summary": show_summary, "table": show_table}[args.kind](args.file)


if __name__ == "__main__":
    main()
