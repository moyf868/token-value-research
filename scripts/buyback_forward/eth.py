"""Ethereum mainnet, read-only receipt verification for the two v1 direct paths.

Mirrors the positive matches in research/buyback_paths/runs batches 30
(SKY resume_sky.py) and 41 (OLY match41.py). We verify receipt flows, not
full call traces. Unknown routes or inconsistent receipts stop the scan so
that a caller cannot advance its cursor past unverified evidence.
"""
ZERO = '0x' + '0' * 40
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

SKY = '0x56072c95faa701256059aa122697b133aded9279'
USDS = '0xdc035d45d973e3ec169d2276ddab16f1e407384f'
SPLITTER = '0xbf7111f13386d23cb2fba5a538107a73f6872bcf'
VOW = '0xd889477102e8c4a857b78fcc2f134535176ec1fc'
FLAPPER = '0x374d9c3d5134052bc558f432afa1df6575f07407'
RECEIVER = '0xbe8e3e3618f7474f8cb1d074a26affef007e98fb'
SKY_POOL = '0x2621cc0b3f3c079c1db0e80794aa24976f0b9e3c'
EXEC = '0xffacc3c568d281ed9c440365e37ddd4f3cc5ce8e5ccac4b1c3b178f10c5531f3'
KICK = '0xe6dde59cbc017becba89714a037778d234a84ce7f0a137487142a007e580d609'
V2_SWAP = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SYNC = '0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1'

OLY = '0x114c7f70be175b1c5a1740eabb8d33bb6dc8b675'
BURNER = '0x04d414559ca346e002ab39ea2884142e44cabe57'
LAUNCH = '0x1fcffcd9842e8e5834ab13a1309116425bb7d236'
ROUTER = '0x4c82d1fbfe28c977cbb58d8c7ff8fcf9f70a2cca'
HOOK = '0x8301a6b5ef08596e7455a6595502512298b31fcc'
MANAGER = '0x000000000004444c5dc75cb358380d2e3de08a90'
OLY_POOL = '0xddf0d866aead57acd0f1e78094eaf2fe480f63452f64a70cad02ec238ece81bb'
V4_SWAP = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
BUY_AND_BURN = '0x672f815954347374520da5fb80563074c6c1a69654ce3d5b7c011428fa2cf7ff'
BURNED = '0xfd38818f5291bf0bb3a2a48aadc06ba8757865d1dabd804585338aab3009dcb6'
MARKERS = {'SKY': (FLAPPER, EXEC), 'OLY': (BURNER, BUY_AND_BURN)}


def _amount(wei):
    return ('%d.%018d' % divmod(wei, 10**18)).rstrip('0').rstrip('.')


def _words(data):
    if not data.startswith('0x') or len(data) % 64 != 2:
        raise ValueError('Malformed ABI response')
    return tuple(int(data[i:i+64], 16) for i in range(2, len(data), 64))


def _topic(address):
    return '0x' + address[2:].zfill(64)


def _many(rpc, queries):
    answers = (rpc.batch(queries) if hasattr(rpc, 'batch')
               else [rpc(method, args) for method, args in queries])
    if len(answers) != len(queries) or any(x is None for x in answers):
        raise ValueError('Incomplete Ethereum evidence batch')
    return answers


def params(symbol, rpc, block):
    """Read cooldown and identity at the same block as the scan checkpoint."""
    def calls(requests):
        return _many(rpc, [('eth_call', [{'to': a, 'data': d}, hex(block)]) for a, d in requests])

    if symbol == 'SKY':
        # hop(), zzz(), burn(), kbump(), flapper(), live(), pair(), receiver()
        values = calls([(SPLITTER, '0xb0b8579b'), (SPLITTER, '0xa4dff0a2'),
                        (SPLITTER, '0x44df8e70'), (VOW, '0x581e5d7e'),
                        (SPLITTER, '0x5ca0d723'), (SPLITTER, '0x957aa58c'),
                        (FLAPPER, '0xa8aa1b31'), (FLAPPER, '0xf7260d3e')])
        gap, last, burn, bump, buyer, live, pair, recipient = (int(x, 16) for x in values)
        lot = burn * bump // 10**45  # Splitter.kick: RAD → WAD
        ok = (live == 1 and lot > 0 and buyer == int(FLAPPER, 16)
              and pair == int(SKY_POOL, 16) and recipient == int(RECEIVER, 16))
        return dict(cooldown=gap, last=last, source='Splitter.hop/zzz/burn + Vow.kbump',
                    route_ok=ok, expected_paid=_amount(lot))
    if symbol != 'OLY':
        raise ValueError(symbol)
    # intervalBetweenBurns(), lastBurnTs(), swapCap(), launchManager(), oly(),
    # v4Router(), getPoolKey(). The cap is before incentives and partial fills.
    values = calls([(BURNER, '0x742bda20'), (BURNER, '0xbef52076'),
                    (BURNER, '0x02df9df1'), (BURNER, '0x47ebe54d'),
                    (BURNER, '0xc1773f84'), (BURNER, '0x2484f1a2'),
                    (LAUNCH, '0x683e76e0')])
    gap, last, cap, launch, token, router = (int(x, 16) for x in values[:-1])
    key = _words(values[-1])
    ok = (launch == int(LAUNCH, 16) and token == int(OLY, 16) and router == int(ROUTER, 16)
          and key == (0, int(OLY, 16), 10000, 200, int(HOOK, 16)) and cap > 0)
    return dict(cooldown=gap, last=last, source='OLY.intervalBetweenBurns/lastBurnTs',
                route_ok=ok, cap=_amount(cap))


def _idx(log):
    return int(log['logIndex'], 16)


def _one(logs, address, sig, *topics):
    found = [l for l in logs if l['address'].lower() == address and
             [t.lower() for t in l['topics'][:1+len(topics)]] == [sig, *topics]]
    if len(found) != 1:
        raise ValueError('Expected one %s event at %s, got %d' % (sig[:10], address, len(found)))
    return found[0]


def _sky(logs, event):
    paid, received = _words(event['data'])
    kick = _one(logs, SPLITTER, KICK)
    to_pool = _one(logs, USDS, TRANSFER, _topic(FLAPPER), _topic(SKY_POOL))
    to_gov = _one(logs, SKY, TRANSFER, _topic(SKY_POOL), _topic(RECEIVER))
    swap = _one(logs, SKY_POOL, V2_SWAP, _topic(FLAPPER), _topic(RECEIVER))
    sync = _one([l for l in logs if _idx(l) == _idx(swap)-1], SKY_POOL, SYNC)
    a, total, bought, d = _words(swap['data'])
    sky, usds = _words(sync['data'])
    # A pre-existing donation may increase the observed input. Count only the
    # Flapper payment, and verify the amount against the pre-Swap reserves.
    if not (0 < paid <= total < usds and a == d == 0 and received == bought > 0
            and _words(kick['data'])[1] == paid
            and _words(to_pool['data']) == (paid,) and _words(to_gov['data']) == (received,)
            and _idx(to_pool) < _idx(to_gov) < _idx(sync) < _idx(event) < _idx(kick)
            and received == (sky+received)*997*paid // ((usds-total)*1000+997*paid)):
        raise ValueError('SKY payment, transfer, reserves or order mismatch')
    return dict(pool=SKY_POOL, paid=_amount(paid), unit='USDS',
                extra=dict(swap_log=_idx(swap), received=_amount(received), payer=FLAPPER))


def _oly(logs, event):
    swap = _one(logs, MANAGER, V4_SWAP, OLY_POOL, _topic(ROUTER))
    credit = _one(logs, OLY, TRANSFER, _topic(MANAGER), _topic(BURNER))
    debit = _one(logs, OLY, TRANSFER, _topic(BURNER), _topic(ZERO))
    burn = _one(logs, BURNER, BURNED, _topic(OLY))
    delta0, received, _, _, _, fee = _words(swap['data'])
    paid = (1 << 256) - delta0  # negative int128, sign-extended to 256 bits
    burned, = _words(burn['data'])
    if not (0 < paid <= 1 << 127 and fee == 10000 and 0 < received < 1 << 127
            and int(event['topics'][1], 16) == received <= burned
            and _words(credit['data']) == (received,) and _words(debit['data']) == (burned,)
            and _idx(swap) < _idx(credit) < _idx(debit) < _idx(burn) < _idx(event)):
        raise ValueError('OLY payment, transfer, burn or order mismatch')
    return dict(pool=OLY_POOL, paid=_amount(paid), unit='ETH',
                extra=dict(swap_log=_idx(swap), received=_amount(received), payer=BURNER))


def scan(symbol, rpc, lo, hi):
    """Inclusive mainnet blocks. A purchase needs both its marker and pool proof."""
    address, sig = MARKERS[symbol]
    if hi < lo:
        return []
    markers = rpc('eth_getLogs', [{'address': address, 'topics': [sig],
                                  'fromBlock': hex(lo), 'toBlock': hex(hi)}])
    events = []
    for i in range(0, len(markers), 12):
        page = markers[i:i+12]
        queries = []
        for log in page:
            queries.extend([('eth_getTransactionReceipt', [log['transactionHash']]),
                            ('eth_getBlockByNumber', [log['blockNumber'], False])])
        result = _many(rpc, queries)
        for marker, receipt, header in zip(page, result[::2], result[1::2]):
            tx = marker['transactionHash']
            logs = receipt['logs']
            event = _one(logs, address, sig)
            block = int(header['number'], 16)
            if not (lo <= block <= hi and int(receipt['status'], 16) == 1
                    and tx == receipt['transactionHash'] == event['transactionHash']
                    and receipt['blockNumber'] == header['number'] == marker['blockNumber']
                    and receipt['blockHash'] == header['hash'] == marker['blockHash']
                    and receipt['transactionIndex'] == marker['transactionIndex']
                    and not marker.get('removed') and not any(l.get('removed') for l in logs)
                    and all(event[k] == marker[k] for k in ('logIndex', 'topics', 'data'))):
                raise ValueError('Inconsistent Ethereum receipt or header for ' + tx)
            detail = (_sky if symbol == 'SKY' else _oly)(logs, event)
            events.append(dict(tx=tx, block=block, ts=int(header['timestamp'], 16),
                               idx=int(receipt['transactionIndex'], 16),
                               block_hash=header['hash'], **detail))
    if len({event['tx'] for event in events}) != len(events):
        raise ValueError('Repeated execution marker')
    return sorted(events, key=lambda x: (x['block'], x['idx']))
