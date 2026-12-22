"""Run with local preview on port 8876. No explorer requests."""
from pathlib import Path
from datetime import date, timedelta
import json
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8876/web/'
catalog = json.loads((ROOT/'data/amm-buybacks/catalog.json').read_text())['projects']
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
    page.select_option('#token-selector',s)
    page.wait_for_function('s=>location.hash==="#buybacks/"+s',arg=s)
    page.wait_for_selector('.amm-stats,.amm-empty')

def no_overflow(page):
    check(page,'document.documentElement.scrollWidth<=innerWidth+1',page.url)

def run():
  with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=setup(browser,1340,960)
    p.goto(BASE)
    p.wait_for_selector('#comparison-body [data-token=SKY]')
    assert not [u for u in requests if '/SKY/' in u and '/amm-buybacks/' in u]
    assert p.locator('#comparison-body > tr[data-symbol]').count()==len(catalog)
    assert p.locator('#comparison-body > tr[data-symbol]').evaluate_all('a=>a.map(r=>r.dataset.symbol)')==[x['symbol'] for x in catalog]
    assert p.locator('#token-selector option').count()==len(catalog)+1
    p.locator('#comparison-body [data-token=SKY]').click()
    p.wait_for_selector('tr[data-symbol=SKY] + .detail-host #panel-buybacks')
    assert p.locator('#comparison-body [data-token=SKY]').get_attribute('aria-expanded')=='true'
    assert p.locator('#comparison-body tr[data-symbol=SKY] .market-value').count()==3
    assert all('—' not in x for x in p.locator('#comparison-body tr[data-symbol=SKY] .market-value').all_text_contents())
    assert p.locator('.amm-range input').first.input_value()==p.locator('#range-start').input_value()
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
    p.wait_for_selector('.amm-tip:visible')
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
    p.click('[data-days="7"]')
    cutoff=json.loads((ROOT/'data/dashboard-lite.json').read_text())['completed_day_cutoff_utc']
    start=(date.fromisoformat(cutoff)-timedelta(days=6)).isoformat()
    p.wait_for_function("""([a,b])=>document.querySelector('[data-days="7"]').getAttribute('aria-pressed')==='true'
        && document.querySelector('#range-start').value===a && document.querySelector('#range-end').value===b
        && document.querySelector('.amm-range input').value===a && document.querySelectorAll('.amm-range input')[1].value===b""",arg=[start,cutoff])
    p.click('#close-detail')
    assert not p.locator('#detail').is_visible()
    p.click('[data-days="30"]')
    p.wait_for_selector('[data-days="30"][aria-pressed="true"]')
    for proj in catalog:
        s=proj['symbol']
        select(p,s)
        assert p.locator('#token-selector').input_value()==s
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
    select(p,'UNI')
    assert p.locator('.detail-tabs button').all_text_contents()[:2]==['收入流向','回购计划与执行']
    p.click('#tab-flow')
    p.press('#tab-flow','ArrowRight')
    assert p.locator('#panel-buybacks').is_visible()
    for tab in ['supply','history','sources','conclusion','flow']:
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
    for s in ['SKY','PUMP','AAVE','UNI','HYPE']:
        select(m,s)
        if s!='HYPE':
            if not m.locator('.amm-open').count():
                m.locator('[data-span=all]').tap()
            m.locator('.amm-open').first.tap()
        no_overflow(m)
    browser.close()
    assert not errors,errors
    print('PASS • no page errors • original tabs, pool links, lazy loading, pagination, chart, drag, time windows, mobile')
if __name__=='__main__':run()
