"""Receipt witnesses. A recurring transfer on its own is never a market purchase."""
import json,gzip
from .registry import TRANSFER
# Prefixes are unique resolvers at build time. Full topics and addresses at runtime.
SPECS = """
HYDRA cc7ed 付款与销毁 1b6fe3d6
INFX feb48 付款与销毁 1b6fe3d6
SHOGUN fd4cb 收币账户 1b6fe3d6
STAX 4bd0f 回购合约 a0fd03f8
HORIZON 1d3d7 回购合约 fd986caf
CC 28ef1 付款与销毁 2dcc2439
DNA 39772 支付和销毁 d0b9355d
FLUID 6f40d 回购代理 8f05f94e
PENDLE 80850 回购代理 8e8412ca
USOCKS 2e43e 代币与付款 8e8412ca
MKR 9f8f7 执行合约 0edd61f9
TORUS b47f5 买入合约 1b3ed074
FWA a0df1 V1_代币与执行,V2_回购,主费用,周奖励
SDEX 5de8a 质押收款 0b6eeea8 旧执行合约,新执行合约
SUSHI 6b359 运营多签,收款合约
YFI 0bc52 收款多签
TITANX f1930 接收库存_V2 1b6fe3d6
TITANX.l f1930 TORUS_分账 9cfd2558
X28 5c479 X28_销毁账户 1b6fe3d6
X28.l 5c479 SHOGUN_买方 e79d8219
LINK 51491 中间合约 4ac5df40 旧执行器
LINK.l 51491 拍卖合约
AAVE 7fc66 Collector a07a543a CoW_结算
COW def1c 回购钱包 a07a543a CoW_结算
LDO 5a98f 增长委员会 a07a543a CoW_结算
ETHFI fe0c3 多签买方,买入代理
REZ 3b508 公告钱包,其他付款方 a07a543a CoW_结算
OHM 64aa3 收付合约,协议收购 3ae5efad 收付合约
OGN 8207c 奖励合约
RSR 32062 收入交易器
SHIB 95ad6 外部平台付款
INV 41d5d DBR_拍卖 89f5adc1
UNI 1f984 - 0143172f Firepit
AJNA - - 21157129 -
SWELL 0a6e7 收款地址 d0c183be 拍卖合约
BIT 38684 接收地址 ecbc4b15 收费与回买
BLACKSHEEP 3d598 接收地址 ecbc4b15 收费与回买
RHSTONK 15346 接收地址 ecbc4b15 收费与回买
RAINBOWHOOD 09b76 接收地址 ecbc4b15 收费与回买
HEDGE 3f910 多签 2dcc2439 执行合约
PACKD 853e1 收费钱包
ELCAS e73f1 V3_执行合约,旧执行合约
ARROWFARM 416d0 执行器 2dcc2439
OVER 6245d 收款地址
FAZE 394d3 付款合约 4c60206a
PSTR b9cd9 执行合约 6cbfbb9b
GNO 9c58b 运营多签 a07a543a 结算
"""
def sig(l):return (l['topics'] or [''])[0]
def addr(word):return '0x'+word[-40:]
def words(l):
    data=bytes.fromhex(l['data'][2:])
    return [int.from_bytes(data[i:i+32],'big',signed=True) for i in range(0,len(data),32)]
METRIC='0x9734819749a91fc3be03ea83205f924ee08479bd3f0da48efc91d94d050cac1e'
COW='0x9008d19f58aabd9ed0d60971565aa8510560ab41'
TRADE='0xa07a543ab8a018198e99ca0184c93fe9050a79400a0a723441f84de1d972cc17'

def metric_amounts(l):
    w=words(l)
    if (sig(l)!=METRIC or l['address']!='0x4f061b8e26eb762ed593d76c7567d54f320b9781'
        or len(l['topics'])!=3 or len(w)!=3):return (0,0)
    return -(w[1]>>128),(w[1]+(1<<127))%(1<<128)-(1<<127)

def metric_flows(l,token,logs):
    qty,usd=metric_amounts(l)
    def moved(coin,src,dst,amount):
        return any(sig(t)==TRANSFER and t['address']==coin and len(t['topics'])==3 and
                   (not src or addr(t['topics'][1])==src) and addr(t['topics'][2])==dst and
                   int(t['data'],16)==amount and int(t['logIndex'],16)<int(l['logIndex'],16) for t in logs)
    return (min(qty,usd)>0 and moved(token,l['address'],addr(l['topics'][2]),qty)
            and moved('0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48','',l['address'],usd))

def direction(l):
    t=sig(l)[:10]; w=words(l)
    if sig(l)==METRIC and min(metric_amounts(l))>0:return 1
    if t=='0xd78ad95f' and len(w)>=4:
        return 0 if w[2]>0 and w[1]>0 and w[3]==0 else 1 if w[3]>0 and w[0]>0 and w[2]==0 else None
    if t in ('0xc42079f9','0x19b47279','0x40e9cecb','0xa4228e1e') and len(w)>=2 and w[0]*w[1]<0:
        return int(w[0]<0) if t=='0x40e9cecb' else int(w[0]>0)
    if t=='0x143f1f8e' and len(w)>=4 and w[1]>0 and w[3]>0 and w[0]!=w[2]:return w[2]
    if t=='0x2170c741' and len(l['topics'])==4 and min(w[:2])>0:return addr(l['topics'][3])
    return None
def resolve(items,part):
    if part=='-':return ''
    matches={x for x in items if x.startswith('0x'+part)}
    if len(matches)!=1:raise ValueError((part,matches))
    return matches.pop()
def compile_specs(d,folder):
    for line in SPECS.strip().splitlines():
        raw,prefix,credit,*rest=line.split(); s=raw.split('.')[0]
        v=d[s]; k='linked' if raw.endswith('.l') else v['primary_kind']
        route=v['paths'][k];refs=route['refs']
        samples=[(e,json.load(gzip.open(folder/(e['tx']+'.gz')))) for e in refs]
        logs=[l for _,r in samples for l in r['logs']]
        def actors(labels):return [] if labels=='-' else [v['actors'][a.replace('_',' ')].lower() for a in labels.split(',')]
        token=resolve([l['address'] for l in logs if sig(l)==TRANSFER],prefix)
        marker=resolve([sig(l) for l in logs],rest[0]) if rest else ''
        receivers=actors(credit);senders=actors(rest[1]) if len(rest)>1 else receivers
        if receivers:
            topics=['0x'+a[2:].zfill(64) for a in receivers]
            query=dict(address=token,topics=[TRANSFER,None,topics[0] if len(topics)==1 else topics])
        else:
            query=dict(topics=[marker])
            if senders:query['address']=senders[0]
        profiles={}
        for e,r in samples:
            indexed={int(l['logIndex'],16):l for l in r['logs']}
            for key,index in e['pools']:
                l=indexed[int(index)];a,pid,_=v['pools'][key]
                if a.lower()!=l['address'] or (pid and pid.lower() not in l['topics']):continue
                direct=direction(l)
                if direct is None:continue
                item=[sig(l),direct]
                if key in profiles and profiles[key]!=item:raise ValueError((key,'conflicting prior'))
                profiles[key]=item
        route['detector']=dict(query=query,receivers=receivers,marker=marker,senders=senders,token=token,profiles=profiles)
        if s=='HORIZON':
            route['detector']['alt_marker']=resolve([sig(l) for l in logs],'a55ddcf0')
        if s in ('AAVE','REZ','COW','ETHFI','LDO','GNO'):
            owner={'AAVE':'Steward','REZ':'ETHFlow','COW':'费用钱包,回购钱包','ETHFI':'多签买方,买入代理'}
            route['detector']['owners']=actors(owner.get(s,credit))
            route['detector']['marker']=TRADE
            route['detector']['senders']=[COW]
        positives=set();ambiguous=set()
        for e,r in samples:
            reviewed={t[0] for t in e['pools']}
            matched=set(classify(v,k,r)['pools'])
            positives.update(matched & reviewed)
            ambiguous.update(matched - reviewed)
        eligible=positives-ambiguous
        route['detector']['profiles']={key:values for key,values in profiles.items() if key in eligible}
        route['detector']['quarantined']=sorted(set(profiles) - eligible | ambiguous)
        passed=sum(bool(classify(v,k,r)['pools']) for e,r in samples)
        profiles=route['detector']['profiles']
        print(s,k,passed,'/',len(refs),'pools',len(profiles),route['prior_pool'] in profiles)
    v=d['EKUBO']; v['paths']['direct']['detector']=dict(query=dict(address=v['actors']['分时扩展']))
    return d

def classify(d,k,r):
    spec=d['paths'][k]['detector'];logs=r['logs']
    if int(r['status'],16)!=1 or any(l.get('removed') or l['transactionHash']!=r['transactionHash'] or
        l['blockHash']!=r['blockHash'] for l in logs):raise ValueError('inconsistent receipt')
    if 'profiles' not in spec:
        keys=[p for p,(_,pid,_) in d['pools'].items() if pid and any(
              l['address']==spec['query']['address'] and not l['topics'] and l['data'].startswith(pid) for l in logs)]
        return dict(pools=[],seen_pools=keys,reason='time_weighted_settlement_only')
    token=spec['token'];receivers=spec['receivers']
    credits=[l for l in logs if l['address']==token and sig(l)==TRANSFER and len(l['topics'])==3
             and addr(l['topics'][2]) in receivers and int(l['data'],16)>0]
    markers=[l for l in logs if sig(l) in (spec['marker'],spec.get('alt_marker')) and (not spec['senders'] or l['address'] in spec['senders'])]
    if 'owners' in spec:
        # A CoW settlement may mix unrelated orders. Demand one of our actual
        # owners, a buy of this asset and an order-sized credit from settlement.
        amounts={int(l['data'],16) for l in credits if addr(l['topics'][1])==COW}
        markers=[l for l in markers if len(l['topics'])==2 and addr(l['topics'][1]) in spec['owners']
                 and len(words(l))>=4 and words(l)[1]==int(token,16) and words(l)[3] in amounts]
    pools=set();idx=[];unresolved=set()
    for key,(topic,side) in spec['profiles'].items():
        a,pid,_=d['pools'][key]
        for l in logs:
            if sig(l)!=topic or l['address']!=a.lower() or (pid and l['topics'][1]!=pid.lower()):continue
            if direction(l)!=side:continue
            if topic==METRIC and not metric_flows(l,token,logs):
                unresolved.add(key);continue
            if token and not any(t['address']==token and sig(t)==TRANSFER and len(t['topics'])==3 and
                addr(t['topics'][1])==a.lower() and int(t['data'],16)>0 for t in logs):
                unresolved.add(key);continue
            if not spec['marker'] and k=='direct' and not any(addr(t['topics'][1])==a.lower() for t in credits) and r['from'] not in receivers:
                unresolved.add(key);continue
            pools.add(key);idx.append(int(l['logIndex'],16))
    reason=''
    if receivers and not credits:reason='credit_unconfirmed'
    elif spec['marker'] and not markers:reason='missing_execution_marker'
    elif not pools:reason='route_or_asset_unresolved'
    if '借贷工厂 V1' in d['actors']:reason='auction_factory_unverified'
    return dict(pools=sorted(pools) if not reason else [],unresolved=sorted(unresolved-pools),seen_pools=sorted(pools|unresolved),reason=reason,
                evidence=sorted(set(idx+[int(l['logIndex'],16) for l in credits+markers])))
def scan(d,k,rpc,lo,hi):
    spec=d['paths'][k]['detector']
    logs=rpc('eth_getLogs',[dict(spec['query'],fromBlock=hex(lo),toBlock=hex(hi))])
    txs={l['transactionHash']:l for l in logs if not l.get('removed')}
    if 'profiles' not in spec:
        txs={l['transactionHash']:l for l in logs if not l['topics'] and
             any(l['data'].startswith(pid) for _,pid,_ in d['pools'].values() if pid)}
    if len(txs)>400:raise OverflowError('receipt budget')
    receipts=rpc.batch([('eth_getTransactionReceipt',[tx]) for tx in txs])
    blocks=list(dict.fromkeys(l['blockNumber'] for l in txs.values()))
    headers=dict(zip(blocks,rpc.batch([('eth_getBlockByNumber',[n,False]) for n in blocks])))
    out=[]
    for (tx,l),r in zip(txs.items(),receipts):
        h=headers[l['blockNumber']]
        if r['transactionHash']!=tx or r['blockHash']!=l['blockHash'] or h['hash']!=l['blockHash']:raise ValueError('changed block')
        info=classify(d,k,r)
        out.append(dict(tx=tx,ts=int(h['timestamp'],16),block=int(h['number'],16),idx=int(r['transactionIndex'],16),
          block_hash=h['hash'],confidence='verified' if info['pools'] else 'candidate',**info))
    return out

if __name__=='__main__':
    from .prepare import BUILD
    from .policy import CONTROLS
    from .registry import SYMBOLS
    d=compile_specs(json.loads((BUILD/'study.json').read_text()),BUILD/'proofs')
    for s,v in d.items():
        for k,route in v['paths'].items():
            assert s in (*CONTROLS,*SYMBOLS,'MOR','GONE') or v['chain']=='Solana' or 'detector' in route,s
    import csv
    with (BUILD.parent/'buyback-predictability-v1/pool_metrics.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            v=d[row['symbol']]
            assert row['pool_key'] in v['pools']
            v['paths'][row['kind']].setdefault('keys',[]).append(row['pool_key'])
    assert sum(len(path['keys']) for v in d.values() for path in v['paths'].values())==334
    (BUILD/'manifest.json').write_text(json.dumps(d,ensure_ascii=False,indent=1))

