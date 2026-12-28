from datetime import timedelta
from dataclasses import replace
import unittest

from tradebot.futures_data import FundingEvent, FuturesDataset
from tradebot.models import Candle
from tradebot.research_v2 import (candidate, CONFIG, ROSTER, select_on_exploration,
                                  study, START, END, SPLIT, DAY)


def candles(prices):
    return tuple(Candle(START + i*DAY, price, price, price, price, 0.)
                 for i, price in enumerate(prices))


def dataset(symbol, holdout_multiplier=1.):
    n = (END-START).days
    split = (SPLIT-START).days
    bars = candles([(100 + i*.1) * (1. if i < split else holdout_multiplier)
                    for i in range(n)])
    return FuturesDataset(symbol, "1d", bars, bars, (), "synthetic")


class FrozenResearchTests(unittest.TestCase):
    def test_momentum_and_volatility_gate(self):
        up = candles([100 + i*.1 for i in range(61)])
        self.assertEqual(candidate("momentum-60")(up[:-1]), 0)
        self.assertEqual(candidate("momentum-60")(up), 1)
        self.assertEqual(candidate("volatility-gated-momentum-60")(up), 1)
        rough = candles([100.]*41 + [100. if i % 2 == 0 else 120. for i in range(20)])
        self.assertEqual(candidate("momentum-60")(rough), 1)
        self.assertEqual(candidate("volatility-gated-momentum-60")(rough), 0)

    def test_breakout_and_range_reversal_exit_to_cash(self):
        # No proactive fill: these are target directions on closed observations.
        series = candles([100.]*55 + [110.,108.,99.])
        rule = candidate("channel-55-20")
        self.assertEqual(rule(series[:55]), 0)
        self.assertEqual(rule(series[:56]), 1)
        self.assertEqual(rule(series), -1)  # last close breaks below both channels
        series = candles([100.,101.]*10 + [103.,100.])
        mean_rule = candidate("range-reversal-20")
        self.assertEqual(mean_rule(series[:-1]), -1)
        self.assertEqual(mean_rule(series), 0)

    def test_funding_gate_never_sees_exact_boundary_or_future_payment(self):
        h = candles([100.+i for i in range(61)])
        d = h[-1].timestamp
        event = FundingEvent(d+timedelta(hours=8), .0001, h[-1].close)
        boundary = FundingEvent(d+DAY, .1, h[-1].close)
        future = FundingEvent(d+DAY+timedelta(hours=8), .1, h[-1].close)
        expensive = FundingEvent(d+timedelta(hours=8), .001, h[-1].close)
        self.assertEqual(candidate("funding-gated-momentum-60", [event,boundary,future])(h), 1)
        self.assertEqual(candidate("funding-gated-momentum-60", [expensive])(h), 0)
        self.assertEqual(candidate("funding-gated-momentum-60", [boundary])(h), 0)
        self.assertEqual(candidate("funding-gated-momentum-60")(h), 0)

    def test_selection_unaffected_by_holdout_shock(self):
        first = [dataset("BTCUSDT"),dataset("ETHUSDT")]
        second = [dataset("BTCUSDT", 2),dataset("ETHUSDT", .5)]
        self.assertEqual(select_on_exploration(first), select_on_exploration(second))
        self.assertEqual(CONFIG.leverage,1)
        self.assertEqual(CONFIG.allocation,.10)

    def test_fixed_inputs_and_duplicate_symbol_rejected(self):
        btc = dataset("BTCUSDT")
        with self.assertRaises(ValueError):
            study([btc,btc])
        eth = dataset("ETHUSDT")
        with self.assertRaises(ValueError):
            study([replace(btc,trades=btc.trades[:-1],marks=btc.marks[:-1]),eth])
        with self.assertRaises(ValueError):
            candidate("unregistered")

    def test_flat_cross_market_chooses_cash_even_when_lookback_valid(self):
        bars = candles([100.]*((END-START).days))
        ds = [FuturesDataset(s,"1d",bars,bars,(),"synthetic") for s in ("BTCUSDT","ETHUSDT")]
        scores,worst,chosen = select_on_exploration(ds)
        self.assertEqual(chosen,"cash")
        self.assertEqual(set(worst),set(ROSTER))
        self.assertEqual(worst["cash"],0)
        self.assertEqual(scores["BTCUSDT"]["cash"]["total_return"],0)

if __name__ == "__main__":
    unittest.main()
