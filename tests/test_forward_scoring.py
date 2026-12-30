import itertools
import unittest

from scripts.buyback_forward.scoring import score


class ForwardScoringTests(unittest.TestCase):
    def test_daily_boundaries_and_signed_errors(self):
        r = score('daily', 100, 1000, [900, 160, 500],
                  [1000, 100, 100, 960, 300, 99], 1050)
        self.assertEqual(r['status'], 'final')
        self.assertEqual((r['calls'], r['actual'], r['hits']), (3, 3, 2))
        self.assertEqual((r['false_alarms'], r['misses']), (1, 1))
        self.assertEqual((r['precision'], r['recall'], r['f1']), (2/3,) * 3)
        self.assertEqual([p['error_s'] for p in r['matches']], [-60, None, None, 60])

    def test_daily_waits_for_complete_coverage(self):
        args = ('daily', 0, 1000, [100, 300, 990], [100, 999, 800])
        r = score(*args, watermark=None)
        self.assertEqual((r['actual'], r['hits'], r['false_alarms']), (0, 0, 0))
        r = score(*args, watermark=359)
        self.assertEqual((r['status'], r['false_alarms']), ('pending', 0))
        self.assertEqual([p['status'] for p in r['matches']], ['hit', 'pending', 'pending'])
        self.assertIsNone(r['precision'])
        self.assertIsNone(r['recall'])
        self.assertIsNone(r['f1'])
        r = score(*args, watermark=800)
        self.assertEqual((r['actual'], r['false_alarms'], r['misses']), (2, 1, 0))
        r = score(*args, watermark=999)
        self.assertEqual((r['status'], r['hits'], r['false_alarms'], r['misses']),
                         ('final', 2, 1, 1))

    def test_daily_empty_and_truncated_windows(self):
        empty = score('daily', 1, 10, [], [], 9)
        self.assertIsNone(empty['f1'])
        self.assertEqual(empty['matches'], [])
        self.assertEqual(score('daily', 1, 10, [], [9], 9)['misses'], 1)
        self.assertEqual(score('daily', 1, 10, [9], [10], 9)['false_alarms'], 1)

    def test_overlapping_tolerances_maximize_distinct_hits(self):
        # Compare every small schedule to brute-force ordered pairing.
        grids = [p for n in range(5) for p in itertools.combinations(range(4), n)]
        for pre in grids:
            for obs in grids:
                best = max(n for n in range(5)
                           for x in itertools.combinations(pre, n)
                           for y in itertools.combinations(obs, n)
                           if all(abs(a - b) <= 1 for a, b in zip(x, y)))
                r = score('daily', 0, 4, pre, obs, 3, tol=1)
                self.assertEqual((r['hits'], r['false_alarms'], r['misses']),
                                 (best, len(pre) - best, len(obs) - best))

    def test_next_uses_first_later_trade_only(self):
        r = score('next', 10, 500, [200], [200, 10, 100, 11], 500)
        self.assertEqual((r['status'], r['actual'], r['hits']), ('final', 1, 0))
        self.assertEqual((r['false_alarms'], r['misses']), (1, 1))
        self.assertEqual(r['matches'], [
            dict(predicted=200, actual=11, error_s=-189, status='wrong')])
        for x in [140, 200, 260]:
            r = score('next', 10, 500, [200], [x], x)
            self.assertEqual((r['status'], r['hits']), ('final', 1))
        self.assertEqual(score('next', 10, 500, [200], [261], 261)['hits'], 0)

    def test_next_timeout_needs_full_coverage(self):
        r = score('next', 10, 200, [200], [260], 259)
        self.assertEqual((r['status'], r['false_alarms']), ('pending', 0))
        self.assertIsNone(r['precision'])
        r = score('next', 10, 200, [200], [], 260)
        self.assertEqual((r['status'], r['false_alarms'], r['actual']), ('final', 1, 0))
        self.assertIsNone(r['recall'])
        self.assertEqual(r['precision'], 0)

    def test_malformed_predictions(self):
        for model, targets in [('unknown', []), ('next', []), ('next', [10]),
                               ('next', [100, 200]), ('daily', [300])]:
            with self.assertRaises(ValueError):
                score(model, 10, 300, targets, [], 500)


if __name__ == '__main__':
    unittest.main()
