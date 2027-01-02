from dataclasses import fields, replace
from fractions import Fraction
import json
from subprocess import check_output
import sys
import unittest

from tradebot.l1_microstructure import BookQuote, observe


OLD = BookQuote("synthetic:spot:A:grid1:session1", "snapshot", 1000, 1001, 99, 101, 4, 4)
NEW = replace(OLD, exchange_ms=1002, received_ms=1003, bid_lots=9, ask_lots=3)


def read(q=NEW, old=OLD, **kwargs):
    return observe(q, previous=old, **{"asof_ms": 1003, "max_age_ms": 10, **kwargs})


class L1Features(unittest.TestCase):
    def assert_abstains(self, row, reason):
        self.assertEqual(row.reason, reason)
        for f in fields(row):
            if f.name != "reason":
                self.assertIsNone(getattr(row, f.name))

    def test_synchronized_snapshot_is_descriptive_not_event_flow(self):
        v = read(fee_bps_per_side=2, slippage_bps_per_side=1)
        self.assertEqual(v.midpoint_ticks, 100)
        self.assertEqual(v.weighted_mid_ticks, Fraction(201, 2))
        self.assertEqual(v.queue_imbalance, Fraction(1, 2))
        self.assertEqual(v.snapshot_pressure_lots, 6)
        self.assertIsNone(v.event_ofi_lots)
        self.assertEqual(v.unchanged_quote_cost_bps, 206)
        self.assertIsNone(read().unchanged_quote_cost_bps)
        self.assertIsNone(read(fee_bps_per_side=0).unchanged_quote_cost_bps)
        self.assertIsNone(read(slippage_bps_per_side=0).unchanged_quote_cost_bps)

    def test_opening_quote_and_missing_quote(self):
        self.assertIsNone(read(old=None).snapshot_pressure_lots)
        self.assertIsNone(read(replace(NEW, kind="event", seq=0), None).event_ofi_lots)
        self.assert_abstains(read(None), "missing_quote")

    def test_price_steps_and_qty_equality_in_event_mode(self):
        old = replace(OLD, kind="event", seq=99)
        for b, a, qb, qa, expected in (
            (99, 101, 4, 4, 0), (99, 101, 9, 3, 6), (99, 101, 3, 5, -2),
            (100, 101, 9, 4, 9), (98, 101, 9, 4, -4),
            (99, 100, 4, 3, -3), (99, 102, 4, 3, 4),
            (100, 102, 9, 3, 13), (98, 100, 9, 3, -7),
        ):
            with self.subTest(b=b, a=a, qb=qb, qa=qa):
                q = replace(NEW, kind="event", seq=100, bid_ticks=b, ask_ticks=a,
                            bid_lots=qb, ask_lots=qa)
                v = read(q, old)
                self.assertIsNone(v.snapshot_pressure_lots)
                self.assertEqual(v.event_ofi_lots, expected)

    def test_sequence_and_scope_guards(self):
        old = replace(OLD, kind="event", seq=7)
        for seq in (6, 7, 9):
            self.assert_abstains(read(replace(NEW, kind="event", seq=seq), old),
                                 "event_sequence_break")
        for q in (replace(NEW, stream="different"), replace(NEW, kind="event", seq=8)):
            self.assert_abstains(read(q), "stream_changed")
        self.assert_abstains(read(replace(NEW, exchange_ms=1000)), "unordered_snapshot")
        same_ms = read(replace(old, seq=8, bid_lots=5), old)
        self.assertEqual(same_ms.event_ofi_lots, 1)

    def test_unavailable_future_and_delayed_messages(self):
        self.assert_abstains(read(asof_ms=1002), "clock_or_lookahead")
        self.assert_abstains(read(max_age_ms=1), "previous_stale")
        self.assert_abstains(read(asof_ms=1100), "stale")
        for q in (replace(NEW, exchange_ms=1004), replace(NEW, received_ms=1004)):
            self.assert_abstains(read(q), "clock_or_lookahead")
        self.assert_abstains(read(old=replace(OLD, exchange_ms=1003, received_ms=1003)),
                             "out_of_order")
        self.assert_abstains(read(replace(NEW, received_ms=1002),
                                 replace(OLD, received_ms=1003)), "out_of_order")
        self.assert_abstains(read(old=replace(OLD, received_ms=1004)),
                             "previous_clock_or_lookahead")
        v = read(asof_ms=1003)
        self.assertEqual(v, read(asof_ms=1004))  # no subsequently arrived book is consulted

    def test_invalid_inputs_abstain_without_numeric_fallback(self):
        for kwargs, reason in (
            ({"stream": " "}, "unknown_stream"), ({"kind": "guessed"}, "unknown_granularity"),
            ({"kind": "event", "seq": None}, "missing_event_sequence"),
            ({"kind": "event", "seq": True}, "missing_event_sequence"),
            ({"seq": 10}, "ambiguous_snapshot_sequence"),
            ({"exchange_ms": -2}, "invalid_clock"), ({"received_ms": 1.2}, "invalid_clock"),
            ({"bid_ticks": 101}, "locked_or_crossed"), ({"ask_ticks": 98}, "locked_or_crossed"),
            ({"ask_lots": 0}, "invalid_price_or_size"),
            ({"bid_lots": 2**63}, "invalid_price_or_size"),
            ({"bid_ticks": float("nan")}, "invalid_price_or_size"),
            ({"bid_ticks": 99.5}, "invalid_price_or_size"),
        ):
            with self.subTest(kwargs=kwargs):
                self.assert_abstains(read(replace(NEW, **kwargs)), reason)

    def test_invalid_policy_is_not_an_abstention_or_free_execution(self):
        for kw in ({"asof_ms": None}, {"max_age_ms": -1}, {"fee_bps_per_side": True},
                   {"fee_bps_per_side": -1}, {"slippage_bps_per_side": 10_001}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                read(**kw)

    def test_mirrored_books_and_spread_cost(self):
        for bid_qty, ask_qty in ((1, 1), (1000, 1), (1, 1000)):
            q = replace(NEW, bid_lots=bid_qty, ask_lots=ask_qty)
            m = replace(q, ask_lots=bid_qty, bid_lots=ask_qty)
            left = read(q, fee_bps_per_side=0, slippage_bps_per_side=0)
            right = read(m)
            self.assertEqual(left.queue_imbalance, -right.queue_imbalance)
            self.assertEqual(left.snapshot_pressure_lots, -right.snapshot_pressure_lots)
            self.assertEqual(left.weighted_mid_ticks + right.weighted_mid_ticks, 200)
            self.assertGreater(left.weighted_mid_ticks, q.bid_ticks)
            self.assertLess(left.weighted_mid_ticks, q.ask_ticks)
            self.assertEqual(left.unchanged_quote_cost_bps, 200)

    def test_standalone_receipt(self):
        out = json.loads(check_output([sys.executable, "-m", "tradebot.l1_microstructure"]))
        self.assertEqual((out["source"], out["weighted_mid_ticks"]), ("synthetic", "201/2"))
        self.assertIsNone(out["event_ofi_lots"])
        self.assertNotIn("win_rate", out)
