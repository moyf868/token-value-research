import unittest
from scripts import catalog_metrics as metrics


class CatalogSnapshots(unittest.TestCase):
    def test_wallet_payments_reproduce_daily_ledger_and_stop_at_scanned_day(self):
        data = metrics.load(metrics.OUT/'overview.json')
        for name, (currency, start, end, _) in metrics.WALLET_PATHS.items():
            p = next(p for p in data['projects'] if p['ticker']==name)
            src = next(s for s in p['data_sources'] if s['kind']=='holders')
            proof = metrics.load(metrics.ROOT/'web'/src['response_path'])
            self.assertEqual(proof, metrics.wallet_daily(name, data['completed_day_cutoff_utc']))
            self.assertEqual(proof['currency'], currency.upper())
            self.assertFalse(proof['unpriced'])
            self.assertEqual([row[0] for row in proof['proof']],
                             list(metrics.dates(start, min(end, data['completed_day_cutoff_utc']))))
            full = metrics.wallet_daily(name, '2026-12-31')
            self.assertEqual(full['proof'][-1][0], end)
            self.assertLessEqual(max(full['trades']), end)
            self.assertEqual(sum(r[1] for r in proof['proof']), sum(map(len,proof['trades'].values())))

    def test_unpriced_payments_are_distinct_from_no_fills(self):
        for ticker, currency in [('COW','weth'), ('LINK','usdc')]:
            proof = metrics.price_payments(ticker,currency,'2026-12-17','2026-12-18',
                                           '',[],{'2026-12-17':[1,10,30]}, {})
            self.assertEqual(proof['unpriced'], [['2026-12-17',1,'10','30']])
            self.assertEqual(proof['proof'], [['2026-12-18',0,'0','0',None,0]])

    def test_frozen_inputs_and_direct_price_conversion(self):
        extras = metrics.load(metrics.OUT / 'overview.json')
        catalog = metrics.load(metrics.AMM / 'catalog.json')['projects']
        cutoff = extras['completed_day_cutoff_utc']
        for project in extras['projects']:
            meta = project['catalog_metrics']
            for source in project['data_sources'] + meta['supply']['sources'] + [meta['series']]:
                metrics.check_source(source)
            ticker = project['ticker']
            if ticker not in metrics.PATHS:
                continue
            item = next(p for p in catalog if p['symbol']==ticker)
            proof = next(s for s in project['data_sources'] if s['kind']=='holders')
            priced = metrics.load(metrics.ROOT/'web'/proof['response_path'])
            quote = next(s for s in project['data_sources'] if s['kind']=='quote')
            raw = metrics.load(metrics.ROOT/'web'/quote['response_path'])
            prices = {metrics.datetime.fromtimestamp(int(r['date']), metrics.timezone.utc).date().isoformat():r['prices']
                      for r in raw if r.get('prices')}
            self.assertEqual(priced, metrics.direct_daily(item, prices, cutoff))
            self.assertTrue(all(r[0]<=cutoff for r in priced['proof']))
            self.assertEqual(sum(r[1] for r in priced['proof']),
                             sum(1 for m in item['months'] for row in metrics.load(metrics.AMM/ticker/(m['key']+'.json'))
                                 if metrics.datetime.fromtimestamp(row[0],metrics.timezone.utc).date().isoformat()<=min(cutoff,metrics.PATHS[ticker][2])))

    def test_missing_quote_is_not_a_zero_or_a_one_dollar_substitution(self):
        t = next(p for p in metrics.load(metrics.AMM/'catalog.json')['projects'] if p['symbol']=='SKY')
        result = metrics.direct_daily(t, {}, '2024-11-15')
        self.assertEqual(result['proof'], [])

    def test_sdex_excludes_staking_and_rejects_incomplete_breakdowns(self):
        parts = {k:{'SMARDEX AMM':n} for k,n in zip(('Ethereum','Polygon','Arbitrum','Base','BSC'),[9,1,2,3,4])}
        data = {'totalDataChart':[[0,19]], 'totalDataChartBreakdown':[[0,parts]]}
        self.assertEqual(metrics.sdex_burn_budget(data), {'1970-01-01':10})
        del parts['Base']
        self.assertEqual(metrics.sdex_burn_budget(data), {})

    def test_refresh_reports_both_rosters_separately(self):
        base = metrics.load(metrics.DATA / 'dashboard-lite.json')
        ext = metrics.load(metrics.OUT / 'overview.json')
        original = {p['ticker'] for p in base['projects']}
        extra = {p['ticker'] for p in ext['projects']}
        self.assertFalse(original & extra)
        self.assertEqual(base['completed_day_cutoff_utc'], ext['completed_day_cutoff_utc'])
        self.assertEqual(original | extra, {p['symbol'] for p in metrics.load(metrics.AMM / 'catalog.json')['projects']})
