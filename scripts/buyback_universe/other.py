"""Read-only GONE (Monad) and MOR (Arbitrum) event scanners.

Derived from local batches 38 and 26. A confirmed order with an unrecognized
route stays a candidate. Missing or inconsistent RPC evidence fails the range.
MOR is linked to a community Safe, not a protocol-owned treasury trade.
"""
from .registry import TRANSFER, _amount, _words

SYMBOLS = ('GONE', 'MOR')
VAULT = '0x0e2980fecae65b07ecc5b59e6e6a1c727147fe94'
GONE = '0x0b7aa5d0a306bc65855419e798e6811fab9c7777'
PAIR = '0x2cd15f5f2e9634f1a8a92f4a5e5a1313ae114d69'
INTER = '0x1d5f026cc3ba68da7251976d65c61a7351667a3a'
BNCB = '0x094adb9ab02ed230697297c219073dc8c69df0df'
WMON = '0x3bd359c1119da7da1d913d1c4d2b7c461115433a'
MINER = '0x73ca9094d791546704f460cefd5fbfb0140c1130'
STAKER = '0x2e67b195e5148825487b310ffab94868b9f0587a'
ROUTER = '0x8986c8fd44eb85294a725a7e61af35e76ba26f91'
EXECUTE = '0xc9d1eab936123e379ea88ea7ccfca5c7e7a90497dfb5a94883999cd38cddf0ec'
FIRST_SWAP = '0x19b47279256b2a23a1665c810c8d55a1758940ee09377d4f8d26497a3577dc83'
FINAL_SWAP = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SYNC = '0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1'

SAFE = '0x151c2b49cdec10b150b2763df3d1c00d70c90956'
COW = '0x9008d19f58aabd9ed0d60971565aa8510560ab41'
MOR = '0x092baadb7def4c3981454dd9c0a0d7ff07bcfc86'
WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'
POOL = '0xe5cf22ee4988d54141b77050967e1052bd9c7f7a'
TRADE = '0xa07a543ab8a018198e99ca0184c93fe9050a79400a0a723441f84de1d972cc17'
V3_SWAP = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
# Start, seconds/part, parts, Safe sell amount and minimum output. A new
# schedule does not invalidate a fully reconciled Safe/pool transaction.
PLANS = ((1793983750, 598, 4481, 3498499764703984, 3813001765070938288),
         (1796667060, 600, 4159, 2087440607299061, 2008539830880091671))


def _require(ok, where):
    if not ok:
        raise ValueError('Buyback evidence mismatch: ' + where)


def _batch(rpc, calls):
    rows = (rpc.batch(calls) if hasattr(rpc, 'batch')
            else [rpc(m, p) for m, p in calls])
    _require(len(rows) == len(calls) and all(x is not None for x in rows), 'incomplete batch')
    return rows


def _topic(a):
    return '0x' + a[2:].zfill(64)


def _logs(rpc, address, topics, lo, hi):
    rows = rpc('eth_getLogs', [dict(address=address, topics=topics,
                                    fromBlock=hex(lo), toBlock=hex(hi))])
    _require(isinstance(rows, list), 'missing logs')
    for x in rows:
        _require(not x.get('removed') and x['address'] == address
                 and x['topics'][:len(topics)] == topics
                 and lo <= int(x['blockNumber'], 16) <= hi, 'log range/identity')
    return rows


def _gone_logs(rpc, lo, hi):
    # totalMonSpent(), totalGoneBought() are monotone in the known vault.
    # Monad RPC allows at most 100 blocks per log query. Most intervals are
    # silent, so use four historical calls and bisect only changed intervals.
    def counters(numbers):
        calls = [('eth_call', [dict(to=VAULT, data=selector), hex(n)])
                 for n in numbers for selector in ('0x7ed42496', '0x7a7214b5')]
        values = _batch(rpc, calls)
        _require(all(len(v) == 66 for v in values), 'vault counters')
        return [(int(a, 16), int(b, 16)) for a, b in zip(values[::2], values[1::2])]

    before, after = counters((lo-1, hi))
    queue = [(lo, hi, before, after)]
    markers = []
    while queue:
        left, right, pre, post = queue.pop()
        if pre == post:
            continue
        _require(pre[0] < post[0] and pre[1] < post[1], 'non-monotone vault counters')
        if right-left+1 > 95:
            mid = (left+right)//2
            pivot, = counters((mid,))
            queue.extend([(mid+1, right, pivot, post), (left, mid, pre, pivot)])
            continue
        part = _logs(rpc, VAULT, [EXECUTE], left, right)
        amounts = [_words(x['data']) for x in part]
        _require(all(sum(a[i] for a in amounts) == post[i]-pre[i] for i in (0, 1)),
                 'unmatched vault spend or delivery')
        markers.extend(part)
    return markers


def _one(items):
    entries = list(items)
    _require(len(entries) == 1, 'expected one matching log')
    return entries[0]


def _pick(logs, contract, topic):
    return _one(x for x in logs if x['address'] == contract and x['topics'][:1] == [topic])


def _idx(x):
    return int(x['logIndex'], 16)


def _ordered(*logs):
    positions = [_idx(x) for x in logs]
    _require(positions == sorted(set(positions)), 'log order')


def _moves(logs, asset, src=None, dst=None, n=None):
    for x in logs:
        if x['address'] != asset or x['topics'][:1] != [TRANSFER]:
            continue
        _, a, b = x['topics']
        if (not src or a == _topic(src)) and (not dst or b == _topic(dst)):
            if n is None or _words(x['data']) == (n,):
                yield x


def _addr(x, index):
    return '0x' + x['topics'][index][-40:]


def _gone(event, marker, receipt, tx):
    logs = receipt['logs']
    spend, quantity, _, minout = _words(marker['data'])
    _require(receipt['to'] == tx['to'] == VAULT and tx['input'][:10] == '0xa73b00b7'
             and tx['from'] == receipt['from'] == _addr(marker, 1)
             and int(tx['value'], 16) == 0 and _addr(marker, 2) == ROUTER, 'vault call')
    amount, floor, deadline, nonce = _words('0x'+tx['input'][10:])
    _require(0 < spend == amount and 0 < minout == floor <= quantity
             and event['ts'] <= deadline, 'vault parameters')
    first = _pick(logs, INTER, FIRST_SWAP)
    output, cost, _, _, _, _, _ = _words(first['data'])
    paid = (1 << 256) - output
    _require(0 < paid < 1<<255 and cost == spend, 'wrapped first leg')
    handler, via = _addr(first, 1), _addr(first, 2)
    wrapped = _one(_moves(logs, WMON, handler, INTER, spend))
    bridge = _one(_moves(logs, BNCB, INTER, via, paid))
    _require(_idx(wrapped) < _idx(first) and _idx(bridge) < _idx(first), 'bridge order')
    if via != ROUTER:
        _require(via == handler, 'unknown bridge')
        _ordered(first, _one(_moves(logs, BNCB, via, ROUTER, paid)))
    target = _pick(logs, PAIR, FINAL_SWAP)
    _require(_addr(target, 2) == VAULT and _words(target['data']) == (paid, 0, 0, quantity),
             'target leg')
    relay = _addr(target, 1)
    fee = _one(_moves(logs, BNCB, PAIR))
    _require(_words(fee['data']) == (paid*135//10000,), 'fee')
    miner = quantity * 9 // 10
    _ordered(first, _one(_moves(logs, BNCB, ROUTER, relay, paid)),
             _one(_moves(logs, BNCB, relay, PAIR, paid)),
             _one(_moves(logs, GONE, PAIR, VAULT, quantity)), fee,
             _pick(logs, PAIR, SYNC), target,
             _one(_moves(logs, GONE, VAULT, MINER, miner)),
             _one(_moves(logs, GONE, VAULT, STAKER, quantity-miner)), marker)
    event.update(pool=PAIR, paid=_amount(paid), unit='BNCB', confidence='verified',
                 extra=dict(payer=VAULT, operator=tx['from'], swap_log=_idx(target),
                            nonce=nonce, spent_mon=_amount(spend), received=_amount(quantity)))


def _mor(event, marker, receipt):
    logs = receipt['logs']
    _require(_pick(logs, COW, TRADE)['topics'] == [TRADE, _topic(SAFE)], 'CoW batch')
    sell, buy, debit, credit, fee, offset, length, _, tail = _words(marker['data'])
    _require((sell, buy, fee, offset, length) == (int(WETH, 16), int(MOR, 16), 0, 192, 56)
             and debit > 0 and credit > 0 and tail >> 96 == int(SAFE, 16)
             and not tail % (1<<64), 'Safe order')
    expiry = (tail >> 64) & 0xffffffff
    _require(event['ts'] <= expiry, 'order expired')
    payment = _one(_moves(logs, WETH, SAFE, COW, debit))
    delivery = _one(_moves(logs, MOR, COW, SAFE, credit))
    swap = _pick(logs, POOL, V3_SWAP)
    x, paid, sqrt, _, _ = _words(swap['data'])
    bought = (1<<256) - x
    _require(0 < bought < 1<<255 and 0 < paid < 1<<255 and sqrt > 0, 'pool direction')
    poolout = _one(_moves(logs, MOR, POOL, _addr(swap, 2), bought))
    poolin = _one(_moves(logs, WETH, dst=POOL, n=paid))
    _ordered(marker, payment, poolout, poolin, swap, delivery)
    _require(any(_idx(payment) < _idx(x) < _idx(swap) for x in _moves(logs, WETH, COW))
             and any(_idx(payment) < _idx(x) < _idx(delivery) for x in _moves(logs, MOR, dst=COW)),
             'settlement flows')
    extra = dict(payer=SAFE, linked=True, order_log=_idx(marker), swap_log=_idx(swap),
                 safe_debit=_amount(debit), safe_credit=_amount(credit),
                 pool_output=_amount(bought), expiry=expiry, schedule_match=False)
    for start, step, count, amount, floor in PLANS:
        n = (event['ts']-start)//step
        if (0 <= n < count and expiry == start+(n+1)*step-1
                and debit == amount and credit >= floor):
            extra.update(schedule_match=True, step=step, part_zero=n, opens=start+n*step)
    event.update(pool=POOL, paid=_amount(paid), unit='WETH', confidence='verified', extra=extra)


def scan(symbol, rpc, lo, hi):
    """Return each observed transaction once, for inclusive block heights."""
    _require(symbol in SYMBOLS, 'unknown chain/symbol')
    if lo > hi:
        return []
    if symbol == 'GONE':
        candidates = _gone_logs(rpc, lo, hi)
    else:
        rows = _logs(rpc, COW, [TRADE, _topic(SAFE)], lo, hi)
        candidates = [x for x in rows if _words(x['data'])[:2] == (int(WETH, 16), int(MOR, 16))]
    output = {}
    for start in range(0, len(candidates), 50):
        group = candidates[start:start+50]
        calls = []
        for x in group:
            calls.extend([('eth_getTransactionReceipt', [x['transactionHash']]),
                          ('eth_getBlockByNumber', [x['blockNumber'], False])])
            if symbol == 'GONE':
                calls.append(('eth_getTransactionByHash', [x['transactionHash']]))
        replies = iter(_batch(rpc, calls))
        for x in group:
            rec, head = next(replies), next(replies)
            tx = next(replies) if symbol == 'GONE' else None
            tid = x['transactionHash']
            _require(int(rec['status'], 16) == 1 and rec['transactionHash'] == tid
                     and rec['blockNumber'] == x['blockNumber'] == head['number']
                     and rec['blockHash'] == x['blockHash'] == head['hash']
                     and rec['transactionIndex'] == x['transactionIndex'], 'receipt identity')
            if symbol == 'GONE':
                _require(tx['hash'] == tid and tx['blockHash'] == head['hash']
                         and tx['transactionIndex'] == x['transactionIndex']
                         and tx['blockNumber'] == x['blockNumber'], 'vault transaction')
            _require(all(not y.get('removed') and y['blockHash'] == head['hash']
                         and y['transactionHash'] == tid and y['blockNumber'] == head['number']
                         and y['transactionIndex'] == x['transactionIndex'] for y in rec['logs']),
                     'receipt logs')
            marker = _one(y for y in rec['logs'] if _idx(y) == _idx(x))
            _require(all(marker[k] == x[k] for k in ('address', 'topics', 'data')), 'marker')
            event = dict(tx=tid, block=int(head['number'], 16), ts=int(head['timestamp'], 16),
                         idx=int(x['transactionIndex'], 16), block_hash=head['hash'],
                         pool=None, paid=None, unit=None, confidence='candidate',
                         extra=dict(marker_log=_idx(x)))
            try:
                if symbol == 'GONE':
                    _gone(event, marker, rec, tx)
                else:
                    _mor(event, marker, rec)
            except (ValueError, IndexError, KeyError, TypeError) as exc:
                event['extra']['reason'] = str(exc)[:120]
            if tid in output:
                event.update(confidence='candidate', pool=None, unit=None, paid=None,
                             extra=dict(reason='multiple order markers'))
            output[tid] = event
    return sorted(output.values(), key=lambda e: (e['block'], e['idx']))
