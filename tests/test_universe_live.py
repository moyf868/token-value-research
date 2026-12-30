import json
from pathlib import Path
import tempfile
import unittest

from scripts.buyback_universe.collect import adapt
from scripts.buyback_universe.ledger import open_db, save, settle, current, DAY
from scripts.buyback_universe.report import export
from scripts.buyback_universe.runner import due
from scripts.buyback_universe.routes import direction, TRANSFER, classify

T=22001*DAY
P=dict(keys=['A','B'],prior_pool='A',activity=1)
D=dict(chain='Ethereum',pools={'A':['0x1','','USDS'],'B':['0x2','','ETH']},paths={'direct':P})

def event(i,t,p='A'):
    return dict(tx=str(i),ts=t,pools=[p] if p else [],confidence='verified' if p else 'candidate')

def batch(lo,t,events):
    return dict(lo=lo,hi=lo,ts=t,hash=str(lo),source='fixture',events=events,params={})

class Live(unittest.TestCase):
    def setUp(self):
        self.db=open_db(':memory:')
        self.addCleanup(self.db.close)

    def initial(self):
        self.store(1,T,[event(str(i),T-60-i*600) for i in range(190)])

    def store(self,n,t,events):
        with self.db:
            save(self.db,'SKY','direct',P,batch(n,t-10,events),t,T)

    def test_daily_and_first_trade_have_independent_version_ids(self):
        self.initial()
        original=self.db.execute("select models from versions where id=1").fetchone()[0]
        self.assertEqual(json.loads(original)['M1']['targets'][0],T+540)
        self.store(2,T+590,[event(300,T+540)])
        self.store(3,T+1190,[event(301,T+1140)])
        self.assertEqual(self.db.execute("select count(*) from versions where version='daily'").fetchone()[0],2)
        self.assertEqual(self.db.execute("select models from versions where id=1").fetchone()[0],original)
        row=self.db.execute("""select r.* from results r join versions v on v.id=r.id
            where v.anchor='300' and r.model='M1'""").fetchone()
        self.assertEqual(row['status'],'final')
        self.assertEqual(json.loads(row['score'])['hits'],1)
        self.assertEqual(self.db.execute("select status from results where id=1 and model='M1'").fetchone()[0],'pending')

    def test_catchup_does_not_backdate_a_prediction(self):
        self.initial()
        self.store(2,T+1220,[event('b',T+1140),event('a',T+540)])
        rows=list(map(tuple,self.db.execute('select version,issued,anchor from versions where id>2 order by id')))
        self.assertEqual(rows,[('catchup',T+1220,'a'),('trade',T+1220,'b')])
        self.assertFalse(self.db.execute('select 1 from results where id=3').fetchone())

    def test_failed_checkpoint_rolls_back(self):
        self.initial()
        with self.assertRaises(ValueError):self.store(3,T+201,[event(200,T+90)])
        self.assertEqual(current(self.db,'SKY','direct')['height'],1)
        self.assertFalse(due(self.db,'SKY','direct',P,T+10,T))
        self.assertTrue(due(self.db,'SKY','direct',P,T+301,T))
        with self.assertRaises(ValueError):self.store(2,T+200,[event(200,T+40),event(201,T+500)])
        self.assertEqual(self.db.execute('select count(*) from events').fetchone()[0],190)

    def test_unknown_is_not_an_empty_day(self):
        self.initial()
        self.store(2,T+1800,[event(500,T+540,None)])
        settle(self.db,'SKY','direct',T+DAY,T+DAY)
        self.assertEqual(self.db.execute("select status from results where id=1 and model='M1'").fetchone()[0],'excluded')
        self.assertEqual(self.db.execute("select count(*) from ticks").fetchone()[0],190)
        with tempfile.TemporaryDirectory() as folder:
            export(self.db,{'SKY':D},Path(folder),T,T+DAY)
            self.assertIn('excluded',(Path(folder)/'scores.csv').read_text())

    def test_pool_identifier_and_split(self):
        v=dict(pools={'A':['0x1','pid','USD'],'B':['0x1','other','USD']},paths={'direct':P})
        e=adapt(v,'direct',dict(extra={'pools':['pid','other','pid']}))
        self.assertEqual(e['pools'],['A','B'])
        self.assertEqual(adapt(v,'direct',dict(pool='0x1'))['confidence'],'candidate')

    def test_balance_gate_requires_five_complete_days(self):
        for i in range(6):
            t=T+i*DAY
            b=batch(i+1,t,[event(i,t-300)])
            b['params']={'funded':True,'threshold':'500'}
            with self.db:save(self.db,'GONE','direct',P,b,t,T)
        rows=[json.loads(x[0])['M4'] for x in self.db.execute(
            "select models from versions where version='daily' and pool='A' order by day")]
        self.assertIsNotNone(rows[4]['reason'])
        self.assertEqual(rows[5]['prob24'],6/7)

    def test_pool_output_and_credit_required(self):
        def word(n):return format(n%(2**256),'064x')
        def address(i):return '0x'+format(i,'040x')
        def log(a,t,data,index):
            return dict(transactionHash='h',blockHash='b',address=address(a),topics=t,
                        data='0x'+''.join(map(word,data)),logIndex=hex(index))
        topic='0xc42079f9'+'0'*56
        swap=log(1,[topic],[10,-11],2)
        credit=log(2,[TRANSFER,'0x'+word(1),'0x'+word(3)],[11],1)
        spec=dict(receivers=[address(3)],marker='',senders=[],token=address(2),profiles={'A':[topic,1]})
        d=dict(actors={},pools={'A':[address(1),'','USD']},paths={'direct':dict(detector=spec)})
        r=dict(transactionHash='h',blockHash='b',status='0x1',logs=[credit,swap],**{'from':address(4)})
        self.assertEqual(classify(d,'direct',r)['pools'],['A'])
        r['logs']=[credit]
        self.assertFalse(classify(d,'direct',r)['pools'])
        swap['data']='0x'+word(-10)+word(11)
        r['logs'].append(swap)
        self.assertFalse(classify(d,'direct',r)['pools'])
        self.assertEqual(direction(swap),0)

if __name__=='__main__':unittest.main()
