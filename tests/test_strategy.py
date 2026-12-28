"""Unit tests use completed synthetic bars and no market connection."""
import unittest
from datetime import datetime, timedelta, timezone

from tradebot.models import Candle
from tradebot.strategy import BuyAndHold, RSIMeanReversion, SMACrossover, make_strategy


def history(closes):
    start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    return [Candle(start + timedelta(days=i), p, p, p, p, 50) for i, p in enumerate(closes)]


class StrategyTests(unittest.TestCase):
    def test_baseline_enters_once(self):
        bars = history([4, 4, 3, 2, 5])
        baseline = BuyAndHold()
        self.assertEqual([baseline(bars[:i]) for i in range(6)], [0, 1, 0, 0, 0, 0])

    def test_baseline_activation_after_warmup(self):
        bars = history([4, 5, 10])
        baseline = BuyAndHold()
        self.assertEqual(baseline.activation_signal([]), 0)
        self.assertEqual(baseline.activation_signal(bars), 1)
        self.assertEqual(baseline.signal(bars), 0)

    def test_sma_waits_then_crosses(self):
        bars = history([10, 10, 10, 12, 13, 9, 8])
        s = SMACrossover(2, 3)
        self.assertEqual([s.signal(bars[:i]) for i in range(8)], [0, 0, 0, 0, 1, 0, -1, 0])

    def test_flat_series(self):
        bars = history([10] * 12)
        for s in (SMACrossover(1, 3), RSIMeanReversion(2)):
            self.assertEqual([s(bars[:i]) for i in range(13)], [0] * 13)

    def test_sma_requires_a_true_cross(self):
        bars = history([1, 2, 3, 4, 5, 6])
        self.assertEqual([SMACrossover(1, 2)(bars[:i]) for i in range(7)], [0] * 7)

    def test_rolling_rsi_recovery_and_rollover(self):
        # RSI(2) at the last five closes: 0, 0, 50, 100, 50.
        bars = history([6, 5, 4, 3, 4, 5, 4])
        s = RSIMeanReversion(2, 30, 70)
        self.assertEqual([s(bars[:i]) for i in range(8)], [0, 0, 0, 0, 0, 1, 0, -1])

    def test_rsi_custom_thresholds(self):
        bars = history([10, 8, 6, 7])  # 0 -> 33 1/3
        self.assertEqual(RSIMeanReversion(2, 25, 75)(bars), 1)
        self.assertEqual(RSIMeanReversion(2, 40, 75)(bars), 0)

    def test_registry_and_unknown_parameters(self):
        for name, cls in (("buy-and-hold", BuyAndHold), ("sma", SMACrossover), ("rsi", RSIMeanReversion)):
            self.assertIsInstance(make_strategy(name), cls)
        self.assertEqual(make_strategy("sma", slow=12, fast=2), SMACrossover(2, 12))
        with self.assertRaises(ValueError):
            make_strategy("unknown")
        with self.assertRaises(ValueError):
            make_strategy("sma", period=3)

    def test_invalid_config(self):
        for params in ((0, 3), (-1, 3), (3, 3), (4, 2), (1.5, 4), (True, 4), (1, False)):
            with self.subTest(sma=params), self.assertRaises(ValueError):
                SMACrossover(*params)
        for params in ((0, 30, 70), (True, 30, 70), (2, 75, 25),
                       (2, 50, 50), (2, -1, 80), (2, 25, 101), (2, False, 80),
                       (2, float("nan"), 70), (2, 30, float("inf")), (2, "30", 70)):
            with self.subTest(rsi=params), self.assertRaises(ValueError):
                RSIMeanReversion(*params)

    def test_prefix_decisions_are_immutable_after_extension(self):
        bars = history([5, 4, 3, 2, 3, 5, 7, 4, 2, 3, 6, 9])
        for s in (BuyAndHold(), SMACrossover(2, 3), RSIMeanReversion(2)):
            seen = tuple(s(bars[:i]) for i in range(1, 9))
            extended = history([bar.close for bar in bars] + [0.01, 1000])
            s(extended)
            self.assertEqual(seen, tuple(s(extended[:i]) for i in range(1, 9)))
