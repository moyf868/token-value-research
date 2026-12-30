"""Offline v1 replay. Run as python3 -B -m scripts.buyback_universe.backtest.

Only the archived inputs are read. Outputs never enter the live schedule.
The scope review and custody checks are specific to the v1 snapshot.
"""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from scripts.buyback_forward.scoring import score
from .models import DAY, brier, predict
from .policy import mechanism

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'outputs/buyback-research-dataset-v1'
PRE = ROOT / 'outputs/buyback-predictability-v1'
OUT = ROOT / 'outputs/buyback-universe/history'
T = int(datetime(2026, 12, 7, tzinfo=timezone.utc).timestamp())
S, E = T - 14*DAY, T + 14*DAY
LABEL = 'offline-v1'
MODELS = ('M0', 'M1', 'M2', 'M3')
# Positive allow-list after reviewing v1 scope_note. The target is the specific
# admitted path, not all possible purchases of the same token. A quiet day is
# usable only when this path was checked throughout that day.
WINDOW_OK = set('SKY OLY AVNT AETH BSX SREY0X HYDRA HEDGE FWA TORUS MNDE HORIZON '
                'PSTR ARROWFARM SHOGUN SUSHI X28 MOR'.split())
PARTIAL = {
    'UNI': '替代月表未声明完整覆盖区间',
    'EKUBO': '未分配的混合成交',
    'GNO': '52 笔订单含其他买卖',
    'OGN': '部分委托可核至池',
    'ETHFI': '部分结算可核至池',
    'INV': '混合来源及多次竞拍未计',
    'OHM': '部分拍卖未归因',
}
SYMBOL_EXCLUSIONS = {'PUMP', 'JUP', 'RAY'}


def workday(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def write(name, data):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]))
        writer.writeheader()
        for row in data:
            writer.writerow({k:round(x, 8) if isinstance(x, float) else x for k,x in row.items()})


def ratio(x, n):
    return x/n if n else None


def capture_changes(symbol, raw):
    patterns = dict(SKY=r'最短 (\d+) 秒', OLY=r'^(\d+) 小时', HEDGE=r'最短间隔设为 (\d+) 秒')
    if not raw or symbol not in patterns:
        return []
    changes = []
    for change in json.loads(raw):
        found = re.search(patterns[symbol], change['label'])
        if found:
            t = int(datetime.fromisoformat(change['time'].replace('Z', '+00:00')).timestamp())
            changes.append((t, int(found[1])*(3600 if symbol=='OLY' else 1), change.get('url')))
    return sorted(changes)


def read_data():
    for line in (SRC / 'SHA256SUMS').read_text().splitlines():
        expected, path = line.split('  ')
        if path.startswith('csv/'):
            assert hashlib.sha256((SRC / path).read_bytes()).hexdigest() == expected, path
    routes = {(r['symbol'],r['kind']):r for r in rows(PRE/'paths.csv')}
    prior = {r['symbol']:r for r in rows(PRE/'projects.csv')}
    changes = {r['symbol']:capture_changes(r['symbol'],r['changes_json'])
               for r in rows(SRC/'csv/buyback_mechanisms.csv')}
    byid, path_ids, at_pool = {}, defaultdict(set), defaultdict(set)
    for r in rows(SRC/'csv/buyback_events.csv'):
        t = int(r['unix_s'])
        if S <= t < E:
            key = (r['symbol'],r['buyback_type'])
            byid[r['event_id']] = (key,t)
            if t<T:
                path_ids[key].add(r['event_id'])
    for r in rows(SRC/'csv/buyback_swaps.csv'):
        h=r['event_id']
        if h in byid:
            at_pool[byid[h][0],r['pool_key']].add(h)
    # Re-derive pool selection with pre-test rows and compare to the frozen
    # v1 choices. Never borrow scores, venue rankings or post-test pool IDs.
    assert len(prior)==78 and len(routes)==81
    for key,row in routes.items():
        cnt={p:len(path_ids[key] & ids) for (k,p),ids in at_pool.items() if k==key}
        cnt={p:n for p,n in cnt.items() if n}
        chosen=min(cnt, key=lambda p:(-cnt[p],p)) if cnt else ''
        assert chosen == row['prior_pool'] and int(row['train_events']) == len(path_ids[key])
        assert cnt.get(chosen,0) == int(row['train_pool_events'])
    for s,existing in sorted(prior.items()):
        key=min((k for k in routes if k[0]==s),key=lambda k:(not path_ids[k],k[1]!='direct'))
        b=key[1]; p=routes[key]['prior_pool']
        assert p==existing['prior_pool'] and b==existing['kind']
        times=sorted({byid[h][1] for h in at_pool[key,p]})
        pre=[t for t in times if t<T]
        active=len({t//DAY for t in pre})
        ready = len(pre)>=10 and active>=5 and s not in SYMBOL_EXCLUSIONS
        assert ready == (existing['eligible']=='1')
        if ready:
            assert s in WINDOW_OK or s in PARTIAL, s
        yield dict(experiment=LABEL,symbol=s,chain=existing['chain'],kind=b,prior_pool=p,
                   mechanism=mechanism(s,b),train_ticks=len(pre),train_days=active,
                   eligible=int(ready),scope=existing['scope']), times, changes[s]


def replay(meta, times, changes):
    s=meta['symbol']
    common={k:meta[k] for k in ('experiment','symbol','kind','prior_pool','mechanism')}
    daily, hourly=[],[]
    for issue in range(T,E,DAY):
        hist = [t for t in times if t<issue]
        state = [z for z in changes if z[0] < issue]
        when, delay, proof=state[-1] if state else (None,None,None)
        # A partial attribution path has no trustworthy zeros. Do not use its
        # apparent gaps as observed negative examples for M5 or point scores.
        complete=s in WINDOW_OK
        forecasts=(predict(hist, issue, meta['mechanism'], cooldown=delay) if complete else
                   {model:dict(targets=[],reason=PARTIAL[s]) for model in MODELS+('M5',)})
        actual=[t for t in times if issue<=t<issue+DAY]
        start=dict(**common,day_utc=workday(issue),issued=issue,cutoff_s=max(hist,default=None),
                   verified_scope=int(complete),observed_ticks=len(actual))
        for model in MODELS:
            estimate=forecasts[model]
            skip=estimate['reason']
            targets=estimate['targets']
            assert all(issue<=t<issue+DAY for t in targets)
            result = score('daily',issue,issue+DAY,targets,actual,issue+DAY-1) if complete and not skip else {}
            daily.append(dict(**start,model=model,reason=skip,gap_s=estimate.get('gap_s'),
                              param_s=delay if model=='M3' else None,
                              param_asof=when if model=='M3' else None,
                              param_source=proof if model=='M3' else None,
                              calls=len(targets),hits=result.get('hits'),
                              false_alarms=result.get('false_alarms'),misses=result.get('misses'),
                              targets_s=json.dumps(targets,separators=(',',':'))))
        est=forecasts['M5']
        available=est.get('probs') if complete else None
        baseline=None
        if available is not None:
            prior_days=est['history_days']
            taken={(t-issue)//3600 for t in hist if t>=issue-prior_days*DAY}
            baseline=len(taken)/(prior_days*24)
        hourly.append(dict(**start,model='M5',reason=est['reason'] if complete else PARTIAL[s],
                           observed_s=json.dumps(actual,separators=(',',':')),
                           history_days=est.get('history_days') if complete else None,
                           probs=json.dumps(available) if available is not None else None,
                           brier=brier(available,issue,actual) if available is not None else None,
                           flat_probability=baseline,
                           flat_brier=brier([baseline]*24,issue,actual) if baseline is not None else None,
                           occupied_hours=json.dumps(sorted({(t-issue)//3600 for t in actual})) if complete else None))
    return daily,hourly


def summarize(meta,times,daily,hourly):
    s=meta['symbol']
    if s in SYMBOL_EXCLUSIONS:
        why='抽样限制'
    elif not meta['prior_pool']:
        why='前期无交易'
    elif not meta['eligible']:
        why='前期不足'
    elif s in PARTIAL:
        why='仅列观测，不计分'
    else:
        why='限定渠道回放'
    target_n=sum(t>=T for t in times) if meta['prior_pool'] else None
    result=dict(**meta,status=why,limitation=PARTIAL.get(s),observed_ticks=target_n)
    for model in MODELS:
        eligible=[r for r in daily if r['model']==model and r['hits'] is not None]
        n=sum(r['calls'] for r in eligible)
        a=sum(r['observed_ticks'] for r in eligible)
        h=sum(r['hits'] for r in eligible)
        metrics=dict(days=len(eligible),calls=n or None,hits=h if n else None,
                     precision=ratio(h,n),recall=ratio(h,a),f1=ratio(2*h,n+a),
                     recall_all_days=ratio(h,target_n) if n else None)
        result.update({model+'_'+k:v for k,v in metrics.items()})
    scored=[r for r in hourly if r['brier'] is not None]
    bs=ratio(sum(r['brier'] for r in scored),len(scored))
    baseline=ratio(sum(r['flat_brier'] for r in scored),len(scored))
    return dict(**result,M5_days=len(scored),M5_brier=bs,flat_brier=baseline)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    projects,daily,hourly=[],[],[]
    for meta,times,changes in read_data():
        d,h=replay(meta,times,changes) if meta['eligible'] else ([],[])
        projects.append(summarize(meta,times,d,h))
        daily.extend(d)
        hourly.extend(h)
    assert len(projects)==78 and len(hourly)==25*14 and len(daily)==len(hourly)*4
    write('projects.csv',projects)
    write('points.csv',daily)
    write('hourly.csv',hourly)
    status=Counter(r['status'] for r in projects)
    lines=['# 78 项目的离线预测对照','',
           '这份结果只描述 v1 历史回放，与本机运行的前瞻实验分别记账。仅使用 2026 年 11 月 23 日至 12 月 6 日的数据筛主池。12 月 7 日至 20 日每天 UTC 零点发报，预测随后 24 小时。','',
           ' · '.join(f'{k} {n} 项' for k,n in sorted(status.items())),'',
           '## 各模型有多少可评分的结果','',
           '| 模型 | 直接项目 | 关联项目 | 发报且可评分的项目日 |',
           '|---|---:|---:|---:|']
    names={'M0':'复制昨天','M1':'间隔中位数','M2':'近期加权或操作员时段','M3':'冷却参数','M5':'逐小时至少一次'}
    for model,name in names.items():
        used=[p for p in projects if p[model+'_days']]
        n=sum(p['kind']=='direct' for p in used)
        days=sum(p[model+'_days'] for p in used)
        lines.append(f'| {model} {name} | {n} | {len(used)-n} | {days} |')
    lines += ['', '## 部分主池对照','',
              '单元格为前后 60 秒内的命中数 / 报出数（有效发报天数）。M5 单列小时 Brier 分数，越低越好。未发报和覆盖不可靠时不计分。','',
              '| 项目 | 归因 | M0 | M1 | M2 | M3 | M5 | 常数概率基线 |',
              '|---|---|---:|---:|---:|---:|---:|---:|']
    for p in projects:
        if p['status']!='限定渠道回放':
            continue
        cells=[f"{p[k+'_hits']} / {p[k+'_calls']} ({p[k+'_days']})" if p[k+'_days'] else '—' for k in MODELS]
        for key in ['M5_brier','flat_brier']:
            cells.append(f"{p[key]:.4f}" if p[key] is not None else '—')
        lines.append('| '+' | '.join([p['symbol'],p['kind']]+cells)+' |')
    lines += ['','## 复核说明','',
        '- [项目表](projects.csv) 列出所有 78 项。仅当前期主池有至少 10 个不同时点且至少活跃 5 天才生成对照。原研究抽样的 RAY、JUP、PUMP 列入观察。3 个混合项目优先选择前期有记录的直接渠道。选择主池只按前期不同交易参与次数，按项目、归因复算并逐项核对旧版 paths.csv 的 prior_pool。没有用扩展监控的近期主池反推历史。',
        '- 以 v1 的 scope_note 审核覆盖，只评价指定渠道可归因的已知成交。EKUBO、GNO、OGN、ETHFI、INV、OHM 存在混合或无法归因的记录，UNI 替代月表没有注明完整覆盖区间。这七个项目只列观察，不预测、不计分。其余项目假设所声明的限定渠道在测试段内完整，未重新逐块验证，不能推断全协议停购或全网无成交。',
        '- [时点表](points.csv) 保存每天各模型报出点的 Unix 秒。同一项目、归因、池、日期的实际观测秒数列表保存在小时表 observed_s，可能只覆盖部分交易。相同时间同一池只算一次，日内一对一匹配。M2 对指定操作员取高频五分钟格中位时点，本表仍按一分钟容差计分。已知参数只取当时已记录变更的 SKY、OLY、HEDGE，并受机制分类约束，不以今天的参数替代。M4 无历史余额轨迹，不回填。',
        '- 各模型可能选择不同日期发报，不能按各自的命中率直接比较优劣。days 为可评分的发报天数，precision、recall、f1 只计这些天。recall_all_days 另以完整测试段的主池实际时点为分母，同时反映未发报的影响。空白为没有对应分母或未通过覆盖审核。',
        '- [小时表](hourly.csv) 每行的 probs 为未来 24 个小时各至少有一笔的概率，occupied_hours 用从 0 开始的小时序号记录实际出现的时段。常数概率对照取相同训练天数中有交易的小时占比。M5 从可见的第一笔向后推断观察窗口，至少三个完整日且两个活跃日才能发报。小时分数和点预测 F1 不可混比。',
        '- 使用了归档后统一的渠道分类。回放假设实际交易在链上时间已可观察，不包含采集延迟或事后确认所需时间。数据不足时不推断停购。正式效果以未来的本地实验为准。',
        '- 在项目根目录运行 `python3 -B -m scripts.buyback_universe.backtest`。只读取本地快照，不查询节点，不写入运行中的预测账本。']
    (OUT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(dict(status),len(projects),len(daily),len(hourly))


if __name__=='__main__':
    main()
