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

    def test_pstr_burn_and_amm(self):
        from scripts.buyback_v36 import join, A, B, RUN, leg
        from scripts.buyback_v031 import records
        q={};join(ROOT,q);p=q['PSTR']
        self.assertEqual(len(p['events']),793)
        ids={x['id']for x in p['events']}
        for f in ['deposits','tax_legs','sync','other']:
            self.assertFalse(ids & {x['tx']for x in records(ROOT/RUN,f)})
        e=p['events'][0];a=e['legs'][0]
        check_leg(e,a,'PSTR')
        self.assertEqual(a['pool'],A)
        for payload in [dict(pool=B),dict(poolId='0x01'),dict(pos=999),dict(input='USDC'),dict(output='HEDGE'),dict(paid='1'),
                        dict(amount='1'),dict(before=0),dict(move=None),dict(poolUrl=self.leg['poolUrl'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**payload),'PSTR')
        for payload in [dict(id=self.trade['id']),dict(kind='linked'),dict(block=1),dict(url=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(dict(e,**payload),a,'PSTR')
        raw=next(records(ROOT/RUN,'swaps'))
        for payload in [dict(destination=B),dict(received_raw=raw['amount_raw']),dict(stock_after='1'),dict(burn_log='0'),
                        dict(tax_raw='0'),dict(initiator=A),dict(payer=A),dict(r0='1'),dict(fee_ppm='0')]:
            with self.assertRaises(ValueError):leg(dict(raw,**payload))
        with self.assertRaises(ValueError):check_leg(e,a,'HEDGE')
        with self.assertRaises(ValueError):pack(dict(p,chain='Ethereum'),self.out)

    def test_torus40(self):
        from scripts.buyback_v40 import join,verified,leg,ROUTES,RUN,records
        q={};join(ROOT,q)
        p=q['TORUS']
        self.assertEqual(len({r['id']for r in p['events']}),len(p['events']))
        g=next(e for e in p['events'] if e['id']=='0x51c6e6d702165c925bcfbabb305575b86624fb9b49e9a739147a6e34e1785ba0')
        self.assertEqual({l['route']for l in g['legs']},set(ROUTES))
        self.assertEqual([l['pos']for l in g['legs']],[1747,1755,1768,1786])
        for l in g['legs']:
            check_leg(g,l,'TORUS')
            z=verified()[g['id'],str(l['pos'])]
            wrong='TitanXBurn' if l['route']!='TitanXBurn' else 'ETHBuild'
            for mod in [dict(route=wrong),dict(selector='0x'),dict(receiver='bad',recipient=z['pool']),dict(payer=z['pool']),dict(entry=''),dict(purpose='?'),dict(actual_burn='999'),dict(debit='1'),dict(tip='0'),dict(after=z['before']),dict(sqrt0='1'),dict(order_log=z['log']),dict(input_token=''),dict(method=''),dict(kind='linked'),dict(minimum_target='0'),dict(frame=''),dict(lp_ticket='10'),dict(chain='10'),dict(pool_id='0xff')]:
                with self.assertRaises(ValueError):leg(dict(z,**mod))
            for mod in [dict(route=wrong),dict(pos=0),dict(output='SKY'),dict(pool=z['payer']),dict(poolId='0xf'),dict(input='ETH'),dict(paid='0'),dict(move=None)]:
                with self.assertRaises(ValueError):check_leg(g,dict(l,**mod),'TORUS')
            for mod in [dict(kind='linked'),dict(id=self.trade['id']),dict(time=''),dict(block=0)]:
                with self.assertRaises(ValueError):check_leg(dict(g,**mod),l,'TORUS')
        for i in records(ROOT/RUN,'excluded'):
            self.assertNotIn(i['tx'],{j['id']for j in p['events']})
        with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)
        with self.assertRaises(ValueError):pack(dict(p,routes={}),self.out)
        with self.assertRaises(ValueError):pack(dict(p,events=[g,g]),self.out)
        with self.assertRaises(ValueError):pack(dict(p,events=[dict(g,legs=g['legs']*2)]),self.out)

    def test_family46(self):
        from scripts.buyback_v46 import join,leg,trusted,PROJECTS,P
        by={};join(ROOT,by)
        sizes={'BILLD': 39, 'AETH': 157, 'SREY0X': 47, 'BSX': 160, 'ALXNDRIA': 49}
        self.assertEqual(set(by),set(sizes))
        for s,p in by.items():
            self.assertEqual(len(p['events']),sizes[s])
            self.assertEqual(len(trusted(s)),sizes[s])
            for e in p['events']:
                l=e['legs'][0];check_leg(e,l,s)
                r=trusted(s)[e['id'],str(l['pos'])]
                for mod in [dict(poolId=None),dict(output='DNA'),dict(pos=r['event_log']),dict(move=None),dict(amount='1'),dict(input='WETH')]:
                    with self.assertRaises(ValueError):check_leg(e,dict(l,**mod),s)
                for mod in [dict(kind='linked'),dict(payer=P),dict(chain='8453'),dict(pool_call='0'),dict(hook=P),dict(registry=P),dict(route=P),dict(received_via=r['burn_log']),dict(operator_budget_raw='0'),dict(received_raw='0'),dict(burn_raw='0'),dict(amount_raw='0'),dict(paid_raw='0'),dict(variant='no_target_output'),dict(tax_ppm='8881'),dict(extra_in_raw='-1'),dict(after=r['before'])]:
                    with self.assertRaises(ValueError):leg(s,dict(r,**mod))
                for h in ['0x815c1520ea92a839c52bb129b2ecf713e36d64f907db07cfa9eb82cd8076aa42', '0xc93f1a9db6902ecd38f9818b6e361872c90922558a229cb3c19a83a287925e7c']:
                    with self.assertRaises(ValueError):check_leg(dict(e,id=h,url='https://etherscan.io/tx/'+h+'#eventlog'),l,s)
                with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),l,s)
            with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_family48(self):
        from scripts.buyback_v48 import join,leg,trusted,PROJECTS,P
        by={};join(ROOT,by)
        sizes={'TXS': 117, 'BTJ': 160, 'ACHILLES': 14, 'EOS': 39, 'BOS': 19, 'VTECH': 196, 'BST': 126, 'MUNCH': 80, 'TBTC': 77, 'A8': 73, 'EF': 54, 'APEXIONX': 4, 'S420': 93, 'SYM': 40, 'ERIKX': 13, 'LOUNGE': 13, 'SHAGGY': 39, 'W': 31, 'CHEW': 2}
        self.assertEqual(set(by),set(sizes))
        for s,p in by.items():
            self.assertEqual(len(p['events']),sizes[s])
            self.assertEqual(len(trusted(s)),sizes[s])
            for e in p['events']:
                l=e['legs'][0];check_leg(e,l,s)
                r=trusted(s)[e['id'],str(l['pos'])]
                for mod in [dict(poolId=None),dict(output='DNA'),dict(pos=r['event_log']),dict(move=None),dict(amount='1'),dict(input='WETH')]:
                    with self.assertRaises(ValueError):check_leg(e,dict(l,**mod),s)
                for mod in [dict(kind='linked'),dict(payer=P),dict(chain='8453'),dict(pool_call='0'),dict(hook=P),dict(registry=P),dict(route=P),dict(received_via=r['burn_log']),dict(operator_budget_raw='0'),dict(received_raw='0'),dict(burn_raw='0'),dict(amount_raw='0'),dict(paid_raw='0'),dict(variant='no_target_output'),dict(tax_ppm='8881'),dict(extra_in_raw='-1'),dict(after=r['before'])]:
                    with self.assertRaises(ValueError):leg(s,dict(r,**mod))
                for h in ['0x0cb4a81497771ee3472b3ae35f51c8a363402b82240a916210d0780d6e613aec', '0xd632f5855973070a14eeb7eb0ea8b4a3281353cc84c0bc0ab35a78aa623475bb']:
                    with self.assertRaises(ValueError):check_leg(dict(e,id=h,url='https://etherscan.io/tx/'+h+'#eventlog'),l,s)
                with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),l,s)
            with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_usocks45(self):
        from scripts.buyback_v45 import join,leg,verified,P,ID,R,T
        data={};join(ROOT,data)
        p=data['USOCKS']
        self.assertEqual(len(p['events']),597)
        self.assertEqual(len(p['events']),len(verified()))
        for e in p['events']:
            z=e['legs'][0];check_leg(e,z,'USOCKS')
            r=verified()[e['id'],str(z['pos'])]
            for mod in [dict(pool=P[:-1]+'b'),dict(poolId=None),dict(poolId=ID[:-1]+'a'),dict(before=z['after']),dict(input='WETH'),dict(output='DNA'),dict(paid='1'),dict(pos=int(r['burn_log'])),dict(move=None)]:
                with self.assertRaises(ValueError):check_leg(e,dict(z,**mod),'USOCKS')
            for mod in [dict(pool_id=''),dict(chain='10'),dict(router=T),dict(payer=R),dict(hook=T),dict(kind='linked'),dict(recipient=R),dict(output_token=P),dict(burn_raw='0'),dict(current_tx_contribution='-1'),dict(paid_raw='0'),dict(event_log=r['log']),dict(pm_swap='4'),dict(after=r['before']),dict(fee_ppm='3000'),dict(inventory_raw='-1'),dict(payment_call='0')]:
                with self.assertRaises(ValueError):leg(dict(r,**mod))
            with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),z,'USOCKS')
            if e['block']==26683333:
                for j in (860,864,879):
                    with self.assertRaises(ValueError):check_leg(e,dict(z,pos=j),'USOCKS')
        with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_dna44(self):
        from scripts.buyback_v44 import join,leg,verified,P,ID,B,T
        data={};join(ROOT,data)
        p=data['DNA']
        self.assertEqual(len(p['events']),98)
        self.assertEqual(len(p['events']),len(verified()))
        for e in p['events']:
            z=e['legs'][0];check_leg(e,z,'DNA')
            r=verified()[e['id'],str(z['pos'])]
            for mod in [dict(pool=P[:-1]+'b'),dict(poolId=None),dict(poolId=ID[:-1]+'a'),dict(before=z['after']),dict(input='WETH'),dict(output='CC'),dict(paid='1'),dict(pos=int(r['burn_log'])),dict(move=None)]:
                with self.assertRaises(ValueError):check_leg(e,dict(z,**mod),'DNA')
            for mod in [dict(pool_id=''),dict(chain='10'),dict(selector='0x'),dict(payer=T),dict(hook=B),dict(kind='linked'),dict(recipient=T),dict(output_token=P),dict(pending_raw='0'),dict(platform_raw='0'),dict(paid_raw=r['spent_raw']),dict(event_log=r['log']),dict(pm_swap='4'),dict(after=r['before']),dict(fee_ppm='3000'),dict(inventory_raw='1'),dict(target_raw='1'),dict(limit='0'),dict(max_input_raw='1'),dict(partial='False' if r['partial']=='True'else 'True')]:
                with self.assertRaises(ValueError):leg(dict(r,**mod))
            with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),z,'DNA')
        with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_platform43(self):
        from scripts.buyback_v43 import join,leg,verified,P,R,B,T
        data={};join(ROOT,data)
        p=data['SHIB']
        self.assertEqual(len(p['events']),46)
        self.assertEqual(len(verified()),59)
        self.assertEqual(p['kind'],'linked')
        self.assertEqual(max(len(e['legs'])for e in p['events']),10)
        for e in p['events']:
            for z in e['legs']:
                check_leg(e,z,'SHIB')
                r=verified()[e['id'],str(z['pos'])]
                for mod in [dict(pool=R),dict(poolId=P),dict(before=z['after']),dict(input='ETH'),dict(output='CC'),dict(paid='1'),dict(pos=int(r['burn_log'])),dict(move=None)]:
                    with self.assertRaises(ValueError):check_leg(e,dict(z,**mod),'SHIB')
                for mod in [dict(pool_id=P),dict(chain='10'),dict(selector='0x'),dict(payer=T),dict(router=B),dict(kind='direct'),dict(recipient=T),dict(output_token=P),dict(dead_raw=r['amount_raw']),dict(dividend_raw='0'),dict(paid_raw='0'),dict(event_log=r['log']),dict(pool_call='4'),dict(after=r['before']),dict(fee_ppm='3000'),dict(tracker=B),dict(position='0')]:
                    with self.assertRaises(ValueError):leg(dict(r,**mod))
                with self.assertRaises(ValueError):check_leg(dict(e,kind='direct'),z,'SHIB')
        with self.assertRaises(ValueError):pack(dict(p,kind='direct'),self.out)

    def test_credits42(self):
        from scripts.buyback_v42 import join,leg,verified,P,ID,B,T
        data={};join(ROOT,data)
        p=data['CC']
        self.assertEqual(len(p['events']),7)
        self.assertEqual(len(p['events']),len(verified()))
        for e in p['events']:
            z=e['legs'][0];check_leg(e,z,'CC')
            r=verified()[e['id'],str(z['pos'])]
            for mod in [dict(pool=P[:-1]+'b'),dict(poolId=None),dict(poolId=ID[:-1]+'a'),dict(before=z['after']),dict(input='WETH'),dict(output='OLY'),dict(paid='1'),dict(pos=int(r['burn_log'])),dict(move=None)]:
                with self.assertRaises(ValueError):check_leg(e,dict(z,**mod),'CC')
            for mod in [dict(pool_id=''),dict(chain='10'),dict(selector='0x'),dict(payer=T),dict(hook=B),dict(kind='linked'),dict(recipient=T),dict(output_token=P),dict(reward_raw='0'),dict(other_raw='0'),dict(paid_raw=r['spent_raw']),dict(event_log=r['log']),dict(pm_swap='4'),dict(after=r['before']),dict(fee_ppm='69000'),dict(returned_raw='0'),dict(same_block_income='1'),dict(amount_raw=r['reward_raw'])]:
                with self.assertRaises(ValueError):leg(dict(r,**mod))
            with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'),z,'CC')
        with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_oly41(self):
        from scripts.buyback_v41 import join,leg,verified,P,ID,B,T
        data={};join(ROOT,data)
        p=data['OLY']
        self.assertGreater(len(p['events']),100)
        self.assertEqual(len(p['events']),len(verified()))
        self.assertNotIn('0x390491e91f0272364b5e80667e061978be2777bb3a65b5cb0874aa3755796c40',[e['id']for e in p['events']])
        retry=next(x for x in p['events'] if x['block']==25889686)
        self.assertEqual(retry['legs'][0]['paid'],'2.748191941812515699')
        self.assertEqual(len(retry['legs']),1)
        for e in [p['events'][0],p['events'][-1],retry]:
            z=e['legs'][0];check_leg(e,z,'OLY')
            r=verified()[e['id'],str(z['pos'])]
            for mod in [dict(pool=P[:-1]+'b'),dict(poolId=None),dict(poolId=ID[:-1]+'a'),dict(before=z['after']),dict(amount='1'),dict(input='WETH'),dict(output='UNI'),dict(paid='1'),dict(pos=int(r['burn_log'])),dict(move=None)]:
                with self.assertRaises(ValueError):check_leg(e,dict(z,**mod),'OLY')
            for mod in [dict(pool_id=''),dict(chain='10'),dict(selector='0x'),dict(payer=T),dict(manager=B),dict(kind='linked'),dict(recipient=T),dict(output_token=P),dict(reward_raw='0'),dict(inventory_raw='10'),dict(paid_raw='1'),dict(event_log=r['log']),dict(tip_call='4'),dict(after=r['before']),dict(fee_ppm='500')]:
                with self.assertRaises(ValueError):leg(dict(r,**mod))
            for mod in [dict(block=1),dict(kind='linked'),dict(id=self.trade['id']),dict(url='https://etherscan.io/tx/'+e['id'])]:
                with self.assertRaises(ValueError):check_leg(dict(e,**mod),z,'OLY')
        with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_burn39(self):
        from scripts.buyback_v39 import join,verified,leg,ITEMS,RUN,records
        q={};join(ROOT,q)
        for s,other in [('INFX','HYDRA'),('HYDRA','INFX')]:
            p=q[s];pool=ITEMS[s][3]
            self.assertGreater(len(p['events']),100)
            self.assertEqual(len(set(x['id']for x in p['events'])),len(p['events']))
            for e in [p['events'][0],p['events'][-1]]:
                self.assertEqual(len(e['legs']),1)
                a=e['legs'][0];check_leg(e,a,s)
                z=verified(s)[e['id'],str(a['pos'])]
                for mod in [dict(chain='10'),dict(outer_sig='0x'),dict(envelope='unknown'),dict(entry=pool),dict(payer=pool),dict(approved=''),dict(kind='linked'),dict(recipient=pool),dict(burn_raw='1'),dict(event_log=z['log']),dict(reward_raw='0'),dict(cash_raw='0'),dict(outer=pool),dict(before=z['after']),dict(fee_ppm='3000'),dict(input_token=pool)]:
                    with self.assertRaises(ValueError):leg(dict(z,**mod),s)
                for mod in [dict(pool=ITEMS[other][3]),dict(poolId=pool),dict(input=s),dict(output=other),dict(pos=int(z['burn_log'])),dict(paid='1'),dict(amount='1'),dict(after='1'),dict(move=None)]:
                    with self.assertRaises(ValueError):check_leg(e,dict(a,**mod),s)
                for mod in [dict(kind='linked'),dict(url=self.trade['url']),dict(block=0),dict(id=self.trade['id'])]:
                    with self.assertRaises(ValueError):check_leg(dict(e,**mod),a,s)
            with self.assertRaises(ValueError):pack(dict(p,chain='Arc'),self.out)
            for x in records(ROOT/RUN/s.lower(),'excluded'):
                self.assertNotIn(x['tx'],[e['id']for e in p['events']])

    def test_gone_monad_leg(self):
        from scripts.buyback_v38g import join,verified,leg,PAIR,INTER,EX,ST
        q={};join(ROOT,q);p=q['GONE']
        self.assertEqual(len(p['events']),107)
        e=p['events'][-1];a=e['legs'][0]
        self.assertEqual(len(e['legs']),1)
        check_leg(e,a,'GONE')
        self.assertEqual(a['pool'],PAIR)
        z=verified()[e['id'],str(a['pos'])]
        for mod in [dict(chain='1'),dict(selector='0x0'),dict(payer=z['router']),dict(kind='linked'),dict(recipient=ST),dict(amount_raw='1'),dict(quote_before=z['quote_after']),dict(miner_raw='1'),dict(stake_raw='0'),dict(mining=ST),dict(deposit_log=z['log']),dict(fee_raw='0'),dict(paid=z['mon']),dict(before=z['after']),dict(burned='1')]:
            with self.assertRaises(ValueError):leg(dict(z,**mod))
        for mod in [dict(pool=INTER,poolUrl=EX+'address/'+INTER),dict(poolId=PAIR),dict(move=None),dict(pos=int(z['position'])),dict(input='MON'),dict(output='BNCB'),dict(amount='1')]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**mod),'GONE')
        for mod in [dict(kind='linked'),dict(url=self.trade['url']),dict(block=7)]:
            with self.assertRaises(ValueError):check_leg(dict(e,**mod),a,'GONE')
        with self.assertRaises(ValueError):check_leg(e,a,'PSTR')
        with self.assertRaises(ValueError):pack(dict(p,chain='Base'),self.out)

    def test_faze_arc_leg(self):
        from scripts.buyback_v38f import join,verified,leg,PID
        from scripts.buyback_v38b import SETS
        q={};join(ROOT,q);p=q['FAZE']
        self.assertGreaterEqual(len(p['events']),74)
        e=p['events'][-1];a=e['legs'][0]
        check_leg(e,a,'FAZE')
        self.assertEqual(a['poolId'],PID)
        z=verified()[e['id'],str(a['pos'])]
        self.assertNotEqual(a['paid'],z['spent'])
        self.assertGreater(int(z['external_raw']),0)
        for mod in [dict(chain='4663'),dict(payer=z['adapter']),dict(kind='linked'),dict(recipient=z['to']),dict(cp_age='29'),dict(cp_age='901'),dict(hook_fee_raw='0'),dict(paid_raw=z['spent_raw']),dict(dead_log=z['log']),dict(reward_raw='1'),dict(amount_raw='1'),dict(input_decimals='6'),dict(before=z['after']),dict(external_raw='0')]:
            with self.assertRaises(ValueError):leg(dict(z,**mod))
        for mod in [dict(poolId=SETS['BIT'][0]),dict(poolId=None),dict(paid=z['spent']),dict(move=None),dict(pos=int(z['burn_log'])),dict(output='BIT'),dict(input='WETH'),dict(poolUrl=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**mod),'FAZE')
        for mod in [dict(kind='linked'),dict(id=self.trade['id']),dict(url=self.trade['url']),dict(block=1)]:
            with self.assertRaises(ValueError):check_leg(dict(e,**mod),a,'FAZE')
        with self.assertRaises(ValueError):check_leg(e,a,'BIT')
        with self.assertRaises(ValueError):pack(dict(p,chain='Robinhood Chain'),self.out)

    def test_stonk_v6(self):
        from scripts.buyback_v38b import join,index,leg,SETS
        q={};join(ROOT,q)
        self.assertEqual({s:len(p['events'])for s,p in q.items()},{'BIT':2,'RHSTONK':100,'BLACKSHEEP':2,'RAINBOWHOOD':1})
        for s,p in q.items():
            e=p['events'][-1];a=e['legs'][0];check_leg(e,a,s)
            z=index(s)[e['id'],str(a['pos'])]
            other=next(v for v in q if v!=s)
            for mod in [dict(recipient=z['pool']),dict(acquired_from='direct_tax_transfer'),dict(log=z['trigger_log']),dict(trigger_quote_raw='1'),dict(kind='linked'),dict(whole_impact=z['move_pct']),dict(paid_raw='1'),dict(amount_raw='1'),dict(chain='5042'),dict(output_token='0x00'),dict(dead_log=z['log'])]:
                with self.assertRaises(ValueError):leg(dict(z,**mod),s)
            for mod in [dict(poolId=SETS[other][0]),dict(output=other),dict(input=s),dict(pos=1),dict(paid='1'),dict(move=None),dict(before='1')]:
                with self.assertRaises(ValueError):check_leg(e,dict(a,**mod),s)
            for mod in [dict(id=self.trade['id']),dict(block=10),dict(kind='linked')]:
                with self.assertRaises(ValueError):check_leg(dict(e,**mod),a,s)
            with self.assertRaises(ValueError):check_leg(e,a,other)
            with self.assertRaises(ValueError):pack(dict(p,chain='Arc'),self.out)

    def test_over_amm(self):
        from scripts.buyback_v38 import join,ONE,TWO,verified,leg
        q={};join(ROOT,q);p=q['OVER']
        self.assertEqual(len(p['events']),11)
        e=p['events'][-1];a=e['legs'][0]
        self.assertEqual(a['pool'],TWO)
        check_leg(e,a,'OVER')
        z,u=verified()[e['id'],str(a['pos'])]
        for mod in [dict(pool=ONE),dict(received_raw=z['amount_raw']),dict(paid_raw='1'),dict(kind='linked'),dict(recipient=z['pool']),dict(allocated='2',input_post='1'),dict(entry=z['vault'])]:
            with self.assertRaises(ValueError):leg(dict(z,**mod),u)
        for mod in [dict(amount_raw='10'),dict(tx='foreign'),dict(pool=TWO),dict(input='USDC'),dict(log=z['last_log'])]:
            with self.assertRaises(ValueError):leg(z,dict(u,**mod))
        for mod in [dict(pool=ONE),dict(pos=99),dict(input='USDG'),dict(output='VIRTUAL'),dict(amount='10'),dict(move=None),dict(before='1')]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**mod),'OVER')
        for mod in [dict(kind='linked'),dict(id=self.trade['id']),dict(block=1),dict(url=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(dict(e,**mod),a,'OVER')
        with self.assertRaises(ValueError):check_leg(e,a,'ELCAS')
        with self.assertRaises(ValueError):pack(dict(p,chain='Ethereum'),self.out)

    def test_elcas_amm(self):
        from scripts.buyback_v37 import join,ID,verified,leg
        from scripts.buyback_v35 import ID as other
        q={};join(ROOT,q);p=q['ELCAS']
        self.assertEqual(len(p['events']),22)
        e=p['events'][-1];a=e['legs'][0]
        self.assertEqual(a['poolId'],ID)
        check_leg(e,a,'ELCAS')
        z=verified()[e['id'],str(a['pos'])]
        for mod in [dict(pool_id=other),dict(received_raw=z['dead_raw']),dict(stock_raw='0'),dict(paid_raw='0'),dict(kind='stock_only'),dict(payer=z['pool'])]:
            with self.assertRaises(ValueError):leg(dict(z,**mod))
        for payload in [dict(poolId=other),dict(poolId=''),dict(pos=999),dict(input='WETH'),dict(output='PACKD'),dict(paid='10'),
                        dict(amount='123'),dict(pool=self.leg['pool']),dict(before=0),dict(move=None),dict(poolUrl=self.leg['poolUrl'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**payload),'ELCAS')
        for payload in [dict(id=self.trade['id']),dict(kind='linked'),dict(block=1),dict(url=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(dict(e,**payload),a,'ELCAS')
        with self.assertRaises(ValueError):check_leg(e,a,'PACKD')
        with self.assertRaises(ValueError):pack(dict(p,chain='Ethereum'),self.out)

    def test_hedge_amm(self):
        from scripts.buyback_v35 import join,ID
        from scripts.buyback_v34 import PID
        q={};join(ROOT,q);p=q['HEDGE']
        self.assertEqual(len(p['events']),756)
        e=p['events'][0];a=e['legs'][0]
        self.assertEqual(a['poolId'],ID)
        check_leg(e,a,'HEDGE')
        for payload in [dict(poolId=PID),dict(poolId=''),dict(pos=999),dict(input='ETH'),dict(output='PACKD'),dict(paid='10'),
                        dict(amount='123'),dict(pool=self.leg['pool']),dict(before=0),dict(move=None),dict(poolUrl=self.leg['poolUrl'])]:
            with self.assertRaises(ValueError):check_leg(e,dict(a,**payload),'HEDGE')
        for payload in [dict(id=self.trade['id']),dict(kind='linked'),dict(block=1),dict(url=self.trade['url'])]:
            with self.assertRaises(ValueError):check_leg(dict(e,**payload),a,'HEDGE')
        with self.assertRaises(ValueError):check_leg(e,a,'PACKD')
        with self.assertRaises(ValueError):pack(dict(p,chain='Ethereum'),self.out)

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
