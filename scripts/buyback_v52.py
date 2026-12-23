"""Verified STAX V2 terminal purchase. An optional input swap is never another STAX fill."""
from decimal import Decimal as D,localcontext
from functools import lru_cache
from pathlib import Path
import json,hashlib
if __package__:from .buyback_v031 import records
else:from buyback_v031 import records
RUN='research/buyback_paths/runs/20261222T134400Z-52/'
POOL='0x190bd81780e46124245d39774776be939bb8595b'
TARGET='0x4bd0f1886010253a18bbb401a788d8972c155b9d'
ASSET='0xe9a53c43a0b58706e67341c4055de861e29ee943'
BUY='0x1698a3e248ff7f0f1f91fe82eedaa3f1212d1f7f'
VAULT='0x5d27813c32dd705404d1a78c9444dab523331717'
ADMIN='0xeb430c15ff72fec66f382e6905e2dcb88a805c51'
AUX='0x57a9a1b4984f8f3eda9e04195b2a3ba1293d0e6c'
ROUTER='0x7a250d5630b4cf539739df2c5dacb4c659f2488d'
ZERO='0x'+'0'*40
E='https://etherscan.io/'
STAMP='386243a06dc44d9796623e6774f68c4c0e959c6686a5cf25e769d14b911c8a53'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(b):
    if not b:raise ValueError('STAX direct purchase, optional swap, balances, caller or price not verified')
def leg(z):
    def i(k):return int(z[k])
    check(z['kind']=='direct' and z['rule']=='stax52.1' and z['chain']=='1' and not z['flag'])
    check(z['pool']==POOL and not z['pool_id'] and z['pool_url']==E+'address/'+POOL and z['url']==E+'tx/'+z['tx']+'#eventlog')
    check(z['buyer']==z['payer']==z['recipient']==BUY and z['whitelisted']=='True' and z['owner']==ADMIN)
    check(z['input']=='ELMNT' and z['input_token']==ASSET and z['output']=='STAX' and z['output_token']==TARGET)
    check(z['fee_ppm']=='3000' and z['protocol']=='Uniswap V2' and z['decimals_in']==z['decimals_out']=='18')
    check(z['router']==ROUTER and z['action']=='buyAndBurn(uint256,uint256,uint256)' and z['pool_call'].startswith(z['router_call']+'.'))
    check(i('timestamp')>=i('first_second')==i('previous')+i('interval') and i('timestamp')<=i('deadline'))
    check(i('first_second')+i('lag')==i('timestamp') and i('block')==i('anchor')+1)
    check(i('additional')in (0,1) and i('rate')==(i('standard')*150//100 if i('additional')else i('standard')))
    initial=i('opening_e')
    if i('additional'):
        check(i('intermediate_log')<i('reward_log') and i('opening_x')>=i('min_x') and initial<i('cap'))
        check(min(i('cap_x'),i('opening_x'))==i('intermediate_paid')>0 and i('intermediate_raw')>0)
        initial+=i('intermediate_raw')
    else:
        check(not z['intermediate_log'] and not z['intermediate_paid'] and not z['intermediate_raw'])
        check(initial>=i('cap') or i('opening_x')<i('min_x'))
    check(i('gross_raw')==min(initial,i('cap')) and i('reward_raw')==i('gross_raw')*i('rate')//10000)
    paid=i('paid_raw');qty=i('amount_raw')
    check(paid>0 and paid+i('reward_raw')==i('gross_raw') and qty>=i('minimum')>0)
    check(i('burn_raw')==i('inventory_raw')+qty and i('inventory_raw')==0)
    check(i('reward_log')<i('payment_log')<i('received_log')<i('sync_log')<i('log')<i('burn_log')<i('event_log'))
    a,b,c,d=[i(k)for k in ('pre0','pre1','post0','post1')]
    check(min(a,b,c,d)>0 and c==a-qty and d==b+paid and qty==paid*997*a//(1000*b+paid*997))
    with localcontext()as ctx:
        ctx.prec=85
        check(D(z['paid'])*10**18==paid and D(z['amount'])*10**18==qty)
        x=D(b)/a;y=D(d)/c
        check(x==D(z['before']) and y==D(z['after']) and (y/x-1)*100==D(z['move_pct']))
    return dict(pool=POOL,poolId='',poolUrl=z['pool_url'],pos=i('log'),input='ELMNT',output='STAX',paid=z['paid'],amount=z['amount'],before=z['before'],after=z['after'],move=float(z['move_pct']))
@lru_cache(maxsize=1)
def verified():
    f=Path(__file__).resolve().parents[1]/RUN/'paths/stax/direct'
    return {(r['tx'],r['log']):r for r in records(f,'swaps')}
def check_leg(e,l,s):
    z=verified().get((e.get('id'),str(l.get('pos'))))
    check(z and s=='STAX' and e['kind']=='direct' and e['block']==int(z['block']) and e['time']==z['utc'] and e['url']==z['url'] and l==leg(z))
def detail(z,ev):
    check(ev['sender']==z['origin'] and ev['entry']==z['entry'] and ev['buyer']==ev['payer']==ev['receiver']==BUY)
    def verify(k,a,b,qty,asset):
        with localcontext()as ctx:
            ctx.prec=85
            check([int(z[k+'_log']),a,b,format(D(z[qty+'_raw'])/10**18,'f'),asset]in ev['transfers'])
    verify('payment',BUY,POOL,'paid','ELMNT')
    verify('received',POOL,BUY,'amount','STAX')
    verify('reward',BUY,z['caller'],'reward','ELMNT')
    verify('burn',BUY,ZERO,'burn','STAX')
    if z['intermediate_log']:
        check(any(v[1:3]==[AUX,BUY] and v[4]=='ELMNT' and v[0]<int(z['intermediate_log']) for v in ev['transfers']))
def info():
    a='../'+RUN;f=a+'paths/stax/direct/'
    actors=[('回购合约',BUY),('STAX 代币',TARGET),('支付币',ASSET),('分配金库',VAULT),('设置权限',ADMIN)]
    return dict(symbol='STAX',name='Stax · Element 280',chain='Ethereum',kind='direct',receiptFiles=True,
        guide=f+'图解.md',chart=f+'scatter.html',source=a+'research52.md',pack=a+'复算.md',
        scope='历史样本。2026-05-01 至 12-22 13:29:59 UTC。窗口内 42 笔，最近一次 11 月 25 日。更早未覆盖，未启用监控。',
        rule='白名单调用，实测冷却 22 小时。有 ELMNT 就可用于买回。余额不足上限时先检查 X28。12 月 2 日管理员把 X28 单笔兑换上限设为零。',
        path='经 Uniswap v2 的 ELMNT / STAX 池买入。9 笔含 X28 换 ELMNT，作为前置兑换单列。扣除调用奖励后支付。',
        destination='买方销毁收到的 STAX。42 笔实际买入量与销毁量逐笔吻合。12 月有金库转入 X28，未发现对应买回。',
        researchPaths={'direct':['回购合约',None,'回购合约','销毁']},
        actors=[dict(label=n,address=v,url=E+'address/'+v+'#code')for n,v in actors])
def join(root,by):
    check(not by.get('STAX',{}).get('events'))
    f=root/RUN/'paths/stax/direct';path=f/'checkpoint.json'
    check(sha(path)==STAMP);cp=json.loads(path.read_text())
    check(cp['chain']==1 and cp['end']==26686247 and cp['start']==24996368 and cp['pools']==1 and cp['kind']=='direct')
    for name,digest in cp['sha'].items():check(sha(f/name)==digest)
    data=f.parent/'verified-flows.json';check(sha(data)==cp['verifiedFlows']);flows=json.loads(data.read_text())
    txs={t['tx']:t for t in records(f,'transactions')};events=[]
    for z in records(f,'swaps'):
        h=z['tx'];t=txs.pop(h);ev=flows.pop(h)
        check(t['logs']==z['log']and t['legs']=='1' and all(z[k]==t[k]for k in ['kind','hash','block','url','utc','entry','payer','recipient','paid_raw','amount_raw','burn_log','event_log']))
        detail(z,ev)
        text='事件 #'+z['event_log']+'，付款 #'+z['payment_log']+'，到账 #'+z['received_log']+'，销毁 #'+z['burn_log']+'。'
        if z['intermediate_log']:text+='前置换币 #'+z['intermediate_log']+' 单列，不累加。'
        events.append(dict(id=h,time=z['utc'],block=int(z['block']),kind='direct',label='先换 ELMNT' if z['intermediate_log']else '直接支付 ELMNT',url=z['url'],note=text,legs=[leg(z)],verifiedFlow=ev))
    check(not txs and not flows and len(events)==cp['trades']==cp['legs']==cp['points']==42)
    by['STAX']=dict(**info(),events=events,changes=[dict(**m,kind='direct')for m in records(f,'changes')])
