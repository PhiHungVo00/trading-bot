"""Synthetic paths with independently calculable fills and cash flows."""

from dataclasses import replace
import unittest

from tradebot.multi_market_research import (
    Basis, Borrow, DataError, Execution, Funding, Pairs, Quote, Snapshot, run,
)


EXECUTION = Execution(60, 2, 1000, 10, 10, 20, 0, 0.001)
PAIRS = Pairs(2, 3, 2, 0.25)
BASIS = Basis(180, 0.02, 0.005, 0.001)


def quotes(mid, timestamp, size=20):
    return Quote(mid - 0.5, mid + 0.5, size, size, timestamp)


def pair_rows(spreads):
    return [
        Snapshot(i * 60, quotes(100 + spread, i * 60), quotes(50, i * 60),
                 Borrow(20, 0.01), Borrow(20, 0.02))
        for i, spread in enumerate(spreads)
    ]


def basis_rows(perp_prices):
    return [
        Snapshot(i * 60, quotes(100, i * 60), quotes(price, i * 60),
                 funding=Funding(0.01, 110) if i % 3 == 0 else None)
        for i, price in enumerate(perp_prices)
    ]


class ResearchTests(unittest.TestCase):
    def test_pairs_short_spread_with_costs_and_next_snapshot_fills(self):
        rows = pair_rows([-1, 0, 1, 4, 3, -1, 0])
        result = run(rows, PAIRS, EXECUTION)

        entry, exit_fill = result.attempts
        self.assertEqual((entry.intent.signal_timestamp, entry.timestamp), (180, 240))
        self.assertEqual(entry.quantities, (-2, 4))
        self.assertEqual(entry.fill_prices, (102.5, 50.5))
        self.assertEqual((exit_fill.intent.signal_timestamp, exit_fill.timestamp), (300, 360))
        self.assertEqual(exit_fill.quantities, (2, -4))
        final = result.points[-1]
        self.assertEqual(final.quantities, (0, 0))
        self.assertAlmostEqual(final.price_pnl, 6)
        self.assertAlmostEqual(final.execution_cost, 6)
        self.assertAlmostEqual(final.fees, 1.206)
        self.assertAlmostEqual(final.borrow_cost, 4.04)
        self.assertAlmostEqual(final.spot_financing, 0.4)
        self.assertAlmostEqual(final.net_pnl, -5.646)

    def test_pairs_long_spread_short_right_and_finance_left(self):
        rows = pair_rows([-1, 0, 1, -4, -3, 1, 0])
        result = run(rows, PAIRS, EXECUTION)
        self.assertEqual(result.attempts[0].quantities, (2, -4))
        self.assertEqual(result.attempts[1].intent.reason, "spread exit")
        self.assertAlmostEqual(result.points[-1].borrow_cost, 8)
        self.assertAlmostEqual(result.points[-1].spot_financing, 0.396)

    def test_flat_and_warmup(self):
        for spreads in ([0, 0, 0, 4, 0], [-1, 0, 1, 0, 0]):
            result = run(pair_rows(spreads), PAIRS, EXECUTION)
            self.assertEqual(result.attempts, ())
            self.assertIsNone(result.pending)
            self.assertEqual(result.points[-1].net_pnl, 0)

    def test_funding_basis_costs_and_settlement_before_same_snapshot_exit(self):
        rows = basis_rows([104, 104, 104, 104, 100, 100, 100])
        no_cost = replace(EXECUTION, left_fee_bps=0, right_fee_bps=0, long_spot_interval_rate=0)
        result = run(rows, BASIS, no_cost)
        self.assertEqual([attempt.timestamp for attempt in result.attempts], [120, 300])
        self.assertEqual(result.attempts[0].intent.signal_timestamp, 60)
        self.assertEqual(result.attempts[0].quantities, (2, -2))
        self.assertEqual(result.points[2].funding_pnl, 0)
        self.assertAlmostEqual(result.points[3].funding_pnl, 2.2)
        self.assertAlmostEqual(result.points[-1].net_pnl, 6.2)

        on_exit = run(rows, BASIS, replace(no_cost, max_hold_steps=1))
        self.assertEqual(on_exit.attempts[1].timestamp, 180)
        self.assertEqual(on_exit.points[3].quantities, (0, 0))
        self.assertAlmostEqual(on_exit.points[3].funding_pnl, 2.2)

    def test_negative_funding_is_a_cost_and_changes_signal_only_later(self):
        rows = basis_rows([104] * 7)
        rows[3] = replace(rows[3], funding=Funding(-0.01, 110))
        result = run(rows, BASIS, EXECUTION)
        self.assertAlmostEqual(result.points[3].funding_pnl, -2.2)
        self.assertEqual(result.attempts[1].intent.signal_timestamp, 240)
        self.assertEqual(result.attempts[1].timestamp, 300)

    def test_opening_on_settlement_earns_only_following_events_and_offset(self):
        rows = basis_rows([100, 100, 104, 104, 104, 104, 104])
        shifted = [
            replace(row, timestamp=row.timestamp + 60,
                    left=replace(row.left, timestamp=row.timestamp + 60),
                    right=replace(row.right, timestamp=row.timestamp + 60))
            for row in rows
        ]
        result = run(shifted, replace(BASIS, funding_offset_seconds=60), EXECUTION)
        self.assertEqual(result.attempts[0].timestamp, 240)
        self.assertEqual(result.points[3].funding_pnl, 0)
        self.assertAlmostEqual(result.points[6].funding_pnl, 2.2)

    def test_appended_or_changed_future_quotes_cannot_change_earlier_results(self):
        rows = pair_rows([-1, 0, 1, 4, 3, -1, 0])
        prefix = run(rows[:5], PAIRS, EXECUTION)
        alternate = rows[:5] + pair_rows([0, 0, 0, 0, 0, 909, 800])[5:]
        for history in (rows, alternate):
            result = run(history, PAIRS, EXECUTION)
            self.assertEqual(result.points[:5], prefix.points)
            self.assertEqual(result.attempts[:1], prefix.attempts)

    def test_rejected_entry_is_atomic_and_does_not_open(self):
        rows = pair_rows([-1, 0, 1, 4, 3])
        variants = [
            (replace(rows[-1], right=quotes(50, rows[-1].timestamp, 0)), EXECUTION,
             "insufficient displayed size"),
            (replace(rows[-1], left_borrow=Borrow(0, 0)), EXECUTION,
             "insufficient spot borrow"),
            (rows[-1], replace(EXECUTION, max_entry_gross=400), "entry gross limit"),
        ]
        for last, limits, reason in variants:
            with self.subTest(reason=reason):
                result = run(rows[:-1] + [last], PAIRS, limits)
                self.assertEqual(result.attempts[0].rejection, reason)
                self.assertIsNone(result.attempts[0].fill_prices)
                self.assertEqual(result.points[-1].quantities, (0, 0))
                self.assertEqual(result.points[-1].net_pnl, 0)

    def test_exit_retries_and_open_end_is_marked(self):
        rows = basis_rows([104] * 6)
        rows[3] = replace(rows[3], right=quotes(104, 180, 0))
        rows[4] = replace(rows[4], right=quotes(104, 240, 0))
        limits = replace(EXECUTION, max_hold_steps=1, slippage_bps=100)
        prefix = run(rows[:5], BASIS, limits)
        self.assertEqual(prefix.points[-1].quantities, (2, -2))
        self.assertEqual(prefix.pending.reason, "holding limit")
        result = run(rows, BASIS, limits)
        self.assertEqual(result.points[-1].quantities, (0, 0))
        self.assertEqual([attempt.rejection for attempt in result.attempts],
                         [None, "insufficient displayed size", "insufficient displayed size", None])
        self.assertEqual(result.attempts[0].fill_prices, (100.5 * 1.01, 103.5 * 0.99))
        self.assertEqual(result.attempts[-1].fill_prices, (99.5 * 0.99, 104.5 * 1.01))
        self.assertEqual(result.attempts[-1].intent, prefix.pending)

    def test_last_snapshot_signal_has_no_fill(self):
        result = run(basis_rows([100, 100, 104]), BASIS, EXECUTION)
        self.assertEqual(result.attempts, ())
        self.assertEqual(result.pending.signal_timestamp, 120)
        self.assertEqual(result.points[-1].quantities, (0, 0))

    def test_missing_invalid_or_unsynchronized_inputs_refuse(self):
        pairs = pair_rows([-1, 0, 1, 4, 3])
        basis = basis_rows([104] * 5)
        for first, message in [
            (replace(pairs[0], timestamp=1), "timestamp"),
            (replace(pairs[0], left=None), "quote"),
            (replace(pairs[0], left=replace(pairs[0].left, timestamp=60)), "unsynchronized"),
            (replace(pairs[0], right=Quote(51, 49, 20, 20, 0)), "quote"),
            (replace(pairs[0], right=Quote(49, 51, float("nan"), 20, 0)), "depth"),
            (replace(pairs[0], right_borrow=None), "borrow"),
            (replace(pairs[0], left_borrow=Borrow(20, -0.01)), "borrow"),
            (replace(pairs[0], funding=Funding(0, 100)), "spot legs"),
        ]:
            with self.subTest(message=message):
                with self.assertRaisesRegex(DataError, message):
                    run([first] + pairs[1:], PAIRS, EXECUTION)
        with self.assertRaisesRegex(DataError, "duplicate"):
            run([pairs[0]] + pairs[:-1], PAIRS, EXECUTION)
        for rows, message in [
            ([replace(basis[0], funding=None)] + basis[1:], "missing or invalid funding"),
            ([replace(basis[0], funding=Funding(0, 0))] + basis[1:], "funding"),
            ([basis[0], replace(basis[1], funding=Funding(0, 100))] + basis[2:], "unexpected"),
            (basis[1:4], "before the last two"),
            (basis[:2], "at least"),
            (basis[:1] + basis[2:], "missing, duplicate"),
        ]:
            with self.subTest(message=message):
                with self.assertRaisesRegex(DataError, message):
                    run(rows, BASIS, EXECUTION)
        # A recorded zero rate is valid and differs from an absent settlement.
        zero_rows = [replace(basis[0], funding=Funding(0, 110))] + basis[1:]
        self.assertEqual(run(zero_rows, BASIS, EXECUTION).attempts, ())

    def test_invalid_configuration(self):
        rows = basis_rows([104] * 5)
        for limits in (
            replace(EXECUTION, units=0),
            replace(EXECUTION, interval_seconds=0),
            replace(EXECUTION, slippage_bps=10_000),
            replace(EXECUTION, left_fee_bps=-1),
        ):
            with self.assertRaisesRegex(ValueError, "execution"):
                run(rows, BASIS, limits)
        for strategy, message in (
            (replace(PAIRS, exit_z=PAIRS.entry_z), "pairs"),
            (replace(BASIS, funding_interval_seconds=61), "schedule"),
            (replace(BASIS, funding_offset_seconds=30), "schedule"),
            (replace(BASIS, min_funding=-1), "basis"),
            (None, "strategy"),
        ):
            with self.assertRaisesRegex(ValueError, message):
                run(rows, strategy, EXECUTION)


if __name__ == "__main__":
    unittest.main()
