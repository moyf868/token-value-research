"""Fixed read-only transports. No signing endpoints or wallet dependencies."""
from ..buyback_forward.rpc import RPC,ReadError
import time
from pathlib import Path
import json
from concurrent.futures import ThreadPoolExecutor

# chain id, estimated seconds/block, conservative log-query cap, public sources
CHAINS={
 'Ethereum':(1,12,20000,['https://ethereum-rpc.publicnode.com']),
 'Arc':(5042,.5,5000,['https://rpc.mainnet.arc.io']),
 'Robinhood Chain':(4663,.11,58000,['https://rpc.mainnet.chain.robinhood.com']),
 'HyperEVM':(999,1,900,['https://rpc.hyperliquid.xyz/evm','https://hyperliquid.drpc.org']),
 'Arbitrum':(42161,.26,45000,['https://arb1.arbitrum.io/rpc','https://arbitrum-one-rpc.publicnode.com']),
 'Gnosis Chain':(100,5,9500,['https://gnosis-rpc.publicnode.com','https://rpc.gnosischain.com']),
 'Monad':(143,.30,95,['https://rpc.monad.xyz','https://monad-mainnet.drpc.org']),
}
def archive():
    path=Path.home()/'Library/Application Support/BuybackForward/v1/config.json'
    return json.loads(path.read_text()).get('archive') if path.is_file() else None
class Reader(RPC):
    def __init__(self,chain,idx=0):
        self.name=chain
        cid,self.seconds,limit,hosts=CHAINS[chain]
        ar=archive() if chain=='Ethereum' else None
        super().__init__(cid,ar if idx==0 else None,hosts[max(0,idx-int(bool(ar)))])
        self.limit=limit

    def batch(self,calls):
        calls=list(calls)
        size=20 if self.archive else 5
        return [v for i in range(0,len(calls),size) for v in super(Reader,self).batch(calls[i:i+size])]

    def tip(self):
        chain,number=self.batch([('eth_chainId',[]),('eth_blockNumber',[])])
        if int(chain,16)!=self.chain:raise ReadError('chain mismatch')
        h=int(number,16)-max(3,int(40/self.seconds))
        head=self.block(h)
        if not -5<time.time()-int(head['timestamp'],16)<600:raise ReadError('head stale')
        return h,head

SOL=['https://solana-rpc.publicnode.com','https://api.mainnet-beta.solana.com']
class SolReader(RPC):
    def __call__(self,method,params):
        if method not in ('getGenesisHash','getSlot','getBlockTime','getTransaction','getSignaturesForAddress'):
            raise ValueError(method)
        return self.post([dict(id=1,jsonrpc='2.0',method=method,params=params)])[0]
    def tip(self):
        if self('getGenesisHash',[])!='5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d':raise ReadError('not mainnet-beta')
        slot=self('getSlot',[{'commitment':'finalized'}])
        ts=self('getBlockTime',[slot])
        if not -5<time.time()-ts<600:raise ReadError('stale Solana head')
        return slot,ts
