"""Small, rebuildable local views. SQLite is the durable ledger."""
import csv,io,json
from collections import Counter,defaultdict
from .policy import CONTROLS,mechanism
from .ledger import stamp,dump,DAY,current
from .collect import cadence

def atomic(path,s):
    tmp=path.with_suffix(path.suffix+'.new')
    tmp.write_text(s,encoding='utf-8');tmp.replace(path)

def write(folder,file,columns,rows):
    buf=io.StringIO(newline='')
    out=csv.writer(buf)
    out.writerow(columns.split());out.writerows(rows)
    atomic(folder/file,'\ufeff'+buf.getvalue())

def export(db,d,folder,start,now,closed=False):
    folder.mkdir(parents=True,exist_ok=True)
    latest={};matrix=[];timing=[];hourly=[];coverage=[];by_sym=[];signals=defaultdict(set)
    scores=[];counts=Counter();observed=set();verified=set();n_trades=Counter();n_unknown=Counter()
    checks={};skips=Counter();all_errors={};tags=defaultdict(list)
    first={tuple(x[:2]):x[2] for x in db.execute('SELECT symbol,kind,min(ts) FROM scans GROUP BY symbol,kind')}
    for r in db.execute('SELECT * FROM issues ORDER BY checked'):
        all_errors[r['symbol'],r['kind']]=r
    for r in db.execute("""SELECT * FROM versions WHERE id IN
          (SELECT max(id) FROM versions WHERE version!='catchup' GROUP BY symbol,kind,pool)"""):
        latest[r['symbol'],r['kind'],r['pool']]=r
    for r in db.execute("SELECT symbol,kind,confidence,count(*) n,max(ts) recent FROM events GROUP BY symbol,kind,confidence"):
        key=r['symbol'],r['kind']
        if r['confidence']=='verified':
            n_trades[key]=r['n'];verified.add(key[0]);checks[key]=r['recent']
        else:n_unknown[key]=r['n']
    stale=set()
    for s,v in d.items():
        total=potential=0;through=[];warnings=[]
        for k,path in v['paths'].items():
            key=s,k;rule=mechanism(s,k); state=current(db,s,k)
            stale_at=state['ts'] if state else 0
            freq=cadence(s,path,checks.get(key,0)>now-7*DAY)
            err=all_errors.get(key)
            msg=err['message'] if err and (not state or err['checked']>state['checked']) else ''
            if state:
                through.append(stale_at)
                if not msg and now-stale_at>freq+900:msg='进度滞后'
                params=json.loads(state['params'])
                if params.get('state_error'):warnings.append('参数读取失败')
                if not params.get('route_ok',True):warnings.append('配置变化')
                if msg:stale.add(s)
            else:stale.add(s)
            if msg:warnings.append(msg)
            if s in CONTROLS:mode='v1 只读'
            elif s in ('JUP','PUMP','AJNA','EKUBO'):mode='候选'
            elif 'detector' in path:mode='样本池比对'
            else:mode='专用解析'
            available=0;calls=0
            for pool in path['keys']:
                addr,pid,asset=v['pools'][pool]
                rec=latest.get((s,k,pool));names=[]
                if rec:
                    data=json.loads(rec['models'])
                    for name,m in sorted(data.items()):
                        valid=m['reason'] is None and now<rec['issued']+DAY and not msg
                        future=[x for x in m['targets'] if x>now]
                        if valid and (future or 'prob24' in m or 'probs' in m):
                            names.append(name);signals[s].add(name)
                            for t in future:
                                timing.append([stamp(t),s,k,pool,name,rec['version'],rec['id'],stamp(rec['issued']),t-rec['issued'],addr,pid])
                            if 'probs' in m or 'prob24' in m:
                                hourly.append([s,k,pool,name,rec['version'],rec['id'],stamp(rec['issued']),dump(m.get('probs',m.get('prob24')))])
                        matrix.append([s,k,pool,name,rec['version'],rec['id'],stamp(rec['issued']),stamp(rec['observed']),
                                       stamp(future[0]) if future and valid else '',len(future) if valid else 0,
                                       msg or m['reason'] or ('' if valid else '等待刷新')])
                    if names:calls+=1
                if mode!='候选' and ('detector' not in path or pool in path['detector'].get('profiles',{})):available+=1
            total+=n_trades[key];potential+=n_unknown[key]
            status='异常' if msg else '等待首扫' if not state else '已有预报' if calls else '待补证' if n_unknown[key] else '持续采集'
            tags[s].append(status)
            coverage.append([s,v['chain'],k,mode,rule,status,freq//60,len(path['keys']),available,calls,
                  stamp(first.get(key)),stamp(stale_at),stamp(checks.get(key)),n_trades[key],n_unknown[key],
                  state['height'] if state else '',state['source'] if state else '',msg])
        if len(through)==len(v['paths']):observed.add(s)
        by_sym.append([s,v['chain'],'/'.join(v['paths']),len(v['pools']),'/'.join(tags[s]),stamp(min(through)) if through else '',
                       total,potential,' '.join(sorted(signals.get(s,[]))),' | '.join(warnings)])
    timing.sort()
    write(folder,'projects.csv','symbol chain kinds pools status through_bjt matched_events candidates active_models warning',by_sym)
    write(folder,'coverage.csv','symbol chain kind detector mechanism status interval_min known_pools configured_pools forecast_pools first_checkpoint_bjt through_bjt last_match_bjt matched_events candidates height source issue',coverage)
    write(folder,'next24h.csv','target_bjt symbol kind pool model version id issued_bjt lead_s pool_address pool_id',timing)
    write(folder,'probabilities.csv','symbol kind pool model version id issued_bjt probabilities',hourly)
    write(folder,'models.csv','symbol kind pool model version id issued_bjt observed_bjt next_bjt remaining abstention',matrix)
    write(folder,'changes.csv','symbol kind seen_bjt detail',
          ([s,k,stamp(t),z] for s,k,t,z in db.execute('SELECT * FROM changes ORDER BY seen DESC LIMIT 2000')))
    write(folder,'events.csv','symbol kind tx actual_bjt seen_bjt confidence pools reason',
          ([s,k,tx,stamp(t),stamp(seen),conf,' '.join(z['pools']),z.get('reason','')]
           for s,k,tx,t,seen,conf,x in db.execute('SELECT * FROM events ORDER BY ts DESC LIMIT 5000') for z in [json.loads(x)]))
    for r in db.execute("""SELECT v.id,v.symbol,v.kind,v.pool,v.version,v.issued,r.model,r.status,r.score
      FROM versions v JOIN results r ON v.id=r.id WHERE r.model!='actual' ORDER BY v.id DESC"""):
        z=json.loads(r['score'] or '{}')
        scores.append([r['id'],r['symbol'],r['kind'],r['pool'],r['version'],stamp(r['issued']),r['model'],r['status'],
                       *[z.get(x,'') for x in ('calls','hits','actual','precision','recall','f1','brier','reason')]])
        counts[r['status']]+=1
    write(folder,'scores.csv','id symbol kind pool version issued_bjt model status calls hits actual precision recall f1 brier reason',scores)
    grouped=defaultdict(Counter)
    for r in scores:
        identity,s,k,p,version,issued,name,status,calls,hits,actual,_,_,_,bs,_=r
        a=grouped[s,k,p,version,name]
        a[status]+=1
        if status=='final':
            a.update(calls=calls or 0,hits=hits or 0,actual=actual or 0,brier=bs or 0)
    def ratio(a,b):return round(a/b,6) if b else ''
    table=[]
    for key,a in sorted(grouped.items()):
        h,c,n=a['hits'],a['calls'],a['actual']
        table.append([*key,a['final'],a['pending'],a['excluded'],a['incomplete'],h,c,n,
            ratio(h,c),ratio(h,n) if key[-1] not in ('M4','M5') else '',
            ratio(2*h,c+n) if key[-1] not in ('M4','M5') else '',
            ratio(a['brier'],a['final']) if key[-1] in ('M4','M5') else ''])
    write(folder,'model_summary.csv','symbol kind pool version model final pending excluded incomplete hits calls actual precision recall f1 mean_brier',table)
    stage='已结束' if closed else '预热' if now<start else '正式观察' if now<start+28*DAY else '收尾对账'
    lines=['# 全量回购预测 · '+stage,'',f'本机更新于 {stamp(now)}，均为北京时间。正式发报从 {stamp(start)} 到 {stamp(start+28*DAY)}。','',
      '| 已有读取断点 | 路径 | 暂有池级匹配的项目 | 当前有预测的项目 | 异常或待首扫 |',
      '|---:|---:|---:|---:|---:|',
      f'| {len(observed)} / {len(d)} | {sum(len(x["paths"]) for x in d.values())} | {len(verified)} | {len(signals)} | {len(stale)} |','',
      f'各自预热起点以来，已匹配 {sum(n_trades.values())} 条渠道记录，另有 {sum(n_unknown.values())} 条候选。直接买入与关联买入分列，不能按笔数推断协议总量。',
      '',f'已登记 {sum(r[7] for r in coverage)} 个渠道与池的组合，其中 {sum(r[8] for r in coverage)} 个配置了自动识别。JUP、PUMP、EKUBO、AJNA 仅收集候选。',
      '',f'当前有预报的项目为 {"、".join(sorted(signals)) or "暂无"}。计分记录中已结算 {counts["final"]} 条，待结算 {counts["pending"]} 条，排除 {counts["excluded"]} 条。预热预报不计分。',
      '', ('需检查 '+ '、'.join(sorted(stale))+'。' if stale else '各项目已有采集断点。'),'',
      '[项目表](projects.csv) · [渠道覆盖](coverage.csv) · [下个时点](next24h.csv) · [逐小时与整日概率](probabilities.csv) · [各模型状态](models.csv) · [最近成交与候选](events.csv) · [按模型汇总](model_summary.csv) · [评分](scores.csv) · [变动线索](changes.csv)','',
      '## 各项目最近一版最早的待验时点','',
      '| 项目 | 归因 | 池 | 模型 | 预报时间 |','|---|---|---|---|---|']
    shown=set()
    for when,s,k,p,m,*_ in timing:
        if (s,k) in shown:continue
        shown.add((s,k));lines.append(f'| {s} | {k} | {p} | {m} | {when} |')
    lines+=['','同池多模型并列验证。表中时间早晚只用于展示。没有报点可能是数据不足、机制不支持或等待新记录，不等于未来没有回购。']
    daily=defaultdict(Counter)
    for day,version,s,k,p,issued,obs,models in db.execute('SELECT day,version,symbol,kind,pool,issued,observed,models FROM versions WHERE day>=0'):
        a=daily[day,s,k]
        if version=='daily':
            a['pools']+=1;a['issued']=issued;a['seen']=obs
            preds=json.loads(models)
            if any(m['reason'] is None for m in preds.values()):a['forecasting']+=1
        else:a[version]+=1
    write(folder,'daily.csv','day symbol kind issued_bjt observed_bjt pools forecasting_pools revisions catchup change',
        ([day+1,s,k,stamp(a['issued']),stamp(a['seen']),a['pools'],a['forecasting'],a['trade'],a['catchup'],a['change']]
          for (day,s,k),a in sorted(daily.items())))
    lines.extend(['','[每日发报与补采](daily.csv) · [分模型比较](model_summary.csv)'])
    atomic(folder/'进度.md','\n'.join(lines)+'\n')
    if closed:atomic(folder/'28天汇总.md','\n'.join(lines)+'\n')
