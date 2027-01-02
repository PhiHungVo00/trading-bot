"""Offline only. The public adapter, book parser and durable journal are the real classes."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tradebot import forward_l1 as journal
from tradebot import toobit_forward as bridge
from tradebot import toobit_public as provider


class Clock:
    def __init__(self): self.wall = 1_800_000_000_000; self.mono = 0.0
    def now(self): return self.wall
    def monotonic(self): return self.mono
    def wait(self, delay):
        if delay < 0: raise AssertionError("negative delay")
        self.wall += round(delay * 1000); self.mono += delay


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "local.sqlite"
        self.c = Clock()
        self.socket = self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("no network")))
        self.addCleanup(self.socket.assert_not_called)
        self.requests = []

    def fake_wire(self, public, route):
        self.assertTrue(public._enabled)
        self.assertEqual(route, provider._DEPTH)
        self.requests.append(self.c.now())
        return {"t": self.c.now()-41, "b": [["100.011","11"]], "a":[["101.055","99"]]}, self.c.now()

    def run_case(self, **kw):
        return bridge.record(self.db, clock=self.c.now, monotonic=self.c.monotonic,
                             sleep=self.c.wait, **kw)

    def history(self):
        return journal.session(self.db, "history", clock=self.c.now)

    def test_real_parser_book_and_journal_preserve_times_and_unit(self):
        with patch.object(provider.PublicFeed, "_get", lambda public, route: self.fake_wire(public, route)):
            result = self.run_case(public=True, slots=3, cadence=5)
        self.assertEqual(len(self.requests), 3)
        self.assertTrue(all(b-a >= 5000 for a,b in zip(self.requests, self.requests[1:])))
        self.assertEqual([r["action"] for r in self.history()], ["observe-only"]*3)
        times = [(r["book"]["event_ms"],r["book"]["received_ms"]) for r in self.history()]
        self.assertEqual(times,[(ts-41,ts) for ts in self.requests])
        state = journal.session(self.db, "status", clock=self.c.now)
        self.assertEqual({key:state["receipt"]["plan"][key] for key in bridge.IDENTITY}, bridge.IDENTITY)
        self.assertEqual((result["phase"], result["observed_slots"], result["missing_slots"]),("finished",3,0))
        self.assertEqual((result["win_rate"], result["paper_roundtrips"], result["venue_orders"]), (None,0,0))
        self.assertNotIn("100.011",json.dumps(result))
        self.assertNotIn("101.055",json.dumps(result))

    def test_no_opt_in_bad_bounds_existing_journal_do_not_request(self):
        with patch.object(provider.PublicFeed, "_get", side_effect=AssertionError("must not be called")):
            for opts in ({}, {"public":True,"slots":100},{"public":True,"cadence":1},{"public":True,"slots":60,"cadence":60}):
                with self.subTest(opts=opts), self.assertRaises(ValueError): self.run_case(**opts)
                self.assertFalse(self.db.exists())
            self.db.write_text("preserve me")
            with self.assertRaises(FileExistsError): self.run_case(public=True)
            self.assertEqual(self.db.read_text(),"preserve me")

    def test_halt_at_first_unavailable_without_fill_or_retry(self):
        with patch.object(provider.PublicFeed, "_get", side_effect=provider.Unavailable("provider HTTP 429")) as get:
            result = self.run_case(public=True)
        self.assertEqual(get.call_count,1)
        self.assertEqual(result["stop_reason"],"provider-unavailable")
        self.assertEqual([x["action"] for x in self.history()], ["unavailable"])
        self.assertEqual((result["observed_slots"],result["missing_slots"],result["win_rate"]), (0,1,None))

    def test_untrusted_book_provenance_cannot_personalize_experiment(self):
        raw,_ = self.fake_wire(provider.PublicFeed(enabled=True),provider._DEPTH)
        # Make a #88 Book, but with non-provider provenance.
        raw["t"] = self.c.now()
        bad = provider._book(raw,self.c.now(),"synthetic-test")
        with patch.object(provider.PublicFeed, "depth", return_value=bad):
            result=self.run_case(public=True)
        self.assertEqual((result["stop_reason"],result["observed_slots"]),("unrecognized-source",0))
        self.assertNotIn("book",self.history()[0])

    def test_delayed_response_is_not_relabelled_for_a_new_slot(self):
        def slow(public, route):
            self.c.wait(7)
            return self.fake_wire(public, route)
        with patch.object(provider.PublicFeed, "_get", slow):
            result = self.run_case(public=True,cadence=5,slots=3)
        self.assertEqual(result["observed_slots"],0)
        self.assertLessEqual(len(self.requests),2)
        self.assertEqual([r["action"] for r in self.history()],["unavailable"]*3)

    def test_keyboard_interrupt_seals_and_does_not_synthesize_remaining_slots(self):
        with patch.object(provider.PublicFeed,"_get",side_effect=KeyboardInterrupt):
            result=self.run_case(public=True)
        self.assertEqual((result["phase"],result["stop_reason"],result["observed_slots"]),("stopped-early","operator-stop",0))
        self.assertEqual(self.history(),[])

    def test_cli_requires_explicit_consent_before_file_or_io(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            bridge.main([str(self.db)])
        self.assertEqual(exc.exception.code,2)
        self.assertFalse(self.db.exists())
