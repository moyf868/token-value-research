"""Offline coverage for the local buyback-catalog quotes."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import catalog_market as market


class CatalogMarketTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id='sky', symbol='sky', current_price=.25, total_supply=100,
                        circulating_supply=40, market_cap=10, max_supply=120,
                        fully_diluted_valuation=30, last_updated='2026-12-20T22:08:00Z')

    def test_same_symbol_different_contract(self):
        _, platform, address = market.ASSETS['EDGE']
        record = dict(id='edgex', symbol='edge', platforms={platform: address})
        self.assertTrue(market.valid_identity('EDGE', record))
        self.assertFalse(market.valid_identity('EDGE', {**record, 'id': 'definitive'}))
        self.assertFalse(market.valid_identity('EDGE', {**record, 'platforms': {'base': address}}))
        self.assertFalse(market.valid_identity('EDGE', {**record, 'platforms': {platform: '0x0'}}))
        _, platform, address = market.ASSETS['JTO']
        jto = dict(id='jito-governance-token', symbol='jto', platforms={platform: address.lower()})
        self.assertFalse(market.valid_identity('JTO', jto))

    def test_market_basis_and_migration(self):
        sky = market.quote('SKY', self.row, {})['market']
        self.assertEqual(25, sky['remaining_supply_fdv'])
        self.assertEqual(30, sky['fully_diluted_valuation'])
        self.assertIsNone(sky['original_cap_fdv'])
        with self.assertRaises(ValueError):
            market.quote('MKR', self.row, {})
        mkr = dict(self.row, symbol='mkr', id='maker', market_cap=0, circulating_supply=0)
        quote = market.quote('MKR', mkr, {})['market']
        self.assertIsNone(quote['market_cap'])
        self.assertIsNone(quote['circulating_supply'])
        self.assertEqual(25, quote['remaining_supply_fdv'])

    def test_for_contract_and_non_self_reported_supply(self):
        cmc = {'data': dict(id=4118, symbol='FOR', name='ForTube',
                            latestUpdateTime=self.row['last_updated'], selfReportedCirculatingSupply=1000,
                            statistics=dict(price=.1, circulatingSupply=40, totalSupply=100, marketCap=4),
                            platforms=[dict(contractChainId=1, contractAddress=market.ASSETS['FOR'][2])])}
        self.assertEqual(market.fortube_row(cmc)['circulating_supply'], 40)
        cmc['data']['platforms'][0]['contractAddress'] = '0x0'
        with self.assertRaises(ValueError):
            market.fortube_row(cmc)

    def test_offline_fallback_hash_and_time(self):
        with tempfile.TemporaryDirectory() as td, patch.object(market, 'OUT', Path(td)):
            source_bytes = json.dumps([self.row]).encode()
            digest = hashlib.sha256(source_bytes).hexdigest()
            source = dict(sha256=digest, retrieved_at='2026-12-20T23:00:00Z', url='https://example.org/markets')
            proof = market.OUT / 'raw' / f'market-{digest}.json'
            proof.parent.mkdir()
            proof.write_bytes(source_bytes)
            old = market.quote('SKY', self.row, source)
            cached = market.fallback('SKY', old, 'new', 'offline')
            self.assertEqual(cached['market'], old['market'])
            self.assertEqual(cached['sources'][0]['status'], 'cached')
            for key in source:
                self.assertEqual(cached['sources'][0][key], source[key])
            proof.write_bytes(b'[]')
            missing = market.fallback('SKY', old, 'new', 'offline')
            self.assertEqual(missing['sources'][0]['status'], 'missing')
            self.assertFalse(missing['market'])
