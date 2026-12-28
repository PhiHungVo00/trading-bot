import json
import unittest
from datetime import datetime, timedelta, timezone
from math import prod

from tradebot.futures import FundingEvent, FuturesConfig
from tradebot.models import Candle
from tradebot.research import _train_score, walk_forward


def bars(prices):
    t = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [Candle(t + timedelta(hours=i), v, v, v, v, 10.) for i, v in enumerate(prices)]


class WalkForwardTest(unittest.TestCase):
    params = dict(train_bars=60, test_bars=20)

    def run_research(self, values, **kwargs):
        return walk_forward(bars(values), **self.params, **kwargs)

    def test_flat_tie_prefers_cash_reports_no_win_rate_and_strict_json(self):
        report = self.run_research([100.]*109)
        self.assertEqual([f["test_bars"] for f in report["folds"]], [20, 20, 9])
        self.assertTrue(all(f["selected"] == "cash" for f in report["folds"]))
        self.assertEqual(report["oos"]["total_return"], 0)
        self.assertIsNone(report["oos"]["win_rate"])
        self.assertLess(report["benchmarks"]["long_perpetual"]["total_return"], 0)
        self.assertEqual(report, self.run_research([100.]*109))
        json.dumps(report, allow_nan=False)

    def test_heldout_shock_does_not_change_selection_or_earlier_equity(self):
        prior = [100 + .8*i for i in range(80)]
        # Third block cannot affect first-fold selection or already completed
        # first-fold P&L; end-of-sample flattening occurs only at final close.
        a = self.run_research(prior + [170.+i for i in range(20)])
        b = self.run_research(prior + [100.-i for i in range(20)])
        self.assertEqual(a["folds"][0], b["folds"][0])
        self.assertEqual(a["folds"][1]["train_scores"], b["folds"][1]["train_scores"])
        self.assertNotEqual(a["oos"]["final_equity"], b["oos"]["final_equity"])

    def test_positive_training_does_not_guarantee_positive_outcome(self):
        result = self.run_research([100.+i for i in range(60)] + [160., 40.] + [40.]*18)
        self.assertNotEqual(result["folds"][0]["selected"], "cash")
        self.assertLess(result["oos"]["total_return"], 0)

    def test_no_portfolio_resets_and_metrics_include_trading_costs(self):
        cfg = FuturesConfig(leverage=1, max_drawdown=.5)
        report = self.run_research([100.+i for i in range(125)], config=cfg)
        self.assertAlmostEqual(prod(1+f["net_return"] for f in report["folds"])-1,
                               report["oos"]["total_return"], places=10)
        self.assertGreater(report["oos"]["fees_paid"], 0)
        self.assertLess(report["stress_double_cost"]["final_equity"], report["oos"]["final_equity"])
        self.assertGreater(report["benchmarks"]["long_perpetual"]["total_return"], 0)

    def test_funding_and_mark_provenance_make_it_to_oos(self):
        series = bars([100.+i for i in range(90)])
        # One settlement in training and one held out. The latter affects
        # the marked perpetual, not cash and not the first candidate choice.
        paid = FundingEvent(series[74].timestamp, .002, series[74].open)
        history = FundingEvent(series[22].timestamp, .001, series[22].open)
        with_funding = walk_forward(series, marks=series, funding=[history, paid], **self.params)
        without_late = walk_forward(series, marks=series, funding=[history], **self.params)
        self.assertEqual(with_funding["folds"][0]["train_scores"], without_late["folds"][0]["train_scores"])
        self.assertEqual(with_funding["oos"]["funding_events"], 1)
        self.assertLess(with_funding["oos"]["funding_net"], 0)
        self.assertEqual(with_funding["benchmarks"]["cash"]["funding_net"], 0)
        self.assertTrue(with_funding["mark_prices_supplied"])

    def test_score_penalizes_unstable_training_and_ruin(self):
        good = [101,102,103,104,105,106]
        bad = [101,102,60,104,105,106]
        self.assertGreater(_train_score(100,good), _train_score(100,bad))
        self.assertLess(_train_score(100,[100,90,80,30,0,0]), 0)

    def test_gaps_short_series_and_misaligned_marks_rejected(self):
        series = bars([100.]*100)
        for invalid in (series[:60], series[:50]+series[51:], series[::-1], series[:50]+series[49:]):
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                walk_forward(invalid, **self.params)
        with self.assertRaises(ValueError):
            walk_forward(series, marks=series[1:], **self.params)
        with self.assertRaises(ValueError):
            walk_forward(series, train_bars=29, test_bars=30)


if __name__ == "__main__":
    unittest.main()
