"""Read-only Solana v1 channels. Coverage is confined to the known receiving ATAs.

One row per signature, not per leg. Unknown routes, unchecked activity and the
indirect JUP/PUMP attributions are candidates only. They cannot train clocks
or be treated as negative evidence. 'paid' is terminal pool input, not the
source cost of a multi-hop swap. A mixed-unit split has no aggregate price.
"""
from decimal import Decimal

WATCH = {
    'RAY': {'HQizfg8T6SvFiMvRqbcxFi5mhUzAf5K57SSsyqwVVzvx': 'PNLCQcVCD26aC7ZWgRyr5ptfaR7bBrWdTFgRWwu2tvF'},
    'MNDE': {'2aTn8J7HF9pfqT7SgSw7PTNkTdYj3k5CFri5HBP2vjGn': 'BBaQsiRo744NAYaqL3nKRfgeJayoqVicEQsEnLpfsJ6x'},
    'JUP': {'DpVH8xQZ4aapxwZ6KW9nuEUs9zEePa8HQvXny9Ajj93T': '6tZT9AUcQn4iHMH79YZEXSy55kDLQ4VbA3PMtfLVNsFX'},
    'PUMP': {
        '7rGfGqbxRH5GaVW7q3FoELfJ2qYF4wqKRtgmKysD7Zuu': '2ifjKjqtETDeHXKsrRxeKWUuwUtXxNS4HepT6eftj6Qz',
        '78TsNCAkm7iZvsjN3Df1pevrkymCGbP8xeMsVrPHJK4Z': '78hoB7emUo7zF5kdNf9TFxzpLRKCy8Jgft5cu69Byuax',
    },
}
SYMBOLS = tuple(WATCH)
MINT = {
    'RAY': '4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R',
    'MNDE': 'MNDEFzGvMt87ueuHvVU9VcTqsAP5b3fTGPsHuuPA5ey',
    'JUP': 'JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN',
    'PUMP': 'pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn',
}
RAY_ROUTE = 'routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS'
RAY_AMM = '675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8'
JUP_ROUTE = 'JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4'
PRO_ROUTE = 'proVF4pMXVaYqmy4NjniPh4pqKNfMmsihgd4wdkCX3u'
SYSTEM = '11111111111111111111111111111111'
SPL = {'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA', 'TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb'}
PAGE = 1000
MAX_PAGES = 4
MAX_RECEIPTS = 8

# Solana rows in buyback-research-dataset-v1 pools.csv. No external files at runtime.
# pool => (program, terminal input unit, input vault, target vault)
POOLS = {
    'JUP': {
        '4bKZ2XX8zJNiRZm9cyHFD83D8S9VrLaB1FchZujvdiu7': ('SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn', 'WETH',
            'Z3jgEqm4UqbG4ws1o1x1RbU4F5Zc79DSbSFEGuXus1i', '5tPeeFqecG9jccbY7H4uzDDXSvwhdYszg5XLPfyQtcJV'),
        'C2HFVHmwLJYPc3DN36khS39NudMdtPTmHUntUkrUQSWS': ('SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn', 'cbBTC',
            'PuvUCGw3n44ACzJeYBhJVhHDeKH3cqTRsWDoU9uFhBj', '5tPeeFqecG9jccbY7H4uzDDXSvwhdYszg5XLPfyQtcJV'),
        'C1MgLojNLWBKADvu9BHdtgzz1oZX4dZ5zGdGcgvvW8Wz': ('whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc', 'WSOL',
            '8MFbZEaXp8Ky8ufhZRgphgMgKVwsjhDhZtNqmEPcxvQK', 'HVJuVW2dRbZ2fynWEY2JK6Ak2YTfVpji73sHZMCqiXSb'),
        'EZVkeboWeXygtq8LMyENHyXdF5wpYrtExRNH9UwB1qYw': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'WSOL',
            '6pkA4kTvKqgiWDrcTVVcJ3N6GszDdK6QC1fxT6GcmEvc', '4wVRntu3HmKkRkRfYvLrovv41Tpm6yt66uNWB9TWgZjj'),
        'Eio6hAieGTAmKgfvbEfbnXke6o5kfEd74tqHm2Z9SFjf': ('LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo', 'WSOL',
            '5DaXj8PBS4D4FbYLuRnD7VcbTKLyZrfQiJ2L3B9eMd5m', '23n1iw2wJxo2SXF3rpj6kEK4RqErL4ax5AcMofVNFyk5'),
        '7T5BKFBFLGSgVBKKcBwrrUTHPtpVGvorKfmYuS4TzdfV': ('SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn', 'WSOL',
            '44GW6aFire4Fd72h4QqjenNKrQLjfnApHhWYXo3S1gvp', '5tPeeFqecG9jccbY7H4uzDDXSvwhdYszg5XLPfyQtcJV'),
    },
    'MNDE': {
        '7WKMDB6tgnaQPsY6GoXcWFiD92aGbzckxzvH1qP7C81c': ('LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo', 'USDC',
            'DygMgvSdpZmV7mvgwao8Q3j5Qe4WtD9pkC7uM54MhZAq', '72eqgqJdt7gPeoAdi1ZQKJrJ9km2CHeKSrRPxFavmRv1'),
        'vjHagYsgZwG9icyFLHu2xWHWdtiS5gfeNzRhDcPt5xq': ('9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP', 'mSOL',
            'GimsuZjYqMXM6xK6S3e9JpGvX6jaMPuNeR6s2piDESmy', '2LferrWvYWtHFfdkmixzt9g3aKa3yBNfgbRrP1CcWMMp'),
        'ByXmPDEzK68zV2werup4fhhhUPwXDWD1PWBqkXEdbQyi': ('whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc', 'WSOL',
            'HM4oc36nvZQPSpBL7te4737UkiJBSkmLcT9JKbiGYzAE', 'ABpPA65iXgjRUWkfvEhG4fxsfDWtkSvGHHFe7JCEdWs5'),
        '2kPA9XUuHUifcCYTnjSuN7ZrC3ma8EKPrtzUhC86zj3m': ('675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8', 'mSOL',
            'TuT7ftAgCQGsETei4Q4nMBwp2QLcDwKnixAEgFSBuao', 'F1zwWuPfYLZfLykDYUqu43A74TUsv8mHuWL6BUrwVhL7'),
        'BVXNG6BrL2Tn3NmppnMeXHjBHTaQSnSnLE99JKwZSWPg': ('whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc', 'mSOL',
            '4Qjvea5ZkYZoN1QLQDJ1rRxXyTj91ftkmoNDNCyTbC8t', '3yDn1MQeHSFf7U3n58BfaXejSjteUUkHBNyW68y6hfsj'),
    },
    'PUMP': {
        'BofA2ViUSudPBTUms2KRuG6AHNeMawjNfwqTJDgx5BKW': ('whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc', 'WSOL',
            'BkSYpPsv11UPDLonxBZf2mFndfuN2MrDwYt4gjDEnk8D', '2wcLHj441NnqiUon4LcmMo6dGAUqwEW84nfFKnfuTnPt'),
        '45ssPkUQs1ssbeDqxD2mZrMdJYAXF7GyQyhS5xDXuWC5': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'WSOL',
            'A5VBGEV5ghKGSNFLpSy83ePE1BMpd2hZ8BHxFafNBNf6', '48xDcrnnENiygxTXGu9KPAuew3xRkfyrfb5iU6BNFbQK'),
        'DHoHTziHqV78PYb72yoXD7r2acV4X8XNo3Fq9wYXYesb': ('SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn', 'USDC',
            '34WpFzQ1WE2nDLLEKJuvCXxapL7ak6CigJS8Ks5NDo5K', 'z75N5MpPZ2vFSFtSt13zwYtyB2R9QW99r3HiLaQdqNc'),
        'ESZBU1SBa6vtENjNW4ELqtsryrJS7DvfqAz74uySnRVx': ('SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn', 'WSOL',
            '44GW6aFire4Fd72h4QqjenNKrQLjfnApHhWYXo3S1gvp', 'z75N5MpPZ2vFSFtSt13zwYtyB2R9QW99r3HiLaQdqNc'),
        'HyA4ct7i4XvZsVrLyb5VJhcTP1EZVDZoF9fFGym16zcj': ('whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc', 'USDC',
            '5Mg2j1oUCfAWk2YcVirxyUA3js5zgHSyNFpsFACwBrxj', 'CWDi1WBqLTVTkGQNQBxTdLTHnfHwzH88x5ADjbUmKN6W'),
        'HEXeWK7CzigT7tU6Tvn4KCWVWdjcxQVaNy6KpXhLWDq1': ('SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn', 'USDT',
            'qZGfSMBqqCK7jFUdBDCVk7uHHgP67WDRD6kTt84gGK2', 'z75N5MpPZ2vFSFtSt13zwYtyB2R9QW99r3HiLaQdqNc'),
        '5YPxToTobawvkbn5rkWKYDhZqHf5v6LAtRLNPGiq6U2A': ('HpNfyc2Saw7RKkQd8nEL4khUcuPhQ7WwY1B2qjx8jxFq', 'WSOL',
            'GMswD1295kTvTr3EN4Nqr1Q7f3oqov261jrZZBnDZMoW', 'BEyX6Nwqj1wQqSJWEHK5ezKtNxatyrgGu1tbCLnLpNQt'),
        '2QDGj5BWMSNyEfmyDFx7eEvWWm4KujUPJ38Xdkntvxtd': ('LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo', 'WSOL',
            'HmWxXkWAewmza3qR7BvuHsREt6AufkXNQS9p1xpSXywv', '2CQgqef6fSMxXdv5nVUKmVHBsjjNijqebnttack8huCw'),
        'FkGgvNwKBMkDAWStXx7C9CbYiwTCHq2pFrkWHkvS9eJg': ('goonuddtQRrWqqn5nFyczVKaie28f3kDkHWkHtURSLE', 'USDC',
            '8iR3pQ7MSZidfu2mP2NtYmSq9prdz3u6mhbRmRbJcx6h', 'BUiRksN6oyCNeDqjPHvtWedVKWFQeiBo5Ft5HeucmTgw'),
    },
    'RAY': {
        '2AXXcN6oN9bBT5owwmTH53C7QHUXvhLeu718Kqt8rvY2': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'WSOL',
            '9Jgp8NpqEDFd5d3RQPfuRY7gMgRFByTNFmi68Ph1yvVb', 'Be1CFyoPAr8aBGxpvCPD2LD21hdz2vjYNq8EcypnmgGD'),
        '6UmmUiYoBjSrhakAobJw8BvkmJtDVxaeBtbt7rxWo1mg': ('675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8', 'USDC',
            'Eqrhxd7bDUCH3MepKmdVkgwazXRzY6iHhEoBpY7yAohk', 'FdmKUE4UMiJYFK5ogCngHzShuVKrFXBamPWcewDr31th'),
        'DVa7Qmb5ct9RCpaU7UTpSaf3GVMYz17vNVU67XpdCRut': ('675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8', 'USDT',
            '5GtSbKJEPaoumrDzNj4kGkgZtfDyUceKaHrPziazALC1', '3wqhzSB9avepM9xMteiZnbJw75zmTBDVmPFLTQAGcSMN'),
        'Enfoa5Xdtirwa46xxa5LUVcQWe7EUb2pGzTjfvU7EBS1': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'WSOL',
            '8R7h2i6br7zPZiTLtQTGgkNMGXY5tTrvEuFr9K246Kq', 'J9GDSMLWMSyRQP3RGdKjXBJjTf77TAJqBrF7QmqyzekT'),
        'AVs9TA4nWDzfPJE9gGVNJMVhcQy3V9PGazuz33BfG2RA': ('675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8', 'WSOL',
            '3mEFzHsJyu2Cpjrz6zPmTzP7uoLFj9SbbecGVzzkL1mJ', 'Em6rHi68trYgBFyJ5261A2nhwuQWfLcirgzZZYoRcrkX'),
        '61R1ndXxvsWXXkWSyNkCxnzwd3zUNB8Q2ibmkiLPC8ht': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'USDC',
            'JBGAcAQP59HrqWsvUF9pXyQjfSpL7ivH3uEt95t7KahY', 'EtjUEdstCK856io1ZNoGs9aamsjBJaSm6rmNYz5uTKqv'),
        'EgZ9WNbtccXHuhpw44FtyMFcLZySqsSDPMCaVANeeRxg': ('CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C', 'UTHR',
            'CCFXxqhN4KVrKTsQHViFodkXaEXVyN9SM88Ej2LobVS5', 'Ck4LfXzs5TQSAD9w9diqbDrsoGDoDBQaknqDuMQv2KW5'),
        '6gpZ9JkLoYvpA5cwdyPZFsDw6tkbPyyXM5FqRqHxMCny': ('675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8', 'mSOL',
            'BusJVbHEkJeYRpHkqCrt85d1LALS1EVcKRjqRFZtBSty', 'GM1CjxKixFkKpakxx5Lg9u3zYjXAK2Gr2pzoy1G88Td5'),
        '8GKgXyJhnWoWyvehznmR1fb8nyDa4yTNUG5irrTB3C6r': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'WSOL',
            '3iwpdqBYRMdrme64nvQKLk778853VuPQyNQWePDCbanU', 'DCdLzoqbT5oiSQKvVtTi1rex97PJW81jJzSQZniiLa4y'),
        '8GJBoSqTQPWsUb93sE7pCa5mJmQDRJ5DsbsUuULxrb8t': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'WSOL',
            'AmH2qb9qz5zE1aacqzWAGMpjvZ155xto64pxv8nPXwQQ', '9PWAhtKXMZETmoXxZ3HvyWCukbVjrRVXNeNTynzQAcPC'),
        '7DFVkReyQT52W1ocZ6Xuva1QSqa6KeGuk9boGALi9C4H': ('CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'USDC',
            '7YfFZkKLSrx5f7rAEGVUX43wm8rUYoWKL1aZbpZKo7Ka', '2ceDmqoxJZYFBBNdbvLh9a6bWEyUXuV8vXwpT69mF8rk'),
    },
}


def _signatures(rpc, ata, since, until):
    opts = dict(limit=PAGE, commitment='finalized')
    for _ in range(MAX_PAGES):
        page = rpc('getSignaturesForAddress', [ata, dict(opts)])
        if not isinstance(page, list):
            raise ValueError('Invalid signature page')
        for row in page:
            if row['err'] is not None:
                continue
            t = row['blockTime']
            if not isinstance(t, int):
                raise ValueError('Missing finalized blockTime')
            if since < t <= until:
                yield row
        if len(page) < PAGE or page[-1]['blockTime'] is not None and page[-1]['blockTime'] < since:
            return
        opts['before'] = page[-1]['signature']
    raise RuntimeError('Solana signature page budget exhausted, split the window')


def _balances(keys, meta):
    balances = {}
    for side, sign in [('preTokenBalances', -1), ('postTokenBalances', 1)]:
        for row in meta[side]:
            key = keys[row['accountIndex']]['pubkey']
            amount = row['uiTokenAmount']
            identity = (row['mint'], row['owner'], amount['decimals'])
            wallet = balances.setdefault(key, dict(identity=identity, delta=0))
            if wallet['identity'] != identity:
                raise ValueError('Account identity changed')
            wallet['delta'] += sign * int(amount['amount'])
    return balances


def _transfers(instructions):
    for i, ix in enumerate(instructions):
        parsed = ix.get('parsed') or {}
        if ix['programId'] in SPL and parsed.get('type') in ('transfer', 'transferChecked'):
            t = parsed['info']
            qty = t['amount'] if 'amount' in t else t['tokenAmount']['amount']
            yield i, (t['source'], t['destination'], int(qty), t.get('authority'))


def _sol_spend(owner, top, index, meta, moves):
    wraps = []
    for ix in top[:index]:
        parsed = ix.get('parsed') or {}
        if ix['programId'] == SYSTEM and parsed.get('type') == 'transfer':
            info = parsed['info']
            if info['source'] == owner:
                wraps.append(info)
    if len(wraps) != 1:
        return False
    spent = meta['preBalances'][0] - meta['postBalances'][0] - meta['fee']
    debit = sum(q for src, _, q, auth in moves.values()
                if src == wraps[0]['destination'] and auth == owner)
    return 0 < spent == debit <= wraps[0]['lamports']


def _ray_payment(route, owner, ata, gain, balances, moves):
    """Raydium v1 exact-input route: opcode, u64 input, u64 minimum."""
    raw = route['data']
    n = 0
    for c in raw:
        n = n * 58 + '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'.index(c)
    data = bytes(len(raw) - len(raw.lstrip('1'))) + n.to_bytes((n.bit_length()+7)//8, 'big')
    if len(data) != 17 or data[0] != 0 or gain < int.from_bytes(data[9:], 'little'):
        return False
    cost = int.from_bytes(data[1:9], 'little')
    path = list(moves.values())
    if not path or len(path) % 2 or not cost:
        return False
    src = path[0][0]
    if balances[src]['identity'][1] != owner or -balances[src]['delta'] != cost:
        return False
    for payment, delivery in zip(path[::2], path[1::2]):
        if (payment[0], payment[2], payment[3]) != (src, cost, owner):
            return False
        if balances[payment[1]]['delta'] != cost:
            return False
        vault, src, cost, auth = delivery
        if balances[vault]['identity'][1] != auth or -balances[vault]['delta'] != cost:
            return False
    return (src, cost) == (ata, gain)


def _legs(symbol, ata, instructions, moves, balances):
    legs = []
    for i, ix in enumerate(instructions):
        acc = set(ix.get('accounts', []))
        for pool, (program, unit, vin, vout) in POOLS[symbol].items():
            if ix['programId'] != program or not {pool, vin, vout} <= acc:
                continue
            height = ix['stackHeight']
            end = next((k for k in range(i + 1, len(instructions))
                        if instructions[k]['stackHeight'] <= height), len(instructions))
            pair = [(j, m) for j, m in moves.items() if i < j < end]
            if len(pair) != 2:
                continue
            (_, (_, a, paid, _)), (j, (b, dst, bought, authority)) = pair
            if (a, b) != (vin, vout):
                continue
            pv, ov = balances[vin], balances[vout]
            if not (pv['delta'] == paid > 0 and -ov['delta'] == bought > 0
                    and ov['identity'][0] == MINT[symbol] and ov['identity'][1] == authority):
                continue
            if dst != ata:
                if balances[dst]['delta'] or not any(
                        k > j and m[:2] == (dst, ata) for k, m in moves.items()):
                    continue
            legs.append(dict(pool=pool, program=program, cpi=i, unit=unit,
                             paid=format(Decimal(paid).scaleb(-pv['identity'][2]), 'f'),
                             bought_raw=bought, via=dst))
    return legs


def _decode(symbol, tx, event):
    meta, transaction = tx['meta'], tx['transaction']
    if (transaction['signatures'][0], tx['slot'], tx['blockTime']) != (
            event['tx'], event['block'], event['ts']) or meta['err'] is not None:
        raise ValueError('Signature, slot, timestamp or status mismatch')
    message = transaction['message']
    keys, top = message['accountKeys'], message['instructions']
    signers = {k['pubkey'] for k in keys if k['signer']}
    balances = _balances(keys, meta)
    credits = [(k, v) for k, v in WATCH[symbol].items()
               if k in balances and balances[k]['delta'] > 0
               and balances[k]['identity'][:2] == (MINT[symbol], v)]
    if not credits:
        return None
    if len(credits) != 1:
        return 'multiple_credits'
    ata, owner = credits[0]
    if symbol != 'JUP' and owner not in signers:
        return None
    if symbol == 'MNDE' and keys[0]['pubkey'] != owner:
        return None
    gain = balances[ata]['delta']
    event['extra'].update(ata=ata, owner=owner, received_raw=gain, decimals=balances[ata]['identity'][2])
    routers = {'RAY': {RAY_ROUTE}, 'MNDE': {JUP_ROUTE, PRO_ROUTE}}.get(symbol, {JUP_ROUTE})
    groups = [g for g in meta['innerInstructions'] or [] if top[g['index']]['programId'] in routers]
    if symbol == 'RAY' and not groups and any(
            x['programId'] == RAY_AMM and x.get('data') == '8' for x in top):
        return None  # AMM opcode 7 collects fees, not a purchase.
    if len(groups) != 1:
        return 'unmatched_route'
    index = groups[0]['index']
    instructions = groups[0]['instructions']
    moves = dict(_transfers(instructions))
    if sum(q for _, dst, q, _ in moves.values() if dst == ata) != gain:
        return 'delivery_mismatch'
    if symbol == 'MNDE' and not _sol_spend(owner, top, index, meta, moves):
        return 'unmatched_sol_debit'
    if symbol == 'RAY' and not _ray_payment(top[index], owner, ata, gain, balances, moves):
        return 'unmatched_debit'
    legs = _legs(symbol, ata, instructions, moves, balances)
    if (sum(l['bought_raw'] for l in legs) != gain
            or len({l['cpi'] for l in legs}) != len(legs)):
        return 'incomplete_pool_proof'
    for account in {l['via'] for l in legs} - {ata}:
        if sum(l['bought_raw'] for l in legs if l['via'] == account) != sum(
                q for src, dst, q, _ in moves.values() if (src, dst) == (account, ata)):
            return 'incomplete_forwarding'
    pools = sorted({l['pool'] for l in legs})
    event['extra'].update(outer=index, legs=legs, pools=pools)
    # A split is a single order. Never assign its entire size to one pool.
    if len(pools) == 1:
        event.update(pool=pools[0], unit=legs[0]['unit'],
                     paid=format(sum(Decimal(l['paid']) for l in legs), 'f'))
    if symbol in ('PUMP', 'JUP'):
        return 'linked_only'
    event['confidence'] = 'verified'
    return 'signed_swap'


def scan(symbol, rpc, since, until):
    """Scan (since, until]. Signature RPC errors propagate, never imply silence."""
    if until < since:
        raise ValueError('Reversed scan window')
    records = {}
    for ata in WATCH[symbol]:
        for row in _signatures(rpc, ata, since, until):
            h = row['signature']
            records[h] = dict(tx=h, ts=row['blockTime'], block=row['slot'], pool=None,
                              paid=None, unit=None, confidence='candidate', extra={'ata': ata})
    latest = sorted(records.values(), key=lambda e: (e['block'], e['tx']), reverse=True)
    result = []
    stop = False
    for i, event in enumerate(latest):
        reason = 'receipt_budget'
        if stop:
            reason = 'receipt_rpc_error'
        elif i < MAX_RECEIPTS:
            try:
                receipt = rpc('getTransaction', [event['tx'], dict(
                    encoding='jsonParsed', commitment='finalized', maxSupportedTransactionVersion=0)])
            except Exception:
                # A rate limit on one signature should not cause repeated retries.
                reason = 'receipt_rpc_error'
                stop = True
            else:
                try:
                    reason = _decode(symbol, receipt, event) if receipt else 'missing_receipt'
                except (ValueError, TypeError, IndexError, KeyError, AttributeError):
                    reason = 'invalid_receipt'
        if reason:
            event['extra']['reason'] = reason
            result.append(event)
    return list(reversed(result))
