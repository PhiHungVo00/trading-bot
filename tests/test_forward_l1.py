import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from decimal import Decimal
from unittest.mock import patch

from tradebot import forward_l1 as lab


def plan(**overrides):
    return {'venue': 'example', 'provenance': 'synthetic-test', 'symbol': 'BTC-Q', 'market': 'spot', 'size_unit': 'base',
            'start_ms': 10000, 'cadence_ms': 1000, 'slots': 7, 'max_age_ms': 500,
            'latency_ms': 300, 'hold_slots': 2, 'threshold_bps': 25, 'fee_bps': 10,
            'slip_bps': 5, **overrides}


def book(ms, bid, ask, **kw):
    return dict(venue='example', market='spot', provenance='synthetic-test', size_unit='base', symbol='BTC-Q', event_ms=ms, received_ms=ms,
                bid=str(bid), ask=str(ask), bid_size='10', ask_size='10') | kw


class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'run.sqlite'

    def call(self, action, ms, data=None):
        return lab.session(self.db, action, data, clock=lambda: ms)

    def init(self, **kwargs):
        self.call('register', 1, plan(**kwargs))
        self.call('start', 9999)

    def sample(self, i, bid, ask, **kw):
        ms = 10000 + 1000*i
        return self.call('observe', ms, book(ms, bid, ask, **kw))

    def open(self):
        self.init()
        self.sample(0, 99, 100)
        self.sample(1, 105, 106)
        return self.sample(2, 107, 108)

    def test_loss_is_retained_after_restart_and_stress_costs_are_higher(self):
        s = self.open()
        self.assertEqual(s['state']['position']['exit_from'], 4)
        self.assertLessEqual(100 - float(s['state']['cash'][1]), 10)
        self.assertEqual(s['observed_win_rate'], [None, None])
        self.sample(3, 89, 90)
        s = self.sample(4, 87, 88)
        self.assertEqual(s['observed_win_rate'], [0, 0])
        self.assertLess(float(s['state']['cash'][1]), float(s['state']['cash'][0]))
        log = self.call('history', 20000)
        self.assertEqual([r['action'] for r in log], ['abstain','signal-for-next-sample','open','hold','close'])
        self.assertTrue(all(float(x)<0 for x in log[-1]['pnl']))
        self.assertEqual(self.call('status', 20000), s)

    def test_winning_paper_sample_is_not_a_promotion(self):
        self.open()
        self.sample(3, 119, 120)
        s = self.sample(4, 130, 131)
        self.assertEqual(s['observed_win_rate'], [1, 1])
        self.assertFalse(s['automatic_promotion'])
        self.assertEqual(s['venue_orders'], 0)

    def test_gap_or_bad_source_cannot_trigger_retroactive_fill(self):
        self.init()
        self.sample(0, 90, 91)
        self.sample(1, 99, 100)
        self.sample(3, 179, 180)
        self.call('observe', 14000, book(13001, 49, 50))
        self.sample(5, 70, 71, venue='other')
        s=self.call('observe', 16020)
        actions = [r['action'] for r in self.call('history', 20000)]
        self.assertEqual(actions, ['abstain','signal-for-next-sample','unavailable','abstain',
                                  'unavailable','unavailable','unavailable'])
        self.assertEqual(s['observed_win_rate'],[None,None])
        self.assertEqual(s['state']['phase'],'finished')

    def test_duplicates_reordered_and_post_stop_inputs_cannot_mutate_receipt(self):
        self.init()
        self.sample(0, 9, 10)
        self.sample(1, 11, 12)
        for i in (0,1):
            with self.assertRaises(ValueError): self.sample(i, 1000, 1001)
        s=self.call('stop', 12500)
        for action,ms in [('start',9999),('observe',15000),('stop',15000)]:
            with self.assertRaises(ValueError): self.call(action, ms)
        self.assertEqual(self.call('status', 99999),s)
        self.assertEqual(len(self.call('history', 99999)),2)
        self.assertEqual(s['state']['phase'],'stopped-early')

    def test_thin_book_cannot_open_and_no_notional_assumed_for_derivatives(self):
        self.init()
        self.sample(0, 9, 10)
        self.sample(1, 11, 12)
        self.sample(2, 19, 20, ask_size='0.0001')
        self.assertEqual(self.call('history',99999)[-1]['reason'],'insufficient-ask-size')
        self.db=self.db.with_name('perp.sqlite')
        self.init(market='linear-perpetual',size_unit='native-unknown')
        self.sample(0,99,100,market='linear-perpetual',size_unit='native-unknown')
        s=self.sample(1,100,101,market='linear-perpetual',size_unit='native-unknown')
        self.assertEqual(self.call('history',19000)[-1]['action'],'observe-only')
        self.assertEqual((s['observed_win_rate'],s['state']['mark']),([None,None],None))

    def test_no_backfill_or_liquidation_on_missing_exit_or_thin_bid(self):
        self.open()
        self.sample(4, 79, 80,bid_size='.001')  # invalid numeric representation
        self.sample(5, 69, 70,bid_size='0.001')
        s = self.call('observe', 19000)
        self.assertEqual(s['state']['phase'],'finished')
        self.assertIsNotNone(s['state']['position'])
        self.assertEqual(s['state']['mark']['slot'],5)
        self.assertFalse(s['state']['mark']['enough_size'])
        self.assertEqual(s['observed_win_rate'],[None,None])
        self.assertEqual(self.call('history', 20000)[5]['reason'],'insufficient-bid-size')
        self.assertEqual([r['slot'] for r in self.call('history', 20000)],list(range(7)))

    def test_freeze_and_invalid_registration(self):
        for bad in [{'start_ms':1},{'cadence_ms':True},{'venue':'bad secret token'},
                    {'market':'future'},{'size_unit':'BTC?'},{'unknown':1},{'hold_slots':7}]:
            with self.assertRaises(ValueError):self.call('register',2,plan(**bad))
        self.call('register',2,plan())
        with self.assertRaises(ValueError): self.call('register',3,plan(fee_bps=20))
        with self.assertRaises(ValueError): self.call('start',10001)
        self.call('start',9999)
        with patch.object(lab.Path,'read_bytes',return_value=b'modified'):
            with self.assertRaises(ValueError): self.sample(0,99,100)
        self.assertEqual(self.call('history',20000),[])

    def test_age_latency_and_safe_input(self):
        self.init()
        self.sample(0, 9, 10)
        self.call('observe',11950,book(11900,19,20))
        self.call('observe',12030,book(12010,29,30))
        self.call('observe',13600,book(13000,39,40))
        self.sample(4, 40, 39)
        self.sample(5, 40, 41, bid_size='0')
        self.sample(6, 40, 41, bid_size='1e200')
        reasons=[r.get('reason') for r in self.call('history',20000)]
        self.assertEqual(reasons[2:],['within-latency','stale snapshot','locked or crossed book',
                                     'price or size out of bounds','expected positive plain decimal string'])

    def test_book_bridge_does_not_invent_a_sequence_or_convert_native_size(self):
        native=SimpleNamespace(venue='toobit',market='linear-perpetual',symbol='BTC-SWAP-USDT',
                               provenance='toobit-public-rest',size_unit='native-depth-quantity-unverified',event_ms=1,received_ms=2,bids=[(Decimal('8'),Decimal('3'))],
                               asks=[(Decimal('9'),Decimal('2'))])
        self.assertEqual(lab.book_input(native),
                         book(1,8,9,venue='toobit',market='linear-perpetual',
                              symbol='BTC-SWAP-USDT',provenance='toobit-public-rest',size_unit='native-unknown',received_ms=2,bid_size='3',ask_size='2'))

    def test_reserved_toobit_source_rejects_inconsistent_declarations(self):
        public = dict(venue='toobit', symbol='BTC-SWAP-USDT', provenance='toobit-public-rest',
                      market='linear-perpetual', size_unit='native-unknown')
        for changes in (
            {'market': 'spot', 'size_unit': 'base'}, {'size_unit': 'base'}, {'market': 'spot'},
            {'symbol': 'BTC-USDT'}, {'venue': 'example'}, {'provenance': 'Toobit-Public-Rest',
                                                          'venue': 'example'},
            {'provenance': 'manual-import', 'market': 'spot', 'size_unit': 'base'},
            {'venue': 'TOOBIT', 'symbol': 'btc-swap-usdt', 'provenance': 'manual-import',
             'market': 'spot', 'size_unit': 'base'},
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, 'Toobit'):
                lab.protocol(plan(**(public | changes)), 1)
        # Through the actual journal, a bad registration cannot poison the next valid run.
        with self.assertRaisesRegex(ValueError, 'Toobit'):
            self.call('register', 1, plan(**(public | {'market': 'spot', 'size_unit': 'base'})))
        self.init(**public)
        for i in range(7):
            state = self.sample(i, 9+i, 10+i, **public)
        self.assertEqual(state['state']['phase'], 'finished')
        self.assertEqual(state['state']['cash'], ['100', '100'])
        self.assertEqual(state['state']['roundtrips'], 0)
        self.assertEqual(state['observed_win_rate'], [None, None])
        self.assertEqual({r['action'] for r in self.call('history', 20000)}, {'observe-only'})

    def test_cli_reads_stdin_no_network_no_trading_account(self):
        def cli(*args,stdin=None):
            return subprocess.run([sys.executable,'-m','tradebot.forward_l1',*args],
                                  input=stdin,text=True,capture_output=True,check=False,
                                  env=os.environ|{'PYTHONDONTWRITEBYTECODE':'1'})
        p = plan(start_ms=2**52)
        self.assertNotEqual(cli('status',str(self.db)).returncode,0)
        self.assertFalse(self.db.exists())
        self.assertEqual(cli('register',str(self.db),'--input',stdin=json.dumps(p)).returncode,0)
        self.assertEqual(cli('start',str(self.db)).returncode,0)
        self.assertEqual(json.loads(cli('status',str(self.db)).stdout)['observed_win_rate'],[None,None])
        self.assertNotEqual(cli('history',str(self.db),'--input',stdin='{}').returncode,0)
        self.assertNotEqual(cli('observe',str(self.db),'--input',stdin='x'*17000).returncode,0)
        self.assertNotEqual(cli('observe',str(self.db),'--input',stdin='{').returncode,0)
        self.assertEqual(cli('stop',str(self.db)).returncode,0)
        self.assertEqual(json.loads(cli('history',str(self.db)).stdout),[])
        with self.assertRaises(ValueError):self.call('other',1)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute('select count(*) from run').fetchone()[0],1)
