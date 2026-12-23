// The curated list is deliberately separate from the growing research archive.
export function confirmedProjects(projects,entries,screen) {
  return projects.filter(p=>Object.hasOwn(screen.assets,p.ticker) &&
    entries.get(p.ticker)?.counts?.direct>0 && entries.get(p.ticker).chain===screen.assets[p.ticker].chain
  ).map(p=>{
    const a=screen.assets[p.ticker];
    const newer=p.market?.market_cap>0 && p.market.last_updated>a.market.last_updated;
    if(newer && a.id) return p;
    const source={kind:'market',provider:'CoinGecko',url:'https://www.coingecko.com/en/coins/'+a.id,
      response_path:'../data/confirmed-quotes.json',latest_observation:a.market.last_updated};
    const info=a.id?'CoinGecko · 按链和合约地址核对。':'尚无按合约地址核实的流通市值。';
    return {...p,market:{...p.market,...a.market},
      catalog_metrics:{...p.catalog_metrics,market_note:info+' '+a.address},
      data_sources:[...(a.id?[source]:[]),...(p.data_sources||[]).filter(x=>x.kind!=='market')]};
  });
}
export function renderPerps(el,screen,projects){
  const fmt=x=>x==null?'—':Math.round(x).toLocaleString('en-US');
  const pct=x=>(x>0?'+':'')+Number(x.toFixed(5))+'%';
  const rows=projects.flatMap(p=>screen.assets[p.ticker].perps);
  const stamp=new Date(screen.asOf).toISOString().slice(0,16).replace('T',' ');
  const safe=s=>String(s).replace(/[&<>"']/g,x=>'&#'+x.charCodeAt(0)+';');
  el.innerHTML=`<summary>永续与现货对照　<span>${new Set(rows.map(x=>x.symbol)).size} 个有永续 · ${projects.length} 个已核回购　${stamp} UTC</span></summary>
    <p>Binance、Hyperliquid、Bybit 和 OKX 的标准合约快照，独立于基本面观察窗口。仅比较 USDT 报价主合约。其余项目在本次范围内未查到永续。</p>
    <div class="table-wrap"><table><thead><tr><th>代币 / 交易所</th><th>24h 成交额</th><th>价差 bp</th><th>买 / 卖深度 ±10 bp</th><th>最近结算</th><th>7 天累计</th><th>30 天累计</th><th>现货对冲基差 bp</th><th>约 1 万 U 基差 bp</th></tr></thead>
    <tbody>${rows.map(x=>`<tr><th scope="row"><a href="#buybacks/${safe(x.symbol)}">${safe(x.symbol)}</a> · ${safe(x.venue)}</th>
    <td>${fmt(x.volume24)}</td><td>${x.spreadBP}</td><td>${fmt(x.bid10)} / ${fmt(x.ask10)}</td>
    <td>${pct(x.lastPct)} / ${x.intervalH}h</td>${[x.funding7Pct,x.funding30Pct].map(v=>`<td class="${v<0?'neg':'pos'}">${pct(v)}</td>`).join('')}
    <td>${x.entryBP}</td><td>${x.entry10kBP??'—'}</td></tr>`).join('')}</tbody></table></div>
    <p>成交额、深度约合美元。正费率表示空头收款。基差按永续买一 ÷ Binance 现货卖一 − 1 计算，1 万 U 档按两腿等币量逐档估算。100 bp = 1%。盘口相差数秒，未扣费用，不能视为成交承诺。</p>
    <p>Binance 现货　${screen.spots.map(x=>safe(x.symbol)+' 买一 / 卖一 '+x.bid+' / '+x.ask+' · 24h $'+fmt(x.volume24)).join('　｜　')}</p>
    <p><a href="../outputs/perp-14/perps.csv" download>盘口与基差 CSV</a>　<a href="../outputs/perp-14/funding.csv" download>资金费结算明细</a>　<a href="../outputs/perp-14/universe.csv" download>14 币合约对照</a></p>`;
}
