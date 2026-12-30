import json
import unittest
from unittest.mock import patch

from scripts.buyback_universe import backtest as bt


class BacktestTest(unittest.TestCase):
    def setUp(self):
        self.meta = dict(experiment=bt.LABEL, symbol='SKY', kind='direct', prior_pool='a',
                         mechanism='cooldown', eligible=1)
        self.times = list(range(bt.S, bt.T, 3600))

    def test_no_lookahead(self):
        early = [(bt.T - 1, 3600, 'old')]
        later = [(bt.T, 7200, 'late')]
        a, h = bt.replay(self.meta, self.times, early)
        b, k = bt.replay(self.meta, self.times + [bt.T, bt.T + 300, bt.T + bt.DAY], early + later)
        for first, second in zip(a[:4], b[:4]):
            self.assertEqual(first['targets_s'], second['targets_s'])
            self.assertLess(second['cutoff_s'], second['issued'])
            self.assertEqual(2, second['observed_ticks'])
        self.assertEqual(a[3]['param_source'], 'old')
        self.assertEqual(b[3]['param_source'], 'old')
        self.assertEqual(b[7]['param_source'], 'late')
        self.assertEqual(h[0]['probs'], k[0]['probs'])
        self.assertNotEqual(h[0]['brier'], k[0]['brier'])
        self.assertEqual(json.loads(k[0]['occupied_hours']), [0])
        self.assertEqual(json.loads(k[0]['observed_s']), [bt.T, bt.T + 300])
        self.assertEqual(k[1]['observed_ticks'], 1)

    def test_no_imputation(self):
        daily, hourly = bt.replay(self.meta, self.times, [(bt.T + 10, 7200, 'future')])
        self.assertIsNone(daily[3]['param_s'])
        self.assertIsNone(daily[3]['hits'])
        self.assertTrue(daily[3]['reason'])
        self.assertEqual(hourly[0]['flat_probability'], 1.)
        self.assertEqual(hourly[0]['flat_brier'], 1.)

    def test_partial_is_observation_only(self):
        meta = dict(self.meta, symbol='GNO', kind='linked', mechanism='twap')
        with patch.object(bt, 'predict', side_effect=AssertionError('incomplete history')):
            daily, hourly = bt.replay(meta, self.times + [bt.T], [])
        self.assertTrue(all(r['reason'] and r['false_alarms'] is None for r in daily))
        self.assertTrue(all(r['brier'] is None and r['flat_brier'] is None for r in hourly))
        self.assertEqual(hourly[0]['observed_ticks'], 1)
        self.assertIsNone(hourly[0]['occupied_hours'])

    def test_frozen_pool_and_universe(self):
        if not (bt.SRC / 'SHA256SUMS').exists() or not (bt.PRE / 'projects.csv').exists():
            self.skipTest('v1 snapshot is local only')
        data = list(bt.read_data())
        self.assertEqual(len(data), 78)
        admitted = {r['symbol'] for r, _, _ in data if r['eligible']}
        self.assertEqual(admitted, bt.WINDOW_OK | set(bt.PARTIAL))
        self.assertFalse(bt.WINDOW_OK.intersection(bt.PARTIAL))
        for meta, times, changes in data:
            self.assertTrue(all(bt.S <= t < bt.E for t in times))
            self.assertEqual(times, sorted(set(times)))
            if not meta['prior_pool']:
                self.assertFalse(times)
            if meta['symbol'] == 'SKY':
                points, hours = bt.replay(meta, times, changes)
                stats = bt.summarize(meta, times, points, hours)
                self.assertEqual((stats['M3_hits'], stats['M3_calls']), (529, 569))
                self.assertEqual(stats['M5_days'], 14)


if __name__ == '__main__':
    unittest.main()
