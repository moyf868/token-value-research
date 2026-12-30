"""Adversarial receipt checks plus an optional complete offline archive replay."""
import csv
import gzip
import json
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from scripts.buyback_universe import registry as reg


def pack(*values):
    return '0x' + ''.join('%064x' % (n % (1 << 256)) for n in values)


def synthetic():
    p = reg.PROJECTS['BILLD']
    tid, bh = pack(3), pack(2)
    h = dict(number='0x4', hash=bh, timestamp='0xa')
    info = dict(blockNumber='0x4', blockHash=bh, transactionIndex='0x2')
    t = dict(info, to=p.proxy, hash=tid, value='0x0',
             input='0xd7684d47' + pack(100, 10, 15, 0, 11)[2:])
    t['from'] = reg.ZERO
    r = dict(info, to=p.proxy, transactionHash=tid, status='0x1', logs=[])
    r['from'] = t['from']

    def log(addr, topics, data):
        r['logs'].append(dict(info, transactionHash=tid, logIndex=hex(len(r['logs'])),
                              address=addr, topics=topics, data=data))

    log(reg.PM, [reg.V4_SWAP, p.pool, pack(int(reg.ROUTER, 16))], pack(-90, 20, 1, 1, 0, 10000))
    for src, dst, amount in [(reg.PM, reg.ROUTE, 20), (reg.ROUTE, p.proxy, 20),
                             (p.proxy, reg.ZERO, 26)]:
        log(p.token, [reg.TRANSFER, pack(int(src, 16)), pack(int(dst, 16))], pack(amount))
    log(p.proxy, [reg.BUY], pack(int(p.token, 16), 100, 20))
    return h, t, r


class RegistryTests(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(len(reg.SYMBOLS), 24)
        self.assertEqual(len({p.pool for p in reg.PROJECTS.values()}), 24)
        self.assertFalse(set(reg.SYMBOLS) & {'SKY', 'AVNT', 'OLY'})

    def test_budget_and_inventory(self):
        h, t, r = synthetic()
        def rpc(method, params):
            return {'eth_getLogs': [r['logs'][-1]], 'eth_getTransactionReceipt': r,
                    'eth_getTransactionByHash': t, 'eth_getBlockByNumber': h}[method]
        row, = reg.scan('BILLD', rpc, 4, 4)
        self.assertEqual(row['paid'], '0.00000000000000009')
        self.assertEqual(row['extra']['gross'], '0.00000000000000002')
        self.assertEqual(row['extra']['burned'], '0.000000000000000026')
        self.assertEqual(row['idx'], 2)

    def test_bad_evidence(self):
        for failure in ('pool', 'block', 'transfer', 'duplicate', 'missing', 'removed', 'operator'):
            with self.subTest(failure=failure):
                h, t, r = synthetic()
                marker = r['logs'][-1]
                if failure == 'pool':
                    r['logs'][0]['topics'][1] = pack(1234)
                if failure == 'block':
                    h['hash'] = pack(1234)
                if failure == 'transfer':
                    r['logs'][1]['data'] = pack(19)
                if failure == 'operator':
                    t['value'] = '0x1'
                if failure == 'removed':
                    marker['removed'] = True
                if failure == 'missing':
                    r = None
                def rpc(method, params):
                    return {'eth_getLogs': [marker] * (2 if failure == 'duplicate' else 1),
                            'eth_getTransactionReceipt': r, 'eth_getTransactionByHash': t,
                            'eth_getBlockByNumber': h}[method]
                with self.assertRaises(ValueError):
                    reg.scan('BILLD', rpc, 4, 4)

    def test_full_local_replay(self):
        root = Path(__file__).resolve().parents[1] / 'research/buyback_paths/runs'
        batches = [root / '20261222T103742Z-46', root / '20261222T111807Z-48']
        if not all((batch / 'raw/orders').is_dir() for batch in batches):
            self.skipTest('Optional local archives unavailable')
        markers, trades = 0, 0
        for symbol in reg.SYMBOLS:
            with self.subTest(symbol=symbol):
                p = reg.PROJECTS[symbol]
                batch = next(b for b in batches if (b / 'paths' / symbol.lower()).is_dir())
                logs, results = {}, {}
                for path in (batch / 'raw/orders').glob('*-' + symbol + '/*.gz'):
                    data = json.loads(gzip.decompress(path.read_bytes()))['results']
                    for h, t, r in zip(data[::4], data[1::4], data[2::4]):
                        results['eth_getBlockByNumber', h['number']] = h
                        results['eth_getTransactionByHash', t['hash']] = t
                        results['eth_getTransactionReceipt', t['hash']] = r
                        logs[t['hash']] = next(x for x in r['logs'] if x['address'] == p.proxy
                                               and x['topics'] == [reg.BUY])

                def rpc(method, params):
                    if method == 'eth_getLogs':
                        self.assertEqual(params[0]['address'], p.proxy)
                        self.assertEqual(params[0]['topics'], [reg.BUY])
                        return list(logs.values())
                    return results[method, params[0]]

                rpc.batch = lambda queries: [rpc(m, a) for m, a in queries]
                output = reg.scan(symbol, rpc, 0, 10**8)
                with (batch / 'paths' / symbol.lower() / 'swaps.csv').open(encoding='utf-8-sig') as f:
                    expected = {x['tx']: x for x in csv.DictReader(f)}
                self.assertEqual(set(expected), {x['tx'] for x in output})
                for actual in output:
                    ref = expected[actual['tx']]
                    self.assertEqual(actual['pool'], ref['pool_id'])
                    self.assertEqual(actual['unit'], ref['input'])
                    self.assertEqual(actual['extra']['swap_log'], int(ref['log']))
                    self.assertEqual(Decimal(actual['paid']), Decimal(ref['paid']))
                    self.assertEqual(actual['block_hash'], ref['hash'])
                    self.assertEqual(actual['block'], int(ref['block']))
                    self.assertEqual(actual['idx'], int(ref['tx_index']))
                    ts = datetime.fromisoformat(ref['utc'].replace('Z', '+00:00')).timestamp()
                    self.assertEqual(actual['ts'], int(ts))
                markers += len(logs)
                trades += len(output)
        self.assertEqual((markers, trades), (1646, 1642))
