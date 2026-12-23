"""Admission, attribution, price basis, distribution, and receipt regressions."""
import unittest,tempfile
from pathlib import Path
from scripts.build_amm import ROOT,pack,check_leg
from scripts import buyback_v50 as v
class TwoPoolsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.by={}
        v.join(ROOT,cls.by)
    def test_partitions(self):
        with tempfile.TemporaryDirectory()as t:
            a=pack(self.by['X28'],Path(t));b=pack(self.by['SHOGUN'],Path(t))
            self.assertEqual(a['counts'],{'direct':709,'linked':5})
            self.assertEqual(b['counts'],{'direct':253})
            self.assertEqual(len(a['pools']),1)
            self.assertEqual(len(b['pools']),1)
            self.assertEqual(a['fourWeek']['byKind']['linked']['buys'],1)
            self.assertEqual(len(set(i['id']for z in self.by.values()for i in z['events'])),967)
            self.assertEqual(sum('整笔同池' in e['note'] for e in self.by['X28']['events']),40)
    def test_pivot(self):
        for s,kind,pool,payin,target,buyer,action in v.EXPECTED.values():
            e=next(i for i in self.by[s]['events']if i['kind']==kind)
            l=e['legs'][0];check_leg(e,l,s)
            for key,x in [('pool',buyer),('poolId','0x'+'a'*64),('pos',l['pos']+1),('amount','0'),('paid','0'),('before',None),('move',0.0)]:
                with self.assertRaises(ValueError):check_leg(e,dict(l,**{key:x}),s)
            with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'if kind=='direct'else'direct'),l,s)
            with self.assertRaises(ValueError):check_leg(e,l,'TITANX')
            z=v.verified()[e['id'],str(l['pos'])]
            v.detail(z,e['verifiedFlow'])
            with self.assertRaises(ValueError):v.detail(z,dict(e['verifiedFlow'],transfers=[]))
    def test_amounts(self):
        for route in v.EXPECTED:
            a=next(z for z in v.verified().values()if z['route']==route)
            v.leg(a)
            for field in ('amount_raw','paid_raw','delivered_raw','reward_raw','reported_raw','burn_raw','minimum'):
                with self.assertRaises(ValueError):v.leg(dict(a,**{field:'0'if field!='minimum'else str(int(a['amount_raw'])+1)}))
            with self.assertRaises(ValueError):v.leg(dict(a,buyer=v.ZERO))
            if route=='shogun':
                with self.assertRaises(ValueError):v.leg(dict(a,reserve_raw='0'))
                with self.assertRaises(ValueError):v.leg(dict(a,v2post0=a['v2pre0']))
            if route=='external':
                with self.assertRaises(ValueError):v.leg(dict(a,delivered_raw=a['amount_raw']))
                with self.assertRaises(ValueError):v.leg(dict(a,kind='direct'))
