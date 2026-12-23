"""Local admission tests use valid observations as controls and mutate just one field."""
import unittest,tempfile
from scripts.build_amm import ROOT,pack,check_leg
from scripts import buyback_v49 as v
class TitanXTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d={};v.join(ROOT,d);cls.data=d['TITANX']
    def test_titanx_separate(self):
        with tempfile.TemporaryDirectory()as t:
            from pathlib import Path
            p=pack(self.data,Path(t))
            self.assertEqual(p['counts'],dict(direct=6,linked=47))
            x=p['fourWeek']['byKind']
            self.assertEqual(x['direct']['buys'],0)
            self.assertEqual(x['linked']['buys'],sum(e['kind']=='linked'and '2026-11-24'<=e['time']<'2026-12-22'for e in self.data['events']))
            self.assertEqual(sum(x['linked']['weeklyHits']),x['linked']['buys'])
    def test_titanx_admission(self):
        for kind in v.KINDS:
            e=next(i for i in self.data['events']if i['kind']==kind);l=e['legs'][0]
            check_leg(e,l,'TITANX')
            for key,x in [('pool',v.V2),('pos',l['pos']+1),('amount','0'),('paid','0'),('before',None),('move',0.0)]:
                with self.assertRaises(ValueError):check_leg(e,dict(l,**{key:x}),'TITANX')
            with self.assertRaises(ValueError):check_leg(dict(e,kind='linked'if kind=='direct'else'direct'),l,'TITANX')
            with self.assertRaises(ValueError):check_leg(e,l,'TORUS')
    def test_titanx_burn_is_not_output(self):
        r=next(z for z in v.verified().values()if z['kind']=='direct'and int(z['extra_burn_raw']))
        with self.assertRaises(ValueError):v.leg(dict(r,amount_raw=r['burn_raw']))
        with self.assertRaises(ValueError):v.leg(dict(r,extra_burn_raw='0'))
        q=next(z for z in v.verified().values()if z['kind']=='linked')
        with self.assertRaises(ValueError):v.leg(dict(q,burn_log='100'))
        with self.assertRaises(ValueError):v.leg(dict(q,rate='400'))
