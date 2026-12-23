"""Exercises point selection after filtering and opening unpriced rows."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]/'data/channel-history'
url='http://127.0.0.1:8876/web/#buybacks/'
with sync_playwright() as pw:
 b=pw.chromium.launch()
 for width in [1370,375]:
  page=b.new_page(viewport=dict(width=width,height=900))
  page.set_default_timeout(6000)
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  for sym in ['UNI','RAY','SKY','OLY']:
   page.goto(url+sym)
   page.wait_for_function('s=>document.querySelector(".cf-head h3")?.textContent===s+" 回购路径"',arg=sym)
   if sym in ('UNI','RAY'):page.select_option('.cf-foot select','0')
   can=page.locator('.amm-plot canvas')
   can.press('Enter')
   page.wait_for_selector('.tx-focus')
   box=page.locator('#channel-flow')
   tx=box.locator('[data-tx]').get_attribute('data-tx')
   assert tx in page.locator('.amm-selection .amm-hash').inner_text()
   assert page.locator('.tx-focus').count()==1
   if sym in ('UNI','RAY'):
    rec=json.loads((root/'paths'/(sym+'-2026-12.json')).read_text())[tx]
    assert box.locator('.tx-step').count()==2
    assert box.locator('.tx-focus').inner_text().find('选中')>=0
    if sym=='UNI':
     assert rec['payer'] in box.locator('.cf-details').text_content()
     assert 'Firepit' in box.inner_text()
     assert '0x1281c' in box.inner_text()
    else:
     assert rec['hops'][0]['pool'] in box.locator('.cf-details').text_content()
     assert rec['hops'][0]['transfers'][1][3].rstrip('0').rstrip('.') in box.inner_text()
    box.screenshot(path=f'/private/tmp/{sym}-tx-{width}.png')
    box.locator('.tx-ledger summary').last.click()
    assert box.locator('.tx-transfer').count()>1
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
   page.get_by_role('button',name='回到散点').click()
   can.press('ArrowLeft')
   page.wait_for_selector('.tx-focus')
   assert box.locator('[data-tx]').get_attribute('data-tx') in page.locator('.amm-selection .amm-hash').inner_text()
   page.get_by_role('button',name='返回区间路径').click()
   page.wait_for_selector('.cf-track')
   if sym in ('UNI','RAY'):assert page.locator('.cf-foot select').input_value()=='0'
   if sym=='RAY':
    page.locator('.amm-open').first.click()
    page.locator('.amm-expanded button').first.click()
    page.wait_for_selector('.tx-step')
    assert box.locator('[data-tx]').get_attribute('data-tx') in page.locator('.amm-expanded .amm-hash').first.inner_text()
   print(width,sym,'OK',flush=True)
  assert not errors,errors
 b.close()
