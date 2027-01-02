import importlib.util
import json
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('replay', Path(__file__).with_name('replay.py'))
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)


def mock_log(n=4):
    start = 1_800_000_000
    rows = []
    data = []
    for i in range(60 + n):
        p = 100+i
        rows.append([start+i*60,p,p+1,p-1,p,2.0])
    for i in range(n):
        ts = (rows[59+i][0]+60)*1000+3000
        data.append(dict(status='accepted',index=i,start_ms=ts,receipt_ms=ts+180,rtt_ms=180,
                         rows=rows[:60] if i==0 else [rows[59+i]]))
    data.append(dict(status='complete' if n==16 else 'stopped', attempts=n if n==16 else n+1,
                     accepted=n, observed_ms=data[-1]['receipt_ms']+60300, reason='transport'))
    return data


def encoded(rows):
    return '\n'.join(json.dumps(r) for r in rows).encode()


class OfflineTests(unittest.TestCase):
    def test_replay_prefix_no_retroactive_fills(self):
        got=study.replay(encoded(mock_log()))
        self.assertEqual(got['forward_updates'],3)
        self.assertTrue(all(a['fills']==0 for a in got['observations'][0]['accounts'].values()))
        out=got['observations'][-1]['accounts']
        self.assertEqual(out['nominal-cash']['normalized_virtual_equity_vnd'],10_000_000)
        self.assertTrue(out['nominal-hold']['open_position'])
        self.assertIsNone(out['nominal-hold']['win_rate'])
        self.assertGreater(out['nominal-hold']['normalized_virtual_equity_vnd'],out['stress-hold']['normalized_virtual_equity_vnd'])
    def test_zero_observations_no_returns(self):
        got=study.replay(encoded([dict(status='stopped',attempts=1,accepted=0,observed_ms=1,reason='transport')]))
        self.assertEqual(got['observations'],[])
        self.assertEqual(got['forward_updates'],0)
    def test_reject_gap_late_missing_and_bad_terminal(self):
        for key in ('gap','late','missing','wrong','oversize'):
            rows=mock_log()
            if key=='gap':rows[2]['rows'][0][0]+=60
            elif key=='late':rows[1]['rtt_ms']=8500
            elif key=='missing':rows.pop()
            elif key=='wrong':rows[-1]['accepted']=9
            elif key=='oversize':rows[1]['rows']*=2
            with self.subTest(key=key), self.assertRaises(ValueError):
                study.parse_log(encoded(rows))
    def test_full_window_and_terminal_validation(self):
        data=mock_log(16)
        got=study.replay(encoded(data))
        self.assertEqual(got['accepted'],16)
        self.assertEqual(got['forward_updates'],15)
        self.assertEqual(got['exchange_orders'],0)

if __name__ == '__main__':unittest.main()
