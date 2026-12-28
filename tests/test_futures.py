import json
import math
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from tradebot.futures import FundingEvent, FuturesConfig, run_futures
from tradebot.models import Candle

T = datetime(2025, 1, 1, tzinfo=timezone.utc)
H = timedelta(hours=1)
BASE = FuturesConfig(initial_cash=1000, allocation=.5, leverage=2,
                     fee_bps=0, slippage_bps=0, maintenance_margin=.005,
                     max_drawdown=1)


def bar(i, op=100, close=None, *, low=None, high=None):
    close = op if close is None else close
    return Candle(T+i*H, op, max(op, close) if high is None else high,
                  min(op, close) if low is None else low, close, 23.)


def schedule(*targets):
    return lambda hist: targets[len(hist)-1]


class FuturesTests(unittest.TestCase):
    def test_long_costed_terminal_or_mark_and_short(self):
        candles = [bar(0, 80), bar(1), bar(2, 110)]
        out = run_futures(candles, lambda h: 1, BASE)
        self.assertEqual((out.open_direction, out.final_equity, out.closed_trades), (1, 1100, 0))
        self.assertIsNone(out.win_rate)
        self.assertEqual((out.trades[0].timestamp, out.trades[0].price), (candles[1].timestamp, 100))
        self.assertEqual(out.mark_source, "trade-price proxy")
        short = run_futures(candles, lambda h: -1, BASE, settle_at_end=True)
        self.assertEqual((short.open_direction, short.final_equity, short.win_rate), (0, 900, 0))
        self.assertEqual(short.trades[-1].reason, "terminal")
        self.assertEqual(short.trades[-1].net_pnl, -100)
        json.dumps(short.to_dict(), allow_nan=False)

    def test_signal_prefix_isolation_and_no_last_fill(self):
        held_histories = []
        def signal(h):
            held_histories.append(h)
            return int(len(h) == 3)
        out = run_futures([bar(0), bar(1), bar(2)], signal)
        self.assertEqual(out.trades, ())
        self.assertEqual([len(h) for h in held_histories], [1, 2, 3])
        with self.assertRaises(IndexError):
            held_histories[0][1]
        self.assertEqual(held_histories[1][-1], bar(1))

    def test_flip_closes_then_opens_and_flat_closes_short(self):
        c = [bar(0), bar(1), bar(2, 120), bar(3, 100)]
        out = run_futures(c, schedule(1,-1,0,1), BASE)
        self.assertEqual([f.action for f in out.trades], ["open","close","open","close"])
        self.assertEqual([f.direction for f in out.trades], [1,1,-1,-1])
        self.assertEqual((out.closed_trades, out.win_rate, out.final_equity), (2,1,1400))

    def test_fees_and_slippage_in_both_directions(self):
        c = [bar(0), bar(1), bar(2)]
        cfg = replace(BASE, fee_bps=100, slippage_bps=100)
        for side in [-1,1]:
            with self.subTest(side=side):
                out = run_futures(c, schedule(side,0,0), cfg)
                ent, ext = out.trades
                self.assertEqual(ent.price, 100 + side)
                self.assertEqual(ext.price, 100 - side)
                self.assertAlmostEqual(ent.fee, .01 * ent.quantity * ent.price)
                self.assertAlmostEqual(ext.fee, .01 * ent.quantity * ext.price)
                net = side * ent.quantity * (ext.price - ent.price) - ent.fee - ext.fee
                self.assertAlmostEqual(ext.net_pnl, net)
                self.assertAlmostEqual(out.final_equity, 1000 + net)
                self.assertAlmostEqual(out.fees_paid, ent.fee + ext.fee)

    def test_no_scaling_repeated_targets_and_only_initial_warmup(self):
        c = [bar(i, p) for i,p in enumerate([70,80,100,101,102])]
        out = run_futures(c, lambda h: 1, BASE, trade_start=c[2].timestamp)
        self.assertEqual(len(out.trades), 1)
        self.assertEqual(out.trades[0].timestamp, c[2].timestamp)
        self.assertEqual(out.final_equity, 1020)

    def test_exact_boundary_funding_paid_only_by_carried_side_before_flip(self):
        c = [bar(i) for i in range(4)]
        f = [FundingEvent(b.timestamp, .001, 100) for b in c]
        out = run_futures(c,schedule(1,-1,0,0),BASE,funding=f)
        # No charge on entering at t1; old long pays 1 at t2; short receives .999 at t3.
        self.assertEqual(out.funding_events, 2)
        self.assertAlmostEqual(out.funding_net, -.001)
        self.assertAlmostEqual(out.final_equity, 999.999)
        self.assertEqual(out.win_rate, .5)

    def test_submillisecond_funding_not_shifted_to_open(self):
        c = [bar(i) for i in range(3)]
        f = [FundingEvent(T+H+timedelta(milliseconds=1), -.002, 101)]
        out = run_futures(c, schedule(1,0,0), BASE, funding=f)
        self.assertAlmostEqual(out.funding_net, 2.02)
        self.assertAlmostEqual(out.final_equity, 1002.02)
        self.assertEqual(out.trades[-1].net_pnl, out.final_equity-1000)

    def test_mark_extreme_liquidates_recovered_close_without_spending_free_cash(self):
        c = [bar(i) for i in range(4)]
        for side, shock in [(1,bar(2, low=45)),(-1,bar(2, high=165))]:
            with self.subTest(side=side):
                marks = [c[0], c[1], shock, c[3]]
                out = run_futures(c, lambda h: side, BASE, marks=marks)
                self.assertEqual(out.mark_source, "mark-price candles")
                self.assertEqual((out.liquidations, out.closed_trades), (1,1))
                self.assertEqual(out.final_equity, 500)
                self.assertEqual(out.trades[-1].reason, "liquidation")
                self.assertEqual((out.halted,out.halt_reason,out.open_direction), (True,"liquidation",0))
                self.assertEqual(len(out.trades),2)

    def test_gap_liquidation_precedes_pending_exit(self):
        c = [bar(0),bar(1),bar(2,45)]
        out = run_futures(c, schedule(1,0,0),BASE)
        self.assertEqual((out.halt_reason, out.trades[-1].price), ("liquidation",45))

    def test_intrabar_credit_never_prevents_worst_case_liquidation(self):
        c = [bar(0),bar(1,low=49),bar(2)]
        event = FundingEvent(T+H+timedelta(minutes=10), -.05,100)
        out = run_futures(c, lambda h: 1, BASE, funding=[event])
        self.assertEqual(out.liquidations, 1)
        self.assertEqual(out.funding_net, 0)

    def test_drawdown_latches_at_close_and_forces_exit_next_open(self):
        c = [bar(0),bar(1,100,85),bar(2,86),bar(3,120)]
        out = run_futures(c, lambda h:1,replace(BASE,max_drawdown=.10))
        self.assertEqual(out.halt_reason, "drawdown")
        self.assertAlmostEqual(out.max_drawdown, .15)
        self.assertEqual(out.final_equity, 860)
        self.assertEqual((out.trades[-1].timestamp,out.trades[-1].reason), (T+2*H,"drawdown"))
        self.assertEqual(out.open_direction,0)

    def test_reject_bad_config_signals_and_data(self):
        for mut in (dict(leverage=11), dict(leverage=False), dict(fee_bps=-1),
                    dict(allocation=2), dict(initial_cash=math.nan), dict(slippage_bps=10000),
                    dict(max_drawdown=0), dict(maintenance_margin=.50)):
            with self.subTest(mut=mut), self.assertRaises(ValueError):
                replace(BASE, **mut)
        for bad in (True,1.0,2,None):
            with self.subTest(target=bad), self.assertRaises(ValueError):
                run_futures([bar(0)], lambda h:bad)
        for candles in ([],[bar(1),bar(0)],[bar(0),bar(0)],[bar(0),bar(1),bar(3)]):
            with self.subTest(c=candles), self.assertRaises(ValueError):
                run_futures(candles, lambda h:1)
        for marks in ([bar(0)],[bar(0),bar(2)]):
            with self.subTest(m=marks), self.assertRaises(ValueError):
                run_futures([bar(0),bar(1)], lambda h:1, marks=marks)

    def test_funding_input_rejections_and_final_interval(self):
        c = [bar(i) for i in range(2)]
        f = FundingEvent(T+H, .001, 100)
        for events in ([f,f],[replace(f,timestamp=T-H)],[replace(f,timestamp=T+2*H)]):
            with self.subTest(f=events), self.assertRaises(ValueError):
                run_futures(c, lambda h:1, funding=events)
        for kw in (dict(mark_price=0),dict(rate=math.inf),dict(timestamp=T.replace(tzinfo=None))):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                replace(f,**kw)
        r=run_futures(c, lambda h:1,BASE,funding=[replace(f,timestamp=T+H*1.9)])
        self.assertAlmostEqual(r.final_equity,999)
