"""Install an isolated local job, without modifying earlier experiments or web assets."""
import os,json,hashlib,subprocess,plistlib,fcntl,time,sqlite3
from pathlib import Path
from .collect import HOME,V1
from .ledger import stamp
from .report import atomic
LABEL='local.buyback.universe28'
def setup():
    os.umask(0o077)
    root=Path(__file__).resolve().parents[2]
    manifest=root/'outputs/buyback-universe/manifest.json'
    raw=manifest.read_text()
    data=json.loads(raw)
    assert len(data)==78 and sum(len(v['paths']) for v in data.values())==81
    start=json.loads((V1/'config.json').read_text())['start']
    plist=Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')
    config=HOME/'config.json'
    if (HOME/'finished').exists():raise ValueError('experiment closed')
    changed=False
    lock=None
    if config.exists():
        old=json.loads(config.read_text())
        if old['label']!=LABEL or old['start']!=start:raise ValueError('another study')
        lock=(HOME/'run.lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if time.time()>=start:raise ValueError('rules locked after study launch')
        if (HOME/'manifest.json').read_text()!=raw:changed=True
    elif HOME.exists() or plist.exists():raise ValueError('unexpected local directory or label')
    spec=dict(Label=LABEL,ProgramArguments=['/usr/bin/python3','-B','-m','scripts.buyback_universe.runner'],
              WorkingDirectory=str(HOME),StartCalendarInterval=[dict(Minute=m) for m in range(1,60,5)],
              RunAtLoad=True,ProcessType='Background',ExitTimeOut=30,ThrottleInterval=10,
              StandardOutPath=str(HOME/'launch.log'),StandardErrorPath=str(HOME/'errors.log'))
    content=plistlib.dumps(spec)
    if plist.exists() and plist.read_bytes()!=content:raise ValueError('unexpected job configuration')
    if changed:
        # Preserve every previous warmup record when expanding coverage before launch.
        db=sqlite3.connect(HOME/'experiment.sqlite3')
        try:
            if db.execute('SELECT 1 FROM versions WHERE day>=0 LIMIT 1').fetchone():raise ValueError('formal forecasts exist')
            if db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]:raise ValueError('busy database')
        finally:db.close()
        previous=HOME/('warmup-'+str(int(time.time())))
        previous.mkdir()
        for leaf in ('config.json','manifest.json','experiment.sqlite3','experiment.sqlite3-wal','experiment.sqlite3-shm','records','scripts'):
            f=HOME/leaf
            if f.exists():f.rename(previous/leaf)
    dest=HOME/'scripts';dest.mkdir(exist_ok=True,parents=True)
    atomic(dest/'__init__.py','')
    files={}
    for pkg,modules in [('buyback_forward','__init__ scoring rpc'),
        ('buyback_universe','__init__ collect ledger report runner models policy routes transport registry other solana')]:
        (dest/pkg).mkdir(exist_ok=True)
        for leaf in modules.split():
            rel=pkg+'/'+leaf+'.py'
            text=(root/'scripts'/rel).read_text()
            compile(text,rel,'exec')
            atomic(dest/rel,text)
            files[rel]=hashlib.sha256(text.encode()).hexdigest()
    atomic(HOME/'manifest.json',raw)
    atomic(config,json.dumps(dict(start=start,label=LABEL,files=files,manifest=hashlib.sha256(raw.encode()).hexdigest(),
        plist_hash=hashlib.sha256(content).hexdigest()),indent=1))
    if not plist.exists():
        plist.parent.mkdir(parents=True,exist_ok=True)
        with plist.open('xb') as f:f.write(content)
    if lock:lock.close()
    domain='gui/'+str(os.getuid());path=domain+'/'+LABEL
    if subprocess.run(['/bin/launchctl','print',path],capture_output=True).returncode:
        subprocess.run(['/bin/launchctl','bootstrap',domain,str(plist)],check=True)
    else:subprocess.run(['/bin/launchctl','kickstart',path],check=True)
    subprocess.run(['/bin/launchctl','print',path],check=True,stdout=subprocess.DEVNULL)
    print('Installed',path,stamp(start),HOME)
if __name__=='__main__':setup()
