import json
import unittest

from tradebot.observed_paper import DAY, audit, main

DIGEST = "b" * 64


def row(i, **change):
    entry = 2 + (i if isinstance(i, int) else 100) * 3600
    return dict({"id": str(i), "state": "closed", "entry": entry, "valued": entry + 3000, "gross": 5,
                 "fee": 1, "slippage": 1, "funding": 0}, **change)


def sample(n):
    return {"schema": "toobit-local-paper-report/1", "kind": "synthetic", "source_status": "locally_reconciled",
            "receipt_sha256": "a" * 64, "ledger_sha256": DIGEST,
            "frozen": 1, "start": 2, "end": 2 + 30 * DAY, "asof": 2 + 30 * DAY,
            "slot_seconds": 60, "seen_slots": 43200, "exposed_slots": 50 * n,
            "halts": 0, "roster_count": n, "positions": [row(i) for i in range(n)]}


class Audit(unittest.TestCase):
    def test_undefined_and_trivial(self):
        r = audit(sample(0))
        self.assertEqual(r["status"], "no_closures")
        self.assertIsNone(r["nonterminal"]["nominal"]["win_rate"])
        r = audit(sample(1))
        self.assertEqual(r["status"], "insufficient_sample_or_coverage")
        self.assertEqual(r["nonterminal"]["nominal"]["iid95_lower_if_all_won"], .05)

    def test_unreviewed_hundred_wins_and_low_coverage(self):
        d = sample(100)
        r = audit(d)
        self.assertEqual(r["status"], "observed_only_pending_independent_review")
        self.assertEqual(r["kind"], "synthetic")
        self.assertFalse(r["promotion"])
        self.assertAlmostEqual(r["nonterminal"]["nominal"]["iid95_lower_if_all_won"], .97048695)
        self.assertEqual(r["ledger_net_including_marks"], [300, 100])
        for pos in d["positions"]:
            pos["valued"] = pos["entry"] + 60
        d["exposed_slots"] = 100
        self.assertEqual(audit(d)["status"], "insufficient_sample_or_coverage")

    def test_loss_and_stress_tie_and_funding_credit(self):
        d = sample(100)
        d["positions"][0] = row(0, gross=0, funding=-1)
        r = audit(d)
        self.assertEqual(r["nonterminal"]["nominal"]["wins"], 99)
        self.assertEqual(r["nonterminal"]["double_cost_same_fills"]["net"], 96)
        self.assertEqual(r["status"], "not_perfect_after_costs")
        self.assertIsNone(r["nonterminal"]["nominal"]["iid95_lower_if_all_won"])
        d["positions"][0] = row(0, gross=6, funding=1)
        r = audit(d)
        self.assertEqual(r["nonterminal"]["nominal"]["wins"], 100)
        self.assertEqual(r["nonterminal"]["double_cost_same_fills"]["ties"], 1)
        self.assertEqual(r["nonterminal"]["double_cost_same_fills"]["win_rate"], .99)
        self.assertEqual(r["status"], "not_perfect_after_costs")

    def test_open_loss_and_terminal_loss_not_hidden(self):
        d = sample(100)
        d["positions"].append(row("o", state="open", entry=d["end"] - 60, valued=d["end"], gross=-2000))
        d["roster_count"] += 1
        d["exposed_slots"] += 1
        r = audit(d)
        self.assertEqual(r["nonterminal"]["nominal"]["win_rate"], 1)
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(r["open_marked_net"], [-2002, -2004])
        self.assertEqual(r["ledger_net_including_marks"], [-1702, -1904])
        d["positions"][-1].update(state="terminal", gross=-10)
        r = audit(d)
        self.assertEqual(r["forced_terminal_net"], [-12, -14])
        self.assertEqual(r["ledger_net_including_marks"], [288, 86])
        d["positions"][-1].update(state="open", gross=None)
        r = audit(d)
        self.assertIsNone(r["ledger_net_including_marks"])
        self.assertIsNone(r["open_marked_net"])
        self.assertEqual(r["unmarked"], 1)

    def test_missing_data_or_custody(self):
        unavailable = dict(sample(0), source_status="unavailable", seen_slots=0)
        self.assertEqual(audit(unavailable)["status"], "blocked")
        self.assertIsNone(audit(unavailable)["ledger_net_including_marks"])
        d = sample(100)
        d.update(frozen=d["start"], asof=d["end"] - 1, seen_slots=43199,
                 exposed_slots=0, halts=1, roster_count=101)
        r = audit(d)
        self.assertEqual(r["status"], "blocked")
        self.assertIsNone(r["ledger_net_including_marks"])
        self.assertEqual(r["blockers"], ["not_frozen_before_start", "incomplete_or_short_window",
                                         "missing_slots", "reported_halt", "roster_count_mismatch",
                                         "no_exposure_reported_for_positions", "exposure_ledger_mismatch"])
        d = sample(0)
        d.update(end=d["start"] + DAY, seen_slots=1440)
        self.assertEqual(audit(d)["status"], "blocked")

    def test_split_winner_and_invented_coverage_are_blocked(self):
        d = sample(100)
        d["positions"][1].update(entry=d["positions"][0]["entry"], valued=d["positions"][0]["valued"])
        r = audit(d)
        self.assertEqual(r["status"], "blocked")
        self.assertEqual(r["position_implied_exposed_slots"], 4950)
        self.assertIn("overlapping_positions", r["blockers"])
        self.assertIn("exposure_ledger_mismatch", r["blockers"])
        d = sample(2)
        d["positions"][0].update(entry=2, valued=10)
        d["positions"][1].update(entry=10, valued=61)
        d["exposed_slots"] = 1
        self.assertEqual(audit(d)["blockers"], [])

    def test_untrusted_input(self):
        for patch in ({"schema": "other"}, {"source_status": ""}, {"kind": "exchange-native"}, {"seen_slots": True},
                      {"slot_seconds": 7}, {"receipt_sha256": None}, {"positions": {}},
                      {"seen_slots": 43201}, {"extra": 3}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                audit(dict(sample(1), **patch))
        for patch in ({"state": ["bad"]}, {"gross": True}, {"gross": None}, {"fee": -1},
                      {"entry": 4000}, {"valued": 2**64}, {"state": "terminal"}, {"id": " "},
                      {"unexpected": 1}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                audit(dict(sample(1), positions=[row(0, **patch)]))
        with self.assertRaises(ValueError):
            audit(dict(sample(2), positions=[row(1), row(1)]))

    def test_cli(self):
        import contextlib
        import io
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps(sample(0)), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main([str(path)]), 0)
            self.assertIsNone(json.loads(out.getvalue())["nonterminal"]["nominal"]["win_rate"])
            path.write_text('{"a":1,"a":2}', encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main([str(path)]), 2)
                self.assertEqual(main([str(path.with_suffix(".missing"))]), 2)
