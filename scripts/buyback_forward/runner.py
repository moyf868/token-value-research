"""One scheduled read-only pass. Inputs and outputs are kept outside the web root."""
import argparse
import hashlib
import subprocess
import csv
import fcntl
import io
import json
import os
from pathlib import Path
from decimal import Decimal
import time
from . import eth, base
from .forecast import DAY, SYMBOLS
from .ledger import stamp, encode, get_state, db_open, save_tick, settle, PRIMARY
from .rpc import RPC

HOME=Path.home()/'Library'/'Application Support'/'BuybackForward'/'v1'
def connect(symbol,cfg,prev,now):
    providers=([RPC(8453),RPC(8453,url='https://mainnet.base.org')] if symbol=='AVNT'
               else [RPC(1,cfg.get('archive')),RPC(1)])
    err=[]
    for client in providers:
        try:
            head=client.head()
            if not -5<=now-int(head['timestamp'],16)<600:raise ValueError('node not fresh')
            if prev:
                if int(head['number'],16)<prev['height']:raise ValueError('node behind')
                if client.block(prev['height'])['hash']!=prev['hash']:
                    raise ValueError('changed checkpoint; verify canonical branch')
            return client,head
        except Exception as exc:
            err.append(str(exc)[:180])
    raise RuntimeError(' | '.join(err))

def sync(db,s,cfg):
    prev=get_state(db,s)
    rpc,header=connect(s,cfg,prev,int(time.time()))
    high=int(header['number'],16)
    depth=600000 if s=='AVNT' else 22000  # About 33 / 73 hours of warmup
    low=prev['height']+1 if prev else high-depth
    if high<low and prev and high==prev['height']:
        if prev['hash']!=header['hash']:raise ValueError('noncanonical block')
    if high-low>depth:
        high=low+depth
        header=rpc.block(high)
    found=(base if s=='AVNT' else eth).scan(s,rpc,low,high)
    params=eth.params(s,rpc,high) if s!='AVNT' else dict(source='AVNT keeper cadence',route_ok=True)
    # Do not commit if the head changed under a multi-request scan.
    if found and rpc('eth_getBlockByNumber',[hex(high),False])['hash']!=header['hash']:
        raise ValueError('chain changed during verification')
    now=int(time.time())
    with db:
        save_tick(db,cfg,s,low,header,found,params,rpc.source,now)
        settle(db,s,cfg['start'],now)
    if now-int(header['timestamp'],16)>600:raise ValueError('backfilling; next tick continues')

def atomic(file,data):
    tmp=file.with_suffix(file.suffix+'.tmp')
    tmp.write_text(data,encoding='utf-8')
    tmp.replace(file)

def csv_file(file,columns,rows):
    stream=io.StringIO(newline='')
    writer=csv.writer(stream)
    writer.writerow(columns)
    writer.writerows(rows)
    atomic(file,'\ufeff'+stream.getvalue())

def export(db,home,cfg,now,errors,closed=False):
    folder=home/'records';folder.mkdir(exist_ok=True)
    start=cfg['start'];end=start+28*DAY
    stage='已截止' if closed else ('预热' if now<start else '观察中' if now<end else '对账中')
    info=dict(status=stage,updated=stamp(now),start=stamp(start),end=stamp(end),assets={},errors=errors)
    lines=['# 三池回购预测 · '+stage,'更新于 '+stamp(now)+'。以下均为北京时间。','每日排期从 '+stamp(start)+' 开始，'+stamp(end)+' 停止新预测。','| 项目 | 已核成交截至 | 最近一笔 | 下个预报点 | 日历剩余点数 | 参考单笔 |','|---|---|---|---|---:|---|']
    schedule=[]
    summaries=[]
    for s in SYMBOLS:
        state=get_state(db,s)
        last=db.execute('SELECT ts FROM events WHERE symbol=? AND is_primary=1 ORDER BY ts DESC LIMIT 1',(s,)).fetchone()
        call=db.execute("SELECT * FROM calls WHERE symbol=? AND kind!='catchup' ORDER BY issued DESC,rowid DESC LIMIT 1",(s,)).fetchone()
        daily=list(db.execute("""SELECT c.*,r.status,r.score FROM calls c LEFT JOIN results r ON r.id=c.id AND r.model='daily'
                                  WHERE c.symbol=? AND kind='daily' ORDER BY issued""",(s,)))
        inc=list(db.execute("""SELECT c.*,r.status,r.score FROM calls c JOIN results r ON r.id=c.id
                              WHERE c.symbol=? AND c.kind='trade' AND r.model='next' AND c.issued>=?""",(s,start)))
        pre=json.loads(call['info']) if call else {}
        ref=pre.get('reference') or {}
        valid=bool(call and state and s not in errors and now-state['ts']<=600 and not closed and now<end)
        targets=[x for x in pre.get('targets',[]) if now<x] if valid else []
        stamp1=stamp(state['ts']) if state else None
        targets_human=[stamp(t) for t in targets]
        detail=dict(source=state['source'] if state else None,through=stamp1,
                    latest=stamp(last['ts']) if last else None,primary=PRIMARY[s],
                    forecast_id=call['id'] if call else None,issued=stamp(call['issued']) if call else None,
                    horizon_end=stamp(call['end']) if call else None,remaining_targets=targets_human,
                    rule=pre.get('rule'),gap_s=pre.get('gap_s'),reason=pre.get('reason'),reference=ref)
        info['assets'][s]=detail
        if call:
            for t in targets_human:schedule.append([s,t,stamp(call['issued']),call['id'],ref.get('amount'),ref.get('unit'),PRIMARY[s]])
        def short(t):return t[5:19].replace('T',' ') if t else '—'
        lines.append('| '+' | '.join([s,short(stamp1),short(detail['latest']),short(next(iter(targets_human),None)),
            str(len(targets)) if valid else '—',str(ref.get('amount') or '—')+' '+ref.get('unit','')])+' |')
        for type_,items in [('日排期',daily),('下一笔',inc)]:
            done=[json.loads(a['score']) for a in items if a['status']=='final']
            counts={k:sum(z[k] for z in done) for k in ('hits','calls','misses','false_alarms','actual')}
            counts.update(final=len(done),issued=len(items))
            detail['daily' if type_=='日排期' else 'next']=counts
            summaries.append('| '+ ' | '.join(map(str,[s,type_,len(items),len(done),counts['hits'],counts['false_alarms'],counts['misses']]))+' |')
        detail['slots_due']=max(0,min(28,(now-start)//DAY+1))
        detail['missed_slots']=max(0,detail['slots_due']-len(daily))
    lines+=['','上表列出最近一版 24 小时日历中尚未到时的预报。AVNT 的输入量只作近期主池支付中位数参考。','',
            '## 已结束的预测，容差为前后 60 秒','','| 项目 | 模型 | 已发版本 | 已结算版本 | 命中 | 误报 | 漏报 |',
            '|---|---|---:|---:|---:|---:|---:|']+summaries
    lines+=['','下一笔预测只考核紧接着的首次成交。日历按时点一对一匹配，预热、回补、日历修订不混入每日原版。',
            '设备休眠、采集超时或未经核实的交易不会被当作零成交。未发的每日版本不会事后补造。']
    for s,a in info['assets'].items():
        if a['missed_slots']:lines.append(f"- {s} 有 {a['missed_slots']} 个应发时段未发。")
        if a['reason']:lines.append('- '+s+' · '+a['reason'])
    for s,e in errors.items():lines.append('- '+s+' · '+e)
    if closed:lines.append('已停止新增预测。未覆盖到完整截止时点的结果不进入正式统计。')
    atomic(folder/'status.json',json.dumps(info,ensure_ascii=False,indent=2))
    atomic(folder/'进度.md','\n\n'.join(lines[:3])+'\n\n'+'\n'.join(lines[3:])+'\n')
    csv_file(folder/'next24h.csv',['symbol','beijing','issued','snapshot','reference','unit','pool'],sorted(schedule,key=lambda r:r[1]))
    # The SQLite ledger is authoritative. The files below are disposable offline views.
    def rows():
        for r in db.execute("""SELECT c.*,r.model,r.score FROM calls c LEFT JOIN results r ON r.id=c.id ORDER BY c.rowid,r.model"""):
            z=json.loads(r['score']) if r['score'] else {}
            yield [r['id'],r['symbol'],r['kind'],stamp(r['issued']),r['model'],z.get('status'),z.get('calls'),z.get('actual'),z.get('hits'),z.get('false_alarms'),z.get('misses'),z.get('precision'),z.get('recall'),z.get('f1')]
    csv_file(folder/'scores.csv','id symbol kind issued model status calls actual hits false_alarms misses precision recall f1'.split(),rows())
    csv_file(folder/'actuals.csv','symbol tx block time first_seen primary_pool detail'.split(),
             ([r['symbol'],r['tx'],r['block'],stamp(r['ts']),stamp(r['seen']),r['is_primary'],r['data']] for r in db.execute('SELECT * FROM events ORDER BY ts')))
    # Immutable JSON files by revision. Even a successful retry cannot overwrite a previous call.
    hist=folder/'snapshots';hist.mkdir(exist_ok=True)
    for c in db.execute('SELECT * FROM calls'):
        path=hist/(c['id'].replace(':','_')+'.json')
        if not path.exists():
            item=dict(c);item['info']=json.loads(item['info'])
            atomic(path,encode(item))
    paid={r['tx']:json.loads(r['data']) for r in db.execute('SELECT tx,data FROM events WHERE is_primary=1')}
    def pairs():
        for r in db.execute("""SELECT c.id,c.kind,c.issued,c.symbol,c.info,r.model,r.status,r.score FROM calls c
                              JOIN results r ON r.id=c.id ORDER BY c.rowid,r.model"""):
            ref=json.loads(r['info']).get('reference') or {}
            for m in json.loads(r['score'])['matches']:
                source=paid.get(m['tx'][0]) if len(m['tx'])==1 else None
                value=source['paid'] if source else None
                scale=None
                if m['status']=='hit' and value and ref.get('amount') and ref['unit']==source['unit'] and Decimal(ref['amount'])>0:
                    scale=round((Decimal(value)/Decimal(ref['amount'])-1)*100,6)
                yield [r['id'],r['symbol'],stamp(r['issued']),r['model'],r['status'],stamp(m['predicted']),stamp(m['actual']),m['error_s'],m['status'],'|'.join(m['tx']),
                       r['kind'],(m['predicted']-r['issued']) if m['predicted'] else None,
                       ref.get('amount') if m['predicted'] else None,ref.get('unit'),value,source['unit'] if source else None,scale]
    csv_file(folder/'comparison.csv','id symbol issued model settlement predicted actual error_seconds status tx version_kind lead_seconds reference unit actual_paid actual_unit deviation_pct'.split(),pairs())
    if closed:
        atomic(folder/'28天汇总.md',final_report(db,info,start,end))
    return info

def final_report(db,info,start,end):
    def rate(a,b):return f'{100*a/b:.1f}%' if b else '—'
    result=['# 三池回购预测 · 28 天实测', '',
            f"北京时间 {stamp(start)} 至 {stamp(end)}。统计正式期内的原版与下一笔预测，排除预热、迟到补采与未完成对账的版本。",
            '', '| 项目 | 模型 | 结算 / 已发 | 命中 / 报出 | 精确率 | 误报 | 漏报 |',
            '|---|---|---:|---:|---:|---:|---:|']
    for s,asset in info['assets'].items():
        for key,label in [('daily','日历'),('next','下一笔')]:
            q=asset[key]
            result.append(f"| {s} | {label} | {q['final']} / {q['issued']} | {q['hits']} / {q['calls']} | {rate(q['hits'],q['calls'])} | {q['false_alarms']} | {q['misses']} |")
    result.extend(['','## 数据完整性',''])
    for s in SYMBOLS:
        slots={r[0] for r in db.execute("SELECT id FROM calls WHERE symbol=? AND kind='daily'",(s,))}
        missing=[stamp(start+i*DAY)[:10] for i in range(28) if s+':daily:'+str(i+1).zfill(2) not in slots]
        backlog=db.execute("SELECT COUNT(*) FROM calls WHERE symbol=? AND kind='catchup' AND issued>=?",(s,start)).fetchone()[0]
        result.append(f"- {s} 未发日期 {', '.join(missing) or '无'}，迟到或积压事件 {backlog} 笔。")
    result.extend(['','命中窗口为前后 60 秒。日历按目标池做一对一匹配。下一笔取发报后首个实际时点，超过窗口仍未发生按误报结算。明细见 comparison.csv。'])
    return '\n'.join(result)+'\n'

def retire(home,cfg):
    # Only archive the matching user job created by this trial. Leave records untouched.
    if home!=HOME or cfg.get('label')!='local.buyback.forward28':return
    plist=Path.home()/'Library'/'LaunchAgents'/(cfg['label']+'.plist')
    if plist.exists():
        if hashlib.sha256(plist.read_bytes()).hexdigest()!=cfg.get('plist_hash'):return
        plist.rename(home/(plist.name+'.completed'))
    subprocess.run(['/bin/launchctl','bootout','gui/'+str(os.getuid())+'/'+cfg['label']],timeout=20)

def run(home,check_only=False):
    report=home/'records'/'status.json'
    if check_only:
        print(report.read_text());return
    cfg=json.loads((home/'config.json').read_text())
    with (home/'running.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print('another tick in progress');return
        if (home/'finished').exists():
            retire(home,cfg);return
        now=int(time.time());end=cfg['start']+28*DAY
        db=db_open(home/'experiment.sqlite3')
        errors={}
        # End forecasts after exactly 28 slots. Allow final observations to arrive,
        # with a hard limit of 24 hours for settling an interrupted last daily run.
        if now<end+DAY:
            for s in SYMBOLS:
                try:sync(db,s,cfg)
                except Exception as exc:
                    errors[s]=str(exc)[:300]
                    with db:db.execute('INSERT INTO issues VALUES(?,?,?)',(now,s,errors[s]))
        pending=db.execute("""SELECT count(*) FROM calls c LEFT JOIN results r ON c.id=r.id AND r.model='daily'
                           WHERE c.kind='daily' AND COALESCE(r.status,'pending')!='final'""").fetchone()[0]
        closed=now>=end+DAY or (now>=end and not pending and not errors and all(get_state(db,s)['ts']>=end for s in SYMBOLS))
        result=export(db,home,cfg,int(time.time()),errors,closed)
        db.close()
        if closed:atomic(home/'finished',stamp(int(time.time())))
        print(stamp(now),result['status'],errors,flush=True)
        if closed:retire(home,cfg)
        if errors:raise SystemExit(1)

if __name__=='__main__':
    os.umask(0o077)
    cli=argparse.ArgumentParser()
    cli.add_argument('--home',type=Path,default=HOME)
    cli.add_argument('--status',action='store_true')
    args=cli.parse_args()
    run(args.home,args.status)
