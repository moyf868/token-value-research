import unittest
from copy import deepcopy
from pathlib import Path
from scripts import buyback_v51 as mod
class HorizonProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        by={};mod.join(Path(__file__).resolve().parents[1],by)
        cls.events=by['HORIZON']['events']
    def test_grouping(self):
        self.assertEqual(len(self.events),719)
        self.assertEqual(sum(len(e['legs'])==2 for e in self.events),2)
        self.assertEqual(len({(e['id'],l['pos'])for e in self.events for l in e['legs']}),721)
    def test_boundaries(self):
        for e in [self.events[0],self.events[-1]]:
            leg=e['legs'][0];mod.check_leg(e,leg,'HORIZON')
            for patch in [dict(amount='0'),dict(pos=-1),dict(before='0'),dict(move=None),dict(pool=mod.TOKEN),dict(poolId='1'),dict(input='USDC')]:
                with self.assertRaises(ValueError):mod.check_leg(e,dict(leg,**patch),'HORIZON')
            for patch in [dict(kind='linked'),dict(block=e['block']+1),dict(url=''),dict(id='')]:
                with self.assertRaises(ValueError):mod.check_leg(dict(e,**patch),leg,'HORIZON')
            with self.assertRaises(ValueError):mod.check_leg(e,leg,'X28')
    def test_vault_and_treasury(self):
        for e in [self.events[0],self.events[-1]]:
            l=e['legs'][0];z=mod.verified()[e['id'],str(l['pos'])]
            for patch in [dict(recipient=z['vault']),dict(implementation=mod.ZERO),dict(treasury_raw='1'),dict(burn_raw='0'),dict(spent_raw='0'),dict(log=z['lp_log'])]:
                with self.assertRaises(ValueError):mod.leg(dict(z,**patch))
            flow=deepcopy(e['verifiedFlow'])
            flow['transfers']=[i for i in flow['transfers']if i[0]!=int(z['payment_log'])]
            with self.assertRaises(ValueError):mod.detail(z,flow)
