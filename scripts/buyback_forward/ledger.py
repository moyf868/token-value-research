"""Local evidence ledger. Append-only calls, independent receipts, replaceable scores."""
import sqlite3
import json
from collections import defaultdict
from datetime import timezone,timedelta,datetime
from .forecast import DAY,SYMBOLS,VERSION,build
from .scoring import score
from . import eth,base

PRIMARY={'SKY':eth.SKY_POOL,'OLY':eth.OLY_POOL,'AVNT':base.PRIMARY}
LOCAL=timezone(timedelta(hours=8))
def stamp(t):
    return datetime.fromtimestamp(t,LOCAL).isoformat(timespec='seconds') if t else None

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True)

def db_open(path):
    db=sqlite3.connect(path,timeout=10)
    db.row_factory=sqlite3.Row
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS state(symbol TEXT PRIMARY KEY,height INTEGER,hash TEXT,ts INTEGER,
      checked INTEGER,source TEXT,params TEXT);
    CREATE TABLE IF NOT EXISTS events(symbol TEXT,tx TEXT,block INTEGER,ts INTEGER,seen INTEGER,
      is_primary INTEGER,data TEXT,PRIMARY KEY(symbol,tx));
    CREATE INDEX IF NOT EXISTS by_time ON events(symbol,ts);
    CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY,symbol TEXT,kind TEXT,issued INTEGER,
      end INTEGER,anchor TEXT,info TEXT);
    CREATE TRIGGER IF NOT EXISTS no_change BEFORE UPDATE ON calls BEGIN SELECT RAISE(ABORT,'frozen'); END;
    CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON calls BEGIN SELECT RAISE(ABORT,'frozen'); END;
    CREATE TABLE IF NOT EXISTS results(id TEXT,model TEXT,status TEXT,scored INTEGER,score TEXT,PRIMARY KEY(id,model));
    CREATE TABLE IF NOT EXISTS issues(ts INTEGER,symbol TEXT,reason TEXT);
    CREATE TABLE IF NOT EXISTS scans(symbol TEXT,checked INTEGER,lo INTEGER,hi INTEGER,hash TEXT,through INTEGER,
      source TEXT,found INTEGER);
    """)
    return db

def get_state(db,s):
    return db.execute("SELECT * FROM state WHERE symbol=?",(s,)).fetchone()

def newest(db,s,now):
    rows=db.execute('SELECT data FROM events WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts,block,tx',
                    (s,now-4*DAY,now))
    return [json.loads(r[0]) for r in rows]

def freeze(db,s,key,kind,issued,anchor,record):
    id_=s+':'+key
    db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?)',
               (id_,s,kind,issued,issued+DAY,anchor,encode(record)))
    return id_

def save_tick(db,config,s,lo,header,found,params,source,now):
    """Atomic advance: never commit events without the related calls and cursor."""
    start=config['start'];end=start+28*DAY
    height=int(header['number'],16);through=int(header['timestamp'],16)
    prev=get_state(db,s)
    if prev and (prev['height']+1!=lo or height<prev['height'] or through<prev['ts']):
        raise ValueError('non-contiguous scan')
    if through>now+5:raise ValueError('node clock in future')
    if not params.get('route_ok',True):raise ValueError('contract route no longer matches')
    fresh=[]
    for e in sorted(found,key=lambda v:(v['block'],v['idx'])):
        if not (lo<=e['block']<=height and e['ts']<=through):
            raise ValueError('event outside completed range')
        db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',
                   (s,e['tx'],e['block'],e['ts'],now,int(e['pool']==PRIMARY[s]),encode(e)))
        fresh.append(e)
    observed=newest(db,s,now+1)
    if s!='AVNT' and params.get('last') and params['last']>=now-3*DAY:
        if not observed or observed[-1]['ts']!=params['last']:
            raise ValueError('latest trigger and verified pool transaction disagree')
    db.execute('INSERT OR REPLACE INTO state VALUES(?,?,?,?,?,?,?)',
               (s,height,header['hash'],through,now,source,encode(params)))
    db.execute('INSERT INTO scans VALUES(?,?,?,?,?,?,?,?)',
               (s,now,lo,height,header['hash'],through,source,len(fresh)))
    if now>=end:return
    prior=json.loads(prev['params']) if prev else {}
    changed=bool(prev and any(prior.get(k)!=params.get(k) for k in ['cooldown','expected_paid','cap']))
    def put(key,kind,anchor=None,reason=None):
        if db.execute('SELECT 1 FROM calls WHERE id=?',(s+':'+key,)).fetchone():return
        info=(dict(targets=[],reason=reason) if reason else
              build(s,observed,params,now,PRIMARY[s],changed=changed,daily=kind=='daily'))
        info.update(params=params,version=VERSION,asof=through,height=height,block_hash=header['hash'],
                    source=source,primary=PRIMARY[s],parameter_change=changed)
        freeze(db,s,key,kind,now,anchor,info)
    # A recovered block range is real history, never a set of successful old predictions.
    if prev:
        for i,e in enumerate(fresh):
            why=None
            if i!=len(fresh)-1:why='superseded before observation'
            elif now-through>600:why='stale node'
            elif now-e['ts']>600:why='late discovery'
            put('trade:'+e['tx'],'catchup' if why else 'trade',e['tx'],why)
    if now-through>600:return
    if not prev:
        put('opening','opening')
    elif changed and (not fresh or now-fresh[-1]['ts']>600):
        put('parameters:'+str(height),'parameters')
    elif prev and now-prev['checked']>900 and (not fresh or now-fresh[-1]['ts']>600):
        put('resume:'+str(height),'resume')
    if start<=now<end:
        slot=(now-start)//DAY
        put('daily:'+str(slot+1).zfill(2),'daily')

def settle(db,s,start,now):
    state=get_state(db,s)
    if not state:return
    mark=state['ts']
    # Work only on pending records. All matches and transaction hashes survive the next refresh.
    q="""SELECT c.*,d.status AS done,n.status AS single FROM calls c
         LEFT JOIN results d ON d.id=c.id AND d.model='daily'
         LEFT JOIN results n ON n.id=c.id AND n.model='next'
         WHERE c.symbol=? AND c.kind!='catchup' AND
         (COALESCE(d.status,'')!='final' OR (c.kind='trade' AND COALESCE(n.status,'')!='final'))"""
    todo=list(db.execute(q,(s,)))
    if not todo:return
    by_ts=defaultdict(list)
    for row in db.execute('SELECT ts,tx FROM events WHERE symbol=? AND is_primary=1 AND ts>=? ORDER BY ts,tx',
                          (s,min(c['issued'] for c in todo))):
        by_ts[row['ts']].append(row['tx'])
    for c in todo:
        info=json.loads(c['info']);targets=info['targets']
        for model in ['daily','next']:
            if model=='daily' and c['done']=='final':continue
            if model=='next' and (c['kind']!='trade' or c['single']=='final' or not targets):continue
            if model=='next' and (info.get('overdue') or targets[0]>=start+28*DAY):continue
            result=score(model,c['issued'],c['end'],targets if model=='daily' else targets[:1],by_ts,mark)
            for item in result['matches']:
                item['tx']=by_ts.get(item['actual'],[])
            db.execute('INSERT OR REPLACE INTO results VALUES(?,?,?,?,?)',
                       (c['id'],model,result['status'],now,encode(result)))
