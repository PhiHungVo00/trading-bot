"""No external sources, credentials, or exchange calls; all marks are synthetic."""
import copy
from fractions import Fraction as F
from functools import partial
import json
from pathlib import Path
import random
from unittest import TestCase
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from tempfile import TemporaryDirectory

from tradebot import portfolio as pf

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "portfolio_risk.json"
SYMS = ["AAAUSDT", "BBBUSDT"]


def frame(i, prices=(100, 100), weights=(1, -1), funding=(0, 0)):
    return {"time_ms": (i+1)*1000, "marks": dict(zip(SYMS, prices)),
            "targets": dict(zip(SYMS, weights)), "funding": dict(zip(SYMS, funding))}


def scenario(*frames, **kw):
    data = {"schema": pf.SCHEMA, "initial_cash": "1000", "interval_ms": 1000,
            "limits": {"gross_cap": 1, "symbol_cap": 1, "cash_reserve": 0,
                       "stress_budget": 1, "max_drawdown": 1, "fee_bps": 0, "slippage_bps": 0},
            "markets": {s: {"lot_step": "0.001", "stress_move": "0.1"} for s in SYMS},
            "frames": list(frames)}
    data["limits"].update(kw)
    return data


class PortfolioTests(TestCase):
    def test_exact_example_costs_pnl_and_wallet_reconcile(self):
        p = pf.replay(json.loads(EXAMPLE.read_text()))
        self.assertEqual((p["fees"], p["slippage"], p["mark_pnl"], p["funding"]),
                         ("4.7425", "4.7425", "-213", "-0.7254"))
        self.assertEqual(p["final_equity"], "9776.7896")
        self.assertEqual(p["frames"][1]["gross_notional"], "4730")

    def test_non_netting_and_prior_intent(self):
        data = scenario(frame(0), frame(1, weights=(0, 0)), frame(2))
        result = pf.replay(data)
        first, second, third = result["frames"]
        self.assertEqual(first["gross_notional"], "0")
        self.assertEqual(second["target_from_ms"], 1000)
        self.assertEqual(second["gross_notional"], "1000")
        self.assertEqual(second["net_notional"], "0")
        self.assertEqual(second["quantities"], {"AAAUSDT": "5", "BBBUSDT": "-5"})
        self.assertEqual(third["gross_notional"], "0")
        self.assertEqual(result["unfilled_last_targets"], {"AAAUSDT": "1", "BBBUSDT": "-1"})
        self.assertEqual(result["frames"][:2], pf.replay({**data, "frames":data["frames"][:2]})["frames"])

    def test_proportional_exact_cap_and_order_independence(self):
        d = scenario(frame(0), frame(1), stress_budget="0.02")
        a = pf.replay(d)
        self.assertEqual(a["frames"][1]["gross_notional"], "200")
        self.assertEqual(a["frames"][1]["stress_loss"], "20")
        d["markets"] = dict(reversed(list(d["markets"].items())))
        self.assertEqual(pf.replay(d), a)
        for kw, expected in [({"cash_reserve":"0.8"}, "200"),
                             ({"gross_cap":"0.3"}, "300"), ({"symbol_cap":"0.1"}, "200"),
                             ({"cash_reserve":1}, "0"), ({"stress_budget":0}, "0")]:
            with self.subTest(kw=kw):
                self.assertEqual(pf.replay(scenario(frame(0), frame(1), **kw))["frames"][-1]["gross_notional"], expected)

    def test_funding_only_old_exposure_and_sticky_drawdown(self):
        a = pf.replay(scenario(frame(0), frame(1, funding=(1, 1)),
                               frame(2, prices=(70, 130), funding=(-1, 1)),
                               frame(3, prices=(100, 100)), max_drawdown="0.2"))
        self.assertEqual(a["frames"][1]["funding_cashflow"], "0")
        self.assertEqual(a["frames"][2]["funding_cashflow"], "1000")
        self.assertEqual(a["frames"][2]["equity"], "1700")
        self.assertEqual(a["maximum_drawdown"], "0.3")
        self.assertTrue(a["halted"])
        self.assertEqual(a["frames"][2]["gross_notional"], "0")
        self.assertEqual(a["frames"][3]["turnover"], "0")
        self.assertEqual(a["unfilled_last_targets"], {})

    def test_cost_induced_stop_pays_both_sides(self):
        a = pf.replay(scenario(frame(0), frame(1), fee_bps=500, slippage_bps=500, max_drawdown="0.01"))
        s = a["frames"][-1]
        self.assertTrue(s["halted"])
        self.assertEqual(s["gross_notional"], "0")
        self.assertGreater(F(s["turnover"]), 1800)
        self.assertEqual(F(a["fees"]) + F(a["slippage"]) + F(a["final_equity"]), 1000)

    def test_gap_loss_not_silently_floored_and_large_lot_not_rounded_up(self):
        a = pf.replay(scenario(frame(0, weights=(0,-1)), frame(1), frame(2, prices=(100, 400))))
        self.assertTrue(a["halted"])
        self.assertEqual(a["final_equity"], "-2000")
        self.assertEqual(a["maximum_drawdown"], "3")
        d = scenario(frame(0), frame(1))
        d["markets"][SYMS[0]]["lot_step"] = 10
        self.assertEqual(pf.replay(d)["frames"][-1]["quantities"][SYMS[0]], "0")

    def test_many_frames_independent_post_cost_caps(self):
        rng = random.Random(12)
        frames = [frame(i, (rng.randrange(70,120), rng.randrange(70,120)),
                        (rng.choice((-1,0,1)), rng.choice((-1,0,1))), ("0.001","-0.001"))
                  for i in range(80)]
        result = pf.replay(scenario(*frames, gross_cap="0.8", symbol_cap="0.43",
                                    cash_reserve="0.25", stress_budget="0.067", fee_bps=23,
                                    slippage_bps=17, max_drawdown="0.7"))
        for s, f in zip(result["frames"], frames):
            eq = F(s["equity"])
            self.assertLessEqual(F(s["gross_notional"]), eq*F("0.75"))
            self.assertGreaterEqual(F(s["unallocated"]), eq*F("0.25"))
            self.assertLessEqual(F(s["stress_loss"]), eq*F("0.067"))
            for sym, quantity in s["quantities"].items():
                self.assertLessEqual(abs(F(quantity)*f["marks"][sym]), eq*F("0.43"))
        self.assertEqual(F(result["final_equity"]), 1000 + F(result["mark_pnl"]) + F(result["funding"])
                         - F(result["fees"]) - F(result["slippage"]))

    def test_reject_incomplete_stale_bad_or_mismatched_inputs(self):
        base = scenario(frame(0), frame(1))
        for path, val in [
            (("schema",), "other"), (("initial_cash",), "NaN"),
            (("initial_cash",), "01"), (("initial_cash",), True), (("initial_cash",), 0),
            (("limits", "max_drawdown"), 0), (("limits", "gross_cap"), "1.01"),
            (("limits", "fee_bps"), -1), (("interval_ms",), False), (("markets",), {}),
            (("markets",), {"bad": {}}), (("markets",SYMS[0],"lot_step"), 0),
            (("frames",), []), (("frames",1,"time_ms"),1000), (("frames",1,"time_ms"),3000),
            (("frames",0,"time_ms"),0), (("frames",1,"marks"),{SYMS[0]:100}),
            (("frames",0,"marks",SYMS[0]), 0), (("frames",0,"targets",SYMS[0]),1.0),
            (("frames",0,"funding",SYMS[0]),"1e100"), (("frames",0,"targets"),{}),
        ]:
            with self.subTest(path=path, val=val):
                d = copy.deepcopy(base)
                node = d
                for k in path[:-1]:
                    node = node[k]
                node[path[-1]] = val
                with self.assertRaises(ValueError):
                    pf.replay(d)
        with self.assertRaisesRegex(ValueError, "magnitude"):
            pf.replay(scenario(frame(0, prices=(1, 1), weights=(1,0)), frame(1, prices=("0.000000000001",1)),
                               frame(2, prices=(999999999999,1))))

    def test_cli_offline_and_invalid_files(self):
        with TemporaryDirectory() as td:
            p = Path(td)/"case.json"
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(pf.main([str(EXAMPLE)]), 0)
                self.assertEqual(json.loads(out.getvalue())["mode"], "offline_shared_wallet_paper")
                run = partial(pf.main, [str(p)])
                self.assertEqual(run(), 2)
                p.write_text('{"schema":1,"schema":2}')
                self.assertEqual(run(), 2)
                p.write_bytes(b'{"x":123}')
                with patch.object(pf, "_MAX_BYTES", 8):
                    self.assertEqual(run(), 2)
            self.assertIn("duplicate JSON", err.getvalue())
            self.assertIn("exceeds 4 MiB", err.getvalue())
