import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tradebot.futures import FuturesConfig
from tradebot.futures_data import FundingEvent, FuturesDataset
from tradebot.futures_paper import (
    futures_paper_status, run_futures_paper, set_futures_paper_halt,
)
from tradebot.models import Candle

T = datetime(2025, 1, 1, tzinfo=timezone.utc)
H = timedelta(hours=1)
CFG = FuturesConfig(initial_cash=1000, allocation=.5, leverage=2,
                    fee_bps=0, slippage_bps=0, max_drawdown=1)


def bar(i, price=100, low=None, high=None):
    return Candle(T + i*H, price, price if high is None else high,
                  price if low is None else low, price, 1)


def sample(first, stop, *, modified=None, mark_override=None, events=()):
    bars = tuple((modified or {}).get(i, bar(i)) for i in range(first, stop))
    marks = tuple((mark_override or {}).get(i, bar(i)) for i in range(first, stop))
    return FuturesDataset("BTCUSDT", "1h", bars, marks, tuple(events), "synthetic")


def iso(i):
    return (T+i*H).isoformat(timespec="microseconds")


class FuturesPaperTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name)/"ledger.db"

    def poll(self, data, observed, fn=lambda h: 1, config=CFG, key="target-v1"):
        return run_futures_paper(data, fn, self.db, config=config, strategy_id=key,
                                 as_of=T+observed*H)

    def test_initial_observation_and_repeated_seed_never_trades(self):
        def saw(history):
            self.assertEqual([b.timestamp for b in history], [T, T+H])
            return -1
        initial = self.poll(sample(0,2),2.25,saw)
        self.assertEqual((initial["total_bars"],initial["processed_bars"],initial["trade_count"]),
                         (2,2,0))
        self.assertEqual(initial["next_intent"]["eligible_open"], iso(3))
        self.assertEqual(initial["next_intent"]["direction"],-1)
        again = self.poll(sample(0,2),2.5,lambda _:self.fail("repeat recomputed signal"))
        self.assertEqual((again["processed_bars"],again["skipped_bars"],again["trade_count"]),
                         (0,2,0))
        self.assertEqual(again["next_intent"],initial["next_intent"])
        self.assertEqual(again["activation_time"],initial["activation_time"])
        json.dumps(futures_paper_status(self.db), allow_nan=False)

    def test_exact_grid_observation_never_uses_same_open(self):
        status = self.poll(sample(0,2),2)
        self.assertEqual(status["next_intent"]["eligible_open"],iso(3))
        status=self.poll(sample(1,3),3)
        self.assertEqual(status["trade_count"],0)
        status=self.poll(sample(2,4),4)
        self.assertEqual(status["trades"][0]["timestamp"],(T+3*H).isoformat())

    def test_intent_already_eligible_not_replaced_before_bar_closes(self):
        self.poll(sample(0,2),2.25,lambda _:1)
        status=self.poll(sample(1,3),3.25,lambda _:-1)
        self.assertEqual([i["eligible_open"] for i in status["pending_intents"]],[iso(3),iso(4)])
        self.assertEqual([i["direction"] for i in status["pending_intents"]],[1,-1])
        self.assertEqual(status["trade_count"],0)
        # Restart: callbacks are intentionally different fixture values. The
        # first approved target was persisted and remains the one to execute.
        status=self.poll(sample(2,4),4.25,lambda _:0)
        self.assertEqual([t["direction"] for t in status["trades"]],[1])
        status=self.poll(sample(3,5),5.25,lambda _:0)
        self.assertEqual([t["direction"] for t in status["trades"]],[1,1,-1])
        self.assertEqual(status["closed_trades"],1)
        status=self.poll(sample(4,6),6.25,lambda _:0)
        self.assertEqual(status["open_direction"],0)

    def test_catchup_only_replays_preexisting_intents_not_unobserved_history(self):
        self.poll(sample(0,2),2.25)
        calls=[]
        def next_target(h):
            calls.append(len(h))
            return -1
        state = self.poll(sample(1,8),8.1,next_target)
        self.assertEqual(calls,[8])
        self.assertEqual(state["trade_count"],1)
        self.assertEqual(state["trades"][0]["timestamp"],(T+3*H).isoformat())
        self.assertEqual(state["open_direction"],1)
        self.assertEqual(state["next_intent"]["eligible_open"],iso(9))
        state=self.poll(sample(7,10),10.1,lambda _:0)
        self.assertEqual([t["timestamp"] for t in state["trades"]],
                         [(T+3*H).isoformat(),(T+9*H).isoformat(),(T+9*H).isoformat()])

    def test_stale_seed_does_not_issue_a_new_trade(self):
        initial=self.poll(sample(0,2),10.5,lambda _:self.fail("stale target"))
        self.assertIsNone(initial["next_intent"])
        catchup=self.poll(sample(1,10),10.6)
        self.assertEqual(catchup["trade_count"],0)
        self.assertEqual(catchup["next_intent"]["eligible_open"],iso(11))

    def test_funding_in_overlaps_not_charged_twice(self):
        self.poll(sample(0,2),2.25)
        event=FundingEvent(T+3*H+timedelta(milliseconds=1),.001,100)
        s=self.poll(sample(1,4,events=[event]),4.25)
        self.assertEqual(s["funding_events"],1)
        self.assertAlmostEqual(s["funding_net"],-1)
        again=self.poll(sample(2,4,events=[event]),4.75)
        self.assertEqual(again["funding_events"],1)
        self.assertEqual(again["funding_net"],s["funding_net"])
        # New bars do not charge old funding again.
        newer=self.poll(sample(3,5,events=[event]),5.25)
        self.assertEqual(newer["funding_net"],s["funding_net"])

    def test_funding_change_or_missing_event_rejected_atomically(self):
        event=FundingEvent(T+H+timedelta(milliseconds=1),.001,100)
        self.poll(sample(0,2,events=[event]),2.25)
        old=futures_paper_status(self.db)
        for events in ([],[FundingEvent(event.timestamp,.002,100)]):
            with self.subTest(events=events),self.assertRaisesRegex(ValueError,"funding"):
                self.poll(sample(1,5,events=events),5.25)
            self.assertEqual(old,futures_paper_status(self.db))

    def test_gap_or_changed_mark_or_trade_rejected_atomically(self):
        self.poll(sample(0,2),2.25)
        old=futures_paper_status(self.db)
        for data in (sample(3,5),sample(1,5,modified={1:bar(1,101)}),
                     sample(1,5,mark_override={1:bar(1,101)})):
            with self.subTest(data=data),self.assertRaises(ValueError):
                self.poll(data,5.25)
            self.assertEqual(old,futures_paper_status(self.db))
        state=self.poll(sample(1,5),5.25)
        self.assertEqual(state["processed_bars"],3)

    def test_manual_halt_cancels_unreached_intent_then_resume_needs_new_signal(self):
        self.poll(sample(0,2),2.25)
        stopped=set_futures_paper_halt(self.db,True,as_of=T+2.5*H)
        self.assertTrue(stopped["manual_halted"])
        self.assertEqual(stopped["next_intent"]["direction"],0)
        state=self.poll(sample(1,4),4.25,lambda _:self.fail("signal while halted"))
        self.assertEqual((state["trade_count"],state["open_direction"]),(0,0))
        resumed=set_futures_paper_halt(self.db,False,as_of=T+4.5*H)
        self.assertFalse(resumed["manual_halted"])
        self.assertIsNone(resumed["next_intent"])
        state=self.poll(sample(3,5),5.25)
        self.assertEqual(state["next_intent"]["eligible_open"],iso(6))

    def test_manual_halt_can_flatten_future_not_rewrite_already_effective_open(self):
        self.poll(sample(0,2),2.25)
        stopped=set_futures_paper_halt(self.db,True,as_of=T+3.25*H)
        self.assertEqual([(i["eligible_open"],i["direction"]) for i in stopped["pending_intents"]],
                         [(iso(3),1),(iso(4),0)])
        event=FundingEvent(T+3*H+timedelta(milliseconds=1),.001,100)
        state=self.poll(sample(1,5,events=[event]),5.25,lambda _:self.fail("signal while halted"))
        self.assertEqual((state["trade_count"],state["open_direction"],state["funding_events"]),(2,0,1))
        self.assertAlmostEqual(state["funding_net"],-1)

    def test_liquidation_latches_persistently_and_no_resume_override(self):
        self.poll(sample(0,2),2.25)
        state=self.poll(sample(1,4,mark_override={3:bar(3,low=45)}),4.25)
        self.assertEqual(state["liquidations"],1)
        self.assertTrue(state["risk_halted"])
        self.assertEqual(state["final_equity"],500)
        self.assertIsNone(state["next_intent"])
        switched=set_futures_paper_halt(self.db,False,as_of=T+4.5*H)
        self.assertTrue(switched["halted"])
        again=self.poll(sample(3,5,mark_override={3:bar(3,low=45)}),5.25,
                        lambda _:self.fail("signal after liquidation"))
        self.assertEqual(again["trade_count"],2)

    def test_invalid_cutoff_config_and_unrelated_db_refused(self):
        with self.assertRaises(ValueError):
            self.poll(sample(0,2),1.5)
        self.assertFalse(self.db.exists())
        with self.assertRaises(FileNotFoundError):
            self.db.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            futures_paper_status(self.db)
        self.assertFalse(self.db.exists())
        self.poll(sample(0,2),2.25)
        for kwargs in ({"observed":2.1},{"observed":2.5,"key":"changed"},
                       {"observed":2.5,"config":FuturesConfig()}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                self.poll(sample(0,2),**kwargs)
        unrelated=Path(self.temp.name)/"other.db"
        with closing(sqlite3.connect(unrelated)) as conn, conn:
            conn.execute("CREATE TABLE keep(secret TEXT)")
        with self.assertRaisesRegex(ValueError,"unrelated"):
            run_futures_paper(sample(0,2),lambda _:1,unrelated,config=CFG,
                              strategy_id="v1",as_of=T+3*H)
        with closing(sqlite3.connect(unrelated)) as conn, conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),
                             [("keep",)])

    def test_concurrent_repeated_update_commits_exactly_once(self):
        self.poll(sample(0,2),2.25)
        data=sample(1,4)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.poll(data,4.25),range(2)))
        self.assertEqual(sorted(r["processed_bars"] for r in results),[0,2])
        end=futures_paper_status(self.db)
        self.assertEqual(end["trade_count"],1)
        self.assertEqual(end["total_bars"],4)
        self.assertEqual(end["intent_count"],2)

    def test_invalid_signal_rolls_back_entire_batch(self):
        self.poll(sample(0,2),2.25)
        old=futures_paper_status(self.db)
        with self.assertRaises(ValueError):
            self.poll(sample(1,5),5.25,lambda _:True)
        self.assertEqual(old,futures_paper_status(self.db))
        self.assertEqual(self.poll(sample(1,5),5.25)["processed_bars"],3)

    def test_observed_lag_research_matches_regular_persisted_watch(self):
        from dataclasses import replace
        from tradebot.futures import run_futures
        config=replace(CFG,fee_bps=5,slippage_bps=10)
        prices=[100,98,100,110,109,105,100,108,107,109]
        bars=tuple(bar(i,p) for i,p in enumerate(prices))
        marks=tuple(bar(i,p+.1) for i,p in enumerate(prices))
        events=(FundingEvent(T+3*H,.001,110.1),
                FundingEvent(T+4*H+timedelta(milliseconds=1),-.002,109.1),
                FundingEvent(T+6*H,.001,100.1))
        def rule(history):
            return (-1,1,0)[len(history)%3]
        for initial in (2,4):
            for lag in (timedelta(0),timedelta(seconds=5)):
                with self.subTest(initial=initial,lag=lag):
                    db=Path(self.temp.name)/f"parity-{initial}-{lag.total_seconds()}.db"
                    last=None
                    for end in range(initial,len(bars)+1):
                        # Simulate frequent restarts; always send the immutable
                        # prefix, not any bar/funding event after observation.
                        ds=FuturesDataset("BTCUSDT","1h",bars[:end],marks[:end],
                            tuple(e for e in events if e.timestamp < T+end*H),"synthetic")
                        last=run_futures_paper(ds,rule,db,config=config,strategy_id="parity-v1",
                                              as_of=T+end*H+lag)
                        research=run_futures(ds.trades,rule,config,marks=ds.marks,funding=ds.funding,
                                             observation_lag=lag,observation_start=T+initial*H+lag)
                        report=research.to_dict()
                        for key in report:
                            if key not in ("execution_policy","observation_lag_seconds","observation_start"):
                                self.assertEqual(last[key],report[key],key)
                    self.assertGreater(last["closed_trades"],0)
                    self.assertGreater(last["funding_events"],0)

    def test_conservative_funding_reference_risk_survives_restarts(self):
        self.poll(sample(0,2),2.25)
        event=FundingEvent(T+3*H+timedelta(milliseconds=1),-.05,49)
        halted=self.poll(sample(1,4,events=[event]),4.25)
        self.assertEqual(halted["liquidations"],1)
        self.assertEqual(halted["final_equity"],500)
        self.assertEqual(halted["funding_net"],0)
        again=self.poll(sample(3,5,events=[event]),5.25,lambda _:self.fail("signal after liquidation"))
        self.assertEqual(again["trade_count"],2)
        self.assertTrue(again["risk_halted"])
