"""Ethereum registry buy-and-burn operators, direct calls only.

Immutable local route manifest from the archive-verified batches 46 and 48.
Count only positive target-pool outputs. Budget, hook credits, inventory and
operator refunds must never be used as the pool's traded amount. The live
check is receipt-level, with no dependence on trace APIs or the old runs.
"""
from typing import NamedTuple

ZERO = '0x' + '0'*40
PM = '0x000000000004444c5dc75cb358380d2e3de08a90'
ROUTE = '0xcaced41f1d1deb1c6c87e4499b96500ca9664621'
ROUTER = '0x66a9893cc07d91d95644aedd05d03f95e1dba8af'
BUY = '0xfaddac7168795951dd83808c3bc862be88d3950d5e0d805ad7bcbc9822bf936b'
V4_SWAP = '0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'


class Route(NamedTuple):
    proxy: str
    token: str
    pool: str
    asset: str
    hook: str
    quote: str
    tax: int


PROJECTS = {
    'A8': Route(
        '0x042db8604724d83c8d73e2820eb1d8827696223f', '0x0830efb647eafad8cf089d22b64defcdeb110d36',
        '0xe6f7a788650b2cd476fdd5b45d6b62ad3dbf8dd2eab20db78b7ea3e9360922e7', 'OMEGA',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x9e06d2b3823c415033a39ba5fd8596629f5186a5', 50000),
    'ACHILLES': Route(
        '0xe93ea4a3e1c204b58f276e97542d5753311a18ac', '0x64fcf7a5cab8de3700617464ec5cb07d3ad285d1',
        '0xb596f786d2c98d7641d1bc1256cbf5f1435c8b8b0aa9766a73d9bec1e5c26e2c', 'ALXNDRIA',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xcee4f4221400c3126b42814cd12da1408cabd40e', 0),
    'AETH': Route(
        '0x0a85df72b8051dadd816a64c94f714efae49fa1c', '0x090b3b80e51265e57a808793bc979fdf7f70de04',
        '0x8b58b8cdac44c450ffd08888ed22e80f1735f53e90c564cc9778cbc024fb449c', 'ETH',
        '0x803d9db0f5dc76591663c1991fe4f0ba4156bacc', '0x0000000000000000000000000000000000000000', 20000),
    'ALXNDRIA': Route(
        '0xc33f10d36338a747e1b5aa5a9660f373d2dfff70', '0xcee4f4221400c3126b42814cd12da1408cabd40e',
        '0x089e1e151228a921d00bd94f25eae216a607b1cf8c3fed8dd865450878134b58', 'ERIKX',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x882d6e62e87f129cd058d4bd49dcd86811d73721', 0),
    'APEXIONX': Route(
        '0x09b596e0ed8abfa5f16c44f12b3f13c6276f4ebd', '0x94d6a872a7d555da13e9a1d227a10116e7c35ffe',
        '0x2b692e758a30f6e5bda579cbd7752c4ab859bff14829ff63d69f6e7b9ded6b46', 'DRAGONX',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x96a5399d07896f757bd4c6ef56461f58db951862', 88800),
    'BILLD': Route(
        '0x38e1142746b8ba332979daf988055a0ddd90e42a', '0x9dee4ee500b2207349ae70b1db5d7546bd02001b',
        '0x0e8d3cd4c671a3cbc72055d685e01d091a0cf4027134526aabba5667b73d92ba', 'ETH',
        '0x803d9db0f5dc76591663c1991fe4f0ba4156bacc', '0x0000000000000000000000000000000000000000', 0),
    'BOS': Route(
        '0x14c8c369727b83433e2e8d1e5f7506b9ff307c74', '0x6a95bd6191a6cc1fc28dbfc3551e5e9c64960870',
        '0xd9aa24b84d61025ce0d7c1536382ed98235e7084a54d4dcf8771aa505946f8ee', 'BST',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xcdca2d80601204d6e00e84377cd53dffd925377c', 0),
    'BST': Route(
        '0xfbf703d2bce40bbb4c74578188c3420f6c432eed', '0xcdca2d80601204d6e00e84377cd53dffd925377c',
        '0x424283b367104a7e3eb9f4564c89756dfcdd1f6bad1a4a1529c31993342a3fbb', 'BTJ',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xc496aa020be20abbb22081833ef08af7bfed7f17', 50000),
    'BSX': Route(
        '0x30df2285ad9558c67056e8927dc9699fddf4622e', '0x90a8351a14b2fb818dac9af30452ecbb74875d5b',
        '0xe6d6228aa8cc589be06e72bc2bf4ed0a3ec7e0acdcffd519f977333b3f817c22', 'TXS',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x4ee092e12f1ca20684f416008f14baa1e86cc660', 33300),
    'BTJ': Route(
        '0x391ad6f9c4443866d3d9edb9cdbd26306afcbf3a', '0xc496aa020be20abbb22081833ef08af7bfed7f17',
        '0x13da7a3d0fa5fb55ba192efea44e00a8ae2c563e28be5dc68b43d0f9db95abdd', 'H420',
        '0x803d9db0f5dc76591663c1991fe4f0ba4156bacc', '0xaa26754dd0c8310cb70f3b66daeab52c8cff3c30', 0),
    'CHEW': Route(
        '0xa551786a3c9b911f862d928660652e164fae1f77', '0x5d8206d4829b84278e7f9a2400b0160f4f9ab3a8',
        '0x11ee379d3159994f0201c5720aad778a0742d3db09db75a4f915bb67608dbc0d', 'BTJ',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xc496aa020be20abbb22081833ef08af7bfed7f17', 20000),
    'EF': Route(
        '0x7e76e28d1a4c8bb2a75d681599b507497d245b13', '0xcee011f5207dfe15d65ef8730cef520d460ab6a8',
        '0x21f6a8cacf76edc0c59752d4119c4013a132f3e1510bd6efa828229578ef913b', 'H420',
        '0x803d9db0f5dc76591663c1991fe4f0ba4156bacc', '0xaa26754dd0c8310cb70f3b66daeab52c8cff3c30', 36900),
    'EOS': Route(
        '0xa760313e47bfec6ae9a04be6ff806ed6798ea832', '0x6593c5160b519b8c8ba08f5d1f32d9a27ab7a299',
        '0x8db111fda9df681a70fed908e10ab52a391ef4a5ae5f937cebf9a0f7ecbbdfe8', 'H420',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xaa26754dd0c8310cb70f3b66daeab52c8cff3c30', 20000),
    'ERIKX': Route(
        '0xc2fd3e1d73cff0edfe08c63b2ba3a544c68b74b4', '0x882d6e62e87f129cd058d4bd49dcd86811d73721',
        '0xc67f95123c82b39cc09dea487d54dad669a64fe0c60510ce42bc6fe8db34be3c', 'DRAGONX',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x96a5399d07896f757bd4c6ef56461f58db951862', 0),
    'LOUNGE': Route(
        '0x5b5b0af28876f0648f37744d580c3a35c72cbbcc', '0xf804f85a07db19f9333de93d2ce505c3e09fc4e2',
        '0x6ea993179ba800970e64c6c3c7753089558eb75d41342a1ceaa6e9239bc20943', 'SMOKE',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x6fba5157f650de083bf8ca1b19cb172dc511843d', 120000),
    'MUNCH': Route(
        '0x4c34f4c5f99fd6083767fcea59ad980fc8441aea', '0x88e2479e2c401a0c6f715aa57c5e1ea5a39ef76d',
        '0xcc51f0755b21cb66adb6ca1aff38a7545dfc54e39e58d692bb06c327fb04ce11', 'H420',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xaa26754dd0c8310cb70f3b66daeab52c8cff3c30', 42000),
    'S420': Route(
        '0xd4f085c8e7eb4eab22d3bd1e516428f9e49a1a93', '0xc8b5dbe3dbdaede2f6816a51446f8e03a64d9940',
        '0x3f3b405f8f4704d230137ed0c6767bc3e4e257fece852800010c310c382982e5', 'H420',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xaa26754dd0c8310cb70f3b66daeab52c8cff3c30', 42000),
    'SHAGGY': Route(
        '0x9155f93286ea86a3e3481b65c07435d2259fb0cf', '0xddb52215178efd89f0807304969c747cd0f14379',
        '0x3b853f6d353b9b1c76a9a90593cd983ae04cab8d8f4712819d1352ff836e5c3e', 'BTJ',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xc496aa020be20abbb22081833ef08af7bfed7f17', 28000),
    'SREY0X': Route(
        '0x995ff0c800eb8ab63da914cd5a63f461f4b25fc2', '0xb65899787dad4e89e51788fad8a152726cb3c4dd',
        '0x86c7d11242f66801f08cb4c3fbcb104df2251cb625a266d50771556b5fffa203', 'TITANX',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xf19308f923582a6f7c465e5ce7a9dc1bec6665b1', 88800),
    'SYM': Route(
        '0x9058a6268f21a81c372c3c5c97e2985bb91051bf', '0x27a4e5c6b5d1007e7acf0afa5b02de3841fb5bfc',
        '0x31d65123187f26a00dd5fd0ef59991c0f4c6d2f1601d5142a5ffe7749cc98345', 'AU',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x58d7fa7356d68c494c2de09f95d55c2ff2d38bd3', 25000),
    'TBTC': Route(
        '0x7e0ae645122755ce2b337a5e20e718d3b9964443', '0x6cf92f7752f97350417548c70333b8e0acb7d8e2',
        '0xe7f34d84826be58565e9159eef823c7919a9718c950c306fef6214a724b2fdd5', 'BDX',
        '0x803d9db0f5dc76591663c1991fe4f0ba4156bacc', '0x9f278dc799bbc61ecb8e5fb8035cbfa29803623b', 81500),
    'TXS': Route(
        '0x9967ab9be1b2632b56d5fa1e49d0fe76d99b4ce1', '0x4ee092e12f1ca20684f416008f14baa1e86cc660',
        '0x37fa6a54975cdc6549ee0862df514515077e30a727ce409ab8c891bdcd78d822', 'TITANX',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xf19308f923582a6f7c465e5ce7a9dc1bec6665b1', 33300),
    'VTECH': Route(
        '0x5c0638030318fc471bd8b948ca285a6bb2e17959', '0x646bc5777a0a25eeb745b84f63b4eb26009936cc',
        '0x5643e1f0d8220401c60bed3637f39637d29e389a6f362d1a54e809e5f23dce04', 'AU',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0x58d7fa7356d68c494c2de09f95d55c2ff2d38bd3', 0),
    'W': Route(
        '0x7ef721c4d37f239845692f91ce0499b93fa0077c', '0x3f90c48332fdf41c9fb59e82c46d41b753a6f8ef',
        '0x541b21baf612d20a60b5203a99e44718bae0f2ef79d148b547c2b22f677e1e71', 'BTJ',
        '0xa6d34d6ac8be369072ccacc6700c1a7363997acc', '0xc496aa020be20abbb22081833ef08af7bfed7f17', 30000),
}
SYMBOLS = tuple(PROJECTS)


def _amount(wei):
    return ('%d.%018d' % divmod(wei, 10**18)).rstrip('0').rstrip('.')


def _words(data):
    if not data.startswith('0x') or len(data) % 64 != 2:
        raise ValueError('Malformed ABI data')
    return tuple(int(data[i:i+64], 16) for i in range(2, len(data), 64))


def _parse(p, marker, receipt, tx, header):
    txid = marker['transactionHash']

    def check(ok, field):
        if not ok:
            raise ValueError('Registry %s mismatch %s' % (field, txid))

    ts = int(header['timestamp'], 16)
    check(header['number'] == marker['blockNumber'] == receipt['blockNumber'] == tx['blockNumber']
          and header['hash'] == marker['blockHash'] == receipt['blockHash'] == tx['blockHash']
          and marker['transactionIndex'] == receipt['transactionIndex'] == tx['transactionIndex']
          and tx['hash'] == txid == receipt['transactionHash'], 'block/tx')
    check(int(receipt['status'], 16) == 1 and tx['to'] == receipt['to'] == p.proxy
          and tx['from'] == receipt['from'] and int(tx['value'], 16) == 0
          and tx['input'][:10] == '0xd7684d47', 'operator')
    logs = receipt['logs']
    check(all(not x.get('removed') and x['transactionHash'] == txid
              and x['blockHash'] == header['hash'] and x['blockNumber'] == header['number']
              and x['transactionIndex'] == tx['transactionIndex'] for x in logs), 'receipt')
    events = [x for x in logs if x['address'] == p.proxy and x['topics'][:1] == [BUY]]
    check(len(events) == 1 and events[0]['topics'] == marker['topics'] == [BUY]
          and marker['address'] == p.proxy and not marker.get('removed')
          and events[0]['data'] == marker['data']
          and events[0]['logIndex'] == marker['logIndex'], 'event')
    cap, refund, minimum, _, deadline = _words('0x' + tx['input'][10:])
    token, budget, received = _words(marker['data'])
    check(token == int(p.token, 16) and budget > refund and cap in (budget, (1<<256)-1)
          and received >= minimum and deadline >= ts, 'budget/target')

    swaps = [x for x in logs if x['address'] == PM and x['topics'][:2] == [V4_SWAP, p.pool]]
    check(len(swaps) == 1 and swaps[0]['topics'][2:] == ['0x' + ROUTER[2:].zfill(64)], 'swap')
    x, y, _, _, _, fee = _words(swaps[0]['data'])
    debit, gross = (x, y) if p.quote < p.token else (y, x)
    paid = (-debit) % (1<<256)
    check(fee == 10000 and 0 <= gross < 1<<127 and paid <= 1<<127, 'fee/direction')
    transfers = []
    for log in logs:
        if log['address'] == p.token and log['topics'][:1] == [TRANSFER]:
            _, src, dst = log['topics']
            amount, = _words(log['data'])
            transfers.append(('0x' + src[-40:], '0x' + dst[-40:], amount, int(log['logIndex'], 16)))

    def leg(src, dst):
        legs = [(n, i) for a, b, n, i in transfers if (a, b) == (src, dst)]
        check(len(legs) == 1, 'token transfer')
        return legs[0]

    credited, first = leg(PM, ROUTE)
    arrived, second = leg(ROUTE, p.proxy)
    burned, third = leg(p.proxy, ZERO)
    swap_idx = int(swaps[0]['logIndex'], 16)
    check(swap_idx < first < second < third < int(marker['logIndex'], 16), 'order')
    added = sum(n for a, b, n, i in transfers if a == p.hook and b == PM)
    tax = sum(n for a, b, n, i in transfers if a == PM and b != ROUTE)
    check(tax == gross * p.tax // 1_000_000
          and gross + added - tax == credited == arrived == received <= burned, 'reconciliation')
    if not gross:  # hook-only transfer, no target pool purchase
        return None
    check(paid > 0, 'input')
    return dict(tx=txid, block=int(header['number'], 16), ts=ts,
                idx=int(tx['transactionIndex'], 16), block_hash=header['hash'],
                pool=p.pool, paid=_amount(paid), unit=p.asset,
                extra=dict(swap_log=swap_idx, operator=tx['from'], payer=p.proxy, manager=PM,
                           received=_amount(received), burned=_amount(burned), gross=_amount(gross),
                           budget_eth=_amount(budget), refund_eth=_amount(refund)))


def scan(symbol, rpc, lo, hi):
    """Return verified target swaps in [lo, hi]. Stop on incomplete evidence."""
    p = PROJECTS[symbol]
    if lo > hi:
        return []
    markers = rpc('eth_getLogs', [dict(address=p.proxy, topics=[BUY],
                                      fromBlock=hex(lo), toBlock=hex(hi))])
    if not isinstance(markers, list):
        raise ValueError('No registry log response')
    seen = set()
    out = []
    for start in range(0, len(markers), 60):
        group = markers[start:start+60]
        calls = []
        for row in group:
            tx = row['transactionHash']
            if tx in seen or not lo <= int(row['blockNumber'], 16) <= hi:
                raise ValueError('Duplicate or out-of-range registry event ' + tx)
            seen.add(tx)
            calls.extend([('eth_getTransactionReceipt', [tx]),
                          ('eth_getTransactionByHash', [tx]),
                          ('eth_getBlockByNumber', [row['blockNumber'], False])])
        replies = (rpc.batch(calls) if hasattr(rpc, 'batch')
                   else [rpc(m, params) for m, params in calls])
        if len(replies) != len(calls) or any(x is None for x in replies):
            raise ValueError('Incomplete registry evidence batch')
        for i, row in enumerate(group):
            item = _parse(p, row, *replies[3*i:3*i+3])
            if item:
                out.append(item)
    return sorted(out, key=lambda x: (x['block'], x['idx']))
