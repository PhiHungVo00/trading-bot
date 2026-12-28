"""Guided sample acceptance: genuine offline replay, safe outputs, dashboard read."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tradebot.futures_dashboard import read_futures_snapshot
from tradebot.futures_data import load_dataset
from tradebot.futures_paper import futures_paper_status
from tradebot.guided_sample import create_sample, main


class GuidedSampleTests(TestCase):
    def test_all_artifacts_match_real_ledger_and_synthetic_source(self):
        with TemporaryDirectory() as tmp, patch("socket.create_connection", side_effect=AssertionError("network")), patch("socket.getaddrinfo", side_effect=AssertionError("network")):
            target = Path(tmp) / "new"
            report = create_sample(target)
            self.assertEqual(set(p.name for p in target.iterdir()),
                             {"dataset.synthetic.json", "futures-paper.sqlite", "report.json", "START_HERE.md"})
            dataset = load_dataset(target / "dataset.synthetic.json")
            self.assertEqual((dataset.venue, dataset.symbol, len(dataset.trades)), ("synthetic", "DEMOUSDT", 240))
            self.assertEqual(report, json.loads((target / "report.json").read_text()))
            self.assertEqual(report["dataset_sha256"], sha256((target / "dataset.synthetic.json").read_bytes()).hexdigest())
            ledger = futures_paper_status(target / "futures-paper.sqlite")
            self.assertEqual(report["ledger"], ledger)
            self.assertTrue(ledger["trades"])
            self.assertGreater(ledger["closed_trades"], 0)
            self.assertTrue(all(f["timestamp"] > ledger["activation_time"] for f in ledger["trades"]))
            self.assertEqual(report["dataset_funding_events"], len(dataset.funding))
            self.assertGreater(ledger["funding_events"], 0)
            self.assertLessEqual(ledger["funding_events"], len(dataset.funding))
            self.assertEqual((report["money"], report["exchange_orders"], report["network_used"]),
                             ("simulated", False, False))
            view = read_futures_snapshot(target / "futures-paper.sqlite",
                                         now=datetime(2025,1,1,tzinfo=timezone.utc))
            self.assertEqual((view["data_source"], view["freshness"], view["equity"]),
                             ("synthetic", "stale", ledger["final_equity"]))
            guide = (target / "START_HERE.md").read_text()
            self.assertIn("SYNTHETIC", guide)
            self.assertIn(str(f'{ledger["final_equity"]:.2f}'), guide)
            other = Path(tmp) / "second"
            self.assertEqual(create_sample(other), report)

    def test_no_overwrite_and_cli_exit(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "already-here"
            target.mkdir()
            sentinel = target / "keep.txt"
            sentinel.write_text("uncorrupted")
            with self.assertRaises(FileExistsError):
                create_sample(target)
            self.assertEqual(sentinel.read_text(), "uncorrupted")
            err, out = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(main(["--out", str(target)]), 2)
                self.assertIn("already exists", err.getvalue())
                self.assertEqual(main(["--out", str(Path(tmp)/"fresh")]), 0)
                self.assertIn("SYNTHETIC", out.getvalue())
                self.assertIn("dashboard --futures-db", out.getvalue())
                with patch("tradebot.guided_sample.create_sample", side_effect=ValueError("broken sample")):
                    self.assertEqual(main(["--out", str(target)]), 2)
                self.assertIn("broken sample", err.getvalue())
