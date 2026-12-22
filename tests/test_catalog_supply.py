"""Reproduce the local supply comparison using the archived disclosures."""
from datetime import date
import unittest

from scripts import catalog_supply as supply


class CatalogSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = supply.read(supply.OUT / 'supply-evidence.json')
        cls.rows = supply.build(date(2026, 12, 21), cls.sources)

    def test_evidence_is_complete_and_hash_checked(self):
        supply.check_sources(self.sources)
        refs = {s['sha256'] for row in self.rows.values() for s in row['sources']
                if s.get('response_path')}
        self.assertEqual(refs, {s['sha256'] for s in self.sources.values()})
        damaged = dict(self.sources['LINK'], sha256='0'*64)
        with self.assertRaises(ValueError):
            supply.check_sources({'LINK': damaged})

    def test_inclusive_start_and_end(self):
        for row in self.rows.values():
            self.assertEqual(row['start'], '2026-12-22')
            self.assertEqual(row['end'], '2027-12-21')
            self.assertTrue(row['label'] and row['note'] and row['sources'])
        self.assertEqual(supply.lock_expiry(date(2026, 12, 31), date(2027, 1, 1)), 48_900_000)
        self.assertIsNone(supply.lock_expiry(date(2027, 1, 1), date(2027, 1, 31)))

    def test_unknown_and_component_zero_are_distinct(self):
        for ticker in ('MKR', 'GMX', 'ORCA', 'COW'):
            self.assertIsNone(self.rows[ticker]['tokens'])
        for ticker in ('SKY', 'CLANKER', 'FOR', 'FLUID', 'JTO', 'KNC'):
            self.assertEqual(self.rows[ticker]['tokens'], 0)

    def test_edge_components_do_not_extend_beyond_their_schedule(self):
        self.assertEqual(self.rows['EDGE']['tokens_90'], 0)
        self.assertAlmostEqual(self.rows['EDGE']['tokens'], (100e6*265+300e6*82)/731)
        self.assertEqual(supply.edge(date(2026, 3, 31), date(2031, 3, 31)), 650_000_000)

    def test_rez_cliff_and_monthly_schedule(self):
        self.assertAlmostEqual(self.rows['REZ']['tokens'], 2e9*5/24)
        self.assertEqual(self.rows['REZ']['tokens_90'], 250e6)
        self.assertAlmostEqual(supply.renzo(date(2027, 2, 27), date(2027, 2, 28)), 2e9/24)
        self.assertEqual(supply.renzo(date(2027, 4, 30), date(2028, 4, 30)), 0)

    def test_projections_respect_disclosure_horizons(self):
        self.assertEqual(self.rows['LINK']['tokens'], 70_000_000)
        self.assertAlmostEqual(self.rows['TREE']['tokens'], 200e6*365/1461)
        self.assertAlmostEqual(self.rows['SDEX']['tokens_30'], (234375000*10+117187500*20)/365)
        self.assertEqual(supply.sdex(date(2027, 12, 31), date(2028, 12, 31)), 58_593_750)
        self.assertIsNone(supply.sdex(date(2032, 12, 31), date(2033, 1, 31)))


if __name__ == '__main__':
    unittest.main()
