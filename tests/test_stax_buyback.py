import unittest
from scripts import buyback_v52 as m
from pathlib import Path
class STAXTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c={};m.join(Path(__file__).resolve().parents[1],c);cls.items=c['STAX']['events']
    def test_target(self):
        self.assertEqual(len(self.items),42)
        self.assertEqual(sum('前置换币' in e['note']for e in self.items),9)
        self.assertEqual(len({e['id']for e in self.items}),42)
        for e in self.items:
            self.assertEqual(len(e['legs']),1)
            m.check_leg(e,e['legs'][0],'STAX')
    def test_side_and_inventory(self):
        for e in [self.items[0],self.items[-1]]:
            leg=e['legs'][0];z=m.verified()[e['id'],str(leg['pos'])]
            for change in (dict(pool=m.AUX),dict(kind='linked'),dict(whitelisted='False'),dict(reward_raw='0'),dict(inventory_raw='1'),dict(paid_raw='0'),dict(post1='1')):
                with self.assertRaises(ValueError):m.leg(dict(z,**change))
            with self.assertRaises(ValueError):m.check_leg(e,dict(leg,pos=z['intermediate_log']),'STAX')
            with self.assertRaises(ValueError):m.detail(z,dict(e['verifiedFlow'],transfers=[]))
