"""Two HORIZON lanes. Never credit the vault's swap or count a two-lane hash twice."""
from pathlib import Path
from decimal import Decimal as D,localcontext
from functools import lru_cache
import json,hashlib
if __package__:from .buyback_v031 import records
else:from buyback_v031 import records
RUN='research/buyback_paths/runs/20261222T130111Z-51/'
BUY='0x14bfbd0a401aa589258bae4f999f7fcb64e3e98d'
TOKEN='0x1d3d7eef805eb51b6b6cbe146e3c1f3de6f590c3'
FUND='0xd22c099cc485099dae0d3985a85bd29e942c533f'
V1='0x4166cc0a989147d84d7f5af846fc6834e206c4c8'
V2='0x4abb5d37ed80b22532a931b9ac14618716449f09'
ZERO='0x'+'0'*40
LANES={'2':('processX28()','X28','0x5c47902c8c80779cb99235e42c354e53f38c3b0d','0x9dc41356d7076b554606bf47d42897bb57cf05bd'),
       '3':('processUsdx()','USDX','0xddf73eacb2218377fc38679ad14dfce51b651dd1','0xdbbdd48cc6769a69ece39e9f588d51c88bac7827')}
E='https://etherscan.io/'
STAMP='77c17564e95177300e6ccdf1aca5bd21fb314bf80fd742599ddb308878f393de'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(b):
    if not b:raise ValueError('invalid HORIZON lane, disbursement, pool proof or price')
def leg(z):
    check(z['rule']=='horizon51.2' and z['kind']=='direct' and z['chain']=='1' and z['output']=='HORIZON' and not z['flag'])
    check(z['implementation'] in (V1,V2) and z['buyer']==z['payer']==z['recipient']==BUY and z['treasury']==FUND and z['output_token']==TOKEN)
    check((z['action'],z['input'],z['input_token'],z['pool'])==LANES.get(z['lane']) and not z['pool_id'])
    check(z['pool_url']==E+'address/'+z['pool'] and z['url']==E+'tx/'+z['tx']+'#eventlog')
    check(z['protocol']=='Uniswap V3' and z['decimals_in']==z['decimals_out']=='18' and z['fee_ppm']=='10000')
    check(z['pool_call'].startswith(z['router_call']+'.') and z['router_call'].startswith(z['entry_call']+'.'))
    def i(k):return int(z[k])
    bal=i('available_raw');elapsed=i('timestamp')-i('previous')
    check(elapsed>=i('interval') and i('previous')+i('interval')==i('first_second'))
    gross=min(bal,bal*min(elapsed,86400)*i('daily_bps')//864000000,i('cap_raw'))
    reward=gross*i('rate')//10000;net=gross-reward;lp=net*i('lp_bps')//10000
    check(gross==i('gross_raw') and lp==i('lp_plan_raw') and net-lp==i('paid_raw')>0)
    check(z['lp_status'] in ('LaneLiquidityAdded','LaneLiquiditySkipped') and i('lp_raw')==(lp if z['lp_status']=='LaneLiquidityAdded' else 0))
    check((i('log')<i('lp_log'))==(z['implementation']==V1))
    check(i('reward_raw')==reward*(net-lp+i('lp_raw'))//net and i('spent_raw')==i('reward_raw')+i('paid_raw')+i('lp_raw'))
    qty=i('amount_raw');check(qty==i('held_after')-i('held_before') and qty>=i('minimum') and qty>0)
    check(i('burn_rate')==(2000 if i('block')<26578668 else 10000) and i('burn_raw')==qty*i('burn_rate')//10000)
    check(i('burn_raw')+i('treasury_raw')==qty and bool(z['treasury_log'])==(i('treasury_raw')>0))
    check(i('received_log')<i('payment_log')<i('log')<i('burn_log')<i('event_log'))
    if z['treasury_log']:check(i('burn_log')<i('treasury_log')<i('event_log'))
    with localcontext()as c:
        c.prec=85
        a,b=i('sqrt0'),i('sqrt1')
        check(b>a>0 and i('liquidity')>0 and D(z['paid'])*10**18==i('paid_raw') and D(z['amount'])*10**18==qty)
        check(D(z['before'])==D(a)**2/(1<<192) and D(z['after'])==D(b)**2/(1<<192) and D(z['move_pct'])==(D(b)**2/D(a)**2-1)*100)
    return dict(pool=z['pool'],poolId='',poolUrl=z['pool_url'],pos=i('log'),input=z['input'],output='HORIZON',paid=z['paid'],amount=z['amount'],before=z['before'],after=z['after'],move=float(z['move_pct']))
@lru_cache(maxsize=1)
def verified():
    f=Path(__file__).resolve().parents[1]/RUN/'paths/horizon/direct'
    return {(r['tx'],r['log']):r for r in records(f,'swaps')}
def check_leg(e,l,s):
    z=verified().get((e.get('id'),str(l.get('pos'))))
    check(z and s=='HORIZON' and e['kind']=='direct' and e['block']==int(z['block']) and e['time']==z['utc'] and e['url']==z['url'] and l==leg(z))
def detail(z,ev):
    check(ev['sender']==z['origin'] and ev['entry']==z['entry'] and ev['buyer']==ev['payer']==ev['receiver']==BUY)
    def test(k,a,b,key,s='HORIZON'):
        with localcontext()as c:
            c.prec=85
            check([int(z[k+'_log']),a,b,format(D(z[key+'_raw'])/10**18,'f'),s]in ev['transfers'])
    test('payment',BUY,z['pool'],'paid',z['input'])
    test('received',z['pool'],BUY,'amount')
    test('burn',BUY,ZERO,'burn')
    if z['treasury_log']:test('treasury',BUY,FUND,'treasury')
    if z['reward_log']:test('reward',BUY,z['caller'],'reward',z['input'])
def info():
    a='../'+RUN;f=a+'paths/horizon/direct/'
    actors=[('回购合约',BUY),('HORIZON',TOKEN),('国库',FUND),('当前实现',V2),('早期实现',V1)]
    return dict(symbol='HORIZON',name='Horizon',chain='Ethereum',kind='direct',receiptFiles=True,
        guide=f+'图解.md',chart=f+'scatter.html',source=a+'证据.md',pack=a+'复算.md',
        scope='2026-11-07 部署至 12-22 12:45:11 UTC。两个末端入口，719 笔交易中 2 笔同时走两个池。另排除 717 条加池换币。未启用监控。',
        rule='任何人可在各自冷却 5 分钟后调用。按余额、间隔和上限算预算，扣调用奖励后，一半计划用于加池，另一半直接买回。没有固定成交时刻。',
        path='X28 和 USDx 各有一个 Uniswap v3 的 1% 池。11 月 12 日升级后先加池，再买回。散点只画回购合约直接收币的那一腿。',
        destination='买回后原先销毁 20%，其余进国库。12 月 7 日 13:34 UTC 起买到的全部销毁。同期还有铸币和其他销毁。',
        researchPaths={'direct':['回购合约',None,'回购合约','销毁或分给国库']},
        actors=[dict(label=n,address=v,url=E+'address/'+v+'#code')for n,v in actors])
def join(root,by):
    check(not by.get('HORIZON',{}).get('events'))
    f=root/RUN/'paths/horizon/direct';path=f/'checkpoint.json'
    check(sha(path)==STAMP);cp=json.loads(path.read_text())
    check(cp['chain']==1 and cp['end']==26686023 and cp['start']==26363872 and cp['pools']==2 and cp['kind']=='direct')
    for name,key in cp['sha'].items():check(sha(f/name)==key)
    data=f.parent/'verified-flows.json';check(sha(data)==cp['verifiedFlows']);flows=json.loads(data.read_text())
    grouped={}
    for z in records(f,'swaps'):grouped.setdefault(z['tx'],[]).append(z)
    events=[]
    for t in records(f,'transactions'):
        h=t['tx'];v=grouped.pop(h);ev=flows.pop(h)
        check(len(v)==int(t['legs'])==len({z['pool']for z in v}) and t['logs'].split()==[z['log']for z in v] and t['orders'].split()==[z['event_log']for z in v])
        notes=[]
        for z in v:
            check(all(z[k]==t[k]for k in ['kind','hash','block','utc','url','entry','origin','payer','recipient']))
            detail(z,ev)
            txt=z['input']+' 事件 #'+z['event_log']+'，付款 #'+z['payment_log']+'，到账 #'+z['received_log']+'，销毁 #'+z['burn_log']
            if z['treasury_log']:txt+='，入国库 #'+z['treasury_log']
            if z['aux_logs']:txt+='。排除加池换币 #'+z['aux_logs']
            elif z['lp_status']=='LaneLiquiditySkipped':txt+='。本次加池跳过'
            notes.append(txt+'。')
        events.append(dict(id=h,time=t['utc'],block=int(t['block']),kind='direct',label=' + '.join(z['input']for z in v)+' 买回',url=t['url'],note=' '.join(notes),legs=[leg(z)for z in v],verifiedFlow=ev))
    check(not grouped and not flows and len(events)==cp['trades']==719 and sum(len(e['legs'])for e in events)==cp['legs']==cp['points']==721)
    by['HORIZON']=dict(**info(),events=events,changes=[dict(**m,kind='direct')for m in records(f,'changes')])
