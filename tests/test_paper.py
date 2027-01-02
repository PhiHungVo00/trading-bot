"""Ledger, restart, market-data integrity, and safety controls; offline fixtures."""
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tradebot.backtest import run_backtest
from tradebot.models import Candle
from tradebot.paper import paper_status, run_paper, set_kill_switch
from tradebot.strategy import BuyAndHold, SMACrossover


def candle(n, open_=100.0, close=100.0):
    ts = datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(hours=n)
    return Candle(ts, open_, max(open_, close), min(open_, close), close, 10.0)


def decisions(history):
    return (1, 0, -1, 1, 0, -1, 0, 0)[len(history) - 1]


def always_buy(history):
    return 1


class PaperTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = Path(self.dir.name) / "test.sqlite"
        self.bars = [candle(i, 100 + i, 101 + i) for i in range(8)]

    def test_matches_independent_backtest_through_overlapping_restarts(self):
        report1 = run_paper(self.bars[:2], decisions, self.db)
        self.assertEqual(report1["trade_count"], 1)
        result = run_paper(self.bars[1:], decisions, self.db)
        self.assertEqual((result["processed_bars"], result["skipped_bars"]), (6, 1))
        reference = run_backtest(self.bars, decisions).to_dict()
        for key in ("initial_cash", "cash", "quantity", "final_equity", "total_return",
                    "max_drawdown", "total_fees", "closed_trades"):
            self.assertEqual(reference[key], result[key], key)
        for paper, back in zip(result["trades"], reference["trades"], strict=True):
            for key in ("side", "price", "quantity", "cash_after", "fee"):
                self.assertEqual(paper[key], back[key])
            for key in ("signal_timestamp", "timestamp"):
                self.assertEqual(datetime.fromisoformat(paper[key]), datetime.fromisoformat(back[key]))
        self.assertEqual(result["total_bars"], 8)
        self.assertEqual(result["mode"], "paper")
        json.dumps(result, allow_nan=False)

    def test_replay_unchanged_is_noop_and_sides_never_pyramid(self):
        run_paper(self.bars, always_buy, self.db, fee_bps=0, slippage_bps=0)
        replay = run_paper(self.bars, always_buy, self.db, fee_bps=0, slippage_bps=0)
        self.assertEqual((replay["processed_bars"], replay["skipped_bars"]), (0, len(self.bars)))
        self.assertEqual(replay["trade_count"], 1)
        self.assertEqual(replay["trades"][0]["price"], self.bars[1].open)
        self.assertEqual(replay["cash"], 7500.0)

    def test_halt_is_durable_and_discards_queued_entry_even_if_resumed_immediately(self):
        run_paper(self.bars[:1], always_buy, self.db)
        self.assertTrue(set_kill_switch(self.db)["halted"])
        self.assertTrue(paper_status(self.db)["kill_switch"])
        self.assertFalse(set_kill_switch(self.db, False)["halted"])
        result = run_paper(self.bars[1:2], always_buy, self.db)
        self.assertEqual(result["trade_count"], 0)
        self.assertEqual(run_paper(self.bars[2:], always_buy, self.db)["trade_count"], 1)

    def test_halt_still_allows_strategy_exits_not_new_entries(self):
        run_paper(self.bars[:2], decisions, self.db)
        set_kill_switch(self.db)
        after = run_paper(self.bars[2:], decisions, self.db)
        self.assertEqual([t["side"] for t in after["trades"]], ["buy", "sell"])
        self.assertEqual(after["quantity"], 0)

    def test_drawdown_latches_and_exit_fills_next_open_not_trigger_close(self):
        market = [candle(0), candle(1, 100, 90), candle(2, 70, 80), candle(3, 80, 81)]
        cfg = dict(max_drawdown=0.05, allocation=1.0, fee_bps=0.0, slippage_bps=0.0)
        triggered = run_paper(market[:2], always_buy, self.db, **cfg)
        self.assertTrue(triggered["risk_halted"])
        self.assertGreater(triggered["quantity"], 0)
        self.assertTrue(set_kill_switch(self.db, False)["halted"])
        final = run_paper(market[2:], always_buy, self.db, **cfg)
        self.assertEqual([t["price"] for t in final["trades"]], [100, 70])
        self.assertEqual(final["cash"], 7000)
        self.assertEqual(final["max_drawdown_pct"], 30.0)
        self.assertEqual(final["quantity"], 0.0)

    def test_old_different_conflicting_and_new_out_of_order_rejected(self):
        run_paper([self.bars[0], self.bars[2]], always_buy, self.db)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            run_paper([candle(0, 1, 2)], always_buy, self.db)
        with self.assertRaisesRegex(ValueError, "stale"):
            run_paper([self.bars[1]], always_buy, self.db)
        with self.assertRaisesRegex(ValueError, "chronological"):
            run_paper([self.bars[2], self.bars[0]], always_buy, self.db)
        self.assertEqual(paper_status(self.db)["total_bars"], 2)

    def test_watch_cadence_gap_skips_no_time_and_can_be_recovered(self):
        cfg = dict(interval_seconds=3600)
        run_paper(self.bars[:1], always_buy, self.db, **cfg)
        with self.assertRaisesRegex(ValueError, "missing"):
            run_paper(self.bars[2:3], always_buy, self.db, **cfg)
        status = paper_status(self.db)
        self.assertEqual((status["total_bars"], status["trade_count"]), (1, 0))
        fixed = run_paper(self.bars, always_buy, self.db, **cfg)
        self.assertEqual(fixed["trades"][0]["price"], self.bars[1].open * (1.0005))

    def test_signal_exception_rolls_back_both_bar_and_tentative_fill(self):
        def broken(history):
            if len(history) == 2:
                raise RuntimeError("example: interrupted before commit")
            return 1
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            run_paper(self.bars[:2], broken, self.db, strategy_id="restart-fixture")
        snapshot = paper_status(self.db)
        self.assertEqual((snapshot["trade_count"], snapshot["total_bars"]), (0, 1))
        recovered = run_paper(self.bars, always_buy, self.db, strategy_id="restart-fixture")
        self.assertEqual((recovered["trade_count"], recovered["total_bars"]), (1, 8))
        self.assertEqual(recovered["skipped_bars"], 1)

    def test_concurrent_replays_are_exactly_once(self):
        with ThreadPoolExecutor(2) as pool:
            tasks = [pool.submit(run_paper, self.bars, decisions, self.db) for _ in range(2)]
            results = [task.result(timeout=15) for task in tasks]
        self.assertEqual(sum(r["processed_bars"] for r in results), 8)
        final = paper_status(self.db)
        self.assertEqual(final["total_bars"], 8)
        self.assertEqual(final["trade_count"], 4)

    def test_ledger_not_reused_for_other_symbol_params_or_risk_policy(self):
        run_paper(self.bars, SMACrossover(2, 3), self.db, symbol="AAA")
        for strategy, kw in ((SMACrossover(2, 4), {"symbol": "AAA"}),
                             (SMACrossover(2, 3), {"symbol": "BBB"}),
                             (SMACrossover(2, 3), {"symbol": "AAA", "allocation": 1})):
            with self.subTest(kw=kw), self.assertRaisesRegex(ValueError, "different"):
                run_paper(self.bars, strategy, self.db, **kw)

    def test_unknown_and_foreign_databases_not_created_or_modified(self):
        with self.assertRaises(sqlite3.OperationalError):
            paper_status(self.db)
        self.assertFalse(self.db.exists())
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("CREATE TABLE unrelated(i INTEGER)")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            run_paper(self.bars, BuyAndHold(), self.db)
        with self.assertRaisesRegex(ValueError, "supported"):
            set_kill_switch(self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master").fetchall(), [("unrelated",)])

    def test_validation_no_unsafe_numbers(self):
        for opts in ({"max_drawdown": 0}, {"max_drawdown": True}, {"max_drawdown": 1.1},
                     {"max_drawdown": float("nan")}, {"allocation": -1}, {"fee_bps": -10},
                     {"interval_seconds": 0}, {"interval_seconds": True}, {"initial_cash": float("inf")}):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                run_paper(self.bars, always_buy, self.db, **opts)
        self.assertFalse(self.db.exists())

    def test_inferred_cadence_persists_for_subsequent_batches(self):
        run_paper(self.bars[:2], always_buy, self.db)
        self.assertEqual(paper_status(self.db)["interval_seconds"], 3600)
        with self.assertRaisesRegex(ValueError, "missing"):
            run_paper(self.bars[3:5], always_buy, self.db)
        self.assertEqual(paper_status(self.db)["total_bars"], 2)

    def test_forward_initial_poll_is_only_history_even_if_strategy_always_buys(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        cutoff = self.bars[4].timestamp + timedelta(minutes=15)
        seeded = run_paper(self.bars[:4], BuyAndHold(), self.db, as_of=cutoff, **cfg)
        self.assertEqual(seeded["warmup_bars"], 4)
        self.assertEqual(seeded["total_bars"], 4)
        self.assertEqual(seeded["trade_count"], 0)
        self.assertEqual(seeded["final_equity"], seeded["initial_cash"])
        self.assertEqual(datetime.fromisoformat(seeded["activation_time"]), cutoff)
        # The first fresh close belongs to a bar whose open was before activation.
        # It can seed a signal, never book that already-past open.
        observation = run_paper(self.bars[1:5], BuyAndHold(), self.db,
                                as_of=self.bars[5].timestamp, **cfg)
        self.assertEqual((observation["processed_bars"], observation["trade_count"]), (1, 0))
        active = run_paper(self.bars[3:6], BuyAndHold(), self.db,
                           as_of=self.bars[6].timestamp, **cfg)
        self.assertEqual(active["trade_count"], 1)
        self.assertEqual(datetime.fromisoformat(active["trades"][0]["timestamp"]), self.bars[5].timestamp)
        self.assertGreater(datetime.fromisoformat(active["trades"][0]["timestamp"]), cutoff)
        # Repeating both historical and newly closed bars does not move the cutoff or duplicate fills.
        repeat = run_paper(self.bars[:6], BuyAndHold(), self.db, as_of=self.bars[7].timestamp, **cfg)
        self.assertEqual((repeat["processed_bars"], repeat["skipped_bars"], repeat["trade_count"]), (0, 6, 1))
        self.assertEqual(repeat["activation_time"], seeded["activation_time"])

    def test_forward_exact_boundary_full_history_and_no_future_or_warmup_historical_fills(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        seen = []
        def inspect(history):
            seen.append(tuple(x.timestamp for x in history))
            return 1
        result = run_paper(self.bars[:4], inspect, self.db, as_of=self.bars[4].timestamp, **cfg)
        self.assertEqual(result["trade_count"], 0)
        self.assertEqual(seen, [tuple(x.timestamp for x in self.bars[:4])])
        result = run_paper(self.bars[4:5], inspect, self.db, as_of=self.bars[5].timestamp, **cfg)
        self.assertEqual(datetime.fromisoformat(result["trades"][0]["timestamp"]), self.bars[4].timestamp)
        with self.assertRaisesRegex(ValueError, "completed"):
            run_paper(self.bars[5:7], inspect, self.db, as_of=self.bars[6].timestamp, **cfg)
        self.assertEqual(paper_status(self.db)["total_bars"], 5)

    def test_forward_longer_window_does_not_rewrite_preseed_history(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        run_paper(self.bars[2:5], always_buy, self.db, as_of=self.bars[5].timestamp, **cfg)
        result = run_paper(self.bars[:6], always_buy, self.db, as_of=self.bars[6].timestamp, **cfg)
        self.assertEqual((result["total_bars"], result["warmup_bars"], result["processed_bars"]), (4, 3, 1))
        self.assertEqual(result["trades"][0]["price"], self.bars[5].open * 1.0005)

    def test_partial_warmup_failure_does_not_persist_any_observations(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        with self.assertRaisesRegex(ValueError, "missing"):
            run_paper([self.bars[0], self.bars[3]], always_buy, self.db,
                      as_of=self.bars[4].timestamp, **cfg)
        empty = paper_status(self.db)
        self.assertEqual(empty["total_bars"], 0)
        self.assertIsNone(empty["activation_time"])
        recovered = run_paper(self.bars[:4], always_buy, self.db, as_of=self.bars[4].timestamp, **cfg)
        self.assertEqual(recovered["warmup_bars"], 4)

    def test_forward_late_batch_cannot_fill_before_receipt_but_queues_future_open(self):
        cfg = dict(interval_seconds=3600, warmup=True, fee_bps=0, slippage_bps=0)
        late = timedelta(minutes=30)
        run_paper(self.bars[:2], BuyAndHold(), self.db,
                  as_of=self.bars[2].timestamp + late, **cfg)
        caught_up = run_paper(self.bars[2:5], BuyAndHold(), self.db,
                              as_of=self.bars[5].timestamp + late, **cfg)
        self.assertEqual(caught_up["trade_count"], 0)
        next_poll = run_paper(self.bars[5:6], BuyAndHold(), self.db,
                              as_of=self.bars[6].timestamp + late, **cfg)
        self.assertEqual(next_poll["trade_count"], 0)
        active = run_paper(self.bars[6:7], BuyAndHold(), self.db,
                           as_of=self.bars[7].timestamp + late, **cfg)
        self.assertEqual(active["trade_count"], 1)
        trade = active["trades"][0]
        self.assertEqual(datetime.fromisoformat(trade["signal_timestamp"]), self.bars[4].timestamp)
        self.assertEqual(datetime.fromisoformat(trade["timestamp"]), self.bars[6].timestamp)
        self.assertEqual(trade["price"], self.bars[6].open)
        self.assertEqual(datetime.fromisoformat(trade["signal_received_at"]), self.bars[5].timestamp + late)
        self.assertEqual(active["forward_receipt_model"], "scheduled_open")
        duplicate = run_paper(self.bars[2:7], BuyAndHold(), self.db,
                              as_of=self.bars[7].timestamp + late, **cfg)
        self.assertEqual(duplicate["trades"], active["trades"])
        self.assertEqual(duplicate["processed_bars"], 0)

    def test_forward_catchup_executes_only_earlier_scheduled_intent_and_then_later_exit(self):
        cfg = dict(interval_seconds=3600, warmup=True, fee_bps=0, slippage_bps=0)
        def signal(history):
            return 1 if len(history) == 2 else (-1 if len(history) in (3, 5) else 0)
        run_paper(self.bars[:2], signal, self.db, as_of=self.bars[2].timestamp, **cfg)
        late = timedelta(minutes=30)
        observed = run_paper(self.bars[2:5], signal, self.db,
                             as_of=self.bars[5].timestamp + late, **cfg)
        self.assertEqual([(t["side"], t["price"]) for t in observed["trades"]],
                         [("buy", self.bars[2].open)])
        final = run_paper(self.bars[5:7], signal, self.db,
                          as_of=self.bars[7].timestamp + late, **cfg)
        self.assertEqual([(t["side"], t["price"]) for t in final["trades"]],
                         [("buy", self.bars[2].open), ("sell", self.bars[6].open)])

    def test_forward_risk_exit_cannot_use_open_before_observed_drawdown(self):
        market = [candle(0), candle(1, 100, 80), candle(2, 70, 60),
                  candle(3, 50, 40), candle(4, 35, 30)]
        cfg = dict(interval_seconds=3600, warmup=True, allocation=1.0,
                   max_drawdown=0.05, fee_bps=0, slippage_bps=0)
        run_paper(market[:1], always_buy, self.db, as_of=market[1].timestamp, **cfg)
        observed = run_paper(market[1:3], always_buy, self.db,
                             as_of=market[3].timestamp + timedelta(minutes=30), **cfg)
        self.assertTrue(observed["risk_halted"])
        self.assertEqual([t["side"] for t in observed["trades"]], ["buy"])
        final = run_paper(market[3:], always_buy, self.db,
                          as_of=market[4].timestamp + timedelta(hours=1), **cfg)
        self.assertEqual([(t["side"], t["price"]) for t in final["trades"]],
                         [("buy", 100), ("sell", 35)])
        self.assertEqual(final["quantity"], 0)

    def test_forward_duplicate_receipt_clock_and_older_poll_rejected(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        run_paper(self.bars[:2], always_buy, self.db, as_of=self.bars[2].timestamp, **cfg)
        run_paper(self.bars[:2], always_buy, self.db, as_of=self.bars[4].timestamp, **cfg)
        before = paper_status(self.db)
        with self.assertRaisesRegex(ValueError, "receipt"):
            run_paper(self.bars[2:3], always_buy, self.db,
                      as_of=self.bars[3].timestamp, **cfg)
        self.assertEqual(paper_status(self.db), before)

    def test_legacy_forward_ledger_preserved_but_missing_receipts_cannot_advance(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        run_paper(self.bars[:2], always_buy, self.db, as_of=self.bars[2].timestamp, **cfg)
        # Downgrade only this synthetic ledger to the pre-receipt schema.
        with closing(sqlite3.connect(self.db)) as conn, conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 2:
                conn.execute("DROP TABLE paper_forward_receipts")
                conn.execute("ALTER TABLE paper_account DROP COLUMN last_receipt")
                conn.execute("ALTER TABLE paper_account DROP COLUMN manual_intervention_at")
                conn.execute("PRAGMA user_version=1")
        before = paper_status(self.db)
        self.assertEqual(before["forward_receipt_model"], "legacy_unverified")
        with self.assertRaisesRegex(ValueError, "receipt"):
            run_paper(self.bars[2:3], always_buy, self.db,
                      as_of=self.bars[3].timestamp, **cfg)
        self.assertEqual(paper_status(self.db), before)
        self.assertTrue(set_kill_switch(self.db)["halted"])

    def test_forward_missing_receipt_row_cannot_silently_advance(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        run_paper(self.bars[:2], always_buy, self.db, as_of=self.bars[2].timestamp, **cfg)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='paper_forward_receipts'").fetchone()
            if exists:
                conn.execute("DELETE FROM paper_forward_receipts WHERE ts=(SELECT MAX(ts) FROM paper_bars)")
        before = paper_status(self.db)
        self.assertEqual(before["forward_receipt_model"], "receipt_incomplete")
        with self.assertRaisesRegex(ValueError, "receipt"):
            run_paper(self.bars[2:3], always_buy, self.db,
                      as_of=self.bars[3].timestamp, **cfg)
        self.assertEqual(paper_status(self.db), before)

    def test_forward_manual_halt_cancels_delayed_entry_without_rearming_on_overlap(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        late = timedelta(minutes=10)
        run_paper(self.bars[:2], BuyAndHold(), self.db,
                  as_of=self.bars[2].timestamp + late, **cfg)
        run_paper(self.bars[2:3], BuyAndHold(), self.db,
                  as_of=self.bars[3].timestamp + late, **cfg)
        self.assertTrue(set_kill_switch(self.db)["halted"])
        self.assertFalse(set_kill_switch(self.db, False)["halted"])
        result = run_paper(self.bars[2:6], BuyAndHold(), self.db,
                           as_of=self.bars[6].timestamp + late, **cfg)
        self.assertEqual(result["trade_count"], 0)

    def test_forward_neutral_receipt_does_not_erase_earlier_nonzero_event_due_same_open(self):
        cfg = dict(interval_seconds=3600, warmup=True, fee_bps=0, slippage_bps=0)
        signal = lambda history: 1 if len(history) == 2 else 0
        run_paper(self.bars[:1], signal, self.db, as_of=self.bars[1].timestamp, **cfg)
        run_paper(self.bars[1:2], signal, self.db,
                  as_of=self.bars[3].timestamp + timedelta(minutes=10), **cfg)
        run_paper(self.bars[2:3], signal, self.db,
                  as_of=self.bars[3].timestamp + timedelta(minutes=20), **cfg)
        final = run_paper(self.bars[3:5], signal, self.db, as_of=self.bars[5].timestamp, **cfg)
        self.assertEqual(final["trade_count"], 1)
        self.assertEqual(datetime.fromisoformat(final["trades"][0]["signal_timestamp"]),
                         self.bars[1].timestamp)
        self.assertEqual(datetime.fromisoformat(final["trades"][0]["timestamp"]),
                         self.bars[4].timestamp)

    def test_forward_manual_intervention_before_or_after_unobserved_due_open_disqualifies(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        late = timedelta(minutes=10)
        for control_time in (self.bars[4].timestamp - late, self.bars[4].timestamp + late):
            with self.subTest(control_time=control_time):
                db = Path(self.dir.name) / f"{control_time.hour}-{control_time.minute}.sqlite"
                run_paper(self.bars[:2], BuyAndHold(), db, as_of=self.bars[2].timestamp + late, **cfg)
                run_paper(self.bars[2:3], BuyAndHold(), db, as_of=self.bars[3].timestamp + late, **cfg)
                with patch("tradebot.paper.datetime", wraps=datetime) as clock:
                    clock.now.return_value = control_time
                    set_kill_switch(db)
                    clock.now.return_value = control_time + timedelta(minutes=1)
                    set_kill_switch(db, False)
                # Conservatively cancel any not-yet-recorded entry, even if
                # its hypothetical open elapsed during stale/unavailable data.
                final = run_paper(self.bars[3:5], BuyAndHold(), db,
                                  as_of=self.bars[5].timestamp + late, **cfg)
                self.assertEqual(final["trade_count"], 0)
                self.assertEqual(final["forward_evidence_status"], "manual_intervention_unqualified")
                self.assertEqual(datetime.fromisoformat(final["manual_intervention_at"]), control_time)
                self.assertEqual(final["total_bars"], 5)

    def test_forward_manual_intervention_does_not_erase_already_recorded_trade(self):
        cfg = dict(interval_seconds=3600, warmup=True)
        run_paper(self.bars[:2], BuyAndHold(), self.db, as_of=self.bars[2].timestamp, **cfg)
        booked = run_paper(self.bars[2:3], BuyAndHold(), self.db,
                           as_of=self.bars[3].timestamp, **cfg)
        self.assertEqual(booked["trade_count"], 1)
        with patch("tradebot.paper.datetime", wraps=datetime) as clock:
            clock.now.return_value = self.bars[3].timestamp + timedelta(minutes=10)
            set_kill_switch(self.db)
            set_kill_switch(self.db, False)
        final = run_paper(self.bars[3:4], BuyAndHold(), self.db,
                          as_of=self.bars[4].timestamp, **cfg)
        self.assertEqual(final["trades"], booked["trades"])
        self.assertEqual(final["forward_evidence_status"], "manual_intervention_unqualified")

    def test_forward_forced_risk_exit_does_not_call_failed_strategy_after_risk_halt(self):
        market = [candle(0), candle(1, 100, 80), candle(2, 70, 60)]
        cfg = dict(interval_seconds=3600, warmup=True, allocation=1.0,
                   max_drawdown=0.05, fee_bps=0, slippage_bps=0)
        def signal(history):
            if len(history) > 1:
                raise RuntimeError("strategy cannot evaluate")
            return 1
        run_paper(market[:1], signal, self.db, as_of=market[1].timestamp, **cfg)
        observed = run_paper(market[1:2], signal, self.db, as_of=market[2].timestamp, **cfg)
        self.assertTrue(observed["risk_halted"])
        final = run_paper(market[2:], signal, self.db,
                          as_of=market[2].timestamp + timedelta(hours=1), **cfg)
        self.assertEqual([(t["side"], t["price"]) for t in final["trades"]],
                         [("buy", 100), ("sell", 70)])

    def test_extreme_percentage_is_rejected_before_fill_or_bar_persists(self):
        config = dict(initial_cash=1.0, fee_bps=0.0, slippage_bps=0.0, allocation=1.0)
        bars = [candle(0, 1, 1), candle(1, 1, 1e308)]
        with self.assertRaisesRegex(ValueError, "percent return"):
            run_paper(bars, always_buy, self.db, **config)
        state = paper_status(self.db)
        self.assertEqual((state["total_bars"], state["trade_count"]), (1, 0))
        json.dumps(state, allow_nan=False)
