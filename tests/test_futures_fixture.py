import json
from decimal import Decimal
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from tradebot import futures_fixture as f
from tradebot.futures import FuturesConfig, run_futures
from tradebot.futures_data import FuturesDataset
from tradebot.futures_paper import run_futures_paper, futures_paper_status, LedgerInputError

START, H = f.START, f.HOUR
C = FuturesConfig(initial_cash=1000, leverage=2, allocation=.1, fee_bps=5,
                  slippage_bps=5, max_drawdown=.2)


class FixtureTest(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.db = self.root / "trial.sqlite"
        self.c = f.contract()
        self.sock = self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("no sockets")))
        self.addCleanup(self.sock.assert_not_called)

    def poll(self, data, observed, **overrides):
        opts = dict(config=C, as_of=START+(observed+.1)*H, require_overlap=True,
                    strategy_id="test-v1", synthetic_contract=self.c)
        return run_futures_paper(data, lambda _: 1, self.db, **(opts | overrides))

    def test_geometry_requires_explicit_multiplier_and_known_fixture(self):
        self.assertEqual(self.c.quantity(1.024, 100),1)
        self.assertEqual(self.c.quantity(.03, 100),0)
        self.assertEqual(self.c.quantity(.05, 2),0)
        self.assertEqual(self.c.quantity(1000, 100),500)
        with self.assertRaises(ValueError):
            replace(self.c, multiplier=Decimal("0"))
        with self.assertRaises(ValueError):
            replace(self.c, multiplier="unknown")
        with self.assertRaises(ValueError):
            replace(self.c, symbol="wrong")
        with self.assertRaises(ValueError):
            run_futures(f.dataset([10],1).trades, lambda _:0, synthetic_contract="unknown")
        with self.assertRaises(ValueError):
            run_futures(f.dataset([10],1).trades, lambda _:0, synthetic_entry_opens=[])
        clean = f.dataset([100]*10, 2)
        for wrong in (replace(clean, venue="custom"), replace(clean,symbol="OTHERUSDT")):
            with self.assertRaisesRegex(ValueError,"real or mismatched"):
                self.poll(wrong,2)
        self.assertFalse(self.db.exists())

    def test_forward_bookkeeping_and_pin_static_contract(self):
        data = [100]*10
        s = self.poll(f.dataset(data,2),2)
        self.assertEqual((s["trade_count"],s["win_rate"]),(0,None))
        self.poll(f.dataset(data,3),3)
        s=self.poll(f.dataset(data,4),4)
        trade=s["trades"][0]
        self.assertEqual(trade["timestamp"],(START+3*H).isoformat())
        self.assertEqual(Decimal(str(trade["quantity"])) % self.c.multiplier,0)
        self.assertLessEqual(trade["quantity"]*trade["price"]/2+trade["fee"],100)
        self.assertEqual(s["synthetic_contract"],self.c.to_dict())
        for cfg in (None, replace(self.c,multiplier=Decimal(".1"))):
            with self.assertRaisesRegex(ValueError,"config changed"):
                self.poll(f.dataset(data,5),5,synthetic_contract=cfg)
        r=futures_paper_status(self.db)
        self.assertEqual(r["trades"],s["trades"])
        self.assertEqual(r["entry_rejections"],[])

    def test_failed_lot_is_not_retried_on_unseen_bars(self):
        self.poll(f.dataset([100]*2,2),2)
        # First eligible bar is too costly for a single contract, later bars
        # are cheap. No fresh registration happened during catch-up.
        prices=[100,100,100,100000,100,100,100]
        s=self.poll(f.dataset(prices,6),6)
        self.assertEqual(s["trades"],[])
        self.assertEqual(s["entry_rejections"],[{"timestamp":(START+3*H).isoformat(),
                                                 "reason":"synthetic-lot-or-notional"}])
        # The next newly observed intent was persisted and will be eligible.
        s=self.poll(f.dataset(prices+[100],8),8)
        self.assertEqual(s["trades"][0]["timestamp"],(START+7*H).isoformat())

    def test_missing_bar_and_stale_seed_do_not_manufacture_entry(self):
        s=self.poll(f.dataset([100]*10,2),5)
        self.assertIsNone(s["next_intent"])
        new=f.dataset([100]*10,6)
        gap=FuturesDataset(f.SYMBOL,"1h",new.trades[3:],new.marks[3:],(),"synthetic")
        with self.assertRaises(LedgerInputError):
            self.poll(gap,6)
        self.assertEqual(futures_paper_status(self.db)["trade_count"],0)

    def test_leverage_can_be_varied_without_automatic_promotion(self):
        for lev in (1, 3, 5):
            with self.subTest(lev=lev):
                r = f.run_fixture(self.root/str(lev), lev)
                self.assertEqual(r["paper_leverage"],lev)
                self.assertFalse(r["automatic_promotion"])
                self.assertEqual(r["cases"]["liquidation-stress"]["liquidations"],1)
        self.assertLess(futures_paper_status(self.root/"1"/"nominal.sqlite")["trades"][0]["quantity"],
                        futures_paper_status(self.root/"5"/"nominal.sqlite")["trades"][0]["quantity"])
        with self.assertRaises(ValueError):
            f.run_fixture(self.root/"bad",11)
        self.assertFalse((self.root/"bad").exists())

    def test_cli_full_fixture_records_losses_stress_and_liquidation(self):
        from io import StringIO
        from contextlib import redirect_stdout,redirect_stderr
        d=self.root/"new"
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(f.main([str(d)]),0)
        result=json.loads(out.getvalue())
        self.assertEqual((result["venue_orders"],result["automatic_promotion"]),(0,False))
        self.assertEqual(result["initial_virtual_vnd"],10_000_000)
        nominal=result["cases"]["nominal"]; double=result["cases"]["double-cost"]
        crash=result["cases"]["liquidation-stress"]
        self.assertEqual(nominal["closed_trades"],2)
        self.assertEqual(nominal["win_rate"],.5)
        self.assertGreater(double["fees_quote_units"],nominal["fees_quote_units"])
        self.assertLess(double["normalized_marked_equity_vnd"],nominal["normalized_marked_equity_vnd"])
        self.assertEqual(crash["liquidations"],1)
        self.assertTrue(crash["risk_halted"])
        self.assertEqual(crash["win_rate"],0)
        ledger=futures_paper_status(d/"nominal.sqlite")
        self.assertLess(ledger["trades"][1]["net_pnl"],0)
        self.assertGreater(ledger["trades"][3]["net_pnl"],0)
        self.assertEqual(ledger["funding_events"],2)
        with redirect_stderr(StringIO()),self.assertRaises(SystemExit):
            f.main([str(d)])
