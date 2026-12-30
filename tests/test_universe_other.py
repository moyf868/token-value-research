"""Offline tests using branches and optional research receipts for MOR/GONE."""
import csv
import gzip
import json
import os
import unittest
from decimal import Decimal
from pathlib import Path

from scripts.buyback_universe import other

RUNS = Path(__file__).resolve().parents[1] / 'research/buyback_paths/runs'
G = RUNS / '20261222T034145Z-38'
M = RUNS / '20261221T221012Z-26'


def payload(f):
    return json.loads(gzip.decompress(f.read_bytes()))['result']


def references(folder, symbol):
    with (folder / 'paths' / symbol / 'swaps.csv').open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def word(n):
    return '0x%064x' % n


class OtherScanners(unittest.TestCase):
    def test_silent_monad(self):
        calls = []

        def rpc(method, args):
            self.assertEqual(method, 'eth_call')
            calls.append(args)
            return word(100)
        self.assertEqual(other.scan('GONE', rpc, 100, 50100), [])
        self.assertEqual(len(calls), 4)
        self.assertEqual({int(a[1], 16) for a in calls}, {99, 50100})

    def test_missing_logs(self):
        def rpc(method, args):
            if method == 'eth_getLogs':
                self.assertLess(int(args[0]['toBlock'], 16)-int(args[0]['fromBlock'], 16), 95)
                return []
            return word(int(int(args[1], 16) >= 700))
        with self.assertRaisesRegex(ValueError, 'unmatched vault spend'):
            other.scan('GONE', rpc, 1, 2000)

    def test_missing_block(self):
        with self.assertRaisesRegex(ValueError, 'incomplete batch'):
            other.scan('GONE', lambda *_: None, 7000, 7010)

    def test_decreasing_counters(self):
        with self.assertRaisesRegex(ValueError, 'non-monotone'):
            other.scan('GONE', lambda m, a: word(7000-int(a[1], 16)), 1, 6800)

    def compare(self, row, event):
        self.assertEqual(event['confidence'], 'verified', event)
        self.assertEqual(row['tx'], event['tx'])
        self.assertEqual(int(row['unix']), event['ts'])
        self.assertEqual(row['pool'], event['pool'])
        self.assertEqual(row['input'], event['unit'])
        self.assertEqual(int(row['log']), event['extra']['swap_log'])
        self.assertEqual(Decimal(row['paid']), Decimal(event['paid']))

    @unittest.skipUnless((G/'raw/gone/0/rc.gz').exists(), 'Monad archives not installed')
    def test_historical_monad(self):
        refs = references(G, 'gone')
        lookup = {}
        for pattern in ('rpc/eth_getTransaction*.gz', '0/rc.gz', '0/hash.gz'):
            for f in (G/'raw/gone').glob(pattern):
                x = json.loads(gzip.decompress(f.read_bytes()))
                m, a = x['q']
                lookup[m, a[0]] = x['result']
        for row in refs:
            height = int(row['block'])
            rec = lookup['eth_getTransactionReceipt', row['tx']]

            def rpc(m, args):
                if m == 'eth_call':
                    k = 'mon_raw' if args[0]['data'] == '0x7ed42496' else 'amount_raw'
                    return word(int(row[k]) if int(args[1], 16) >= height else 0)
                if m == 'eth_getLogs':
                    a = args[0]
                    self.assertTrue(int(a['fromBlock'], 16) <= height <= int(a['toBlock'], 16))
                    self.assertLess(int(a['toBlock'], 16) - int(a['fromBlock'], 16), 95)
                    return [x for x in rec['logs'] if x['address'] == a['address']
                            and x['topics'][:1] == a['topics']]
                if m == 'eth_getBlockByNumber':
                    return dict(number=hex(height), hash=row['hash'], timestamp=hex(int(row['unix'])))
                return lookup[m, args[0]]
            event, = other.scan('GONE', rpc, height-12000, height+2000)
            self.compare(row, event)
        self.assertEqual(len(refs), 107)

    @unittest.skipUnless((M/'raw/networks/arb/mor/receipts').is_dir(), 'Arbitrum archives not installed')
    def test_historical_arbitrum(self):
        refs = references(M, 'mor')
        self.assertEqual(len(refs), 6520)
        if not os.environ.get('BUYBACK_REPLAY_ALL'):
            refs = refs[::250]+refs[-1:]
        for row in refs:
            rec = payload(M/'raw/networks/arb/mor/receipts'/(row['tx']+'.gz'))
            height = int(row['block'])

            def rpc(m, args):
                if m == 'eth_getLogs':
                    a = args[0]
                    return [x for x in rec['logs'] if x['address'] == a['address']
                            and x['topics'] == a['topics']]
                if m == 'eth_getBlockByNumber':
                    return dict(number=hex(height), hash=row['block_hash'], timestamp=hex(int(row['unix'])))
                self.assertEqual(m, 'eth_getTransactionReceipt')
                return rec
            event, = other.scan('MOR', rpc, height, height)
            self.compare(row, event)
            self.assertTrue(event['extra']['schedule_match'])
            if row is refs[-1]:
                rec['logs'] = [x for x in rec['logs'] if x['address'] != other.POOL]
                unknown, = other.scan('MOR', rpc, height, height)
                self.assertEqual(unknown['confidence'], 'candidate')
                self.assertIsNone(unknown['pool'])
