"""Offline QA of the exact standalone observer, never the live market."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "docs/research/kraken-usd-forward-20261229/observer.py"
SPEC = importlib.util.spec_from_file_location("kraken_forward_observer", MODULE)
observer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(observer)
BASE = 1_800_000_000
def payload(shift=0, last=62, bias=0):
    rows = []
    for i in range(last+1):
        n = i+shift
        price = 100+n+bias
        rows.append([BASE+n*60, str(price), str(price+1), str(price-1), str(price), str(price), "2.00", 3])
    return {"error": [], "result": {"XXBTZUSD": rows, "last": BASE+(last+shift)*60}}
def get(sample, minute=62):
    t = BASE+minute*60+3
    return observer.parse(json.dumps(sample).encode(), t, t+.2, .2)
class ObserverTests(unittest.TestCase):
    def test_last_uncommitted_dropped(self):
        data = payload()
        # Final open candle may change; never use it for the signal.
        data["result"]["XXBTZUSD"][-1][1:5] = ["1000", "1001", "999", "1000"]
        got = get(data)
        self.assertEqual((len(got), got[-1].close), (62, 161))
    def test_invalid_market_timing_shape_and_counts(self):
        for label in ["pair", "error", "gap", "old", "nan", "too_few", "too_many"]:
            data = payload()
            if label=="pair": data["result"]["XBTUSD"] = data["result"].pop("XXBTZUSD")
            if label=="error": data["error"] = ["EGeneral"]
            if label=="gap": del data["result"]["XXBTZUSD"][30]
            if label=="old": data=payload(shift=-1)
            if label=="nan": data["result"]["XXBTZUSD"][-3][3]="nan"
            if label=="too_few": data=payload(last=59)
            if label=="too_many": data=payload(last=70)
            with self.subTest(label=label), self.assertRaises(ValueError): get(data)
    def test_no_synthetic_fallback_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            with patch.object(observer, "once", side_effect=ValueError("test source unavailable")) as net, contextlib.redirect_stdout(io.StringIO()):
                observer.run()
            net.assert_called_once()
            log = json.loads(Path("local-report.jsonl").read_text())
            self.assertEqual((log["accepted"],log["exchange_orders"],log["result"]), (0,0,"stopped"))
            self.assertFalse(list(Path(".").glob("*.sqlite")))
    def test_cloud_harness_requires_explicit_opt_in(self):
        run = subprocess.run([sys.executable, str(MODULE)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("--public", run.stderr)
    def test_signal_lag_independent_of_last_candle(self):
        rows = get(payload())
        changed = [*rows[:-1], observer.Candle(rows[-1].timestamp, 1, 1, 1, 1, 0)]
        for name in ["sma", "rsi", "adaptive", "cash", "hold"]:
            strategy = observer.Lagged(name)
            self.assertEqual(strategy.signal(rows), strategy.signal(changed))
        self.assertEqual(observer.Lagged("adaptive").signal(rows), 1)
        self.assertEqual(observer.Lagged("cash").signal(rows), 0)
    def test_pure_engine_balances_and_no_retroactive_fills(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            account = {}
            for i in range(3):
                rows = get(payload(shift=i),62+i)
                account = observer.process(rows,BASE+(62+i)*60+3)
                if i==0:
                    self.assertTrue(all(x["fills"]==0 and x["virtual_equity_usd"]==10_000 for x in account.values()))
            self.assertEqual(account["nominal-cash"]["fills"], 0)
            self.assertTrue(account["nominal-hold"]["open_position"])
            self.assertEqual(account["nominal-hold"]["closed"], 0)
            self.assertIsNone(account["nominal-hold"]["win_rate"])
            self.assertLess(account["stress-hold"]["virtual_equity_usd"],account["nominal-hold"]["virtual_equity_usd"])
            self.assertGreater(account["nominal-hold"]["paid_fees_usd"], 0)
            self.assertEqual(account["nominal-hold"]["realized_pnl_usd"], 0)
            self.assertEqual(len(account), 10)
