"""Offline, read-only inputs -> validated per-month AMM evidence. Run python3 -B scripts/build_amm.py."""
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D, getcontext
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'amm-buybacks'
RUNS = ROOT / 'research/buyback_paths/runs'
FIRST = RUNS / '20261221T125921Z-01'
PRIMARY = 'HYPE PUMP UNI JUP RAY CAKE BNB AAVE ASTER SKY'.split()
getcontext().prec = 72
def require(test, msg):
    if not test:
        raise ValueError(msg)

def sky(root):
    # Read the full table once. Match every leg to the independent raw log archive.
    src = root / 'research/sky_history'
    buyer = '0x374d9c3d5134052bc558f432afa1df6575f07407'
    gov = '0xbe8e3e3618f7474f8cb1d074a26affef007e98fb'
    pair = '0x2621cc0b3f3c079c1db0e80794aa24976f0b9e3c'
    token = '0x56072c95faa701256059aa122697b133aded9279'
    usds = '0xdc035d45d973e3ec169d2276ddab16f1e407384f'
    split = '0xbf7111f13386d23cb2fba5a538107a73f6872bcf'
    events = []
    changes = []
    phase = None
    def link(h): return 'https://etherscan.io/tx/'+h+'#eventlog'
    def read_csv(p):
        with p.open(encoding='utf-8-sig') as f:
            yield from csv.DictReader(f)
    overlap = {r['tx']:r for r in read_csv(FIRST/'paths/sky/trades.csv')}
    rows = iter(read_csv(src/'trades.csv'))
    addresses = [buyer,gov,pair,split]
    def topic(x):return '0x'+x[2:].zfill(64)
    transfer='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
    swap='0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
    sync='0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1'
    execute='0xffacc3c568d281ed9c440365e37ddd4f3cc5ce8e5ccac4b1c3b178f10c5531f3'
    kick='0xe6dde59cbc017becba89714a037778d234a84ce7f0a137487142a007e580d609'
    scale=10**18
    with gzip.open(src/'evidence.jsonl.gz','rt') as f:
        for line in f:
            stamp,block,_,h,_,_,logs=json.loads(line)
            if not any(a==buyer and t and t[0]==execute for i,a,t,d in logs):continue
            r=next(rows)
            require(r['tx']==h and block==int(r['block']) and datetime.fromisoformat(r['utc']).timestamp()==stamp and r['pool']==pair,h)
            bypos={i:(a,t,d) for i,a,t,d in logs}
            def at(key,who,sig):
                a,t,d=bypos[int(r[key])]
                require(a==who and t[0]==sig,h)
                return [int(d[i:i+64],16) for i in range(2,len(d),64)]
            s=int(r['swap_log']);e=int(r['exec_log']);k=int(r['kick_log'])
            require(int(r['sync_log'])==s-1 and s<e<k and bypos[s][1][1:]==[topic(buyer),topic(gov)],h)
            x,y=at('sync_log',pair,sync)
            a,b,c,d=at('swap_log',pair,swap)
            u,v=at('exec_log',buyer,execute)
            require(u==at('kick_log',split,kick)[1] and v==c and d==0 and b>=u>0 and c>0,h)
            require(D(r['usds_in'])*scale==u and D(r['sky_out'])*scale==v and D(r['extra_usds'])*scale==b-u,h)
            for addr,from_,to,qty in [(usds,buyer,pair,u),(token,pair,gov,v)]:
                require(sum(1 for i,z,t,raw in logs if z==addr and t==[transfer,topic(from_),topic(to)] and i<s and int(raw,16)==qty)==1,h)
            x0,y0=x+c-a,y-b
            require(c==997*u*x0//(1000*y0+997*u),h)
            pre,post=D(y0)/x0,D(y)/x
            move=round((post/pre-1)*100,10)
            require(move==D(r['move_pct']) and round(pre,14)==D(r['before_usds_per_sky']) and round(post,14)==D(r['after_usds_per_sky']),h)
            if h in overlap:
                prior=overlap.pop(h)
                require(int(prior['lot_wei'])==u and int(prior['sky_wei'])==v and int(prior['swap_log'])==s,h)
            if phase!=u and events and block<24656386:
                changes.append(dict(time=r['utc'],label='观察到单笔支付变为 '+r['usds_in']+' USDS（首笔成交）',url=link(h)))
            phase=u
            note=f"Sync #{s-1} · Exec #{e} · Kick #{k}"
            if b!=u:note+=' · 池另收 '+r['extra_usds']+' USDS，未计入协议支付'
            events.append(dict(time=r['utc'],id=h,block=block,kind='direct',url=link(h),label='回购买入',note=note,
                legs=[dict(pool=pair,poolUrl='https://etherscan.io/address/'+pair+'#code',pos=s,input='USDS',output='SKY',
                    paid=r['usds_in'],amount=r['sky_out'],move=float(move),before=r['before_usds_per_sky'],after=r['after_usds_per_sky'])]))
    require(next(rows,None) is None and not overlap and len(events)==21324,'SKY full history/overlap mismatch')
    for row in read_csv(FIRST/'paths/sky/changes.csv'):
        changes.append(dict(time=row['config_utc'],label=f"分配 {row['burn_pct']}% · 每笔 {row['lot_usds']} USDS · 最短 {row['hop_s']} 秒",url=link(row['tx'])))
    return dict(symbol='SKY',name='Sky',chain='Ethereum',kind='direct',
        rule='公开触发，满足账面、冷却和预言机报价门槛后执行。截点配置为每轮 6,000 USDS，55% 买入，最短间隔 2,119 秒。',
        path='Splitter 分配 → Flapper 执行 → Uniswap V2 的 SKY / USDS 池',
        destination='SKY 进入治理代理，后续奖励和销毁可使用历史库存。余下的 USDS 分给质押奖励。',
        scope='从主网区块 20,663,735 查至 26,679,166（2026-12-21 13:50:23 UTC）。只含这条执行路径，末日不完整。逐笔比对 Swap、付款、金库收款及相邻 Sync，按储备比计算池价。',
        source='../research/sky_history/README.md',example='https://etherscan.io/address/'+buyer+'#code',
        actors=[dict(label=n,address=x,url='https://etherscan.io/address/'+x+'#code') for n,x in zip(['执行合约','治理代理','交易池','分配器'],addresses)],
        events=events,changes=changes)

def stamp(time):
    z=datetime.fromisoformat(time.replace('Z','+00:00'))
    require(z.tzinfo is not None,time)
    return int(z.timestamp())

def month(t):return datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m')
def positive(v):return v not in ('',None) and D(str(v)).is_finite() and D(str(v))>0
def clean(v):return str(v) if v not in ('',None) else None
def valid_url(url):return isinstance(url,str) and url.startswith('https://') and bool(urlparse(url).hostname)
ADDR=r'0x[0-9A-Fa-f]{40}'
HASH=r'0x[0-9A-Fa-f]{64}'
B58=r'[1-9A-HJ-NP-Za-km-z]'
# PoolKey identities verified for this archive. Unseen shared pools need separate review.
V4_PAIRS={
    '0x230ecd3c25b44af30db59c15f70df7794eb13f67a200f230b7400daa96fe804d': ('ETH','FWA'),
    '0x4bc5c4f252776c4a87047884f42bfa6f7ba98599d30a22496648b9f660354355': ('ETH', 'LINK'),
    '0x50ae33c238824aa1937d5d9f1766c487bca39b548f8d957994e8357eeeca3280': ('USDC', 'LINK'),
    '0xb2b5618903d74bbac9e9049a035c3827afc4487cde3b994a1568b050f4c8e2e4': ('ETH', 'LINK'),
    '0xec219fb1d62c4372bf4ece4d0777a626d20348cc32565923af5cd30bdb9563a8': ('WETH', 'LINK'),
    '0x2e9eef85c2822c6ec9ee3d3e7da32873797c478de9815ca3021c4b21665b619d': ('ETH', 'ETHFI'),
    '0xdc7fce4bd99f38e199da4a12c2c029195aa80c29d86b3176b3c1c99e25278d5c': ('ETH', 'ETHFI'),

    '0x553f5e94603f1fcdaa08eb22499d59e4a39e2f8d071c3c6946c27e5e38754ffc': ('ETH', 'ETHFI'),
    '0x7538d3111238148077980be904fcb7eb6efd7e729978be59c65f5fb1ae2fb309': ('USDT', 'ETHFI'),
    '0x526cc4c56982e84ce640c387c0a5454fc2030d30f7fc77a8bb64d71718edbdaa': ('ETH', 'ETHFI'),

    '0x950dbfdcf1539f6112326ccf59f6c6c6fce494c2ef16a0a21c85aa5945cc6cfd': ('ezETH','REZ'),
    '0xc54493a23ae7d31ebee8a668f1ebf9fd7046ac98670612cc7d9bafd47c7ed963': ('ETH','COW'),
    '0x1c60dc7ce348dc9f1e8992c027350acfda4ba66e2365aa87cbdd98c490185088': ('ETH','AAVE'),
    '0x2187d779d9b173dd7202b38b54dca6eb04d1b32ca261980869195b5b9fa97ef8': ('USDC', 'AAVE'),
    '0xba2b2a8995d4698d7a8be56cf686bee3da8aa9b10b11535c43e91c1a670f7021': ('USDT', 'AAVE'),
    '0xcd019866bb9876e0c3f135bc5fe856a0566d490c1b2fcca97e8205ee25048e6f': ('UNI', 'AAVE'),
    '0x1b41a46ff6d543cff31a027b03fe6299777e9a1db12680a7346f4d138d7c656a': ('USDT', 'COW'),
    '0xeb1aa9f45b04b2a0b8fff2e114d4c9099298ef1403f2ab4d7df502dd8a3362f0': ('USDT', 'COW'),
    '0xe7e64a776c0c57da08b21758e556a6704857c0a6f566f60f583ffe261b13baef': ('USDC', 'REZ'),
    '0xd790576b49a17562cd29054c4dd79d3c3fa17aeb14432cd9c20dc3b382f5042c': ('ETH', 'PENDLE'),
    '0x35a69205bed8888653505ba8bdb26c07682efb3a2ac907fd9a481018e2bcbdeb': ('UNI', 'PENDLE'),
    '0xd2ad94b8525f9e8850e4766339fad4382f95c89a13f0892454d88cfbce04c0c9': ('USDC', 'PENDLE'),
    '0xd1a94ee7e5c1db913ece2db4b671be4b30ba81bf6060cf6d9487c428182cf153': ('ETH', 'PENDLE'),
    '0xdc9c05579031efea5ed16baa1b720871eff7af1e339e335a9cfe294a6e814a8c': ('USDT', 'PENDLE'),
    '0x8e3af7255dfefbcd6c4b0e3680a33a9bd5d588befb2c48f5ae404225b9816045': ('USDC', 'PENDLE'),
    '0xb46ed79ece372d580e01dd798cf8cb2455b48a2c6639b928abd056e7c9bde17a': ('COMP', 'PENDLE'),
    '0xb1aabf4d36e1e062d7cd067b90c740d480934eb6933e47348f2f01f1eb71b1e8': ('ETH', 'SWELL'),
    '0x8592a6b99f79630f1df3781ee89149fbb12b01c7e1df0e82c4069981564cb409': ('USDC', 'SWELL'),
}
EKUBO_CORE='0x00000000000014aa86c5d3c41765bb24e11bd701'
EKUBO_PAIRS={
    '0xedeaae143f233a3a5d4fabd3166afa0e2108fe7741489237274b939ca17fcff8':('ETH', 'EKUBO'),
    '0x3f710124fd42693734ce3843bf74b33bb67f8eacfddf30772225cc0186c8e55f':('WBTC', 'EKUBO'),
    '0x5f06cfafaa77f98acf24f25b7a6d24af7896e165e2e78045855e432e5245d136':('USDC', 'EKUBO'),
    '0x1aaf75dd5f245ecab22d5ef640cfebd553e84e61d097b303fb0bc0ded1b46789':('USDT', 'EKUBO'),
    '0x94e1a3deb56bded513251fb7b7436c14c18e8e7c169138ce525fd94449481831':('USDe', 'EKUBO'),
    '0x5140fda1dac210b280a184953b8977277599acccba7824f425b6db2f36749e09':('BOLD', 'EKUBO'),
}

def check_leg(e,l,symbol):
    """No protocol metrics are inferred from settlement totals, prices, names or burn events."""
    tx=e.get('id','')
    sol=bool(re.fullmatch(B58+'{84,90}',tx))
    require(sol or re.fullmatch(HASH,tx),f'{symbol}: no on-chain tx {tx}')
    require(valid_url(e.get('url')) and tx.lower() in e['url'].lower(),f'invalid transaction URL: {e.get("url")}')
    require(str(e.get('block','')).isdigit() and int(e['block'])>0,f'missing block {tx}')
    address=l.get('pool','')
    require(re.fullmatch(B58+'{32,44}' if sol else ADDR,address),f'bad pool {address}')
    pid=l.get('poolId')
    if symbol in ('ARROWFARM','PACKD') or l.get('output') in ('ARROWFARM','PACKD') or address.lower() in ('0x8366a39cc670b4001a1121b8f6a443a643e40951','0x81af43b4a865633cd16c9758569cdb5846c54caf'):
        if __package__:from .buyback_v34 import check_leg as check_rh
        else:from buyback_v34 import check_leg as check_rh
        check_rh(e,l,symbol)
    if symbol=='AVNT' or l.get('output')=='AVNT':
        require(symbol=='AVNT','wrong AVNT asset')
        if __package__:from .buyback_v33 import check_leg as check_avnt
        else:from buyback_v33 import check_leg as check_avnt
        check_avnt(e,l)
    if symbol=='FWA' or pid=='0x230ecd3c25b44af30db59c15f70df7794eb13f67a200f230b7400daa96fe804d':
        require(symbol=='FWA','wrong V4 asset')
        if __package__:from .buyback_v32 import check_leg as check_fwa
        else:from buyback_v32 import check_leg as check_fwa
        check_fwa(e,l)
    if symbol=='SWELL' or pid in ('0xb1aabf4d36e1e062d7cd067b90c740d480934eb6933e47348f2f01f1eb71b1e8','0x8592a6b99f79630f1df3781ee89149fbb12b01c7e1df0e82c4069981564cb409'):
        require(symbol=='SWELL','wrong V4 asset')
        if __package__:from .buyback_v29 import check_leg as check_swell
        else:from buyback_v29 import check_leg as check_swell
        check_swell(e,l)
    if symbol=='OHM':
        if __package__:from .buyback_v28 import check_leg as check_ohm
        else:from buyback_v28 import check_leg as check_ohm
        check_ohm(e,l)
    if symbol=='GNO':
        if __package__:from .buyback_v27 import check_leg as check_gno
        else:from buyback_v27 import check_leg as check_gno
        check_gno(e,l)
    if symbol=='MOR' or address.lower()=='0xe5cf22ee4988d54141b77050967e1052bd9c7f7a':
        require(symbol=='MOR' and not pid and address.lower()=='0xe5cf22ee4988d54141b77050967e1052bd9c7f7a' and e.get('kind')=='linked','wrong MOR pool or kind')
        require(e['url']=='https://arbiscan.io/tx/'+tx+'#eventlog' and l.get('poolUrl')=='https://arbiscan.io/address/'+address,'wrong MOR chain')
        require(l['input']=='WETH' and l['output']=='MOR','wrong MOR direction')
    if sol:
        require(not pid, 'Solana requires an actual pool account')
        if l.get('vaults'):
            require(len(set(l['vaults']))==2 and all(re.fullmatch(B58+'{32,44}',v) for v in l['vaults']),tx)
    elif address.lower()=='0x000000000004444c5dc75cb358380d2e3de08a90':
        require(V4_PAIRS.get(pid)==(l['input'],l['output']), f'unknown V4 pool or direction {tx}')
    elif address.lower()=='0x8366a39cc670b4001a1121b8f6a443a643e40951':
        require(symbol=='PACKD' and pid=='0xf40adb78665275f2cdd62e06fc29d0a892c359790017612d198086ac6cd392ef','unknown Robinhood pool ID')
    elif address.lower()==EKUBO_CORE:
        require(symbol=='EKUBO' and e.get('kind')=='direct' and EKUBO_PAIRS.get(pid)==(l['input'],l['output']),f'unknown Ekubo pool or direction {tx}')
        require(l.get('poolUrl')==f'https://prod-api.ekubo.org/pools/1/{EKUBO_CORE}/{pid}/key',f'wrong Ekubo pool key {tx}')
    elif address.lower()=='0xba12222222228d8ba445958a75a0704d566bf2c8':
        require(re.fullmatch(HASH,pid or ''),f'no Balancer pool id {tx}')
    elif address.lower()=='0xba1333333333a1ba1108e8412f11850a5c319ba9':
        require(re.fullmatch(ADDR,pid or ''),f'no Balancer pool address {tx}')
    else:
        require(not pid,'unknown shared pool')
    need=(pid[:42] if pid and address.lower().startswith('0xba1') else pid or address)
    require(valid_url(l.get('poolUrl')) and (need in l['poolUrl'] if sol else need.lower() in l['poolUrl'].lower()),f'no pool link {l.get("poolUrl")}')
    require(l.get('pos') not in ('',None) and re.search(r'\d',str(l['pos'])),f'no position {tx}')
    require(positive(l.get('paid')) and positive(l.get('amount')) and l.get('input') and l.get('output') and l['input']!=l['output'],f'bad direction {tx}')
    if l.get('move') is not None:
        require(positive(l.get('before')) and positive(l.get('after')),f'no verified pre/post {tx}')
        pct=(D(str(l['after']))/D(str(l['before']))-1)*100
        tol=max(D('0.00001'),abs(pct)*D('3e-16')) if symbol=='SDEX' else D('0.00001')
        # For the three tiny-reserve legs validate exact JS rounding after the integer reserve proof.
        exact_wei_price = (symbol=='ETHFI' and address.lower()=='0xbcf7fd8fcfafe674b725f6c2dc08e3ff450ebef6'
                           and abs(pct)>D('1e10') and float(pct)==l['move'])
        if symbol=='GNO':
            # The input rows and precise price ratios were already validated. Allow one float rounding.
            tol=abs(pct)*D('3e-16')
        require(exact_wei_price or abs(pct-D(str(l['move']))) < tol,f'bad price {tx}: {pct} / {l["move"]}')

def write_json(path,obj):
    payload=json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists() or path.read_bytes()!=payload:
        tmp=path.with_suffix('.tmp')
        tmp.write_bytes(payload);tmp.replace(path)
    return hashlib.sha256(payload).hexdigest()[:16]

def pack(project,directory):
    meta={k:v for k,v in project.items() if k not in ('events','changes')}
    symbol=project['symbol']
    if symbol in ('ARROWFARM','PACKD'):require(project['chain']=='Robinhood Chain' and project['kind']=='direct','wrong Robinhood chain or attribution')
    if symbol=='AVNT':require(project['chain']=='Base' and project['kind']=='direct','wrong AVNT network or attribution')
    if symbol=='FWA':require(project['chain']=='Ethereum' and project['kind']=='direct','wrong FWA network or attribution')
    if symbol=='SWELL':require(project['chain']=='Ethereum' and project['kind']=='linked','wrong SWELL chain or attribution')
    if symbol=='OHM':require(project['chain']=='Ethereum' and project['kind']=='linked','wrong OHM chain or attribution')
    if symbol=='GNO':require(project['chain']=='Gnosis Chain' and project['kind']=='linked','wrong GNO chain')
    if symbol=='MOR':require(project['chain']=='Arbitrum','wrong MOR network')
    require(re.fullmatch('[A-Z0-9_-]+',symbol) and project['chain'] and project['rule'] and project['scope'],symbol)
    pools=[];seen=set();seen_legs=set();buckets=defaultdict(list);labels=Counter()
    for e in project['events']:
        # Strict whitelist. Only independently attributed direct and explicitly linked trades.
        if project['kind'] not in ('direct','linked') or e['kind'] not in ('direct','linked') or not e.get('legs'):
            if valid_url(e.get('url')) and len(meta.get('excluded',[]))<3:
                meta.setdefault('excluded',[]).append({k:e.get(k,'') for k in ['id','label','url']})
            continue
        require(e['kind']==project['kind'] or e['kind']=='linked', symbol+' attribution')
        require((project['chain']=='Solana')==(not e['id'].startswith('0x')),symbol+' chain')
        txkey=e['id'].lower() if e['id'].startswith('0x') else e['id']
        require(txkey not in seen,'duplicate transaction '+e['id'])
        seen.add(txkey)
        ti=stamp(e['time']);legs=[]
        for l in e['legs']:
            check_leg(e,l,symbol)
            key=(e['id'],str(l['pos']))
            require(key not in seen_legs,'duplicate leg '+str(key));seen_legs.add(key)
            out=l['output']
            require(out.upper() in (symbol,'FW'+symbol,'W'+symbol),f'wrong target {symbol}: {out}')
            pool=dict(address=l['pool'],poolId=l.get('poolId') or '',url=l['poolUrl'],input=l['input'],output=out)
            if l.get('poolInputs'):
                inputs=l['poolInputs']
                require(isinstance(inputs,list) and len(set(inputs))==len(inputs)>1 and
                        l['input'] in inputs and out not in inputs and (not pool['poolId'] or symbol in ('GNO','OHM')),'invalid multi-asset pool')
                pool.update(inputs=inputs,input=' / '.join(inputs))
            if l.get('vaults'):pool['vaults']=l['vaults']
            if l.get('program'):pool['program']=l['program']
            if pool not in pools:
                require(all((x['address'],x['poolId'])!=(pool['address'],pool['poolId']) for x in pools), 'pool metadata conflict')
                pools.append(pool)
            legs.append([pools.index(pool),str(l['pos']),str(l['paid']),str(l['amount']),l.get('move'),clean(l.get('before')),clean(l.get('after'))])
            if 'inputs' in pool:
                legs[-1].append(l['input'])
        labels[e['kind']]+=1
        url=None if e['url']=='https://etherscan.io/tx/'+e['id']+'#eventlog' else e['url']
        buckets[month(ti)].append([ti,e['id'],int(e['block']),e['kind'],e['label'],e.get('note',''),url,legs])
    meta.update(pools=pools,months=[],counts=dict(labels),changes=sorted(project.get('changes',[]),key=lambda r:r['time']))
    if len(labels)>1:
        meta['byKind']={}
        for kind in labels:
            rows=[row for bucket in buckets.values() for row in bucket if row[3]==kind]
            meta['byKind'][kind]=dict(first=min(r[0] for r in rows),last=max(r[0] for r in rows),
                                      pools=sorted({l[0] for r in rows for l in r[7]}))
    for key,events in sorted(buckets.items()):
        events.sort(key=lambda e:(e[0],e[2],e[1]))
        digest=write_json(directory/symbol/(key+'.json'),events)
        meta['months'].append(dict(key=key,first=events[0][0],last=events[-1][0],n=len(events),version=digest))
    print(symbol,len(seen),len(seen_legs),len(pools),dict(labels))
    return meta

def build():
    from buyback_bridge_web import projects as bridge
    from buyback_paths_web import projects as paths
    from buyback_screen_web import projects as screen, reviews
    entries=[sky(ROOT),*bridge(ROOT),*paths(ROOT),*screen(ROOT)]
    by={p['symbol']:p for p in entries}
    require(len(by)==len(entries) and set(PRIMARY)<=by.keys(),'project coverage')
    for ticker,extra in reviews(ROOT).items():by[ticker].update(extra)
    from buyback_v031 import join
    join(ROOT,by)
    from buyback_v05 import join as join_v05
    join_v05(ROOT,by)
    from buyback_v06 import join as join_v06
    join_v06(ROOT,by)
    from buyback_v07 import join as join_v07
    join_v07(ROOT,by)
    from buyback_v08 import join as join_v08
    join_v08(ROOT,by)
    from buyback_v09 import join as join_v09
    join_v09(ROOT,by)
    from buyback_v10 import join as join_v10
    join_v10(ROOT,by)
    from buyback_v11 import join as join_v11
    join_v11(ROOT,by)
    from buyback_v13 import join as join_v13
    join_v13(ROOT,by)
    from buyback_v16 import join as join_v16
    join_v16(ROOT,by)
    from buyback_v17 import join as join_v17
    join_v17(ROOT,by)
    from buyback_v30 import join as join_v30
    join_v30(ROOT,by)
    from buyback_v19 import join as join_v19
    join_v19(ROOT,by)
    from buyback_v20 import join as join_v20
    join_v20(ROOT,by)
    from buyback_v21 import join as join_v21
    join_v21(ROOT,by)
    from buyback_v22 import join as join_v22
    join_v22(ROOT,by)
    from buyback_v23 import join as join_v23
    join_v23(ROOT,by)
    from buyback_v25 import join as join_v25
    join_v25(ROOT,by)
    from buyback_v26 import join as join_v26
    join_v26(ROOT,by)
    from buyback_v27 import join as join_v27
    join_v27(ROOT,by)
    from buyback_v28 import join as join_v28
    join_v28(ROOT,by)
    from buyback_v29 import join as join_v29
    join_v29(ROOT,by)
    from buyback_v31 import join as join_v31
    join_v31(ROOT,by)
    from buyback_v32 import join as join_v32
    join_v32(ROOT,by)
    from buyback_v33 import join as join_v33
    join_v33(ROOT,by)
    from buyback_v34 import join as join_v34
    join_v34(ROOT,by)
    catalog=[pack(by[k],OUT) for k in [*PRIMARY,*sorted(set(by)-set(PRIMARY))]]
    from catalog_amm_gaps import append_missing,refresh_unchanged_daily_proof
    append_missing(catalog)
    refresh_unchanged_daily_proof(next(p for p in catalog if p['symbol']=='SKY'))
    write_json(OUT/'catalog.json',dict(version=1,projects=catalog))
if __name__=='__main__':build()
