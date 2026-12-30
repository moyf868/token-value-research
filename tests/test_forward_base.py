"""Offline Base adapter checks against the original 93 receipts, no live RPC."""
import csv
import gzip
import json
import unittest
from pathlib import Path

from scripts.buyback_forward import base

ARCHIVE = (Path(__file__).resolve().parents[1] / 'research/buyback_paths/runs'
           / '20261222T012109Z-33')


def _rows(name):
    with (ARCHIVE / 'paths/avnt' / (name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


class _Rpc:
    def __init__(self, rows):
        self.receipts, self.headers, self.logs = {}, {}, []
        for row in rows:
            self.headers[int(row['block'])] = dict(hash=row['hash'], timestamp=hex(int(row['unix'])))
            for k in ('tx', 'claim', 'approval'):
                tx = row[k]
                with gzip.open(ARCHIVE / 'raw/networks/base' / (tx+'.gz')) as f:
                    receipt = json.load(f)['result']
                self.receipts[tx] = receipt
                self.logs.extend(receipt['logs'])

    def block(self, n):
        return self.headers[n]

    def __call__(self, method, args):
        value, = args
        if method == 'eth_getTransactionReceipt':
            return self.receipts[value]
        if method != 'eth_getLogs':
            raise AssertionError(method)
        lo, hi = int(value['fromBlock'], 16), int(value['toBlock'], 16)
        return [r for r in self.logs if r['address'] == value['address']
                and lo <= int(r['blockNumber'], 16) <= hi
                and r['topics'][:len(value['topics'])] == value['topics']]


@unittest.skipUnless((ARCHIVE / 'raw/networks/base').exists(), 'requires local study archive')
class BaseEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = _rows('transactions')
        cls.rpc = _Rpc(cls.rows)

    def test_every_terminal_leg_and_route(self):
        result = base.scan('AVNT', self.rpc, min(self.rpc.headers), max(self.rpc.headers))
        self.assertEqual(len(result), 93)
        self.assertEqual(sum(x['pool'] == base.PRIMARY for x in result), 92)
        legs = {(x['tx'], str(l['log_index'])): (l['pool'], l['unit'], str(l['paid_raw']))
                for x in result for l in x['extra']['legs']}
        reference = {(l['tx'], l['log']): (l['pool'], l['input'], l['paid_raw']) for l in _rows('swaps')}
        self.assertEqual(legs, reference)
        for x, row in zip(result, self.rows):
            self.assertEqual((x['tx'], x['block'], x['ts'], x['idx'], x['block_hash']),
                             (row['tx'], int(row['block']), int(row['unix']), int(row['tx_index']), row['hash']))
            for k in ('claim', 'approval', 'executor'):
                self.assertEqual(x['extra'][k], row[k])

    def test_payment_only_window_and_alternate_route(self):
        row = next(r for r in self.rows if r['tx'].startswith('0xf98319d7'))
        n = int(row['block'])
        x, = base.scan('AVNT', self.rpc, n, n)
        self.assertNotIn(base.PRIMARY, x['extra']['pools'])
        self.assertEqual(len(x['extra']['legs']), 2)
        self.assertEqual(base.scan('AVNT', self.rpc, n-1, n-1), [])

    def test_missing_proofs_fail_closed(self):
        n = int(self.rows[0]['block'])
        for name in (base.CLAIM, base.APPROVE):
            rpc = _Rpc(self.rows[:1])
            rpc.logs = [r for r in rpc.logs if not r['topics'] or r['topics'][0] != name]
            with self.assertRaisesRegex(ValueError, 'claim/approval'):
                base.scan('AVNT', rpc, n, n)
        rpc = _Rpc(self.rows[:1])
        rpc.headers[n]['hash'] = '0x0'
        with self.assertRaisesRegex(ValueError, 'noncanonical'):
            base.scan('AVNT', rpc, n, n)
        for k in ('from', 'to'):
            rpc = _Rpc(self.rows[:1])
            rpc.receipts[self.rows[0]['tx']][k] = base.DEAD
            with self.assertRaisesRegex(ValueError, 'route changed'):
                base.scan('AVNT', rpc, n, n)

    def test_missing_transfer_cannot_be_a_swap(self):
        rpc = _Rpc(self.rows[:1])
        rec = rpc.receipts[self.rows[0]['tx']]
        rec['logs'] = [r for r in rec['logs'] if r['address'] != base.AVNT]
        with self.assertRaisesRegex(ValueError, 'dead'):
            base.scan('AVNT', rpc, min(rpc.headers), max(rpc.headers))

    def test_unrecognized_split_is_not_a_primary_miss(self):
        row = next(r for r in self.rows if int(r['legs']) > 1)
        rpc = _Rpc([row])
        rec = rpc.receipts[row['tx']]
        swap = next(x for x in rec['logs'] if x['topics'] and x['topics'][0] in base.SWAPS
                    and x['address'] == base.PRIMARY)
        swap['topics'][0] = '0x' + '0' * 64
        with self.assertRaisesRegex(ValueError, 'unallocated'):
            base.scan('AVNT', rpc, min(rpc.headers), max(rpc.headers))
