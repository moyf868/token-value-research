"""Base AVNT event and terminal-pool monitor. All calls are read-only.

Match the fee wallet, not a fixed executor or fixed pool. The archived
20261222T012109Z-33 study has examples of changing executors, multi-pool
orders and zero-value V4 wrappers. This monitor checks logs and receipts,
not historical inventory or full internal execution traces.
"""
from collections import defaultdict

PRIMARY = '0x67b3cf9f0b878eac7aa6cc118cd17f4fce7bceac'
KEEPER = '0xa75886ada4de4ba28f2385615216e48e7bea1410'
FEES = '0x8a311d7048c35985aa31c131b9a13e03a5f7422d'
ENTRY = '0x0000000000001ff3684f28c67538d4d072c22734'
AVNT = '0x696f9436b67233384889472cd7cd58a6fb5df4f1'
DEAD = '0x000000000000000000000000000000000000dead'
USDC = '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913'
WETH = '0x4200000000000000000000000000000000000006'
TR = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
CLAIM = '0xe39512b759e8d0f853f5c4a9192e01f1f257f1bf2c7871626ed8f636909981c7'
APPROVE = '0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925'
SWAPS = {
    '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67',
    '0x121cb44ee54098b1a04743c487e7460d8dd429b27f88b1f4d4767396e1a59f79',
}


def _topic(a):
    return '0x' + a[2:].rjust(64, '0')


def _addr(v):
    return '0x' + v[-40:].lower()


def _key(row):
    return tuple(int(row[k], 16) for k in ('blockNumber', 'transactionIndex', 'logIndex'))


def _logs(rpc, address, topics, lo, hi):
    q = dict(address=address, topics=topics, fromBlock=hex(max(lo, 0)), toBlock=hex(hi))
    rows = rpc('eth_getLogs', [q])
    if rows is None or any(x.get('removed') for x in rows):
        raise ValueError('AVNT missing or removed log; retry this range')
    return rows


def _fmt(raw, n):
    return ('%d.' % (raw // 10**n) + str(raw % 10**n).zfill(n)).rstrip('0').rstrip('.')


def _funding(rpc, p, paid):
    # Claims/approvals can precede the requested range. The longest observed
    # interval in the original 93 orders was 45 blocks. Check up to 512.
    block = _key(p)[0]
    cs = _logs(rpc, FEES, [CLAIM], block-512, block)
    aps = _logs(rpc, USDC, [APPROVE, _topic(KEEPER), _topic(ENTRY)], block-512, block)
    approved = [a for a in aps if int(a['data'], 16) == paid and _key(a)<_key(p)]
    claims = []
    for c in cs:
        data = c['data'][2:]
        if (len(data) == 192 and _addr(data[:64]) == KEEPER and
                int(data[64:128], 16) + int(data[128:], 16) == paid):
            claims.append(c)
    pairs = [(c, a) for c in claims for a in approved if _key(c)<_key(a)]
    if len(pairs) != 1:
        raise ValueError('AVNT claim/approval changed or incomplete: ' + p['transactionHash'])
    return [i['transactionHash'] for i in pairs[0]]


def _decode(payment, receipt):
    """Identify real terminal swaps using both ERC20 flows and signed deltas."""
    executor = _addr(payment['topics'][2])
    tx = payment['transactionHash']
    if not receipt or receipt['transactionHash'] != tx or receipt['blockHash'] != payment['blockHash']:
        raise ValueError('AVNT missing or inconsistent receipt: ' + tx)
    if (int(receipt['status'], 16) != 1 or receipt['from'].lower() != KEEPER or
            (receipt.get('to') or '').lower() != ENTRY):
        raise ValueError('AVNT payment route changed: ' + tx)
    transfers = defaultdict(list)
    swaps = []
    for row in sorted(receipt['logs'], key=_key):
        topics = row['topics']
        if len(topics) != 3:
            continue
        token, pos = row['address'].lower(), _key(row)[2]
        if topics[0] == TR and token in (AVNT, USDC, WETH):
            transfers[token, _addr(topics[1]), _addr(topics[2]), int(row['data'], 16)].append(pos)
        if topics[0] in SWAPS:
            raw = bytes.fromhex(row['data'][2:])
            deltas = [int.from_bytes(raw[i:i+32], 'big', signed=True) for i in (0, 32)]
            swaps.append((pos, token, _addr(topics[2]), deltas))
    debit = int(payment['data'], 16)
    if transfers[USDC, KEEPER, executor, debit] != [_key(payment)[2]] or not debit:
        raise ValueError('AVNT payment missing in receipt: ' + tx)
    burn = [(idx, v) for (token, src, dst, v), idxs in transfers.items()
            if (token, src, dst) == (AVNT, executor, DEAD) and v for idx in idxs]
    if len(burn) != 1:
        raise ValueError('AVNT expected unique transfer to dead: ' + tx)
    end, net = burn[0]
    legs, consumed = [], set()
    gross = 0
    for idx, pool, to, vals in swaps:
        # In these pools AVNT is token0 against USDC and token1 against WETH.
        for token, unit, decimals, side in [(USDC, 'USDC', 6, 0), (WETH, 'WETH', 18, 1)]:
            paid, received = vals[1-side], -vals[side]
            if paid <= 0 or received <= 0:
                continue
            ins = transfers[token, to, pool, paid]
            outs = transfers[AVNT, pool, to, received]
            if not outs:  # unrelated swap earlier in a multi-hop order
                continue
            if idx >= end:
                raise ValueError('AVNT incorrect receipt order: ' + tx)
            for options in (ins, outs):
                candidates = [z for z in options if _key(payment)[2] < z < idx and z not in consumed]
                if not candidates:
                    raise ValueError('AVNT missing swap transfers: ' + tx)
                consumed.add(max(candidates))
            # An outer V4 zero-amount wrapper may forward the same output to
            # the executor. Follow exact, chronologically ordered AVNT legs.
            reachable = {to}
            hops = sorted((i, a, b) for (t, a, b, v), indices in transfers.items()
                          if t == AVNT and v == received for i in indices if idx < i < end)
            for _, a, b in hops:
                if a in reachable:
                    reachable.add(b)
            if executor not in reachable:
                raise ValueError('AVNT unverified terminal receiver: ' + tx)
            gross += received
            legs.append(dict(pool=pool, unit=unit, paid_raw=paid, paid=_fmt(paid, decimals),
                             received=_fmt(received, 18), log_index=idx))
    if not legs:
        raise ValueError('AVNT no recognized terminal swaps: ' + tx)
    # A partially understood split is not evidence of a primary-pool miss.
    incoming = sum(v * len(indices) for (t, _, dst, v), indices in transfers.items()
                   if t == AVNT and dst == executor)
    if gross != incoming:
        raise ValueError('AVNT unallocated executor receipts: ' + tx)
    return legs, executor, net, end


def scan(symbol, rpc, lo, hi):
    """Return one record per attributed order, including main-pool misses."""
    if symbol != 'AVNT':
        raise ValueError('AVNT adapter received ' + symbol)
    found = {}
    for start in range(lo, hi+1, 50000):
        for p in _logs(rpc, USDC, [TR, _topic(KEEPER)], start, min(start+49999, hi)):
            if not int(p['data'], 16):
                continue
            tx = p['transactionHash']
            if tx in found:
                if _key(p) != _key(found[tx]):
                    raise ValueError('AVNT multiple payment logs: ' + tx)
                continue
            found[tx] = p
    result = []
    for p in sorted(found.values(), key=_key):
        tx = p['transactionHash']
        block, idx, pos = _key(p)
        debit = int(p['data'], 16)
        receipt = rpc('eth_getTransactionReceipt', [tx])
        legs, executor, net, end = _decode(p, receipt)
        claim, approval = _funding(rpc, p, debit)
        header = rpc.block(block)
        if header['hash'] != p['blockHash']:
            raise ValueError('AVNT noncanonical payment block: ' + tx)
        pools = list(dict.fromkeys(l['pool'] for l in legs))
        pool = PRIMARY if PRIMARY in pools else pools[0]
        unit = next(l['unit'] for l in legs if l['pool'] == pool)
        amt = sum(l['paid_raw'] for l in legs if l['pool'] == pool)
        result.append(dict(tx=tx, block=block, ts=int(header['timestamp'], 16), idx=idx,
                           block_hash=header['hash'], pool=pool,
                           paid=_fmt(amt, 6 if unit == 'USDC' else 18), unit=unit,
                           extra=dict(primary=PRIMARY in pools, pools=pools, legs=legs, keeper=KEEPER,
                                      entry=ENTRY, executor=executor, claim=claim, approval=approval,
                                      debit_usdc=_fmt(debit, 6), payment_log=pos,
                                      dead_log=end, received_dead=_fmt(net, 18))))
    return result
