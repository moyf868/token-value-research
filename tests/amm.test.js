import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {atDay,DAY,decode,monthsFor,summarize,shiftPeriod} from '../web/amm-data.js';
const read=file=>JSON.parse(readFileSync(new URL('../data/amm-buybacks/'+file+'.json',import.meta.url)));
const projects=read('catalog').projects;
test('SKY full archive joins monthly slices once and matches an independent week',()=>{
  const p=projects.find(x=>x.symbol==='SKY'),a=atDay('2026-12-14'),b=atDay('2026-12-20');
  assert.equal(monthsFor(p,a,b).length,1);
  const data=p.months.flatMap(m=>read('SKY/'+m.key)).map(decode);
  assert.equal(new Set(data.map(e=>e.id)).size,21341);
  assert.equal(data.length,21341);
  const period=summarize(data.filter(x=>x.time>=a&&x.time<b+DAY),p,'direct');
  assert.equal(period.trades.length,284);
  assert.equal(period.payments.get('USDS'),937200);
  assert.equal(period.points.length,284);
  assert.equal(summarize(data,p,'linked').median,null);
  assert.deepEqual(shiftPeriod(a,b,-10*DAY,a-2*DAY,b),[a-2*DAY,b-2*DAY]);
});
test('one transaction can use several pools and several legs, unknown price stays absent',()=>{
  const p={pools:[{input:'X',output:'Y'},{input:'Z',output:'Y'}]};
  const legs=[[0,'1','10','2',null,null,null],[0,'3','15','3',1,1,1.01],[1,'4','20','1',null,null,null]];
  const rows=['linked','direct','burn'].map((kind,i)=>decode([123,'hash'+i,123,kind,'','','',legs]));
  const s=summarize(rows,p,'linked');
  assert.equal(s.trades.length,1);assert.equal(s.legs,3);assert.equal(s.points.length,1);
  assert.equal(s.counts.get(0).tx.size,1);assert.equal(s.counts.get(0).legs,2);
  assert.equal(s.outputs.get('Y'),6);
  assert.equal(summarize(rows,p,'direct',1).median,null);
  assert.equal(summarize(rows,p,'burn').legs,0);
});
test('all published monthly data are individually attributable, with no double-counted legs',()=>{
  for(const p of projects){
    const seen=new Set(),count={};
    for(const m of p.months){
      const rows=read(p.symbol+'/'+m.key).map(decode);
      assert.equal(rows.length,m.n);
      for(const r of rows){
        assert.ok(!seen.has(r.id)&&r.legs.length&&r.url.includes(r.id)&&r.block>0);seen.add(r.id);
        if(p.byKind){
          assert.ok(['linked','direct'].includes(r.kind));
          const band=p.byKind[r.kind];
          assert.ok(band.first<=r.time&&r.time<=band.last&&r.legs.every(l=>band.pools.includes(l.pool)));
        }else assert.equal(r.kind,p.kind);
        count[r.kind]=(count[r.kind]||0)+1;
        assert.equal(r.legs.length,new Set(r.legs.map(l=>l.pos)).size);
        for(const l of r.legs){
          assert.ok(l.pos&&p.pools[l.pool]?.url&&Number(l.amount)>0&&Number(l.paid)>0);
          if(l.move!=null)assert.ok(l.before>0&&l.after>0&&Math.abs((l.after/l.before-1)*100-l.move)<Math.max(.00001,Math.abs(l.move)*Number.EPSILON*3));
        }
      }
    }
    assert.deepEqual(count,p.counts);
    assert.equal(seen.size,Object.values(p.counts).reduce((s,n)=>s+n,0));
  }
});

test('LINK keeps withdrawn automation separate from auction fills even when the pool is shared',()=>{
  const p=projects.find(x=>x.symbol==='LINK');
  const rows=p.months.flatMap(m=>read('LINK/'+m.key)).map(decode);
  const old=summarize(rows,p,'direct'),live=summarize(rows,p,'linked');
  assert.deepEqual([old.trades.length,old.legs,old.points.length,old.counts.size],[998,998,998,1]);
  assert.deepEqual([live.trades.length,live.legs,live.points.length,live.counts.size],[117,202,202,16]);
  const i=p.pools.findIndex(p=>p.address==='0xa6cc3c2531fdaa6ae1a3ca84c2855806728693e8');
  assert.equal(old.counts.get(i).legs,998);
  assert.ok(live.counts.get(i).legs>0);
  assert.ok(Math.abs(old.outputs.get('LINK')-4447720.959990809)<1e-7);
  assert.ok(old.trades.every(r=>r.block<=25545134&&r.legs[0].pool===i));
  assert.equal(old.trades.filter(r=>r.note.includes('同块加池')).length,394);
  assert.ok(old.trades.find(r=>r.block===24590877).note.includes('43.08%'));
  assert.ok(live.trades.every(r=>r.block>=25571474));
  assert.equal(p.byKind.direct.last,old.trades.at(-1).time);
  assert.equal(summarize(rows.filter(x=>x.block>=25589523),p,'direct').trades.length,0);
});

test('SDEX keeps both executors under one transaction, without counting inventory as an AMM leg',()=>{
  const p=projects.find(x=>x.symbol==='SDEX');
  const rows=p.months.flatMap(m=>read('SDEX/'+m.key)).map(decode);
  const nov=rows.filter(r=>r.time>=atDay('2026-11-01')&&r.time<atDay('2026-12-01'));
  const m=summarize(nov,p,'direct');
  assert.equal(m.trades.length,2);
  assert.equal(m.legs,3);
  assert.equal(m.points.length,3);
  const both=nov.find(r=>r.id==='0x6bf9781cb7aa8fa622a1b92d216502b0697b9df0bb48727183110df85d5f669f');
  assert.deepEqual(both.legs.map(l=>l.pos),['209','242']);
  assert.equal(both.legs[1].amount,'0.000000000000000901');
  assert.equal(p.channels.length,2);
  assert.ok(rows.every(r=>r.legs.every(l=>p.pools[l.pool].output==='SDEX')));
});
test('AJNA counts a split once and never treats auction takers as protocol AMM purchases',()=>{
 const p=projects.find(x=>x.symbol==='AJNA');
 const rows=p.months.flatMap(m=>read('AJNA/'+m.key)).map(decode);
 const ids=new Set(rows.map(r=>r.id));
 const linked=summarize(rows,p,'linked');
 assert.equal(summarize(rows,p,'direct').trades.length,0);
 assert.equal(linked.trades.length,29);
 assert.equal(linked.points.length,33);
 assert.equal(rows.filter(r=>r.legs.length===2).length,4);
 assert.ok(!ids.has('0x85d37e89792c80789bbc5a8650ea029ae5ed3893f43db411de1e6779cc831a00'));
 assert.ok(ids.has('0x8d7ec2d0a967ec23d29fc79a695c0228a299e48aa4f94a0ebeb1d6ce440f6bcb'));
});
test('MNDE requires real pool accounts, excludes distribution and counts terminal legs once',()=>{
 const p=projects.find(x=>x.symbol==='MNDE');
 const rows=p.months.flatMap(m=>read('MNDE/'+m.key)).map(decode);
 const t=summarize(rows,p,'direct');
 assert.deepEqual([p.pools.length,t.trades.length,t.legs,t.points.length],[5,144,319,293]);
 assert.equal(rows.filter(r=>r.legs.length>1).length,115);
 assert.equal(rows.filter(r=>r.id.startsWith('543tfbA6c')).length,0);
 assert.equal(p.channels.length,3);
 for (const r of rows) for(const l of r.legs){
   const pool=p.pools[l.pool];
   assert.equal(pool.vaults.length,2);
   assert.equal(l.move==null,pool.program.startsWith('675kPX9'));
   assert.ok(/^\d+\.\d+$/.test(l.pos)&&r.url==='https://solscan.io/tx/'+r.id);
 }
});
test('INV excludes mixed provenance and associates callback purchases without classifying them as direct',()=>{
 const p=projects.find(x=>x.symbol==='INV');
 const rows=p.months.flatMap(m=>read('INV/'+m.key)).map(decode);
 const t=summarize(rows,p,'linked');
 assert.deepEqual([t.trades.length,t.legs,t.points.length,p.pools.length],[72,72,72,2]);
 assert.equal(summarize(rows,p,'direct').trades.length,0);
 assert.equal(rows.filter(r=>r.time<atDay('2026-12-01')).length,18);
 const example=rows.find(r=>r.id==='0x18fd7398707d1efb979f7f2671b133bdc721ce6ea18c249d0c7d7814fb6a2fa5');
 assert.equal(example.legs[0].pos,'226');
 assert.ok(!rows.some(r=>r.id==='0x72800a38327ff83ec5ed2ea5ee9380e48cc5f9f29d8c0fd0114c0c357750a1bc'));
});
test('SKY extensions preserve the old coverage and only add verified new hashes',()=>{
 const p=projects.find(x=>x.symbol==='SKY');
 const data=p.months.flatMap(m=>read('SKY/'+m.key)).map(decode);
 assert.equal(data.filter(t=>t.block<=26679448).length,21325);
 const fresh=data.filter(t=>t.block>26679448&&t.block<=26679832);
 assert.deepEqual(fresh.map(t=>t.block),[26679489,26679666]);
 assert.deepEqual(fresh.map(t=>t.legs[0].pos),['468','832']);
 assert.equal(fresh[1].id,'0x5d373b17b6ffc07c7f5d1a2d7a0f11ad5c9c13af48c49006874986603586316a');
});
test('OGN only admits continuous paths, with order and delivery kept separate from AMM gross',()=>{
 const p=projects.find(x=>x.symbol==='OGN');
 const rows=p.months.flatMap(m=>read('OGN/'+m.key)).map(decode).filter(r=>r.block<=26679832);
 const t=summarize(rows,p,'linked');
 assert.deepEqual([t.trades.length,t.legs,t.points.length,p.pools.length],[108,108,108,1]);
 assert.equal(summarize(rows,p,'direct').trades.length,0);
 assert.equal(new Set(rows.map(e=>e.id)).size,108);
 assert.equal(rows.filter(r=>r.time<atDay('2026-12-01')).length,46);
 assert.equal(rows.filter(r=>r.legs[0].move<0).length,11);
 assert.equal(rows.filter(r=>r.note.includes('窗口开启')).length,30);
 assert.ok(rows.every(r=>r.note.includes('实收')&&r.legs[0].before&&r.legs[0].after));
 assert.ok(!rows.some(r=>r.id.startsWith('0xe2ee7261')||r.id.startsWith('0xcf9b8432')));
 assert.equal(p.pools[0].address,'0x56a344f1aa03943f536b94436de6a6e10116cf86');
 assert.equal(p.channels.length,2);
 const e=rows.find(r=>r.id.startsWith('0x87808e38'));
 assert.equal(e.legs[0].pos,'321');
 assert.equal(e.legs[0].amount,'13701.978996404743400042');
 assert.ok(e.note.includes('13699.238600605462451362'));
});
test('RSR joins the two Curve inputs under one address without aggregating unlike payments',()=>{
 const p=projects.find(x=>x.symbol==='RSR');
 const rows=p.months.flatMap(m=>read('RSR/'+m.key)).map(decode).filter(r=>r.block<=26679416);
 const t=summarize(rows,p,'linked');
 assert.deepEqual([t.trades.length,t.legs,t.points.length,p.pools.length],[45,124,124,2]);
 assert.equal(summarize(rows,p,'direct').trades.length,0);
 const i=p.pools.findIndex(x=>x.address==='0xdb6925ea42897ca786a045b252d95aa7370f44b4');
 assert.deepEqual([...t.payments.keys()].sort(),['ETH+','WETH','eUSD']);
 assert.equal(t.counts.get(i).paid,null);
 assert.equal(t.counts.get(i).legs,106);
 assert.equal(t.counts.get(i).tx.size,36);
 assert.equal(t.counts.get(1-i).tx.size,17);
 const q=summarize(rows,p,'linked',i);
 assert.equal(q.trades.length,36);
 assert.equal(q.payments.size,2);
 assert.deepEqual([...q.payments],[...t.counts.get(i).payments]);
 assert.equal(rows.filter(r=>new Set(r.legs.map(l=>l.pool)).size>1).length,8);
 assert.equal(t.points.filter(x=>x.y<0).length,28);
 const example=rows.find(x=>x.id.startsWith('0xe8a97618'));
 assert.equal(example.legs.length,11);
 assert.ok(example.note.includes('1062247.366481331481908375'));
 for(const input of [undefined,'WETH','fake']){
   const bad={...example,legs:[{...example.legs.find(l=>l.pool===i),input}]};
   assert.throws(()=>summarize([bad],p,'linked'),/币种/);
 }
});

test('ETHFI counts one CoW settlement once, distinguishes shared IDs and preserves net delivery',()=>{
 const p=projects.find(x=>x.symbol==='ETHFI');
 const rows=p.months.flatMap(m=>read('ETHFI/'+m.key)).map(decode).filter(r=>r.block>=26316189&&r.block<=26679416);
 const t=summarize(rows,p,'linked');
 assert.deepEqual([t.trades.length,t.legs,t.points.length],[465,646,646]);
 assert.equal(summarize(rows,p,'direct').trades.length,0);
 assert.equal(new Set(t.trades.map(r=>r.id)).size,465);
 assert.equal(rows.filter(r=>r.legs.length>1).length,147);
 assert.deepEqual([...t.payments.keys()].sort(),['ETH','USDC','USDT','WETH']);
 assert.deepEqual([...t.counts.values()].map(c=>c.legs).sort((a,b)=>a-b),[2,4,11,24,170,196,239]);
 const v4=p.pools.filter((x,i)=>t.counts.has(i)&&x.address==='0x000000000004444c5dc75cb358380d2e3de08a90');
 assert.equal(new Set(v4.map(x=>x.poolId)).size,3);
 assert.ok(v4.every(x=>x.url.includes(x.poolId)));
 const example=rows.find(r=>r.id.startsWith('0xb1783e715f'));
 assert.equal(example.legs.length,2);
 assert.ok(example.note.includes('8221.947656434974562816'));
 assert.equal(rows.filter(r=>r.note.includes('单笔预签')).length,7);
 assert.equal(p.channels.length,3);
});

test('ETHFI early schedules retain the actual pool, including isolated tiny V2 reserves',()=>{
 const p=projects.find(x=>x.symbol==='ETHFI');
 const rows=p.months.flatMap(m=>read('ETHFI/'+m.key)).map(decode).filter(r=>r.block>=25928177&&r.block<=26680184);
 const t=summarize(rows,p,'linked');
 assert.deepEqual([t.trades.length,t.legs,t.points.length,t.counts.size],[708,995,995,11]);
 assert.equal(rows.filter(r=>r.legs.length>1).length,224);
 assert.equal(rows.filter(r=>r.note.includes('单笔预签')).length,8);
 const i=p.pools.findIndex(x=>x.address==='0xbcf7fd8fcfafe674b725f6c2dc08e3ff450ebef6');
 const dust=summarize(rows,p,'linked',i);
 assert.equal(dust.legs,3);
 assert.ok(dust.trades.every(t=>t.note.includes('极小储备')));
 assert.equal(t.points.filter(p=>p.y>1e10).length,3);
 assert.equal(t.points.filter(p=>p.y<=3).length,992);
 const first=rows.find(r=>r.id.startsWith('0xa508ffc9'));
 assert.equal(p.pools[first.legs[0].pool].input,'USDT');
 assert.ok(first.note.includes('100 USDC'));
 assert.ok(first.note.includes('162.166406175354458654'));
});

test('SUSHI distinguishes AMM outputs from LP inventory, bar redemption and subsequent delivery',()=>{
 const p=projects.find(x=>x.symbol==='SUSHI');
 const rows=p.months.flatMap(m=>read('SUSHI/'+m.key)).map(decode).filter(r=>r.block>=25480312&&r.block<=26680311);
 const t=summarize(rows,p,'direct');
 assert.deepEqual([t.trades.length,t.legs,t.points.length,t.counts.size],[85,320,320,13]);
 assert.ok(Math.abs(t.outputs.get('SUSHI')-48902.89223163829)<1e-8);
 assert.equal(summarize(rows,p,'linked').trades.length,0);
 const dec=rows.find(v=>v.id.startsWith('0x37b17727'));
 assert.equal(dec.legs.length,5);
 assert.ok(dec.note.includes('22548.31210195532415972'));
 assert.ok(dec.note.includes('25407.656243907319818966'));
 assert.ok(!rows.some(r=>r.id.startsWith('0x93e76f46')));
 assert.equal(rows.filter(r=>r.note.includes('旧合约')).length,67);
 assert.equal(rows.find(r=>r.id.startsWith('0xb509e3ba')).legs.length,3);
 assert.equal(t.points.filter(r=>r.y>1e5).length,3);
});

test('SUSHI counts compound transactions once across the six routes',()=>{
 const p=projects.find(x=>x.symbol==='SUSHI');
 const rows=p.months.flatMap(m=>read('SUSHI/'+m.key)).map(decode).filter(r=>r.block>=25280312&&r.block<=26680311);
 const t=summarize(rows,p,'direct');
 assert.deepEqual([t.trades.length,t.legs,t.points.length,t.counts.size],[88,324,324,13]);
 assert.equal(p.channels.length,6);
 assert.equal(new Set(rows.map(r=>r.id)).size,88);
 assert.equal(rows.filter(r=>r.note.includes('合并计一次')).length,8);
 assert.equal(rows.filter(r=>r.note.includes('撤出 Kashi')).length,2);
 assert.ok(Math.abs(t.outputs.get('SUSHI')-48908.24064608974)<1e-8);
});

test('YFI limits historical AMM purchases to final legs and distinguishes named buybacks',()=>{
 const p=projects.find(x=>x.symbol==='YFI');
 const rows=p.months.flatMap(m=>read('YFI/'+m.key)).map(decode).filter(r=>r.block>=11300000&&r.block<=12699999);
 const sum=summarize(rows,p,'direct');
 assert.deepEqual([sum.trades.length,sum.legs,sum.points.length,sum.counts.size],[6,6,6,2]);
 assert.equal(p.channels.length,3);
 assert.ok(Math.abs(sum.outputs.get('YFI')-12.01647371960654)<1e-10);
 assert.ok(rows.find(x=>x.id.startsWith('0x3ba7f5')).note.includes('3.863381274989204953'));
 assert.equal(rows.filter(r=>r.note.includes('未列入治理帖')).length,3);
 assert.ok(!rows.some(r=>['0xa121fd','0xf401d4','0x1f694a','0xa9ff71'].some(prefix=>r.id.startsWith(prefix))));
 assert.equal(summarize(rows,p,'linked').trades.length,0);
});

test('SKY four predeclared slots exclude the backfilled trade and keep the late execution',()=>{
 const p=projects.find(x=>x.symbol==='SKY');
 const rows=p.months.flatMap(m=>read('SKY/'+m.key)).map(decode);
 assert.equal(rows.filter(r=>r.block<=26679832).length,21327);
 const tail=rows.filter(r=>r.block>26679832&&r.block<=26680597);
 assert.deepEqual(tail.map(r=>r.block),[26679843,26680020,26680197,26680373,26680549]);
 assert.equal(summarize(tail,p,'direct').payments.get('USDS'),16500);
 assert.equal(tail[4].time-tail[3].time,2136);
 assert.equal(tail[4].id,'0x91b5613653dba1c9c3cd5e8cbdd3e967d78da4d4e6f31fd8f55905df8d7f2a1e');
 assert.ok(tail[4].note.includes('晚 12 秒'));
});

test('PENDLE reconciles direct AMM legs, wraps, recipient and settlement boundaries',()=>{
 const p=projects.find(x=>x.symbol==='PENDLE');
 const rows=p.months.flatMap(m=>read('PENDLE/'+m.key)).map(decode).filter(r=>r.block>=26280662&&r.block<=26680661);
 const sum=summarize(rows,p,'direct');
 assert.deepEqual([sum.trades.length,sum.legs,sum.points.length,sum.counts.size],[250,663,663,13]);
 assert.ok(Math.abs(sum.outputs.get('PENDLE')-540218.3606901046)<1e-8);
 assert.equal(rows.filter(r=>r.note.includes('另有')).length,29);
 assert.equal(rows.filter(r=>r.note.includes('fwPENDLE')).length,198);
 assert.equal(rows.filter(r=>r.note.includes('USDT')).length,250);
 assert.equal([...sum.counts.keys()].filter(i=>p.pools[i].poolId).length,5);
 assert.ok(!rows.some(r=>r.id.startsWith('0x21df957a')));
 assert.equal(summarize(rows,p,'linked').trades.length,0);
});

test('PENDLE before and after the backend rotation uses both operators and a V4-only exception',()=>{
 const p=projects.find(x=>x.symbol==='PENDLE');
 const rows=p.months.flatMap(m=>read('PENDLE/'+m.key)).map(decode).filter(r=>r.block>=25880662&&r.block<=26680661);
 const sum=summarize(rows,p,'direct');
 assert.deepEqual([sum.trades.length,sum.legs,sum.points.length,sum.counts.size],[556,1850,1850,15]);
 assert.equal(rows.filter(r=>r.block<25973861).length,93);
 assert.ok(Math.abs(sum.outputs.get('PENDLE')-917827.3014989711)<1e-8);
 assert.equal(rows.filter(r=>r.note.includes('另有')).length,68);
 assert.equal(rows.filter(r=>r.note.includes('独立地址')).length,12);
 assert.equal([...sum.counts.keys()].filter(i=>p.pools[i].poolId).length,7);
 const ref=p.pools.findIndex(v=>v.address.startsWith('0x57af956d'));
 assert.equal(sum.counts.get(ref).tx.size,555);
 const odd=rows.filter(r=>!sum.counts.get(ref).tx.has(r.id));
 assert.equal(odd.length,1);
 assert.equal(odd[0].id,'0xe9da70afa03d66c7a723b54527cf2f55c8bd6bd5163c302346ecf974a1eb00ff');
 assert.ok(odd[0].note.includes('只走 V4'));
 assert.equal(summarize(rows,p,'linked').trades.length,0);
});

test('LDO includes one committee settlement and excludes the NEST test, RFQ and treasury returns',()=>{
 const p=projects.find(x=>x.symbol==='LDO');
 const rows=p.months.flatMap(m=>read('LDO/'+m.key)).map(decode);
 const sum=summarize(rows,p,'linked');
 assert.deepEqual([sum.trades.length,sum.legs,sum.points.length,sum.counts.size],[1,2,2,2]);
 assert.equal(rows[0].id,'0xbfd85bd964fe9a3ec81b4c9343cdbe97b39c684eb82408572a9ecbb1a61532e9');
 assert.equal(rows[0].block,24936248);
 assert.ok(Math.abs(sum.outputs.get('LDO')-294054.3062020164)<1e-8);
 assert.ok(Math.abs(sum.payments.get('WETH')-48.42201047008306)<1e-10);
 assert.ok(rows[0].note.includes('600115.966262430847749027'));
 assert.equal(summarize(rows,p,'direct').trades.length,0);
 assert.ok(p.changes.some(c=>c.label.includes('NEST')&&c.label.includes('测试')));
});

test('Ekubo separates six Core pools, includes only positive single-owner fills and counts hashes once',()=>{
 const p=projects.find(x=>x.symbol==='EKUBO');
 const data=p.months.flatMap(m=>read('EKUBO/'+m.key)).map(decode);
 const sum=summarize(data,p,'direct');
 assert.equal(p.months.length,8);
 assert.equal(new Set(p.pools.map(x=>x.address)).size,1);
 assert.equal(new Set(p.pools.map(x=>x.poolId)).size,6);
 assert.equal(new Set(data.map(x=>x.id)).size,10441);
 assert.equal(sum.legs,13603);
 assert.equal(sum.points.length,13603);
 assert.ok(Math.abs(sum.outputs.get('EKUBO')-70675.66328100868)<1e-7);
 assert.equal(summarize(data,p,'linked').legs,0);
 assert.equal(read('EKUBO/2026-10').length,1582);
 assert.ok(data.every(t=>t.legs.every(l=>+l.amount>0)));
});

test('MOR separates Arbitrum pool gross trades from conditional order proceeds',()=>{
 const p=projects.find(x=>x.symbol==='MOR');
 const raw=p.months.flatMap(m=>read('MOR/'+m.key));
 const data=raw.map(decode);
 const agg=summarize(data,p,'linked');
 assert.equal(p.chain,'Arbitrum');
 assert.equal(p.pools.length,1);
 assert.equal(p.changes.length,2);
 assert.equal(p.months.length,2);
 assert.ok(raw.every(x=>x[6]==='https://arbiscan.io/tx/'+x[1]+'#eventlog'));
 assert.equal(new Set(data.map(t=>t.id)).size,6520);
 assert.equal(agg.points.length,6520);
 assert.equal(summarize(data,p,'direct').legs,0);
 assert.ok(Math.abs(agg.outputs.get('MOR')-51334.23916900344)<1e-7);
 assert.ok(Math.abs(agg.payments.get('WETH')-19.93298562350229)<1e-9);
});

test('GNO keeps orders with conflicting GNO fills outside pool counts',()=>{
 const p=projects.find(v=>v.symbol==='GNO');
 const records=p.months.flatMap(m=>read('GNO/'+m.key));
 const d=records.map(decode),all=summarize(d,p,'linked');
 assert.equal(p.chain,'Gnosis Chain');
 assert.equal(p.months.length,4);
 assert.equal(p.pools.length,95);
 assert.equal(p.pools.filter(x=>x.inputs?.length>1).length,5);
 assert.equal(all.legs,27231);
 assert.equal(all.points.length,22016);
 assert.equal(new Set(d.map(v=>v.id)).size,6591);
 assert.ok(Math.abs(all.outputs.get('GNO')-30897.8495105799)<1e-6);
 assert.ok(records.every(x=>x[6]==='https://gnosisscan.io/tx/'+x[1]+'#eventlog'));
 assert.equal(summarize(d,p,'direct').legs,0);
 assert.equal(p.changes.length,17);
 assert.equal([...all.counts.values()].filter(x=>x.payments.size>1 && x.paid===null).length,5);
});

test('OHM counts only matched auction seller pool legs, never redeems or inventory burns',()=>{
 const p=projects.find(x=>x.symbol==='OHM');
 const data=p.months.flatMap(m=>read('OHM/'+m.key)).map(decode);
 const a=summarize(data,p,'linked');
 assert.deepEqual([p.chain,p.kind,p.months.length,p.pools.length],['Ethereum','linked',4,14]);
 assert.deepEqual([a.trades.length,a.legs,a.points.length,summarize(data,p,'direct').legs],[498,556,531,0]);
 assert.equal(new Set(data.map(x=>x.id)).size,a.trades.length);
 assert.equal(p.changes.length,2);
 assert.ok(Math.abs(a.outputs.get('OHM')-6772.32962527)<1e-7);
 assert.equal([...a.counts.values()].filter(x=>x.payments.size>1 && x.paid===null).length,1);
 assert.equal(read('OHM/2026-11').length,176);
 assert.ok(data.every(x=>x.url.includes(x.id)));
 assert.ok(!data.some(x=>x.id.startsWith('0x6d406ee4')));
 assert.ok(data.some(x=>x.id.startsWith('0xc268aaba')));
});

test('SWELL excludes inventory and reversed cash flows and counts split auction once',()=>{
 const p=projects.find(x=>x.symbol==='SWELL');
 const data=p.months.flatMap(m=>read('SWELL/'+m.key)).map(decode);
 const a=summarize(data,p,'linked');
 assert.deepEqual([p.chain,p.kind,p.months.length,p.pools.length],['Ethereum','linked',8,2]);
 assert.deepEqual([a.trades.length,a.legs,a.points.length,summarize(data,p,'direct').legs],[13,14,14,0]);
 assert.equal(new Set(data.map(x=>x.id)).size,13);
 assert.ok(Math.abs(a.outputs.get('SWELL')-18084942.999690052)<1e-6);
 assert.equal(read('SWELL/2026-12').length,2);
 assert.ok(data.every(x=>x.url.includes(x.id)));
 assert.ok(!data.some(x=>x.id.startsWith('0x3b1e68a3')||x.id.startsWith('0x7b041eea')));
 assert.ok(data.some(x=>x.id.startsWith('0xd56a0caa')));
});

test('SKY extension preserves the eight observed outcomes and separates the next trade',()=>{
 const p=projects.find(x=>x.symbol==='SKY');
 const rows=p.months.flatMap(m=>read('SKY/'+m.key)).map(decode);
 const next=rows.filter(e=>e.block>26680597&&e.block<=26682194);
 assert.equal(rows.filter(e=>e.block<=26680597).length,21332);
 assert.equal(next.length,9);
 assert.equal(summarize(next,p,'direct').payments.get('USDS'),29700);
 assert.equal(next[0].id,'0xd7651882b68ad0e7358750316728880972b92c0090dcea0a198fdafde4c324f4');
 assert.ok(next[0].note.includes('晚 60 秒'));
 assert.ok(next[5].note.includes('晚 12 秒'));
 assert.equal(next[8].block,26682145);
 assert.ok(p.path.includes('9 笔在首个时隙'));
});
