"""Audit Chainlink Reserve funding via Ethereum event logs, supports offline replay.
Usage: python3 verify_link.py --fetch  # calls public RPC and stores timestamped immutable responses
       python3 verify_link.py          # offline, verifies SHA256, boundaries, transfers and reconciliation
"""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv, io, json, hashlib, time, sys, urllib.request, gzip
if not __debug__: raise RuntimeError("Do not disable audit checks with -O")
folder=Path(__file__).resolve().parent
raw=folder/'raw'
api='https://mainnet.gateway.tenderly.co'
fetch='--fetch' in sys.argv
if fetch:raw.mkdir(exist_ok=True)
archive=folder/'link-ethereum.jsonl.gz'
cached={}
used={}
if archive.exists() and not fetch:
 with gzip.open(archive,'rt',encoding='utf8') as f:
  for line in f:
   entry=json.loads(line)
   key=hashlib.sha256(json.dumps(entry['request']).encode('utf8')).hexdigest()
   assert key not in cached
   cached[key]=entry
d0='2026-11-20'
d1='2026-12-20' # exclusive
LINK='0x514910771af9ca656af840dff83e8264ecf986ca'
USDC='0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
WALLET='0x8f3b89e0a78d16eab1493cc8bbc6f6f33339bc70'
RESERVE='0x9a709b7b69ea42d5eeb1cebc48674c69e1569ec6'
AGG='0x5680681ed3767b96914ce741a308155c7fb9171d'
TRANSFER='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
def pad(s):return '0x'+s[2:].zfill(64)
def sha(data):return hashlib.sha256(data).hexdigest()
def rpc(method,params):
 req={'id':1,'jsonrpc':'2.0','method':method,'params':params}
 payload=json.dumps(req).encode('utf8')
 fn=raw/(method+'-'+sha(payload)+'.json')
 if sha(payload) not in cached and not fn.exists():
  if not fetch: raise FileNotFoundError(fn)
  for i in range(5):
   try:
    data=urllib.request.urlopen(urllib.request.Request(api,data=payload,headers={'Content-Type':'application/json'}),timeout=20).read()
    utc=datetime.now(timezone.utc).isoformat()
    doc=json.loads(data)
    if 'error' in doc or doc.get('result') is None:raise ValueError(str(doc.get('error')))
    fn.write_text(json.dumps({'url':api,'request':req,'fetched_at_utc':utc,'sha256':sha(data),'body':data.decode('utf8')}))
    break
   except Exception as e:
    print('retry',i,e,method,str(params)[:130],flush=True)
    if i==4:raise
    time.sleep(2**i)
 r=cached.get(sha(payload)) or json.loads(fn.read_text())
 used[sha(payload)]=r
 assert r['request']==req and r['url']==api and sha(r['body'].encode('utf8'))==r['sha256']
 return json.loads(r['body'])['result']
def block(b):
 info=rpc('eth_getBlockByNumber',[hex(b),False])
 assert int(info['number'],16)==b
 return info
def stamp(b):return int(block(b)['timestamp'],16)
def ts(iso):return int(datetime.fromisoformat(iso+'T00:00:00+00:00').timestamp())
def boundary(iso):
 t=ts(iso)
 b=26651288+round((t-ts('2026-12-17')-59675)/12.055)
 for _ in range(12):
  diff=t-stamp(b)
  if diff==0 or (diff<0 and stamp(b-1)<t):break
  b+=(diff+11)//12
 assert stamp(b-1)<t<=stamp(b)
 return b
def scan(args):
 kind,start,end=args
 def logs(asset,fr,to):
  topics=[TRANSFER,fr,to] if to else [TRANSFER,fr]
  return rpc('eth_getLogs',[dict(address=asset,fromBlock=hex(start),toBlock=hex(end),topics=topics)])
 if kind=='in':return logs(LINK,None,pad(WALLET))
 if kind=='out':return logs([LINK,USDC],[pad(WALLET),pad(AGG)],None)
 if kind=='reserve':return logs(LINK,None,pad(RESERVE))
 raise ValueError(kind)
def scanall(low,high,kinds):
 jobs=[(kind,start,min(start+1499,high-1)) for kind in kinds for start in range(low,high,1500)]
 data={key:[] for key in kinds}
 with ThreadPoolExecutor(4) as ex:
  for i,(job,events) in enumerate(zip(jobs,ex.map(scan,jobs))):
   if fetch and i%25==0:print(i,'/',len(jobs),job,flush=True)
   for e in events: 
    assert not e['removed'] and job[1]<=int(e['blockNumber'],16)<=job[2]
   data[job[0]].extend(events)
 return data
def load():
 assert rpc('eth_chainId',[])=='0x1'
 with ThreadPoolExecutor(2) as ex:
  low,high=ex.map(boundary,[d0,d1])
 print('boundaries',low,high,flush=True)
 data=scanall(low,high,['in','out'])
 return low,high,data
def key(e):
 return (e['transactionHash'],int(e['logIndex'],16))
def value(e):return int(e['data'],16)
def iso(e):return datetime.fromtimestamp(int(e['blockTimestamp'],16),timezone.utc).isoformat()
def fmt(n,dec=18):return format(Decimal(n)/(10**dec),'f')
def verify_receipt(row):
 tx,event_list=row
 rc=rpc('eth_getTransactionReceipt',[tx])
 assert rc['transactionHash']==tx and rc['status']=='0x1'
 all_logs={key(e):e for e in rc['logs']}
 assert len(all_logs)==len(rc['logs'])
 for e in event_list:
  a=all_logs[key(e)]
  assert not a['removed'] and a['blockHash']==rc['blockHash']
  for field in ['transactionIndex','blockNumber','blockHash','address','topics','data']:
   assert a[field]==e[field]
 for e in rc['logs']:
  if e['address']==USDC and e['topics'][0]==TRANSFER:assert e['topics'][2]!=pad(WALLET),'unexpected USDC refund'
 return tx
def summarize(data,lo,hi,check=False):
 incoming=data['in']
 usdc=[e for e in data['out'] if e['address']==USDC and e['topics'][1]==pad(WALLET)]
 forward=[e for e in data['out'] if e['address']==LINK and e['topics'][1]==pad(WALLET)]
 reserve=data['reserve']
 assert all(e['topics'][0]==TRANSFER and ts(lo)<=int(e['blockTimestamp'],16)<ts(hi) for e in incoming+data['out']+reserve)
 assert all(e['topics'][2]==pad(WALLET) and e['address']==LINK for e in incoming)
 assert all(e['topics'][2]==pad(AGG) for e in forward)
 assert all(e['topics'][1]==pad(AGG) and e['topics'][2]==pad(RESERVE) and e['address']==LINK for e in reserve)
 assert sorted(key(e) for e in reserve)==sorted(key(e) for e in data['out'] if e['address']==LINK and e['topics'][2]==pad(RESERVE))
 # One and the same reserve transfer appears in the out and reserve scans. Only include it once.
 events=incoming+usdc+forward+reserve
 assert len(set(key(e) for e in events))==len(events)
 txs=defaultdict(list)
 for e in events:txs[e['transactionHash']].append(e)
 if check:
  with ThreadPoolExecutor(3) as ex:list(ex.map(verify_receipt,txs.items()))
  for e in reserve:
   b=block(int(e['blockNumber'],16))
   assert b['hash']==e['blockHash'] and b['timestamp']==e['blockTimestamp']
   assert b['transactions'][int(e['transactionIndex'],16)]==e['transactionHash']
 # One transaction can contain multiple legs. Match all spend/incoming legs by transaction hash.
 records=[]
 proof=[]
 for tx,logs in txs.items():
  e=logs[0]
  assert all(iso(l)==iso(e) and l['blockHash']==e['blockHash'] for l in logs)
  rcv=[l for l in logs if l in incoming]
  pay=[l for l in logs if l in usdc]
  if pay and rcv:
   assert Counter(l['topics'][2] for l in pay)==Counter(l['topics'][1] for l in rcv)
   n=sum(map(value,pay))
   q=sum(map(value,rcv))
   kind='purchase'
   records.append((iso(e)[:10],tx,n,q))
  elif rcv:
   kind='direct_link'
   n=0
   q=sum(map(value,rcv))
  elif any(l in forward for l in logs):
   kind='forward'
   n=sum(map(value,pay))
   q=sum(value(l) for l in logs if l in forward)
   assert n in (0,1),'unmatched USDC'
  else:
   assert all(l in reserve for l in logs),'unmatched spend'
   kind='reserve'
   n=0
   q=sum(map(value,logs))
  proof.append(dict(utc=iso(e),block=int(e['blockNumber'],16),tx=tx,kind=kind,usdc=fmt(n,6),link=fmt(q),log_indices=sorted(key(l)[1] for l in logs)))
 daily=[]
 for d in sorted(set(iso(l)[:10] for l in events)):
  def day(logs):return [l for l in logs if iso(l)[:10]==d]
  purchases=[r for r in records if r[0]==d]
  spent=sum(r[2] for r in purchases)
  bought=sum(r[3] for r in purchases)
  received=sum(map(value,day(incoming)))
  forwarded=sum(map(value,day(forward)))
  booked=sum(map(value,day(reserve)))
  assert received==forwarded
  assert abs(forwarded-booked)<=10**9,'reserve amounts differ by more than 0.000000001 LINK'
  assert max(int(l['blockNumber'],16) for l in day(forward))<min(int(l['blockNumber'],16) for l in day(reserve))
  daily.append(dict(date=d,tx_count=len(purchases),spent_usdc=fmt(spent,6),purchased_link=fmt(bought),direct_link=fmt(received-bought),reserve_link=fmt(booked),first_trade=purchases[0][1],reserve_tx=day(reserve)[0]['transactionHash']))
 return dict(start_utc=lo,end_exclusive_utc=hi,tx_count=len(records),spent_usdc=fmt(sum(r[2] for r in records),6),purchased_link=fmt(sum(r[3] for r in records)),direct_link=fmt(sum(map(value,incoming))-sum(r[3] for r in records)),reserve_link=fmt(sum(map(value,reserve))),days_with_activity=daily),sorted(proof,key=lambda x:(x['block'],x['log_indices'][0]))
def main():
 low,high,data=load()
 data.update(scanall(low,high,['reserve']))
 mainstats,proof=summarize(data,d0,d1,True)
 edges=[]
 for start,end in [('2026-11-19',d0),(d1,'2026-12-21')]:
  stats,_=summarize(scanall(boundary(start),boundary(end),['in','out','reserve']),start,end)
  edges.append(stats)
 # Chainlink typeAndVersion() at the final deposit block.
 for address,expected in [(WALLET,'GPV2CompatibleAuction v1.0.0'),(AGG,'Reserves 1.0.0'),('0xd6e39d42acee7abcc460e6ea78a0844a0980e78f','Fee Aggregator 1.0.0')]:
  result=rpc('eth_call',[{'to':address,'data':'0x181f5a77'},hex(26651288)])
  assert bytes.fromhex(result[2:])[64:].decode().rstrip(chr(0))==expected
 records=io.StringIO()
 wr=csv.writer(records,lineterminator=chr(10))
 wr.writerow(['utc','tx','usdc_raw','link_raw','block','usdc_log_indices','link_log_indices'])
 for row in proof:
  if row['kind']!='purchase':continue
  tx=row['tx']
  def indices(events,asset):
   return '|'.join(str(key(l)[1]) for l in events if l['transactionHash']==tx and l['address']==asset)
  wr.writerow([row['utc'],tx,int(Decimal(row['usdc'])*10**6),int(Decimal(row['link'])*10**18),row['block'],indices(data['out'],USDC),indices(data['in'],LINK)])
 csvfile=folder/'link-purchases.csv'
 if fetch:csvfile.write_text(records.getvalue())
 else:assert csvfile.read_text()==records.getvalue()
 if cached:assert set(used)==set(cached)
 if fetch:
  with archive.open('wb') as buf,gzip.GzipFile(fileobj=buf,mode='wb',mtime=0) as f:
   for h in sorted(used):f.write((json.dumps(used[h])+'\n').encode())
 times=[r['fetched_at_utc'] for r in used.values()]
 stats={'chain_id':1,'rpc':api,'wallet':WALLET,'aggregator':AGG,'reserve':RESERVE,'link':LINK,'usdc':USDC,'official_source':'https://chain.link/blog/chainlink-reserve-strategic-link-reserve','start_block':low,'end_block_exclusive':high,'fetch_start':min(times),'fetch_end':max(times),'raw_responses':len(used),'archive_sha256':sha(archive.read_bytes()),'main':mainstats,'excluded_edges':edges}
 print(json.dumps(stats,indent=2))
 report={'summary':stats,'transactions':proof}
 if fetch:(folder/'link-executions.json').write_text(json.dumps(report,indent=2)+'\n')
 else:assert json.loads((folder/'link-executions.json').read_text())==report
if __name__=='__main__':main()
