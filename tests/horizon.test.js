import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {scatter} from '../web/amm-chart.js';
import {atDay,loadRange,summarize} from '../web/amm-data.js';
const get=k=>JSON.parse(readFileSync(new URL('../data/amm-buybacks/'+k+'.json',import.meta.url)));
const p=get('catalog').projects.find(q=>q.symbol==='HORIZON');
const start=atDay('2026-11-10'),end=atDay('2026-12-22');
test('HORIZON lazy range and two lane transactions use distinct keys',async t=>{
  const requests=[];
  t.mock.method(globalThis,'fetch',async path=>{
    const m=path.match(/HORIZON\/(\d{4}-\d\d)\.json/);assert(m);
    requests.push(m[1]);return {ok:true,json:async()=>get('HORIZON/'+m[1])};
  });
  const monthly=await loadRange(p,atDay('2026-12-01'),end);
  assert.equal(monthly.length,326);assert.deepEqual(requests,['2026-12']);
  const rows=await loadRange(p,start,end);assert.equal(rows.length,719);
  assert.deepEqual(requests,['2026-12','2026-11']);
  assert.equal(summarize(rows,p,'linked').points.length,0);
  assert.equal(summarize(rows,p,'direct').points.length,721);
  assert.equal(rows.filter(r=>r.legs.length===2).length,2);
  assert.ok(rows.every(r=>r.url.includes('/tx/'+r.id+'#eventlog')));
  for(const [ix,meta]of p.pools.entries()){
    const s=summarize(rows,p,'direct',ix);
    assert.equal(s.points.length,meta.input==='X28'?588:133);
    assert.equal(s.trades.length,s.points.length);
    for(const width of [320,1160]){
      const arcs=[],out=[];
      const ctx=new Proxy({arc:(x,y,r)=>arcs.push({clientX:x,clientY:y,r})},{get:(o,k)=>o[k]??(()=>{})});
      const canvas={clientHeight:320,clientWidth:width,getContext:()=>ctx,getBoundingClientRect:()=>({left:0,top:0}),setPointerCapture:()=>{}};
      const tip={style:{},offsetWidth:160,offsetHeight:68};
      const host={querySelector:x=>x==='canvas'?canvas:tip};
      globalThis.window={devicePixelRatio:2};
      globalThis.ResizeObserver=class{observe(){}disconnect(){}};
      globalThis.cancelAnimationFrame=()=>{};
      const markers=p.changes.map(m=>({...m,ts:Date.parse(m.time)/1000}));
      const stop=scatter(host,{points:s.points,start,end,markers,onSelect:k=>out.push(k),onShift:k=>out.push(k),onMarker:k=>out.push(k)});
      assert.equal(arcs.length,s.points.length+markers.length);
      const touch=(a,drag=0)=>{const v={...a,pointerId:1,isPrimary:true,button:0};canvas.onpointerdown(v);canvas.onpointerup({...v,clientX:v.clientX+drag});};
      touch(arcs[0]);assert.equal(out.pop().url,markers[0].url);
      touch(arcs[markers.length]);assert.equal(out.pop().row.id,s.points[0].row.id);
      touch(arcs[markers.length],32);assert.ok(out.pop()<0);stop();
    }
  }
});
