"""Run with local preview on port 8876. No explorer requests."""
from pathlib import Path
from datetime import date, timedelta, datetime, timezone
import json
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8876/web/'
catalog = json.loads((ROOT/'data/amm-buybacks/catalog.json').read_text())['projects']
approved=json.loads((ROOT/'data/confirmed-buybacks.json').read_text())['assets']
catalog=[x for x in catalog if x['symbol'] in approved]
assert len(catalog)==len(approved) and all(x['counts'].get('direct') for x in catalog)
errors, requests = [], []

def setup(browser, width, height):
    page=browser.new_page(viewport={'width':width,'height':height},has_touch=width<600)
    page.set_default_timeout(6000)
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('request',lambda r: requests.append(r.url))
    page.on('response',lambda r: errors.append((r.status,r.url)) if r.status>=400 else None)
    return page

def check(page, test, message=''):
    assert page.evaluate(test),message or test

def select(page,s):
    if page.evaluate('location.hash')!='#buybacks/'+s:
        page.locator('#chain-rows [data-symbol="'+s+'"]').click()
    page.wait_for_function('s=>location.hash==="#buybacks/"+s',arg=s)
    page.wait_for_function('s=>document.querySelector("#chain-title").textContent.startsWith(s+" ·")',arg=s)
    page.wait_for_selector('#chain-trades .amm-stats,#chain-trades .amm-empty')

def no_overflow(page):
    check(page,'document.documentElement.scrollWidth<=innerWidth+1',page.url)

def terminal_swaps(browser,width,symbol,expected,points,marker_count):
    """Check transaction and scatter counts independently, including shared hashes."""
    p=setup(browser,width,860)
    p.goto(BASE+'#buybacks/'+symbol)
    p.wait_for_selector('#chain-trades .amm-trade')
    p.locator('#chain-trades [data-span=all]').click()
    p.wait_for_selector('.amm-body:not([aria-busy]) .amm-trade')
    root=ROOT/'data/amm-buybacks'
    item=next(p for p in json.loads((root/'catalog.json').read_text())['projects'] if p['symbol']==symbol)
    rows=[r for m in item['months'] for r in json.loads((root/symbol/(m['key']+'.json')).read_text())]
    ids=[r[1] for r in reversed(rows)]
    assert len(ids)==len(set(ids))==expected and sum(len(r[-1])for r in rows)==points
    assert p.locator('.amm-trade').count()==5
    assert [a.get_attribute('href').split('/tx/')[1].split('#')[0]for a in p.locator('.amm-trade a').all()]==ids[:5]
    n=5
    while n<len(ids):
        p.locator('.amm-more').click()
        n=min(n+20,len(ids))
        assert p.locator('.amm-trade').count()==n
    assert not p.locator('.amm-more').count()
    p.locator('.amm-open').first.click()
    assert ids[0] in p.locator('.amm-expanded .amm-hash a').first.inner_text()
    no_overflow(p)
    assert p.locator('.amm-markers [data-change]').count()==marker_count
    p.locator('.amm-markers [data-change]').last.click()
    assert p.locator('.amm-selection a').first.get_attribute('href')==item['changes'][-1]['url']
    for ix,meta in enumerate(item['pools']):
        p.locator('.amm-pool').select_option(str(ix),force=True)
        assert p.locator('.amm-pool-row').count()==1
        assert p.locator('.amm-pool-row a').last.get_attribute('href')==meta['url']
        c=p.locator('.amm-plot canvas')
        c.evaluate("el=>el.scrollIntoView({block:'center'})")
        pos=c.evaluate("""el=>{const d=el.getContext('2d').getImageData(0,0,el.width,el.height).data;
            for(let i=0;i<d.length;i+=4)if(d[i+1]>200&&d[i+1]-d[i]>55&&d[i+3]>95)
                return {x:i/4%el.width,y:Math.floor(i/4/el.width)}}""")
        assert pos
        c.click(position=pos)
        p.wait_for_selector('#channel-flow .tx-focus')
        h=p.locator('.amm-selection .amm-hash a').first.get_attribute('href').split('/tx/')[1].split('#')[0]
        assert any(r[1]==h and any(q[0]==ix for q in r[-1]) for r in rows)
        p.get_by_role('button',name='回到散点').click()
        no_overflow(p)
    p.locator('.amm-pool').select_option('-1',force=True)
    out=(ROOT/'web'/item['guide']).resolve().parents[3]/'acceptance'/symbol.lower()
    shot=out/(symbol+'-direct-'+str(width)+'.jpg')
    if out.is_dir() and not shot.exists():
        p.locator('#chain-detail').screenshot(path=str(shot),quality=80)
    for m in item['months']:
        first=datetime.fromtimestamp(m['first'],tz=timezone.utc).date().isoformat()
        last=datetime.fromtimestamp(m['last'],tz=timezone.utc).date().isoformat()
        total=m['n']
        p.locator('.amm-range input').first.fill(first)
        p.locator('.amm-range input').last.fill(last)
        p.locator('.amm-range button').click()
        p.wait_for_selector('.amm-body:not([aria-busy]) .amm-trade')
        assert int(p.locator('.amm-stats dd').first.inner_text().split(' / ')[0].replace(',',''))==total
    p.close()
    print(symbol,width,len(item['pools']),expected,points,'markers, paging, links, months, width OK')

def run():
  with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=setup(browser,1340,960)
    p.goto(BASE)
    p.wait_for_selector('#comparison-body [data-token=HYPE]')
    core=set('HYPE PUMP UNI JUP RAY CAKE BNB AAVE ASTER'.split())
    assert set(p.locator('#comparison-body > tr[data-symbol]').evaluate_all('a=>a.map(r=>r.dataset.symbol)'))==core
    assert p.locator('#token-selector option').count()==10
    assert p.locator('[data-sort=marketCap]').locator('..').get_attribute('aria-sort')=='descending'
    assert not [u for u in requests if 'amm-buybacks/' in u]
    p.screenshot(path='/private/tmp/fund-view.png')
    for sym in core:
        p.select_option('#token-selector',sym)
        p.wait_for_selector('#panel-flow')
        assert sym in p.locator('#detail h2').first.inner_text()
    p.select_option('#token-selector','HYPE')
    p.click('#chain-tab')
    p.wait_for_selector('#chain-rows [data-symbol=SKY]')
    assert not p.locator('#perps').count() and '永续' not in p.locator('#chain-panel').inner_text()
    assert p.locator('#chain-table th').count()==7
    assert p.locator('#chain-rows tr').evaluate_all('rs=>rs.every(r=>[...r.cells].reduce((n,c)=>n+c.colSpan,0)===7)')
    assert not any('confirmed-buybacks.json' in url for url in requests)
    assert '—' not in p.locator('#chain-rows').inner_text()
    p.click('#channel-help summary')
    assert p.locator('#channel-help dl').is_visible()
    p.click('#channel-help summary')
    names=lambda:set(p.locator('#chain-rows a').evaluate_all('a=>a.map(r=>r.dataset.symbol)'))
    assert set(approved)|{'HYPE','UNI','RAY','JUP','AAVE','PUMP'}<=names()
    p.click('[data-group="book"]')
    assert names()=={'HYPE'}
    p.click('#chain-rows a')
    p.wait_for_selector('.book-table tbody tr')
    assert p.locator('.book-table tbody tr').count()==5
    p.click('#chain-trades button')
    assert p.locator('.book-table tbody tr').count()==25
    p.click('[data-group="linked"]')
    assert {'UNI','JUP','AAVE','PUMP'}<=names()
    select(p,'UNI')
    p.wait_for_selector('.amm-trade')
    assert '133 / 167' in p.locator('#chain-summary').inner_text()
    p.click('[data-group="other"]')
    assert 'RAY' not in names() and names()
    p.click('[data-group="steady"]')
    assert set(approved)|{'RAY'}<=names()
    select(p,'RAY')
    p.wait_for_selector('.amm-trade')
    assert '149 / 168' in p.locator('#chain-summary').inner_text()
    for cls in ['.amm-method','.amm-sample']:
        assert not p.locator(cls).evaluate('e=>e.open')
        p.locator(cls+' > summary').click()
        assert p.locator(cls).evaluate('e=>e.open')
        p.locator(cls+' > summary').click()
    assert not p.locator('.amm-overview').is_visible()
    p.click('#chain-close')
    p.click('[data-group="all"]')
    p.evaluate('window.scrollTo(0,0)')
    p.screenshot(path='/private/tmp/chain-view.png')
    p.select_option('#chain-sort','days')
    select(p,'SKY')
    p.wait_for_selector('.amm-trade')
    assert len([u for u in requests if '/amm-buybacks/SKY/' in u])==2
    assert p.locator('.amm-trade').count()==5
    p.locator('.amm-more').click()
    assert p.locator('.amm-trade').count()==25
    p.locator('.amm-more').click()
    assert p.locator('.amm-trade').count()==45
    p.locator('.amm-open').first.click()
    assert len(p.locator('.amm-expanded .amm-hash a').first.inner_text().split()[0])==66
    c=p.locator('.amm-plot canvas')
    c.evaluate("el=>el.scrollIntoView({block:'center'})")
    c.press('Enter')
    p.wait_for_selector('.amm-selection .amm-proof')
    # Hit a real green dot on the canvas with a pointer.
    px=c.evaluate("""el=>{const a=el.getContext('2d'),d=a.getImageData(0,0,el.width,el.height).data;
      for(let i=0;i<d.length;i+=4) if(d[i+1]>200&&d[i+1]-d[i]>50&&d[i+3]>100)
       return {x:i/4%el.width,y:Math.floor(i/4/el.width)}}""")
    assert px
    c.click(position=px)
    p.wait_for_selector('#channel-flow .tx-focus')
    p.get_by_role('button',name='回到散点').click()
    p.screenshot(path='/private/tmp/amm-desktop.jpg')
    old=p.locator('.amm-range input').first.input_value()
    box=c.bounding_box()
    x,y=box['x']+100,box['y']+90
    p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+box['width']*.82,y,steps=8);p.mouse.up()
    p.wait_for_function("old=>document.querySelector('.amm-range input').value<old",arg=old)
    p.wait_for_selector('.amm-body:not([aria-busy]) .amm-trade')
    assert any('/SKY/2026-10' in u for u in requests)
    p.click('[data-span=all]')
    p.wait_for_function("()=>document.querySelector('.amm-stats dd')?.textContent.replaceAll(',','').includes('21341')")
    assert p.locator('[data-change]').count()>=6
    p.locator('[data-change]').first.click()
    assert p.locator('.amm-selection a').count()
    p.locator('.amm-range input').first.fill('2026-12-14')
    p.locator('.amm-range input').last.fill('2026-12-20')
    p.click('.amm-range button')
    p.wait_for_function("()=>document.querySelector('.amm-stats dd')?.textContent==='284 / 284'")
    assert '937,200' in p.locator('.amm-stats').inner_text()
    p.click('#fund-tab')
    assert p.locator('#token-selector').input_value()=='HYPE'
    p.click('[data-days="7"]')
    cutoff=json.loads((ROOT/'data/dashboard-lite.json').read_text())['completed_day_cutoff_utc']
    start=(date.fromisoformat(cutoff)-timedelta(days=6)).isoformat()
    p.wait_for_function("""([a,b])=>document.querySelector('[data-days="7"]').getAttribute('aria-pressed')==='true'
        && document.querySelector('#range-start').value===a && document.querySelector('#range-end').value===b
        && document.querySelector('#chain-trades .amm-range input').value==='2026-12-14'""",arg=[start,cutoff])
    p.click('#close-detail')
    assert not p.locator('#detail').is_visible()
    p.click('[data-days="30"]')
    p.wait_for_selector('[data-days="30"][aria-pressed="true"]')
    p.click('#chain-tab')
    p.wait_for_selector('#chain-detail')
    assert p.locator('#chain-sort').input_value()=='days'
    assert p.locator('.amm-range input').first.input_value()=='2026-12-14'
    for proj in catalog:
        s=proj['symbol']
        select(p,s)
        assert s in p.locator('#chain-title').inner_text()
        no_overflow(p)
        if s in ('COW','LINK'):
            wallet=p.locator('#panel-buybacks .wallet-summary')
            wallet.locator('a').first.wait_for()
            assert '钱包明细暂不可用' not in wallet.inner_text()
            if p.locator('#range-end').input_value()=='2026-12-19':
                assert ('89 笔买入' if s=='COW' else '108 笔买入') in wallet.inner_text()
                wallet.locator('summary').first.click()
                wallet.locator('[data-execution-day] summary').first.click()
                tx=wallet.locator('[data-execution-day] a').first
                assert tx.get_attribute('href').startswith('https://etherscan.io/tx/0x')
                no_overflow(p)
        if s in ('FOR','KNC','ORCA'):
            assert '本期回购率为何留空' in p.locator('.amm-empty').inner_text()
        if not proj['months']:
            assert not p.locator('.amm-stats, .amm-plot, .amm-trade').count(),s
            continue
        p.click('[data-span=all]')
        p.wait_for_selector('.amm-body:not([aria-busy]) .amm-trade')
        all_pools=set()
        for kind,count in proj['counts'].items():
            if proj.get('byKind'):
                p.click('[data-kind="'+kind+'"]')
                p.wait_for_selector('.amm-body:not([aria-busy]) .amm-trade')
                indices=proj['byKind'][kind]['pools']
            else:
                indices=list(range(len(proj['pools'])))
            all_pools.update(indices)
            assert int(p.locator('.amm-stats dd').first.inner_text().split(' / ')[0].replace(',',''))==count,(s,kind)
            assert p.locator('.amm-pool-row').count()==len(indices),(s,kind)
            assert p.locator('.amm-pool option').count()==len(indices)+1
            p.locator('.amm-open').first.click()
            assert p.locator('.amm-expanded .amm-proof-leg a').count(),s
            if len(indices)>1:
                p.select_option('.amm-pool',str(indices[0]))
                assert p.locator('.amm-pool-row').count()==1
            print(s,kind,count,'OK')
        assert all_pools==set(range(len(proj['pools'])))
    p.click('#fund-tab')
    p.select_option('#token-selector','BNB')
    assert p.locator('.detail-tabs button').all_text_contents()[:2]==['收入流向','回购计划与执行']
    p.click('#tab-flow')
    p.press('#tab-flow','ArrowRight')
    assert p.locator('#panel-buybacks').is_visible()
    for tab in ['supply','sources','flow']:
        p.click('#tab-'+tab)
        assert p.locator('#panel-'+tab).is_visible()
    p.click('#close-detail')
    p.click('[data-sort=ticker]')
    p.click('#reset-sort')
    p.click('#metric-help')
    p.click('#source-close')
    p.close()
    m=setup(browser,375,820)
    m.goto(BASE+'#buybacks/SKY')
    m.wait_for_selector('.amm-trade')
    no_overflow(m)
    m.locator('.amm-plot canvas').evaluate("el=>el.scrollIntoView({block:'center'})")
    m.screenshot(path='/private/tmp/amm-mobile.jpg')
    m.locator('.amm-more').tap()
    assert m.locator('.amm-trade').count()==25
    m.locator('.amm-open').first.tap()
    no_overflow(m)
    m.set_viewport_size({'width':320,'height':720})
    for s in ['SKY','AVNT','MNDE','AETH','OLY']:
        select(m,s)
        if s!='HYPE':
            if not m.locator('.amm-open').count():
                m.locator('[data-span=all]').tap()
            m.locator('.amm-open').first.tap()
        no_overflow(m)
    for width in [1360,375]:
        terminal_swaps(browser,width,'HORIZON',719,721,4)
        terminal_swaps(browser,width,'STAX',42,42,1)
    browser.close()
    assert not errors,errors
    print('PASS • no page errors • original tabs, pool links, lazy loading, pagination, chart, drag, time windows, mobile')
if __name__=='__main__':run()
