"""Build local channel metadata and replay reference receipts for pool recognition."""
from pathlib import Path
import csv, json, gzip
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
from .transport import Reader
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'outputs/buyback-research-dataset-v1/csv'
BUILD=ROOT/'outputs/buyback-universe'
def read(n):
    with (SRC/(n+'.csv')).open(encoding='utf-8-sig') as f:yield from csv.DictReader(f)
def create():
    D={r['symbol']:dict(chain=r['chain'],actors={},pools={},scope=r['scope_note'],rule=r['rule_text'],primary_kind=r['primary_kind']) for r in read('buyback_mechanisms')}
    for r in read('actors'):
        if r['address']:D[r['symbol']]['actors'][r['role_label']]=r['address']
    for r in read('pools'):
        D[r['symbol']]['pools'][r['pool_key']]=[r['pool_address'],r['pool_id'],r['token_in']]
    orders=defaultdict(list); events={}
    for r in read('buyback_events'):
        s=r['symbol'];kind=r['buyback_type'];h=r['event_id']
        e=dict(tx=r['tx_hash'],ts=int(r['unix_s']),pools=[],kind=kind,payer=r['payer'],entry=r['entry_address'],receiver=r['receiver'],sender=r['tx_sender'])
        events[h]=e;orders[s,kind].append(e)
    for r in read('buyback_swaps'):
        e=events[r['event_id']]
        e['pools'].append([r['pool_key'],r['log_index']])
    for (s,kind),arr in orders.items():
        arr.sort(key=lambda x:x['ts'])
        d=D[s]; d.setdefault('paths',{})
        most=Counter(p for e in arr[-120:] for p in {v[0] for v in e['pools']})
        a=[arr[i] for i in sorted(set([0,len(arr)//2]+[len(arr)-x for x in [1,2,3,4] if x<=len(arr)]))]
        # Add the newest known receipt per missing pool. These are positive controls only.
        missing={k for e in arr for k,_ in e['pools']}-{k for e in a for k,_ in e['pools']}
        for e in reversed(arr):
            if not missing:break
            keys={k for k,_ in e['pools']}
            if keys & missing:
                a.append(e);missing-=keys
        a.sort(key=lambda e:(e['ts'],e['tx']))
        d['paths'][kind]=dict(refs=a,prior_pool=min(most,key=lambda k:(-most[k],k)),last=arr[-1]['ts'],n=len(arr),activity=sum(e['ts']>=1796601600 for e in arr))
    assert len(D)==78
    BUILD.mkdir(exist_ok=True)
    (BUILD/'study.json').write_text(json.dumps(D,ensure_ascii=False,indent=1))
    return D

def sample(item):
    chain,txs=item
    root=BUILD/'proofs';root.mkdir(exist_ok=True)
    rpc=Reader(chain)
    waiting=[h for h in txs if not (root/(h+'.gz')).exists()]
    n=20 if rpc.archive else 5
    for i in range(0,len(waiting),n):
        batch=waiting[i:i+n]
        def collect(hashes):
            try:
                results=rpc.batch([('eth_getTransactionReceipt',[h]) for h in hashes])
            except Exception as exc:
                if len(hashes)>1:
                    for h in hashes:collect([h])
                else:print(chain,'sample failure',hashes[0][:10],str(exc)[:160],flush=True)
                return
            for h,r in zip(hashes,results):
                assert r['transactionHash']==h
                (root/(h+'.gz')).write_bytes(gzip.compress(json.dumps(r).encode()))
        collect(batch)
    print(chain,len(txs),'finished',flush=True)
if __name__=='__main__':
    groups=defaultdict(set)
    for s,d in create().items():
        if s in ('SKY','OLY','AVNT') or d['chain']=='Solana' or '池规则' in d['actors'] and '回购代理' in d['actors']:continue
        for c in d['paths'].values():groups[d['chain']].update(e['tx'] for e in c['refs'])
    with ThreadPoolExecutor(7) as pool:list(pool.map(sample,groups.items()))
