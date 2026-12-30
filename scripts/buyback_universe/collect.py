"""Per-channel checkpoints. No write privileges on either upstream ledger."""
from pathlib import Path
import json,sqlite3,time
from . import routes,registry,solana,other
from .transport import Reader,SolReader,CHAINS,SOL,archive
from .policy import CONTROLS

V1=Path.home()/'Library/Application Support/BuybackForward/v1'
HOME=V1.parent/'universe'
def cadence(s,path,recent):
    # Avoid a 30-minute polling interval on observed 10–35 minute paths.
    if s in CONTROLS or s in ('RAY','MOR','TORUS','FWA','HYDRA'):return 300
    if recent or path['activity'] or s in ('PSTR','FAZE','GONE','MNDE','PUMP','JUP'):return 1800
    return 86400

def adapt(d,k,event):
    """Only matched pools can become labels. Preserve raw evidence on abstention."""
    if 'pools' not in event:
        allowed=d['paths'][k]['keys']
        by_id={(pid or a):key for key,(a,pid,_) in d['pools'].items() if key in allowed}
        ids=event.get('extra',{}).get('pools') or ([event['pool']] if event.get('pool') else [])
        matched={by_id[x] for x in ids if x in by_id}
        if len(matched)!=len(set(ids)) or not ids:
            event.update(confidence='candidate',reason='unresolved_pool')
        event['pools']=sorted(matched)
    event.setdefault('confidence','verified')
    if not set(event['pools']).issubset(d['paths'][k]['keys']):raise ValueError('pool outside channel')
    if event['confidence']!='verified':
        event['reason']=event.get('extra',{}).get('reason') or event.get('reason','unverified')
    return event

def control(s,prev):
    db=sqlite3.connect((V1/'experiment.sqlite3').as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    try:
        db.execute('BEGIN')
        r=dict(db.execute('select * from state where symbol=?',(s,)).fetchone())
        if prev and (r['height']<prev['height'] or
                r['height']==prev['height'] and r['hash']!=prev['hash']):raise ValueError('control reset')
        if time.time()-r['ts']>1200:raise ValueError('control feed stale')
        lo=prev['height']+1 if prev else db.execute('select min(lo) from scans where symbol=?',(s,)).fetchone()[0]
        data=[json.loads(x[0]) for x in db.execute(
            'select data from events where symbol=? and block>=? and block<=? order by block,ts',(s,lo,r['height']))]
        return dict(lo=lo,hi=r['height'],hash=r['hash'],ts=r['ts'],source='v1/'+r['source'],
                    params=json.loads(r['params']),events=data)
    finally:db.close()

# One chain worker processes a small batch, retaining its own RPC header cache.
def remote(chain,idx=0):
    if chain=='Solana':return SolReader(0,url=SOL[idx])
    return Reader(chain,idx)

def read(s,d,k,prev,rpc,tip):
    height,head=tip
    if d['chain']=='Solana':
        # Consecutive Solana slots can share a timestamp. Leave the latest
        # seconds open rather than losing the next slot at the boundary.
        head-=3
        since=prev['ts'] if prev else head-(300 if s=='RAY' else 1800)
        if head<since:raise ValueError('older Solana checkpoint')
        rows=solana.scan(s,rpc,since,head)
        return dict(lo=prev['height']+1 if prev else None,hi=height,ts=head,hash='',source=rpc.source,
                    params=dict(since=since),events=rows)
    if prev:
        if height<prev['height'] or rpc.block(prev['height'])['hash']!=prev['hash']:
            raise ValueError('checkpoint mismatch')
        lo=prev['height']+1
    else:
        depth={'Ethereum':9400,'Arc':4800,'Robinhood Chain':43000,'HyperEVM':850,
               'Gnosis Chain':8500,'Arbitrum':26500,'Monad':24000}[d['chain']]
        lo=height-depth+1
    span={'Ethereum':13500,'HyperEVM':7200,'Arc':30000,'Robinhood Chain':255000,
          'Arbitrum':47000,'Monad':330000,'Gnosis Chain':19000}[d['chain']]
    hi=min(height,lo+span-1)
    while True:
        try:
            if hi<lo:rows=[]
            elif s in registry.SYMBOLS:rows=registry.scan(s,rpc,lo,hi)
            elif s in other.SYMBOLS:rows=other.scan(s,rpc,lo,hi)
            else:rows=routes.scan(d,k,rpc,lo,hi)
            break
        except OverflowError:
            if hi==lo:raise
            hi=(lo+hi)//2
    h=rpc.block(hi)
    if rows and rpc('eth_getBlockByNumber',[hex(hi),False])['hash']!=h['hash']:raise ValueError('range changed')
    if any(not lo<=r['block']<=hi for r in rows):raise ValueError('event outside scan')
    return dict(lo=lo,hi=hi,ts=int(h['timestamp'],16),hash=h['hash'],source=rpc.source,params=chain_params(s,d,rpc,hi),events=rows)

def worker(tasks,queue):
    clients={}
    for s,d,k,prev in tasks:
        try:
            if s in CONTROLS:
                batch=control(s,prev)
            else:
                chain=d['chain']
                count=len(SOL) if chain=='Solana' else len(CHAINS[chain][3])+int(chain=='Ethereum' and bool(archive()))
                errors=[]
                for i in range(count):
                    try:
                        if i not in clients or time.monotonic()-clients[i][2]>90:
                            rpc=remote(chain,i)
                            clients[i]=(rpc,rpc.tip(),time.monotonic())
                        rpc,tip,_=clients[i]
                        batch=read(s,d,k,prev,rpc,tip)
                        break
                    except Exception as exc:
                        errors.append(str(exc)[:180])
                else:raise RuntimeError(' | '.join(errors))
            batch['events']=[adapt(d,k,e) for e in batch['events']]
            queue.put((s,k,batch,None))
        except Exception as exc:queue.put((s,k,None,str(exc)[:400]))

def chain_params(s,d,rpc,hi):
    """Optional live state. Degrade the affected model only if unavailable."""
    if s not in ('HYDRA','INFX','GONE'):return {}
    def call(to,selector):return 'eth_call',[dict(to=to,data=selector),hex(hi)]
    try:
        if s=='GONE':
            buyer=other.VAULT
            threshold,paused=map(lambda x:int(x,16),rpc.batch([call(buyer,'0x220923e3'),call(buyer,'0xbcd7bc5e')]))
            bal=int(rpc.post([dict(id=1,jsonrpc='2.0',method='eth_getBalance',params=[buyer,hex(hi)])])[0],16)
            if not threshold or paused not in (0,1):raise ValueError('unexpected threshold state')
            return dict(balance=str(bal),threshold=str(threshold),paused=paused,
                        funded=bal>=threshold and not paused,source='MON/buybackThreshold/buybackPaused')
        a=d['actors'];buyer=a['付款与销毁'];token=a['目标代币']
        vals=rpc.batch([call(buyer,i) for i in ('0xf586c6d9','0x2704ca92','0x67ceadab')]+
                       [call(token,'0xe90225cb'),call(a['支付资产'],'0x70a08231'+buyer[2:].zfill(64))])
        pair,last,wait,registered,bal=(int(x,16) for x in vals)
        expected=d['pools'][d['paths']['direct']['prior_pool']][0]
        return dict(route_ok=pair==int(expected,16) and registered==int(buyer,16),
                    last=last,cooldown=wait+1,balance=str(bal),funded=bal>0,source='BuynBurnInterval + 1 / balanceOf')
    except Exception as exc:return dict(state_error=str(exc)[:120])
