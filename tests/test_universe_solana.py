"""Offline tests of the Solana scanner using minimal parsed RPC receipts."""
import unittest
from unittest.mock import patch

from scripts.buyback_universe import solana as sol


def sig(t, h='sig', err=None):
    return dict(signature=h, slot=t+100, blockTime=t, err=err)


def fixture(symbol):
    ata, owner = next(iter(sol.WATCH[symbol].items()))
    pool, (pid, unit, vin, vout) = next(
        (p, v) for p, v in sol.POOLS[symbol].items() if v[1] == 'WSOL')
    accounts = [owner, ata, vin, vout, 'source']
    keys = [dict(pubkey=key, signer=key == owner) for key in accounts]

    def balances(values):
        out = []
        for i, n in enumerate(values, 1):
            target = i in (1, 3)
            decimals = 6 if target and symbol != 'MNDE' else 9
            out.append(dict(accountIndex=i, owner=owner if i in (1, 4) else 'vault',
                            mint=sol.MINT[symbol] if target else 'WSOL',
                            uiTokenAmount=dict(amount=str(n), decimals=decimals)))
        return out

    def move(src, dst, amount, auth):
        info = dict(source=src, destination=dst, amount=str(amount), authority=auth)
        return dict(programId=sorted(sol.SPL)[0], stackHeight=3, parsed=dict(type='transfer', info=info))

    ins = [dict(programId=pid, stackHeight=2, accounts=[pool, vin, vout]),
           move('source', vin, 1, owner), move(vout, ata, 2, 'vault')]
    route = dict(programId=sol.JUP_ROUTE)
    if symbol == 'RAY':
        n = 1 << 120  # opcode 0, input 1, minimum 0
        data = ''
        while n:
            n, digit = divmod(n, 58)
            data = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'[digit] + data
        route = dict(programId=sol.RAY_ROUTE, data='1' + data)
    wrap = dict(programId=sol.SYSTEM, parsed=dict(type='transfer', info=dict(
        source=owner, destination='source', lamports=1)))
    meta = dict(err=None, preBalances=[5020], postBalances=[19], fee=5000,
                preTokenBalances=balances([1, 4, 12, 5]), postTokenBalances=balances([3, 5, 10, 4]),
                innerInstructions=[dict(index=1, instructions=ins)])
    msg = dict(accountKeys=keys, instructions=[wrap, route])
    return dict(blockTime=10, slot=110, transaction=dict(signatures=['sig'], message=msg), meta=meta)


def scan(symbol, receipt):
    def rpc(method, params):
        if method == 'getSignaturesForAddress':
            return [sig(11), sig(10), sig(10, 'bad', err='failed'), sig(9)]
        if method == 'getTransaction':
            return receipt
        raise AssertionError(method)
    return sol.scan(symbol, rpc, 9, 10)


class SolanaTests(unittest.TestCase):
    def test_v1_attribution_and_boundaries(self):
        self.assertEqual(set(sol.SYMBOLS), {'JUP', 'PUMP', 'MNDE', 'RAY'})
        for symbol in sol.SYMBOLS:
            with self.subTest(symbol=symbol):
                event, = scan(symbol, fixture(symbol))
                self.assertEqual(event['paid'], '0.000000001')
                self.assertEqual(event['unit'], 'WSOL')
                self.assertEqual(event['ts'], 10)
                self.assertIn(event['pool'], sol.POOLS[symbol])
                self.assertEqual(event['confidence'],
                                 'verified' if symbol in ('RAY', 'MNDE') else 'candidate')

    def test_disallow_ambiguous_or_mismatched_proofs(self):
        for scenario in ('pool', 'vault', 'cpi', 'debit', 'signature', 'failed'):
            rec = fixture('MNDE')
            meta = rec['meta']
            ix = meta['innerInstructions'][0]['instructions']
            if scenario == 'pool':
                ix[0]['accounts'][0] = 'not-that-pool'
            if scenario == 'vault':
                meta['preTokenBalances'][2]['uiTokenAmount']['amount'] = '13'
            if scenario == 'cpi':
                ix[2]['stackHeight'] = 2
            if scenario == 'debit':
                meta['postBalances'][0] = 17
            if scenario == 'signature':
                rec['transaction']['signatures'][0] = 'other'
            if scenario == 'failed':
                meta['err'] = 'error'
            event, = scan('MNDE', rec)
            self.assertIsNone(event['pool'], scenario)
            self.assertEqual(event['confidence'], 'candidate', scenario)
        rec = fixture('RAY')
        rec['transaction']['message']['instructions'][1]['data'] = '1'
        self.assertEqual(scan('RAY', rec)[0]['confidence'], 'candidate')

    def test_known_fee_collection_and_unsigned_activity(self):
        rec = fixture('RAY')
        rec['transaction']['message']['instructions'][1] = dict(programId=sol.RAY_AMM, data='8')
        self.assertEqual(scan('RAY', rec), [])
        rec = fixture('MNDE')
        rec['transaction']['message']['accountKeys'][0]['signer'] = False
        self.assertEqual(scan('MNDE', rec), [])

    def test_budget_and_errors(self):
        calls = []

        def rpc(method, params):
            if method == 'getSignaturesForAddress':
                return [sig(i, str(i)) for i in range(29, 0, -1)]
            calls.append(params[0])
            return None

        events = sol.scan('PUMP', rpc, 0, 29)
        self.assertEqual(len(events), 29)  # signatures deduped across ATAs
        self.assertEqual(len(calls), sol.MAX_RECEIPTS)
        self.assertTrue(all(e['confidence'] == 'candidate' and not e['pool'] for e in events))
        with patch.object(sol, 'PAGE', 29):
            with self.assertRaises(RuntimeError):
                sol.scan('RAY', rpc, 0, 29)

        def throttled(method, params):
            if method == 'getSignaturesForAddress':
                return [sig(2, 'new'), sig(1, 'old')]
            calls.append(params[0])
            raise TimeoutError()

        calls.clear()
        events = sol.scan('RAY', throttled, 0, 2)
        self.assertEqual(calls, ['new'])
        self.assertTrue(all(e['extra']['reason'] == 'receipt_rpc_error' for e in events))
        with self.assertRaises(ValueError):
            sol.scan('JUP', lambda m, p: None, 0, 2)

    def test_paging(self):
        def rpc(method, params):
            if method == 'getTransaction':
                return None
            if 'before' not in params[1]:
                return [sig(3, 'a'), sig(2, 'b')]
            self.assertEqual(params[1]['before'], 'b')
            return [sig(2, 'c'), sig(0, 'd')]
        with patch.object(sol, 'PAGE', 2):
            events = sol.scan('RAY', rpc, 1, 3)
            self.assertEqual([e['tx'] for e in events], ['b', 'c', 'a'])


if __name__ == '__main__':
    unittest.main()
