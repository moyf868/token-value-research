import json
from pathlib import Path
import tempfile
import unittest
from scripts.build_amm import pack, check_leg, ROOT, PRIMARY, OUT, V4_PAIRS


class AmmTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name)
        tx='0x'+'b'*64
        addr='0x'+'a'*40
        self.leg=dict(pool=addr,poolUrl='https://etherscan.io/address/'+addr,pos=7,
                      input='USDC',output='SKY',paid='3.5',amount='10',move=2,before=1,after=1.02)
        self.trade=dict(time='2026-12-19T00:00:00Z',id=tx,url='https://etherscan.io/tx/'+tx,
                        block=21000000,kind='direct',label='test',legs=[self.leg])
        self.project=dict(symbol='SKY',chain='Ethereum',kind='direct',rule='demo',
                          scope='demo',events=[self.trade])

    def test_robinhood_pool_receipts(self):
        from scripts.buyback_v34 import join,PID,U
        projects={}
        join(ROOT,projects)
        for s,n in [('PACKD',16),('ARROWFARM',113)]:
            q=projects[s];events=q['events']
            self.assertEqual(len(events),n)
            self.assertEqual(len({e['id'] for e in events}),n)
            e=events[0];a=e['legs'][0]
            check_leg(e,a,s)
            for fields in [dict(poolId='0x'+'d'*64),dict(pool='0x'+'f'*40),dict(output='OTHER'),dict(input='WETH'),
                           dict(pos=99),dict(before='2'),dict(move=0),dict(paid='1'),dict(amount='0.23'),dict(poolUrl=self.leg['poolUrl'])]:
                with self.assertRaises(ValueError):check_leg(e,dict(a,**fields),s)
            for fields in [dict(kind='linked'),dict(id=self.trade['id']),dict(block=123),dict(url='https://etherscan.io/tx/'+e['id'])]:
                with self.assertRaises(ValueError):check_leg(dict(e,**fields),a,s)
            with self.assertRaises(ValueError):pack(dict(q,chain='Ethereum'),self.out)
            with self.assertRaises(ValueError):check_leg(e,a,'UNI')
            if s=='PACKD':
                self.assertEqual((a['pool'],a['poolId']),(U,PID))
                with self.assertRaises(ValueError):check_leg(e,dict(a,poolId=''),s)
            else:self.assertFalse(a.get('poolId'))

    def test_avnt_base_receipts(self):
        from scripts.buyback_v33 import evidence, RUN
        rows=evidence(ROOT/RUN)
        self.assertEqual((len(rows),len({e['id']for e in rows}),sum(len(e['legs'])for e in rows)),(93,93,186))
        self.assertEqual(len({l['pool'] for e in rows for l in e['legs']}),7)
        e=next(e for e in rows if len(e['legs'])>2)
        a=e['legs'][0]
        check_leg(e,a,'AVNT')
        for q in [dict(pos=a['pos']+1),dict(amount='1'),dict(move=None),dict(before=None),dict(pool='0x'+'1'*40),
                  dict(poolId='0x'+'a'*64),dict(input='AVNT'),dict(output='USD'),dict(poolUrl=self.leg['poolUrl'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**q),'AVNT')
        for q in [dict(kind='linked'),dict(block=e['block']-1),dict(url='https://etherscan.io/tx/'+e['id'])]:
            with self.assertRaises(ValueError):check_leg(dict(e,**q),a,'AVNT')
        valid=dict(self.project,symbol='AVNT',chain='Base',events=[e])
        for q in [dict(chain='Ethereum'),dict(events=[e,e]),dict(events=[dict(e,legs=[a,a])])]:
            with self.assertRaises(ValueError):pack(dict(valid,**q),self.out)
        self.assertTrue(any(len({l['pool']for l in e['legs']})<len(e['legs']) for e in rows))

    def test_swell_only_bidder_legs(self):
        from scripts.buyback_v29 import evidence, RUN
        rows=evidence(ROOT/RUN)
        self.assertEqual((len(rows),sum(len(e['legs'])for e in rows)),(13,14))
        ev=next(e for e in rows if len(e['legs'])==2)
        a,b=ev['legs']
        check_leg(ev,a,'SWELL')
        for q in [dict(poolId=b['poolId']),dict(move=None),dict(pos=b['pos']),dict(amount='1'),dict(poolUrl=b['poolUrl']),dict(input=b['input'])]:
            with self.assertRaises(ValueError):check_leg(ev,dict(a,**q),'SWELL')
        for q in [dict(kind='direct'),dict(block=10),dict(id='0x'+'5'*64)]:
            with self.assertRaises(ValueError):check_leg(dict(ev,**q),a,'SWELL')
        with self.assertRaises(ValueError):check_leg(ev,a,'OHM')
        with self.assertRaises(ValueError):pack(dict(self.project,symbol='SWELL',kind='linked',chain='Base',events=[ev]),self.out)

    def test_non_pool_evidence(self):
        for k in ('book','burn','index','api','transfer','test','unknown','disclosure'):
            for meta in [{**self.project,'kind':k},
                         {**self.project,'events':[{**self.trade,'kind':k}]}]:
                d=pack(meta,self.out)
                self.assertFalse(d['counts'] or d['pools'] or d['months'])
        self.assertFalse(list(self.out.iterdir()))

    def test_missing_receipt_fields(self):
        for key,value in [('id','order-id'),('block',None),('url','https://example.com')]:
            with self.assertRaises(ValueError):
                check_leg({**self.trade,key:value},self.leg,'SKY')
        for key,value in [('pos',None),('pool',''),('poolUrl',''),('input','SKY'),
                          ('paid',0),('amount',''),('before',None),('move',5)]:
            with self.assertRaises(ValueError):
                check_leg(self.trade,{**self.leg,key:value},'SKY')

    def test_fwa_hook_and_wrong_provenance(self):
        from scripts.buyback_v31 import records, RUN, V, PID, POOL, tx
        # Take a real fee-paying leg. Its Hook sale cannot serve as another buy.
        v=next(i for i in records(ROOT/RUN,'swaps') if i['version']=='V2')
        e=dict(id=v['tx'],time=v['utc'],url=tx(v['tx']),block=int(v['block']),kind='direct')
        leg=dict(pool=V,poolId=PID,poolUrl=POOL,pos=int(v['log']),input='ETH',output='FWA',
                 amount=v['amount'],paid=v['paid'],move=float(v['move_pct']),before=v['before'],after=v['after'])
        check_leg(e,leg,'FWA')
        for q in [dict(pos=v['fee_sale']),dict(pos=v['burn_log']),dict(amount=v['net']),dict(input='WETH'),
                  dict(move=None),dict(poolId='0x'+'b'*64),dict(after=v['final_price'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(leg,**q),'FWA')
        with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),leg,'FWA')
        with self.assertRaises(ValueError):check_leg(e,leg,'LINK')
        with self.assertRaises(ValueError):pack(dict(self.project,symbol='FWA',chain='Base'),self.out)

    def test_fwa_fee_router_and_weekly(self):
        from scripts.buyback_v32 import index, leg
        for ver in ['Weekly','Router']:
            s=next(i for i in index().values()if i['version']==ver)
            e=dict(id=s['tx'],time=s['utc'],url=s['url'],block=int(s['block']),kind='direct')
            l=leg(s)
            check_leg(e,l,'FWA')
            for q in [dict(pos=s['credit_log']),dict(pos=s['fee_sale']),dict(input='FWA'),dict(output='ETH'),
                      dict(amount=s['net']),dict(poolId='0x'+'f'*64),dict(after=s['final_price']),dict(paid='1')]:
                with self.assertRaises(ValueError):check_leg(e,dict(l,**q),'FWA')
            with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),l,'FWA')
            with self.assertRaises(ValueError):leg(dict(s,receiver=s['caller']))
        overlap=[v for v in index().values()if v['tx'].startswith('0x938c06d4')]
        self.assertEqual([int(i['log'])for i in overlap],[290])

    def test_shared_manager(self):
        mgr='0x000000000004444c5dc75cb358380d2e3de08a90'
        leg={**self.leg,'pool':mgr,'poolUrl':'https://etherscan.io/address/'+mgr}
        with self.assertRaises(ValueError):check_leg(self.trade,leg,'SKY')
        pid=next(pid for pid,pair in V4_PAIRS.items() if pair==('ETH','LINK'))
        leg.update(poolId=pid,poolUrl='https://app.uniswap.org/explore/pools/ethereum/'+pid)
        with self.assertRaises(ValueError):check_leg(self.trade,leg,'SKY')
        leg['input'],leg['output']=V4_PAIRS[pid]
        check_leg(self.trade,leg,leg['output'])

    def test_duplicate_and_wrong_output(self):
        for changes in [dict(legs=[self.leg,self.leg]),dict(legs=[{**self.leg,'output':'ALT'}])]:
            with self.assertRaises(ValueError):
                pack({**self.project,'events':[{**self.trade,**changes}]},self.out)
        with self.assertRaises(ValueError):
            pack({**self.project,'events':[self.trade,self.trade]},self.out)
        with self.assertRaises(ValueError):
            pack({**self.project,'kind':'linked'},self.out)

    def test_catalog(self):
        entries=json.loads((OUT/'catalog.json').read_text())['projects']
        by={p['symbol']:p for p in entries}
        tickers={p['ticker'] for p in json.loads((ROOT/'data/dashboard-lite.json').read_text())['projects']}
        self.assertLessEqual(set(PRIMARY)|tickers,set(by))
        for p in entries:
            if p['source'].startswith('../'):self.assertTrue((ROOT/'web'/p['source']).is_file(),p['source'])
            self.assertEqual(bool(p['months']),bool(p['pools']))
            if not p['months']:self.assertEqual(p['counts'],{})
            self.assertEqual(len(p['pools']),len({(x['address'],x['poolId']) for x in p['pools']}))
        self.assertEqual(by['SKY']['counts'],dict(direct=21341))
        for s in ['UNI','AAVE','COW','REZ','PUMP','JUP']:
            self.assertEqual(set(by[s]['counts']),{'linked'})
        self.assertEqual(by['LDO']['counts'],dict(linked=1))
        self.assertEqual(len(by['LDO']['pools']),2)
        for s in ['HYPE','CAKE','ASTER','BNB','CLANKER']:
            self.assertFalse(by[s]['pools'])

    def test_ekubo_shared_core(self):
        from scripts.build_amm import EKUBO_CORE, EKUBO_PAIRS
        pid=next(iter(EKUBO_PAIRS))
        asset,token=EKUBO_PAIRS[pid]
        url='https://prod-api.ekubo.org/pools/1/'+EKUBO_CORE+'/'+pid+'/key'
        leg=dict(self.leg,pool=EKUBO_CORE,poolId=pid,poolUrl=url,input=asset,output=token)
        check_leg(self.trade,leg,token)
        for bad in [dict(poolId=''),dict(poolId='0x'+'0'*64),dict(input='FAKE'),dict(amount='0'),dict(poolUrl=url+'x')]:
            with self.assertRaises(ValueError):check_leg(self.trade,dict(leg,**bad),token)
        with self.assertRaises(ValueError):check_leg(dict(self.trade,kind='linked'),leg,token)

    def test_mor_network_and_direction(self):
        pool='0xe5cf22ee4988d54141b77050967e1052bd9c7f7a'
        leg=dict(self.leg,pool=pool,poolUrl='https://arbiscan.io/address/'+pool,input='WETH',output='MOR')
        e=dict(self.trade,url='https://arbiscan.io/tx/'+self.trade['id']+'#eventlog',kind='linked',legs=[leg])
        check_leg(e,leg,'MOR')
        for x in [dict(kind='direct'),dict(url=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(dict(e,**x),leg,'MOR')
        for x in [dict(poolId='0x'+'b'*64),dict(input='USDC'),dict(pool=self.leg['pool'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(leg,**x),'MOR')
        with self.assertRaises(ValueError):pack(dict(self.project,symbol='MOR',kind='linked',events=[e]),self.out)

    def test_gno_shared_pool_and_payment(self):
        from scripts.buyback_v27 import permitted,txlink
        p=next(x for x in permitted().values() if '|' in x['inputs'])
        xs=p['inputs'].split('|')
        ev=dict(self.trade,url=txlink(self.trade['id']),kind='linked')
        leg=dict(self.leg,pool=p['pool'],poolId=p['pool_id'],poolUrl=p['pool_url'],input=xs[0],poolInputs=xs,output='GNO',move=None,before=None,after=None)
        check_leg(ev,leg,'GNO')
        for change in [dict(poolId=''),dict(pool=p['id'][:42]),dict(poolInputs=xs[:1]),dict(input='GNO'),dict(move=1),dict(poolUrl=self.leg['poolUrl'])]:
            with self.assertRaises(ValueError):check_leg(ev,dict(leg,**change),'GNO')
        with self.assertRaises(ValueError):check_leg(dict(ev,kind='direct'),leg,'GNO')
        with self.assertRaises(ValueError):check_leg(dict(ev,url=self.trade['url']),leg,'GNO')

    def test_ohm_requires_teller_and_same_receipt_pool_proof(self):
        from scripts.buyback_v28 import evidence,RUN
        events=evidence(ROOT/RUN)
        self.assertEqual(len(events),498)
        self.assertEqual(sum(len(i['legs'])for i in events),556)
        ev,leg=next((i,l)for i in events for l in i['legs']if l.get('poolInputs'))
        check_leg(ev,leg,'OHM')
        for z in [dict(poolId=''),dict(poolInputs=['DAI']),dict(pos='99999'),dict(amount='1'),dict(output='USDS')]:
            with self.assertRaises(ValueError):check_leg(ev,dict(leg,**z),'OHM')
        for z in [dict(block=10),dict(kind='direct'),dict(id=self.trade['id'],url=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(dict(ev,**z),leg,'OHM')
        x,y=next((e,l)for e in events for l in e['legs']if l['move'] is None)
        with self.assertRaises(ValueError):check_leg(x,dict(y,move=0,before='1',after='1'),'OHM')
        with self.assertRaises(ValueError):pack(dict(self.project,symbol='OHM',kind='linked',chain='Arbitrum',events=[ev]),self.out)
