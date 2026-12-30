"""Run one local, read-only collection pass. Each path advances independently."""
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import fcntl,os,time,hashlib,subprocess,json
from pathlib import Path
from queue import Queue
from .collect import HOME,CONTROLS,worker,cadence
from .ledger import open_db,current,save,DAY,stamp
from .report import export,atomic

def due(db,s,k,path,now,start):
    prev=current(db,s,k)
    if not prev:return True
    last=(db.execute('SELECT max(ts) FROM events WHERE symbol=? AND kind=? AND confidence=?',
                     (s,k,'verified')).fetchone()[0] or 0)
    period=cadence(s,path,last>now-7*DAY)
    # Group slots by local experiment day, unaffected by duration of the previous scan.
    if (now-start)//period>(prev['checked']-start)//period:return True
    if prev['checked']-prev['ts']>600:return True
    if now>=start+28*DAY and db.execute("""SELECT 1 FROM versions v JOIN results r ON v.id=r.id
           WHERE v.symbol=? AND v.kind=? AND r.status='pending' AND v.issued+86400<=? LIMIT 1""",
           (s,k,now)).fetchone():return True
    return False

def collect(db,d,now,start):
    groups=defaultdict(list);eth=0
    for s,v in d.items():
        for k,p in v['paths'].items():
            if not due(db,s,k,p,now,start):continue
            group=v['chain']
            if s in CONTROLS:group='control'
            elif group=='Ethereum':eth+=1;group+='-'+str(eth%3)
            elif s=='RAY':group='ray'
            groups[group].append((s,v,k,current(db,s,k)))
    queue=Queue();ok=0;fail=0;n=0
    with ThreadPoolExecutor(12) as pool:
        futures=[pool.submit(worker,tasks,queue) for tasks in groups.values()]
        for _ in range(sum(map(len,groups.values()))):
            s,k,b,error=queue.get(timeout=480)
            t=int(time.time())
            try:
                if error:raise RuntimeError(error)
                with db:n+=save(db,s,k,d[s]['paths'][k],b,t,start)
                ok+=1
            except Exception as exc:
                msg=str(exc)[:400]
                with db:db.execute('INSERT INTO issues VALUES(?,?,?,?)',(s,k,t,msg))
                fail+=1;print(stamp(t),s,k,msg,flush=True)
        for f in futures:f.result()
    print(stamp(int(time.time())),'channels',ok,'errors',fail,'new rows',n,flush=True)

def retire(home,config):
    label=config['label']
    if home!=HOME or label!='local.buyback.universe28':return
    plist=Path.home()/'Library/LaunchAgents'/(label+'.plist')
    if plist.exists():
        if hashlib.sha256(plist.read_bytes()).hexdigest()!=config.get('plist_hash'):return
        plist.rename(home/(plist.name+'.completed'))
    subprocess.run(['/bin/launchctl','bootout','gui/'+str(os.getuid())+'/'+label],timeout=20)

def main(home=HOME):
    os.umask(0o077)
    with (home/'run.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        config=json.loads((home/'config.json').read_text())
        start=config['start'];now=int(time.time())
        if (home/'finished').exists():return retire(home,config)
        d=json.loads((home/'manifest.json').read_text())
        db=open_db(home/'experiment.sqlite3')
        try:
            collect(db,d,now,start)
            t=int(time.time())
            end=start+28*DAY
            closed=t>=end+DAY+3600 or (t>=end+DAY and not db.execute(
                "SELECT 1 FROM results WHERE status='pending' LIMIT 1").fetchone())
            if closed:
                with db:db.execute("UPDATE results SET status='incomplete',scored=? WHERE status='pending'",(t,))
            export(db,d,home/'records',start,t,closed)
        finally:db.close()
        if closed:
            atomic(home/'finished',stamp(t));retire(home,config)

if __name__=='__main__':main()
