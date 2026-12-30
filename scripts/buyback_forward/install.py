"""Install the user-scoped local data job. No sudo, no changes to the website."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import time

from .runner import HOME
from .ledger import stamp
from .forecast import DAY

LABEL='local.buyback.forward28'
def setup(alias,port):
    os.umask(0o077)
    d=HOME
    plist=Path.home()/'Library'/'LaunchAgents'/(LABEL+'.plist')
    service='gui/'+str(os.getuid())
    conf=d/'config.json'
    if (d/'finished').exists():raise RuntimeError('Trial already completed')
    if conf.exists():
        config=json.loads(conf.read_text())
    else:
        if plist.exists():raise RuntimeError('A different job already owns this label')
        # Beijing 04:00 = 20:00 UTC the preceding date.
        start=((int(time.time())-20*3600)//DAY+1)*DAY+20*3600
        config={'start':start,'start_beijing':stamp(start),'end_beijing':stamp(start+28*DAY),
                'archive':{'alias':alias,'port':port} if alias else None}
    package=d/'buyback_forward'
    package.mkdir(parents=True,exist_ok=True)
    for src in Path(__file__).resolve().parent.glob('*.py'):
        if src.name=='install.py':continue
        tmp=package/(src.name+'.new')
        shutil.copyfile(src,tmp)
        tmp.replace(package/src.name)
    spec=dict(Label=LABEL,ProgramArguments=['/usr/bin/python3','-B','-m','buyback_forward.runner'],
              WorkingDirectory=str(d),StartCalendarInterval=[dict(Minute=i) for i in range(0,60,5)],
              RunAtLoad=True,ProcessType='Background',ExitTimeOut=30,ThrottleInterval=10,
              StandardOutPath=str(d/'launch.log'), StandardErrorPath=str(d/'errors.log'))
    content=plistlib.dumps(spec)
    if plist.exists() and plist.read_bytes()!=content:raise RuntimeError('Unexpected job contents')
    config.update(label=LABEL,plist_hash=hashlib.sha256(content).hexdigest())
    conf.write_text(json.dumps(config,indent=2))
    if not plist.exists():
        plist.parent.mkdir(parents=True,exist_ok=True)
        with plist.open('xb') as f:f.write(content)
    addr=service+'/'+LABEL
    if subprocess.run(['/bin/launchctl','print',addr],capture_output=True).returncode:
        subprocess.run(['/bin/launchctl','bootstrap',service,str(plist)],check=True)
    else:
        subprocess.run(['/bin/launchctl','kickstart',addr],check=True)
    subprocess.run(['/bin/launchctl','print',addr],check=True,stdout=subprocess.DEVNULL)
    print('Installed',addr,config['start_beijing'],config['end_beijing'],str(d))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--archive-alias')
    p.add_argument('--archive-port',type=int)
    args=p.parse_args()
    if args.archive_alias and not args.archive_port:p.error('supply loopback port')
    setup(args.archive_alias,args.archive_port)
