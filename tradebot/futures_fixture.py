"""Offline perpetual accounting acceptance fixture. No strategy recommendation or market IO."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path

from .futures import FuturesConfig
from .futures_data import FundingEvent, FuturesDataset
from .futures_lot import SyntheticContract
from .futures_paper import futures_paper_status, run_futures_paper
from .instruments import InstrumentRules
from .models import Candle

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
INITIAL_VND = 10_000_000
SYMBOL = "FIXTUREUSDT"


def contract():
    # These numbers are deliberate test geometry, NOT any exchange's rules.
    return SyntheticContract(SYMBOL, Decimal("0.05"),
                             InstrumentRules(*(Decimal(v) for v in
                                               ("1", "0", "100000", "1", "1", "10000",
                                                "1", "1", "10000", "5"))))


def dataset(prices, stop, *, funding=(), mark_prices=None):
    candles = tuple(Candle(START + i * HOUR, p, p, p, p, 10)
                    for i, p in enumerate(prices[:stop]))
    marks = candles if mark_prices is None else tuple(
        Candle(START + i * HOUR, p, p, p, p, 0) for i, p in enumerate(mark_prices[:stop]))
    end = START + stop * HOUR
    return FuturesDataset(SYMBOL, "1h", candles, marks,
                          tuple(f for f in funding if f.timestamp < end), "synthetic")


def target(history):
    # Fixed, scripted direction changes to exercise accounting; NOT a trading signal.
    count = len(history)
    return 1 if count <= 3 else -1 if count <= 6 else 0


def summarize(report):
    return {
        "closed_trades": report["closed_trades"], "win_rate": report["win_rate"],
        "funding_net_quote_units": report["funding_net"], "fees_quote_units": report["fees_paid"],
        "marked_final_quote_units": report["final_equity"], "total_return": report["total_return"],
        "normalized_marked_equity_vnd": round(INITIAL_VND * report["final_equity"] / report["initial_cash"]),
        "liquidations": report["liquidations"], "risk_halted": report["risk_halted"],
        "entry_rejections": len(report["entry_rejections"]),
    }


def run_fixture(directory, leverage=2):
    # Keep the existing engine's bounds and default. No dynamic promotion.
    if type(leverage) is not int or not 1 <= leverage <= 10:
        raise ValueError("synthetic leverage must be an integer from 1 to 10")
    # No overwrite of previous ledgers. All files are deliberately synthetic.
    directory.mkdir(mode=0o700)
    cases = {}
    prices = [100, 100, 100, 100, 80, 79, 70, 68, 70, 71]
    funding = [FundingEvent(START + 4.5 * HOUR, .001, 80),
               FundingEvent(START + 6.5 * HOUR, .001, 70)]
    for label, cost, mark_prices in (("nominal", 5, None), ("double-cost", 10, None),
                                     ("liquidation-stress", 10, [100]*4 + [.01]*6)):
        # Extreme stress gaps the mark after an entry at the prior trade open;
        # not an exact venue liquidation model.
        db = directory / f"{label}.sqlite"
        cfg = FuturesConfig(initial_cash=1000, leverage=leverage, allocation=.1,
                            fee_bps=cost, slippage_bps=cost, max_drawdown=.2)
        for stop in range(2, len(prices) + 1):
            report = run_futures_paper(dataset(prices, stop, funding=funding, mark_prices=mark_prices), target, db,
                                       config=cfg, strategy_id="fixture-script-v1",
                                       as_of=START + (stop + .1) * HOUR, require_overlap=True,
                                       synthetic_contract=contract())
        cases[label] = summarize(futures_paper_status(db))
    return {"mode": "synthetic-accounting-fixture", "initial_virtual_vnd": INITIAL_VND,
            "vnd_display": "normalized-equity-only-not-an-fx-conversion", "venue_orders": 0,
            "automatic_promotion": False, "paper_leverage": leverage, "allocation_cap": .1, "cases": cases}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("new_directory", type=Path, help="new local directory for synthetic ledgers")
    cli.add_argument("--leverage", type=int, default=2, choices=range(1, 11),
                     help="explicit synthetic stress parameter only (default 2)")
    args = cli.parse_args(argv)
    try:
        result = run_fixture(args.new_directory, args.leverage)
    except (OSError, ValueError):
        cli.exit(2, "fixture: choose a new local directory and check fixture inputs\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
