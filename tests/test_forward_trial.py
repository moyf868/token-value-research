import csv
import json
import sqlite3
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from scripts.buyback_forward import runner
from scripts.buyback_forward.ledger import save_tick,db_open,settle,PRIMARY
from scripts.buyback_forward.forecast import DAY,build
from scripts.buyback_forward.rpc import RPC

T=1798574400

def event(t, height, pool=PRIMARY['SKY']):
    return dict(tx=hex(t),block=height,idx=1,ts=t,pool=pool,paid='3300',
                unit='USDS',block_hash=hex(height))

def setup(last, gap=1944):
    return dict(route_ok=True,cooldown=gap,last=last,expected_paid='3300')

class TestTrial(unittest.TestCase):
    def setUp(self):
        self.db=db_open(':memory:')
        self.conf={'start':T}
        self.temp=tempfile.TemporaryDirectory()
        self.out=Path(self.temp.name)
        self.zero=T-100
        self.issue(1,T-40,[event(self.zero-1944,1),event(self.zero,1)],setup(self.zero))

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def issue(self,k,t,found,params):
        with self.db:
            h={'number':hex(k),'timestamp':hex(t-10),'hash':hex(k)}
            save_tick(self.db,self.conf,'SKY',k,h,found,params,'test',t)
            settle(self.db,'SKY',T,t)

    def count(self,table):
        return self.db.execute('select count(*) from '+table).fetchone()[0]

    def test_frozen_daily_roll_hit_and_no_double_count(self):
        self.issue(2,T+3,[],setup(self.zero))
        sql="SELECT info FROM calls WHERE id='SKY:daily:01'"
        frozen=self.db.execute(sql).fetchone()[0]
        nxt=json.loads(frozen)['targets'][0]
        self.issue(3,nxt+40,[event(nxt,3)],setup(nxt))
        self.issue(4,nxt+100,[],setup(nxt))
        self.assertEqual(self.count('calls'),3)  # opening + one daily + one revision
        self.assertEqual(self.db.execute(sql).fetchone()[0],frozen)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE calls SET info='wrong'")
        self.issue(5,nxt+1990,[event(nxt+1944,5)],setup(nxt+1944))
        settled=self.db.execute("SELECT score FROM results WHERE model='next' and status='final'").fetchone()
        self.assertEqual(json.loads(settled[0])['hits'],1)
        runner.export(self.db,self.out,self.conf,nxt+1990,{},False)
        self.assertEqual(len(list((self.out/'records/snapshots').glob('*.json'))),4)
        with (self.out/'records/comparison.csv').open(encoding='utf-8-sig') as f:
            rows=list(csv.DictReader(f))
        self.assertTrue(any(r['model']=='next' and r['tx']==hex(nxt+1944) and r['status']=='hit' for r in rows))

    def test_no_lookahead_or_backdated_versions(self):
        hist=[event(T-100,1),event(T-2044,1),event(T+1,3)]
        old=build('SKY',hist[:-1],setup(T-100),T,PRIMARY['SKY'])
        self.assertEqual(build('SKY',hist,setup(T-100),T,PRIMARY['SKY']),old)
        self.issue(2,T+DAY+15,[event(T+50,2),event(T+2500,2)],setup(T+2500))
        ids=dict(self.db.execute('select id,kind from calls'))
        self.assertNotIn('SKY:daily:01',ids)
        self.assertIn('SKY:daily:02',ids)
        self.assertEqual(list(ids.values()).count('catchup'),2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM results WHERE model='next'").fetchone()[0],0)

    def test_checkpoint_and_atomic_failure(self):
        with self.assertRaises(ValueError):self.issue(3,T+30,[],setup(self.zero))
        with self.assertRaises(ValueError):self.issue(2,T+30,[event(T+1,2)],setup(T+2))
        self.assertEqual(self.count('events'),2)
        self.assertEqual(self.count('scans'),1)
        with self.assertRaises(ValueError):
            self.issue(2,T+30,[],dict(setup(self.zero),route_ok=False))
        with self.assertRaises(ValueError):RPC(1)('eth_sendRawTransaction',[])
        self.assertEqual(self.db.execute('select height from state').fetchone()[0],1)

    def test_change_and_no_fictitious_schedule(self):
        self.issue(2,T+10,[],setup(self.zero,2119))
        for r in self.db.execute("select info from calls where kind!='opening'"):
            self.assertEqual(json.loads(r[0])['gap_s'],2124)
        self.assertEqual(self.count('calls'),3)
        self.issue(3,T+DAY+1,[],setup(self.zero,2119))
        z=self.db.execute("select info from calls where id='SKY:daily:02'").fetchone()
        self.assertFalse(json.loads(z[0])['targets'])

    def test_28day_boundary(self):
        last=self.zero
        for i in range(28):
            t=T+DAY*i+35
            last=t-28
            self.issue(i+2,t,[event(last,i+2)],setup(last))
        self.issue(30,T+28*DAY+100,[],setup(last))
        rows=list(self.db.execute("select * from calls where kind='daily'"))
        self.assertEqual(len(rows),28)
        self.assertTrue(all(q['issued']<T+28*DAY and q['end']==q['issued']+DAY for q in rows))
        self.assertEqual(self.db.execute("select count(*) from results where id like '%:daily:%' and status='final'").fetchone()[0],28)
        (self.out/'config.json').write_text(json.dumps(self.conf))
        with patch.object(runner,'sync') as sync, patch.object(runner.time,'time',return_value=T+30*DAY):
            runner.run(self.out)
            runner.run(self.out)
            sync.assert_not_called()
            self.assertTrue((self.out/'finished').exists())

    def test_avnt_route_change(self):
        q=[event(T-21630,1,PRIMARY['AVNT']),event(T-30,2,'other')]
        b=build('AVNT',q,{},T,PRIMARY['AVNT'])
        self.assertEqual(b['pool'],PRIMARY['AVNT'])
        self.assertEqual(b['targets'][0],T+21570)
        self.assertEqual(b['reference']['amount'],'3300')
