"""Offline read-only event tests. Fixtures require no archive or credentials."""
import unittest

from scripts.buyback_forward import eth as e


def words(*values):
    return '0x' + ''.join('%064x' % (n % 2**256) for n in values)


class Sample:
    def __init__(self, symbol):
        self.identity = dict(transactionHash='0xabc', blockHash='0xdef',
                             blockNumber='0x10', transactionIndex='0xa')
        self.logs = []
        self.block = dict(number='0x10', hash='0xdef', timestamp='0x800')
        self.receipt = dict(self.identity, logs=self.logs, status='0x1')
        self.calls = {}
        if symbol == 'SKY':
            p = 3300 * 10**18
            a, b = 10000000 * 10**18, 1000000 * 10**18
            got = a*997*p // (b*1000 + 997*p)
            self.transfer(e.USDS, e.FLAPPER, e.SKY_POOL, p)
            self.transfer(e.SKY, e.SKY_POOL, e.RECEIVER, got)
            self.log(e.SKY_POOL, [e.SYNC], a-got, b+p+3)
            self.log(e.SKY_POOL, [e.V2_SWAP, words(int(e.FLAPPER, 16)), words(int(e.RECEIVER, 16))],
                     0, p+3, got, 0)
            self.log(e.FLAPPER, [e.EXEC], p, got)
            self.log(e.SPLITTER, [e.KICK], 6000*10**45, p, 2700*10**18)
        else:
            self.log(e.MANAGER, [e.V4_SWAP, e.OLY_POOL, words(int(e.ROUTER, 16))],
                     -995*10**14, 200, 1, 1, 1, 10000)
            self.transfer(e.OLY, e.MANAGER, e.BURNER, 200)
            self.transfer(e.OLY, e.BURNER, e.ZERO, 205)
            self.log(e.BURNER, [e.BURNED, words(int(e.OLY, 16))], 205)
            self.log(e.BURNER, [e.BUY_AND_BURN, words(200)])

    def log(self, address, topics, *data):
        self.logs.append(dict(self.identity, address=address, topics=topics,
                              data=words(*data), logIndex=hex(len(self.logs))))

    def transfer(self, token, sender, receiver, amt):
        self.log(token, [e.TRANSFER, words(int(sender, 16)), words(int(receiver, 16))], amt)

    def __call__(self, method, args):
        if method == 'eth_getLogs':
            q, = args
            return [l for l in self.logs if l['address'] == q['address']
                    and l['topics'][:1] == q['topics']
                    and int(q['fromBlock'], 16) <= 16 <= int(q['toBlock'], 16)]
        if method == 'eth_getBlockByNumber':
            return self.block
        if method == 'eth_getTransactionReceipt':
            return self.receipt
        if method == 'eth_call' and args[1] == '0x10':
            return self.calls[args[0]['data']]
        raise AssertionError(method)

    def batch(self, queries):
        return [self(*q) for q in queries]


class EthForwardTests(unittest.TestCase):
    def test_sky_receipt_and_pool_donation(self):
        rpc = Sample('SKY')
        self.assertEqual(e.scan('SKY', rpc, 1, 15), [])
        row, = e.scan('SKY', rpc, 16, 16)
        self.assertEqual((row['ts'], row['idx'], row['paid'], row['unit'], row['pool']),
                         (2048, 10, '3300', 'USDS', e.SKY_POOL))
        rpc.logs[2]['data'] = words(1, 2)
        with self.assertRaises(ValueError):
            e.scan('SKY', rpc, 16, 16)

    def test_oly_exact_payment_and_inventory_burn(self):
        rpc = Sample('OLY')
        row, = e.scan('OLY', rpc, 1, 99)
        self.assertEqual((row['paid'], row['unit'], row['pool']), ('0.0995', 'ETH', e.OLY_POOL))
        self.assertEqual(row['extra']['received'], '0.0000000000000002')
        rpc.logs.pop()  # A burn without BuyAndBurnExecuted never counts.
        self.assertEqual(e.scan('OLY', rpc, 1, 99), [])

    def test_wrong_pool_or_unverified_header_raises(self):
        rpc = Sample('OLY')
        rpc.logs[0]['topics'][1] = words(5)
        with self.assertRaises(ValueError):
            e.scan('OLY', rpc, 1, 99)
        rpc = Sample('SKY')
        rpc.block['hash'] = '0xbbb'
        with self.assertRaises(ValueError):
            e.scan('SKY', rpc, 1, 99)

    def test_sky_params_are_block_pinned_and_follow_route(self):
        rpc = Sample('SKY')
        rpc.calls = {'0xb0b8579b': words(2119), '0xa4dff0a2': words(1337),
                     '0x44df8e70': words(55*10**16), '0x581e5d7e': words(6000*10**45),
                     '0x5ca0d723': words(int(e.FLAPPER,16)), '0x957aa58c': words(1),
                     '0xa8aa1b31': words(int(e.SKY_POOL,16)), '0xf7260d3e': words(int(e.RECEIVER,16))}
        p = e.params('SKY', rpc, 16)
        self.assertEqual((p['last'], p['cooldown'], p['expected_paid']), (1337, 2119, '3300'))
        self.assertTrue(p['route_ok'])
        rpc.calls['0x5ca0d723'] = words(0)
        self.assertFalse(e.params('SKY', rpc, 16)['route_ok'])

    def test_oly_params_require_pool_key(self):
        rpc = Sample('OLY')
        rpc.calls = {'0x742bda20': words(43200), '0xbef52076': words(1337),
                     '0x02df9df1': words(10**17), '0x47ebe54d': words(int(e.LAUNCH,16)),
                     '0xc1773f84': words(int(e.OLY,16)), '0x2484f1a2': words(int(e.ROUTER,16)),
                     '0x683e76e0': words(0, int(e.OLY,16), 10000, 200, int(e.HOOK,16))}
        p = e.params('OLY', rpc, 16)
        self.assertEqual((p['last'], p['cooldown'], p['cap']), (1337, 43200, '0.1'))
        self.assertTrue(p['route_ok'])
        rpc.calls['0x683e76e0'] = words(0, int(e.OLY,16), 500, 200, int(e.HOOK,16))
        self.assertFalse(e.params('OLY', rpc, 16)['route_ok'])
