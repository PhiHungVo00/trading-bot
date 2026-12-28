import unittest
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from itertools import cycle, islice
from random import Random

from tradebot.futures import FuturesConfig
from tradebot.futures_data import FuturesDataset, FundingEvent
from tradebot.models import Candle
from tradebot.robustness import (audit_causality, bootstrap_equity, dataset_hash,
                                  robustness_report, _sample_logs)


def dataset(n=70):
    start = datetime(2026,1,1,tzinfo=timezone.utc)
    prices = [100.+i % 7 for i in range(n)]
    bars = tuple(Candle(start+i*timedelta(days=1),p,p+1,p-1,p,1.) for i,p in enumerate(prices))
    fund = tuple(FundingEvent(c.timestamp,.0002,c.close) for c in bars)
    return FuturesDataset("BTCUSDT","1d",bars,bars,fund,"synthetic")


def recent(ds):
    return lambda h: int(h[-1].close > h[-2].close)-int(h[-1].close < h[-2].close) if len(h)>1 else 0


class AuditTests(unittest.TestCase):
    def test_causal_rule_same_with_missing_and_mutated_future(self):
        result = audit_causality(dataset(),recent,startup_lengths=(1,2,200))
        self.assertEqual(result["status"],"no_sampled_differences")
        self.assertTrue(all(r["prefix_target_differences"]==r["mutated_suffix_target_differences"]==0
                            for r in result["sampled_cutoffs"]))
        self.assertEqual([r["status"] for r in result["startup_sensitivity"]],
                         ["sensitive","no_sampled_differences","insufficient_data"])

    def test_future_price_closure_detected_and_simulation_skipped(self):
        def cheating(ds):
            secret = ds.trades[-1].close
            return lambda h: int(secret > h[-1].close)
        d=dataset()
        a = audit_causality(d,cheating)
        self.assertEqual(a["status"],"differences_detected")
        self.assertTrue(any(r["prefix_target_differences"] for r in a["sampled_cutoffs"]))
        self.assertTrue(any(r["mutated_suffix_target_differences"] for r in a["sampled_cutoffs"]))
        report=robustness_report(d,cheating,strategy_id="cheat")
        self.assertIsNone(report["observed"])
        self.assertIsNone(report["conditional_equity_resampling"])

    def test_future_funding_and_mark_closures_detected(self):
        d=dataset()
        def future_funding(ds):
            return lambda h: int(ds.funding[-1].rate > 0)
        def future_mark(ds):
            return lambda h: int(ds.marks[-1].close > h[-1].close)
        for maker in (future_funding,future_mark):
            with self.subTest(maker=maker):
                result=audit_causality(d,maker)
                self.assertEqual(result["status"],"differences_detected")
                self.assertTrue(any(r["mutated_suffix_target_differences"] for r in result["sampled_cutoffs"]))

    def test_stateful_factory_restarts_and_warns_about_truncation(self):
        def stateful(ds):
            count=0
            def next_signal(h):
                nonlocal count
                count+=1
                return count % 2
            return next_signal
        result=audit_causality(dataset(),stateful,startup_lengths=(2,))
        self.assertEqual(result["status"],"no_sampled_differences")
        self.assertEqual(result["startup_sensitivity"][0]["status"],"sensitive")

    def test_one_bar_and_invalid_target(self):
        self.assertEqual(audit_causality(dataset(1),recent)["status"],"insufficient_data")
        with self.assertRaises(ValueError):
            audit_causality(dataset(),lambda d: lambda h: True)

    def test_hash_depends_on_marks_and_funding(self):
        d=dataset()
        self.assertEqual(dataset_hash(d),dataset_hash(dataset()))
        self.assertNotEqual(dataset_hash(d),dataset_hash(replace(d,funding=d.funding[:-1])))
        self.assertNotEqual(dataset_hash(d),dataset_hash(replace(d,marks=tuple(
            replace(c,volume=c.volume+1) for c in d.marks))))

    def test_report_reproducible_and_config_hashed(self):
        d=dataset()
        kw=dict(strategy_id="recent-v1",max_checks=4,startup_lengths=(2,),
                block_bars=4,repetitions=100)
        a=robustness_report(d,recent,**kw)
        b=robustness_report(d,recent,**kw)
        self.assertEqual(a,b)
        c=robustness_report(d,recent,config=FuturesConfig(fee_bps=7),**kw)
        self.assertNotEqual(a["config_sha256"],c["config_sha256"])
        self.assertEqual(a["data_sha256"],c["data_sha256"])
        json.dumps(a,allow_nan=False)


class BootstrapTests(unittest.TestCase):
    @staticmethod
    def path():
        factors=islice(cycle((1.01,.99,1.02,.98,1.005)),80)
        eq=100.
        result=[]
        for x in factors:
            eq*=x
            result.append(eq)
        return result

    def test_sample_uses_contiguous_blocks_and_same_length(self):
        vals=list(_sample_logs(list(range(13)),4,Random(10)))
        self.assertEqual(len(vals),13)
        for first in range(0,13,4):
            group=vals[first:first+4]
            self.assertEqual(group,list(range(group[0],group[0]+len(group))))
            self.assertTrue(0 <= group[0] <= 9)

    def test_quantiles_deterministic_and_bounded(self):
        kw=dict(closed_trades=20,block_bars=5,repetitions=100,seed=18)
        a=bootstrap_equity(100,self.path(),**kw)
        self.assertEqual(a,bootstrap_equity(100,self.path(),**kw))
        self.assertNotEqual(a,bootstrap_equity(100,self.path(),**{**kw,"seed":19}))
        self.assertEqual(a["scenarios_run"],100)
        self.assertEqual(a["status"],"conditional_scenarios_only")
        self.assertEqual(sorted(a["return_quantiles"].values()),list(a["return_quantiles"].values()))
        self.assertTrue(all(0<=v<=1 for v in a["max_drawdown_quantiles"].values()))
        self.assertTrue(0<=a["scenario_negative_return_fraction"]<=1)
        json.dumps(a,allow_nan=False)

    def test_constant_negative_factors_resampled_as_net_losses(self):
        eqs=[100*.99**i for i in range(1,61)]
        b=bootstrap_equity(100,eqs,closed_trades=30,block_bars=5,repetitions=100)
        self.assertEqual(b["scenario_negative_return_fraction"],1)
        for p in b["return_quantiles"].values():
            self.assertAlmostEqual(p,.99**60-1,places=12)
        for p in b["max_drawdown_quantiles"].values():
            self.assertAlmostEqual(p,1-.99**60,places=12)

    def test_insufficient_cases_no_quantiles(self):
        for eq,count,reason in (
            ([100.]*100,30,"no_equity_variation"),
            (self.path(),1,"too_few_closed_trades"),
            ([100.,101.],30,"need_at_least_30_bars_and_5_block_lengths"),
            (self.path()+[0.,0.],30,"zero_equity_log_return_undefined"),
        ):
            with self.subTest(reason=reason):
                b=bootstrap_equity(100,eq,closed_trades=count,repetitions=100)
                self.assertEqual(b["status"],"insufficient_data")
                self.assertIn(reason,b["reasons"])
                self.assertIsNone(b["return_quantiles"])
                self.assertEqual(b["scenarios_run"],0)

    def test_invalid_equity_and_limits_rejected(self):
        for e in ([float("nan")],[float("inf")],[-10],[0,30]):
            with self.subTest(e=e), self.assertRaises(ValueError):
                bootstrap_equity(100,e,closed_trades=0)
        for opts in ({"block_bars":0},{"repetitions":True},{"seed":-1},
                     {"repetitions":50000},{"drawdown_threshold":0}):
            with self.subTest(opts=opts),self.assertRaises(ValueError):
                bootstrap_equity(100,self.path(),closed_trades=20,**opts)


if __name__ == "__main__":
    unittest.main()
