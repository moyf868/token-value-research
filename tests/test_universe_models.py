import unittest

from scripts.buyback_universe.models import DAY, HOUR, brier, predict

T = 21000 * DAY


class ModelTests(unittest.TestCase):
    def test_day_recurrence_past_only(self):
        gap = 6 * HOUR
        events = list(range(T - DAY * 7, T, gap))
        r = predict(events, T, 'scheduled')
        self.assertEqual(r, predict(reversed(events * 2 + [T, T + 1000]), T, 'scheduled'))
        for k in ('M0', 'M1', 'M2'):
            self.assertEqual(r[k]['targets'], list(range(T, T + DAY, gap)))
        self.assertIsNotNone(r['M3']['reason'])
        self.assertNotIn('M4', r)

    def test_clock_operator(self):
        hist = [T - d * DAY + 120 for d in range(1, 14) if d != 3]
        x = predict(hist, T, 'operator')['M2']
        self.assertEqual(x['targets'], [T + 120])
        self.assertEqual(x['window_start'], T)
        self.assertEqual(x['window_end'], T + 300)
        self.assertEqual(predict(hist, T + 3600, 'operator')['M2']['targets'], [T + DAY + 120])

    def test_known_cooldown_can_reset(self):
        hist = [T - 100 - i * 2124 for i in range(8)]
        a = predict(hist, T, 'cooldown', 2119)['M3']
        self.assertEqual(a['gap_s'], 2124)
        b = predict(hist, T, 'cooldown', 1944)['M3']
        self.assertEqual(b['targets'][0], T - 100 + 1944)
        c = predict(hist, T, 'cooldown', 3124)['M3']
        self.assertEqual(c['targets'][0], T - 100 + 3124)
        for unavailable in (None, 0, -2, True):
            self.assertTrue(predict(hist, T, 'cooldown', unavailable)['M3']['reason'])

    def test_guard_dense_stale_sparse(self):
        for hist in ([], [T - 5 * DAY], [T - 12]):
            self.assertTrue(all(m['reason'] for m in predict(hist, T, 'scheduled').values()))
        dense = [T - i * 60 for i in range(1, 8000)]
        r = predict(dense, T, 'scheduled')
        for k in ('M0', 'M1', 'M2'):
            self.assertTrue(r[k]['reason'])
        self.assertTrue(all(.98 < v < 1 for v in r['M5']['probs']))
        overdue = predict([T - 3000, T - 2000], T, 'cooldown', 1000)
        for k in ('M1', 'M3'):
            self.assertFalse(overdue[k]['targets'])

    def test_event_probability_not_count(self):
        times = [T - i * DAY + 10 for i in range(1, 13)]
        repeat = [t + 100 for t in times]
        a = predict(times, T, 'multi')
        self.assertEqual(a['M5'], predict(times + repeat, T, 'multi')['M5'])
        self.assertGreater(a['M5']['probs'][0], .9)
        self.assertLess(max(a['M5']['probs'][1:]), .1)
        for m in ('multi', 'auction', 'discretionary', 'balance', 'other'):
            r = predict(times, T, m)
            self.assertFalse(any(r[k]['targets'] for k in ('M1', 'M2', 'M3')))
            self.assertEqual(len(r['M5']['probs']), 24)

    def test_brier(self):
        self.assertEqual(brier([1] + [0] * 23, T, [T - 1, T, T + 1, T + DAY]), 0)
        self.assertEqual(brier([.5] * 24, T, [T, T + HOUR]), .25)
        for probs in ([], [2] * 24, [float('nan')] * 24):
            with self.assertRaises(ValueError):
                brier(probs, T, [])


if __name__ == '__main__':
    unittest.main()
