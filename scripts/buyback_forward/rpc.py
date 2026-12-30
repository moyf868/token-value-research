"""Read-only RPC. A fresh client and cache for each tick."""
import json
import subprocess
import time
ALLOWED={'eth_chainId','eth_blockNumber','eth_getLogs','eth_getBlockByNumber','eth_getTransactionByHash',
         'eth_getTransactionReceipt','eth_call','eth_getCode','eth_getStorageAt','eth_getTransactionCount'}

class ReadError(RuntimeError):
    pass

class RPC:
    def __init__(self,chain,archive=None,url=None):
        self.chain=chain
        self.cache={}
        self.archive=archive
        self.url=url or ('https://ethereum-rpc.publicnode.com' if chain==1 else 'https://base-rpc.publicnode.com')
        self.source='archive' if archive else self.url
        self.limit=50000 if chain==8453 else 30000

    def post(self,q):
        args=['/usr/bin/curl','-fsS','--connect-timeout','6','--max-time','24',
              '-H','Content-Type: application/json','--data-binary','@-',self.url]
        if self.archive:
            args=['/usr/bin/ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=6',
                  '-o','ClearAllForwardings=yes','--',self.archive['alias'],
                  "curl -fsS --max-time 24 -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:%d"%int(self.archive['port'])]
        output=subprocess.run(args,input=json.dumps(q[0] if len(q)==1 else q).encode(),capture_output=True,timeout=34)
        if output.returncode:
            raise ReadError(output.stderr.decode(errors='replace')[-250:])
        body=json.loads(output.stdout)
        items=body if isinstance(body,list) else [body]
        byid={r.get('id'):r for r in items}
        result=[]
        for req in q:
            msg=byid.get(req['id'],{})
            if msg.get('result') is None or msg.get('error'):
                raise ReadError(str((req['method'],msg.get('error','no result')))[:240])
            result.append(msg['result'])
        return result

    def batch(self, calls):
        calls=list(calls)
        if not all(m in ALLOWED for m,p in calls):
            raise ValueError('Only read-only chain queries are supported')
        out=[]
        for i in range(0,len(calls),20):
            q=[dict(id=j+1,jsonrpc='2.0',method=m,params=p) for j,(m,p) in enumerate(calls[i:i+20])]
            for attempt in range(2):
                try:
                    out.extend(self.post(q))
                    break
                except (ReadError,ValueError,subprocess.TimeoutExpired) as exc:
                    if attempt or 'range' in str(exc).lower():raise
                    time.sleep(0.6)
        return out

    def __call__(self,m,p):
        if m!='eth_getLogs':return self.batch([(m,p)])[0]
        q=p[0];a=int(q['fromBlock'],16);b=int(q['toBlock'],16)
        if a>b:return []
        if b-a+1>self.limit:
            return [r for i in range(a,b+1,self.limit)
                    for r in self(m,[dict(q,fromBlock=hex(i),toBlock=hex(min(b,i+self.limit-1)))])]
        try:
            logs=self.batch([(m,p)])[0]
        except ReadError as exc:
            if a>=b or not any(x in str(exc).lower() for x in ['range','too many results','size exceeded','more than']):raise
            self.limit=max(1,(b-a+1)//2)
            return self(m,p)
        if not isinstance(logs,list) or any(r.get('removed') for r in logs):
            raise ReadError('Invalid or removed logs')
        return logs

    def block(self,n):
        if n not in self.cache:
            v=self('eth_getBlockByNumber',[hex(n) if isinstance(n,int) else n,False])
            if isinstance(n,int) and int(v['number'],16)!=n:raise ReadError('Wrong block')
            self.cache[n]=v
        return self.cache[n]

    def head(self):
        cid,h=self.batch([('eth_chainId',[]),('eth_blockNumber',[])])
        if int(cid,16)!=self.chain:raise ReadError('Unexpected chain ID')
        return self.block(int(h,16)-(3 if self.chain==1 else 120))
