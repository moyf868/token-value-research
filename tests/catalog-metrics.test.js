import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {calculate, calculateReferenceMultiples} from '../web/core.js';
import {catalogWindow, mergeCatalog, walletSummary} from '../web/catalog-metrics.js';
import {createRangeEngine} from '../web/range-engine.js';
import {sortProjects} from '../web/comparison-sort.js';

const read=file=>JSON.parse(readFileSync(new URL('../data/'+file+'.json',import.meta.url)));
const roster=new Map(read('amm-buybacks/catalog').projects.map(p=>[p.symbol,p]));
const core=read('dashboard-lite'), ext=read('catalog-metrics/overview');
const {snapshot,issues}=mergeCatalog(core,roster,ext);
const verified=async meta=>{
  const raw=readFileSync(new URL('../web/'+meta.response_path,import.meta.url));
  assert.equal(createHash('sha256').update(raw).digest('hex'),meta.sha256);
  return JSON.parse(raw);
};

test('one comparison row for each ticker, preferring primary metrics',()=>{
  const names=snapshot.projects.map(p=>p.ticker);
  assert.deepEqual(issues,[]);
  assert.equal(new Set(names).size,names.length);
  assert.deepEqual(new Set(names),new Set(roster.keys()));
  assert.equal(snapshot.projects[0],core.projects[0]);
  assert.ok(names.includes('SKY'));
  assert.equal(names.filter(t=>t==='MKR').length,1);
  assert.ok(snapshot.projects.find(p=>p.ticker==='SKY').market.fully_diluted_valuation>0);
  for (const direction of ['asc','desc']) {
    const sorted=sortProjects(snapshot.projects,{key:'revenue',direction},{days:30});
    const nums=sorted.map(p=>calculate(p).revenue);
    assert.ok(nums.slice(nums.indexOf(null)).every(v=>v===null));
    const known=nums.filter(Number.isFinite);
    assert.deepEqual(known,[...known].sort((a,b)=>direction==='asc'?a-b:b-a));
  }
});

test('precomputed values match verified custom windows for the entire extension', async()=>{
  const calculateRange=createRangeEngine(verified);
  for(const days of [7,30,90,365]){
    const {start,end}=ext.projects[0].windows[days].fees;
    const result=await calculateRange(ext.projects,start,end);
    assert.deepEqual(result.errors,[]);
    result.projects.forEach(({ticker,window},index)=>{
      const p=ext.projects[index];
      assert.equal(ticker,p.ticker);
      for(const [kind,v] of Object.entries(window)){
        const expected=p.windows[days][kind];
        assert.equal(v.coverage_days,expected.coverage_days);
        if(expected.usd===null)assert.equal(v.usd,null);
        else assert.ok(Math.abs(v.usd-expected.usd)<=1e-6*Math.max(1,Math.abs(expected.usd)));
      }
    });
  }
});

test('non-passive amounts do not become returns, reserves are not protocol sales',()=>{
  const get=t=>ext.projects.find(p=>p.ticker===t);
  for(const ticker of ['KNC','FOR','ORCA']){
    assert.equal(calculate(get(ticker)).grossYieldMc,null);
    assert.equal(calculateReferenceMultiples(get(ticker)).peFdv,null);
  }
  assert.equal(calculateReferenceMultiples(get('LINK')).psMc,null);
  assert.equal(calculateReferenceMultiples(get('LINK')).psFdv,null);
  assert.equal(calculate(get('MKR')).revenue,null);
  assert.equal(calculate(get('MKR')).grossYieldFdv,null);
});

test('wallet spend drives both ratios, excluding overlapping pool legs and reserve transfers',async()=>{
  const expected={
    COW:[89, 27, 764.1657142857143, 13226689.982697334, 1180488.6853336627],
    LINK:[108, 4, 4046011.70, 503706.91762671563, 4044481.8586076563],
  };
  for(const [ticker,[n,active,paid,qty,usd]] of Object.entries(expected)){
    const p=ext.projects.find(p=>p.ticker===ticker);
    const proof=await verified(p.data_sources.find(s=>s.kind==='holders'));
    const history=await verified(p.catalog_metrics.series);
    const w=catalogWindow(history.rows,'2026-11-20','2026-12-19',30);
    const project={...p,windows:{30:w}};
    const summary=walletSummary(proof,ticker,w.holders);
    assert.equal(summary.count,n);
    assert.equal(summary.active.length,active);
    assert.ok(Math.abs(summary.paid-paid)<1e-6);
    assert.ok(Math.abs(summary.tokens-qty)<1e-6);
    assert.ok(Math.abs(w.holders.usd-usd)<1e-6);
    const result=calculate(project,30,'reported');
    const ref=calculateReferenceMultiples(project);
    assert.ok(Math.abs(result.grossYieldMc-usd*365/30/p.market.market_cap)<1e-9);
    assert.ok(Math.abs(result.grossYieldFdv-usd*365/30/p.market.fully_diluted_valuation)<1e-9);
    assert.ok(Math.abs(ref.peMc*result.grossYieldMc-1)<1e-9);
    if(ticker==='LINK'){
      assert.equal(w.revenue.usd,null);
      assert.notEqual(w.comparison_only.usd,w.holders.usd);
      const partial=catalogWindow(history.rows,'2026-11-19','2026-12-19',31);
      assert.equal(partial.holders.coverage_days,30);
      assert.equal(partial.holders.usd,null);
      assert.equal(calculate({...p,windows:{31:partial}},31).grossYieldMc,null);
    }
    assert.equal(catalogWindow(history.rows,'2026-12-07','2026-12-09',3).holders.usd,0);
    const fills=proof.trades[summary.active[0][0]];
    fills[1][0]=fills[0][0];
    assert.throws(()=>walletSummary(proof,ticker,w.holders),/重复/);
  }
});

test('SKY uses direct payments converted by day and leaves out staking',async()=>{
  const p=ext.projects.find(p=>p.ticker==='SKY');
  const proof=await verified(p.data_sources.find(s=>s.kind==='holders'));
  const {start,end,usd}=p.windows[30].holders;
  const valid=proof.proof.filter(([day])=>day>=start&&day<=end);
  if(valid.length!==30){assert.equal(usd,null);return;}
  assert.ok(Math.abs(valid.reduce((n,[,,paid,,price])=>n+Number(paid)*price,0)-usd)<1e-5);
  assert.equal(calculate(p).holder,usd);
  assert.ok(proof.months.length>0);
});

test('no stale preset carried across a cutoff, missing dates do not count as zero',()=>{
  const {snapshot,issues}=mergeCatalog({...core,completed_day_cutoff_utc:'2099-01-01'},roster,ext);
  assert.equal(issues.length,ext.projects.length);
  assert.equal(calculate(snapshot.projects.find(p=>p.ticker==='SKY')).revenue,null);
  const w=catalogWindow([['2026-01-01',1,0,null],['2026-01-02',null,0,12]],'2026-01-01','2026-01-02',2);
  assert.equal(w.revenue.usd,0);
  assert.equal(w.fees.usd,null);
  assert.equal(w.holders.observed_usd,12);
  assert.equal(w.holders.usd,null);
});
