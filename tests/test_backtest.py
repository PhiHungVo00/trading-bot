import json
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

from tradebot.backtest import BacktestConfig, run_backtest
from tradebot.models import Candle


START = datetime(2024, 1, 1, tzinfo=timezone.utc)


def bar(i, o=10.0, c=None, volume=100):
    c = o if c is None else c
    return Candle(START + timedelta(days=i), o, max(o,c), min(o,c), c, volume)


def signals(*values):
    return lambda history: values[len(history) - 1]


class DataTests(unittest.TestCase):
    def test_utc_normalized_and_immutable(self):
        local = START.astimezone(timezone(timedelta(hours=7)))
        candle = Candle(local, 1, 1, 1, 1, 0)
        self.assertEqual(candle.timestamp, START)
        self.assertIs(candle.timestamp.tzinfo, timezone.utc)
        with self.assertRaises(FrozenInstanceError):
            candle.close = 2

    def test_bad_candles_rejected(self):
        for fields in [
            (START.replace(tzinfo=None), 1,1,1,1,1), (START, 0,1,1,1,1),
            (START, 1,1,2,1,1), (START, 1,1,1,2,1), (START, 1,1,1,1,-1),
            (START, 1,1,1,1,float("nan")), (START, True,1,1,1,1),
            (START, 1,float("inf"),1,1,1),
        ]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                Candle(*fields)

    def test_config_validation(self):
        for field, value in [
            ("initial_cash", 0), ("allocation", 0), ("allocation", 1.001),
            ("fee_bps", -1), ("slippage_bps", 10000), ("min_notional", -1),
            ("fee_bps", True), ("initial_cash", float("inf")),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                BacktestConfig(**{field:value})

    def test_invalid_input_sequence(self):
        for series in ([], [bar(1), bar(0)], [bar(0), bar(0)], [1]):
            with self.subTest(series=series), self.assertRaises(ValueError):
                run_backtest(series, lambda h: 0)


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = BacktestConfig(initial_cash=100, fee_bps=0, slippage_bps=0, allocation=1)

    def test_signal_uses_only_completed_bars_and_next_open(self):
        seen = []
        class S:
            def signal(self, history):
                seen.append(history)
                return (1, -1, 0)[len(history) - 1]
        series = [bar(0, 9, 10), bar(1, 20, 30), bar(2, 15, 5)]
        result = run_backtest(iter(series), S(), self.cfg)
        self.assertEqual([list(h) for h in seen], [series[:n] for n in (1,2,3)])
        with self.assertRaises(IndexError):
            _ = seen[0][1]
        self.assertEqual([t.price for t in result.trades], [20,15])
        self.assertEqual(result.trades[0].signal_timestamp, START)
        self.assertEqual(result.trades[0].timestamp, series[1].timestamp)
        self.assertEqual(result.final_equity, 75)
        self.assertEqual([e.equity for e in result.equity_curve], [100,150,75])
        self.assertEqual(result.max_drawdown, 0.5)
        self.assertEqual(result.total_return, -0.25)
        self.assertEqual(result.closed_trades, 1)

    def test_last_signal_never_fills_or_forces_liquidation(self):
        self.assertFalse(run_backtest([bar(0)], signals(1), self.cfg).trades)
        result = run_backtest([bar(0), bar(1, 10, 12)], signals(1,-1), self.cfg)
        self.assertEqual(len(result.trades), 1)
        self.assertEqual(result.quantity, 10)
        self.assertEqual(result.cash, 0)
        self.assertEqual(result.final_equity, 120)

    def test_cash_budget_accounts_for_costs(self):
        cfg = BacktestConfig(initial_cash=100, fee_bps=100, slippage_bps=100, allocation=1)
        result = run_backtest([bar(i,10) for i in range(3)], signals(1,-1,0), cfg)
        entry, exit_trade = result.trades
        self.assertAlmostEqual(entry.price, 10.1)
        self.assertAlmostEqual(exit_trade.price, 9.9)
        self.assertAlmostEqual(entry.quantity, (100 / 1.01) / 10.1)
        self.assertAlmostEqual(entry.fee, entry.quantity * entry.price * .01)
        self.assertEqual(entry.cash_after, 0)
        expected_exit = entry.quantity * 9.9 * .99
        self.assertAlmostEqual(result.final_equity, expected_exit)
        self.assertAlmostEqual(result.total_fees, entry.fee + exit_trade.fee)
        self.assertAlmostEqual(result.max_drawdown, (100 - expected_exit) / 100)

    def test_partial_allocation_no_pyramiding_or_shorting(self):
        cfg = BacktestConfig(initial_cash=100, fee_bps=0, slippage_bps=0, allocation=.25)
        result = run_backtest([bar(i) for i in range(7)], signals(-1,1,1,-1,-1,0,0), cfg)
        self.assertEqual([t.side for t in result.trades], ["buy","sell"])
        self.assertEqual(result.trades[0].cash_after, 75)
        self.assertEqual(result.final_equity, 100)

    def test_no_fill_when_insufficient_cash_for_minimum(self):
        cfg = BacktestConfig(initial_cash=100, allocation=1, fee_bps=100, min_notional=100)
        result = run_backtest([bar(0),bar(1)], signals(1,0), cfg)
        self.assertFalse(result.trades)   # 100 quote cannot cover minimum order + fees
        self.assertEqual(result.cash, cfg.initial_cash)
        self.assertEqual(result.total_fees, 0)

    def test_execution_only_uses_open_not_future_close_or_volume(self):
        first = [bar(0), bar(1, 11, 22, volume=700)]
        second = [bar(0), bar(1, 11, 5, volume=0)]
        a = run_backtest(first, signals(1,0), self.cfg)
        b = run_backtest(second, signals(1,0), self.cfg)
        self.assertEqual(a.trades, b.trades)
        self.assertNotEqual(a.final_equity, b.final_equity)

    def test_unrecognized_strategy_output_rejected(self):
        for value in (True, 1.0, 2, -2, "buy"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                run_backtest([bar(0)], lambda h: value)

    def test_deterministic_and_json_compatible(self):
        args = [bar(i) for i in range(3)], signals(1,0,-1), self.cfg
        first = run_backtest(*args)
        self.assertEqual(first.to_dict(), run_backtest(*args).to_dict())
        report = json.loads(json.dumps(first.to_dict(), allow_nan=False))
        self.assertEqual(report["trades"][0]["timestamp"], bar(1).timestamp.isoformat())
        self.assertEqual(len(report["equity_curve"]), 3)

    def test_future_price_does_not_change_past_fills_or_equity(self):
        prefix = [bar(0,9),bar(1,12),bar(2,15)]
        decision = lambda h: 1 if h[-1].close >= 12 else -1
        low = run_backtest(prefix + [bar(3,2)], decision, self.cfg)
        high = run_backtest(prefix + [bar(3,200)], decision, self.cfg)
        self.assertEqual(low.trades[:1], high.trades[:1])
        self.assertEqual(low.equity_curve[:3], high.equity_curve[:3])
