"""Check real pool/actor links in the local research preview."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json
url='http://127.0.0.1:8876/web/#buybacks/'
stats=json.loads((Path(__file__).resolve().parents[1]/'data/channel-history/summary.json').read_text())['stats']
with sync_playwright() as pw:
 b=pw.chromium.launch()
 for w in (1370,375):
  p=b.new_page(viewport={'width':w,'height':930})
  errors=[]
  p.on('pageerror',lambda e:errors.append(str(e)))
  p.set_default_timeout(6000)
  for s in (['SKY','RAY','UNI','OLY','HYPE'] if w<600 else list(stats)):
   p.goto(url+s)
   p.wait_for_function('s=>document.querySelector(".cf-head h3")?.textContent===s+" 回购路径"',arg=s)
   assert p.locator('.cf-pool').count()==1 and p.locator('.cf-details a').count()>0,s
   assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),s
   if s!='HYPE':
    assert p.locator('.cf-pool a').count()>=1,(s,p.locator('#channel-flow').inner_text())
    assert p.locator('.cf-foot a').count(),s
   if s in ('SKY','UNI','OLY'):
    p.locator('#channel-flow').screenshot(path=f'/private/tmp/{s}-path-{w}.png')
   if s=='SKY':
    assert p.locator('.cf-details a').count()==5
    assert '0xe564c4' in p.locator('.cf-details a').first.text_content()
   if s=='UNI':
    p.select_option('.cf-foot select','1')
    assert p.locator('#chain-trades .amm-pool').input_value()=='1'
    assert '0x1d42064' in p.locator('.cf-pool a').first.get_attribute('href')
    p.select_option('#chain-trades .amm-pool','0')
    assert p.locator('.cf-foot select').input_value()=='0'
   if s=='OLY':assert 'Pool ID' in p.locator('.cf-pool').inner_text()
   if s=='HYPE':assert not p.locator('.cf-pool a').count()
   else:
    p.locator('.amm-open').first.click()
    p.wait_for_selector('.tx-step',state='attached')
    assert p.locator('.tx-role').count(),s
    assert p.locator('#channel-flow [data-tx]').get_attribute('data-tx') in p.locator('.amm-expanded .amm-hash').first.inner_text(),s
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),s
  assert not errors,errors
  print(w,'OK')
 b.close()
