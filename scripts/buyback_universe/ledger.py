"""Append-only observations and forecasts. Transactions and per-pool clocks have different keys."""
import json,sqlite3
from datetime import datetime,timezone,timedelta
from .policy import mechanism
from .models import DAY,predict,brier
from ..buyback_forward.scoring import score

def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def stamp(t):
    return datetime.fromtimestamp(t,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S') if t else ''

def open_db(file):
    db=sqlite3.connect(file,timeout=15)
    db.row_factory=sqlite3.Row
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS state(symbol TEXT,kind TEXT,height INTEGER,hash TEXT,ts INTEGER,
      checked INTEGER,source TEXT,params TEXT,PRIMARY KEY(symbol,kind));
    CREATE TABLE IF NOT EXISTS scans(symbol TEXT,kind TEXT,checked INTEGER,lo INTEGER,hi INTEGER,
      hash TEXT,ts INTEGER,source TEXT,params TEXT,found INTEGER);
    CREATE TABLE IF NOT EXISTS issues(symbol TEXT,kind TEXT,checked INTEGER,message TEXT);
    CREATE TABLE IF NOT EXISTS events(symbol TEXT,kind TEXT,tx TEXT,ts INTEGER,seen INTEGER,
      confidence TEXT,detail TEXT,PRIMARY KEY(symbol,kind,tx));
    CREATE INDEX IF NOT EXISTS event_lookup ON events(symbol,kind,confidence,ts);
    CREATE TABLE IF NOT EXISTS ticks(symbol TEXT,kind TEXT,pool TEXT,tx TEXT,ts INTEGER,
      PRIMARY KEY(symbol,kind,pool,tx));
    CREATE INDEX IF NOT EXISTS tick_lookup ON ticks(symbol,kind,pool,ts);
    CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY,symbol TEXT,kind TEXT,pool TEXT,
      day INTEGER,version TEXT,issued INTEGER,observed INTEGER,mechanism TEXT,anchor TEXT,
      params TEXT,models TEXT,UNIQUE(symbol,kind,pool,day,version,anchor));
    CREATE INDEX IF NOT EXISTS by_pool ON versions(symbol,kind,pool,version,day);
    CREATE TABLE IF NOT EXISTS results(id INTEGER,model TEXT,status TEXT,scored INTEGER,
      score TEXT,PRIMARY KEY(id,model));
    CREATE INDEX IF NOT EXISTS outstanding ON results(status,id);
    CREATE TABLE IF NOT EXISTS changes(symbol TEXT,kind TEXT,seen INTEGER,detail TEXT);
    """)
    return db

def current(db,s,k):
    x=db.execute('SELECT * FROM state WHERE symbol=? AND kind=?',(s,k)).fetchone()
    return dict(x) if x else None

def abstain(why):return dict(reason=why,targets=[])
def balance_model(db,key,params,issued):
    """M4. A daily binary target conditional on the observed funding gate only."""
    if 'funded' not in params:return abstain('缺少同时点余额或门槛')
    rows=db.execute("""SELECT v.params,r.score FROM versions v JOIN results r ON r.id=v.id
      WHERE symbol=? AND kind=? AND pool=? AND version='daily' AND issued+86400<=?
      AND r.model='actual' AND r.status='final' ORDER BY issued""",(*key,issued))
    outcomes=[]
    for p,detail in rows:
        past=json.loads(p)
        if past.get('funded')==params['funded'] and past.get('threshold')==params.get('threshold'):
            outcomes.append(bool(json.loads(detail)['actual']))
    if len(outcomes)<5:return abstain('同一资金状态已结算日不足五天')
    return dict(targets=[],reason=None,days=len(outcomes),prob24=(1+sum(outcomes))/(len(outcomes)+2))

def make_models(db,key,issued,params,eligible=True):
    s,k,pool=key
    times=[x[0] for x in db.execute("""SELECT DISTINCT ts FROM ticks WHERE symbol=? AND kind=? AND pool=?
        AND ts>=? AND ts<? ORDER BY ts""",(*key,issued-14*DAY,issued))]
    # An ambiguous receipt can conceal another buy. Do not infer silence across that break.
    prior=db.execute("""SELECT max(ts) FROM events WHERE symbol=? AND kind=? AND confidence='candidate' AND ts<?""",
                     (s,k,issued)).fetchone()[0]
    if prior is not None:times=[t for t in times if t>prior]
    rule=mechanism(s,k)
    if not eligible or not params.get('route_ok',True):
        return {f'M{i}':abstain('缺可核实的池路径或合约配置有变化') for i in range(6)}
    gap=params.get('cooldown') if times and params.get('last')==times[-1] else None
    preds=predict(times,issued,rule,gap)
    preds['M4']=balance_model(db,key,params,issued)
    return preds

def issue(db,s,k,path,params,day,now,ts,added,initial,change):
    """Forecast only at observation time. Late multi-fill batches get one current revision."""
    daily='opening' if day<0 else 'daily'
    daily_due=not db.execute("SELECT 1 FROM versions WHERE symbol=? AND kind=? AND day=? AND version=?",
                               (s,k,day,daily)).fetchone()
    for pool in path['keys']:
        trades=sorted((e['ts'],e['tx']) for e in added if e['confidence']=='verified' and pool in e['pools'])
        flags=[]
        if daily_due:flags.append((daily,''))
        if trades and not initial:flags.append(('trade',trades[-1][1]))
        if (change or any(e['confidence']=='candidate' for e in added)) and not flags:
            flags.append(('change',str(now)))
        if not flags:continue
        key=s,k,pool
        eligible=('detector' not in path or pool in path['detector'].get('profiles',{})) and s not in ('PUMP','JUP','AJNA')
        models=make_models(db,key,now,params,eligible)
        for version,anchor in flags:
            c=db.execute("""INSERT INTO versions(symbol,kind,pool,day,version,issued,observed,mechanism,anchor,params,models)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(*key,day,version,now,ts,mechanism(s,k),anchor,dump(params),dump(models)))
            if version=='opening' or day<0:continue
            jobs=['actual'] if version=='daily' and eligible else []
            for name,model in models.items():
                if model['reason'] is None:
                    jobs.append(name)
            db.executemany('INSERT INTO results VALUES(?,?,?,NULL,NULL)',[(c.lastrowid,n,'pending') for n in jobs])

def settle(db,s,k,through,now):
    rows=list(db.execute("""SELECT v.*,r.model FROM versions v JOIN results r ON v.id=r.id
      WHERE v.symbol=? AND v.kind=? AND r.status='pending'""",(s,k)))
    cache={}
    for r in rows:
        issued=r['issued'];end=issued+DAY;pool=r['pool'];m=r['model']
        pred=json.loads(r['models']).get(m,{})
        rolling=r['version']!='daily' and m not in ('M4','M5')
        target=next((t for t in pred.get('targets',[]) if t>issued),None)
        if not rolling and through<end-1:continue
        if (pool,issued) not in cache:
            cache[pool,issued]=[t[0] for t in db.execute("""SELECT DISTINCT ts FROM ticks WHERE symbol=?
            AND kind=? AND pool=? AND ts>=? AND ts<? AND ts<=? ORDER BY ts""",(s,k,pool,issued,end,through))]
        actual=cache[pool,issued]
        until=end-1
        if rolling:
            first=next((t for t in actual if t>issued),None)
            if target is None:
                result=dict(reason='预报未提前发出',status='excluded')
            else:
                until=min(target+60,end-1,first if first is not None else end-1)
                if through<until:continue
                result=score('next',issued,end,[target],actual,until)
                if through>=end-1 and result['status']=='pending':
                    result=score('next',issued,end,[target],actual,target+60)
        elif m=='actual':result=dict(actual=len(actual),status='final')
        elif m=='M4':result=dict(brier=(pred['prob24']-int(bool(actual)))**2,status='final',actual=len(actual))
        elif m=='M5':result=dict(brier=brier(pred['probs'],issued,actual),status='final',actual=len(actual))
        else:result=score('daily',issued,end,pred['targets'],actual,through)
        if db.execute("""SELECT 1 FROM events WHERE symbol=? AND kind=? AND confidence='candidate'
                         AND ts BETWEEN ? AND ? LIMIT 1""",(s,k,issued,until)).fetchone():
            result=dict(status='excluded',reason='区间含待核实记录')
        db.execute('UPDATE results SET status=?,scored=?,score=? WHERE id=? AND model=?',
                   (result['status'],now,dump(result),r['id'],m))

def save(db,s,k,path,b,now,start):
    prev=current(db,s,k)
    if prev and (prev['ts']>b['ts'] or prev['height']>b['hi'] or
                 b['lo']!=prev['height']+1):raise ValueError('noncontiguous checkpoint')
    additions=[];params=b['params'];changed=[]
    for e in sorted(b['events'],key=lambda x:(x['ts'],x['tx'])):
        if e['ts']>b['ts']:raise ValueError('beyond checkpoint')
        old=db.execute('select detail from events where symbol=? and kind=? and tx=?',(s,k,e['tx'])).fetchone()
        if old:
            if old[0]!=dump(e):raise ValueError('changed event')
            continue
        db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',(s,k,e['tx'],e['ts'],now,e['confidence'],dump(e)))
        additions.append(e)
        if e['confidence']=='verified':
            db.executemany('INSERT INTO ticks VALUES(?,?,?,?,?)',[(s,k,p,e['tx'],e['ts']) for p in e['pools']])
        if e.get('unresolved') or e.get('confidence')=='candidate' or path['prior_pool'] not in e['pools']:
            changed.append((e['tx'],e.get('reason') or 'other_pool_or_partial_route'))
    prior=json.loads(prev['params']) if prev else {}
    delta=[a for a in ('route_ok','cooldown','threshold','paused','expected_paid') if prev and prior.get(a)!=params.get(a)]
    if prev and now<start+28*DAY:
        ordered=[e for e in additions if e['confidence']=='verified']
        for index,e in enumerate(ordered):
            # All labels retained. One revision for the newest observation per pool.
            # A forecast backdated to the fill time would use information unavailable then.
            newer=set(p for later in ordered[index+1:] for p in later['pools'])
            for p in set(e['pools']) & newer:
                db.execute("INSERT OR IGNORE INTO versions(symbol,kind,pool,day,version,issued,observed,mechanism,anchor,params,models) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           (s,k,p,(now-start)//DAY,'catchup',now,b['ts'],mechanism(s,k),e['tx'],dump(params),'{}'))
    if delta or changed or 'state_error' in params:
        db.execute('INSERT INTO changes VALUES(?,?,?,?)',(s,k,now,dump(dict(params=delta,events=changed,error=params.get('state_error')))))
    rec=(s,k,b['hi'],b['hash'],b['ts'],now,b['source'],dump(params))
    db.execute('INSERT OR REPLACE INTO state VALUES(?,?,?,?,?,?,?,?)',rec)
    db.execute('INSERT INTO scans VALUES(?,?,?,?,?,?,?,?,?,?)',(s,k,now,b['lo'],b['hi'],b['hash'],b['ts'],b['source'],dump(params),len(additions)))
    settle(db,s,k,b['ts'],now)
    day=(now-start)//DAY
    if -1<=day<28 and -5<=now-b['ts']<=600:
        issue(db,s,k,path,params,day,now,b['ts'],additions,not prev,bool(delta))
    return len(additions)
