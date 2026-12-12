"""Run both matrices with python docs/research/backtests/engine/round3.py."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import date, datetime
from functools import lru_cache
from itertools import product

from interval_runner import ROOT, PRESETS, N, SEED, FIELDS, digest, quantiles
from round2 import WINDOWS, STOP, samples, series, barbell
from round2_6 import WINDOWS as PEAKS
from round2_7 import scenario
from simulator import simulate

CORE = list(WINDOWS)[:5]
LOCAL = CORE[3:]
LIMITS = (300, 1000)
SHOCK = date(2022, 1, 4)
DURATION = (5, 8)
COST = .0005
METRICS = ('final_cny','annual_twr','max_drawdown','max_underwater_days','depleted_sessions')
SHOCKS = {'base':(0,0), 'rate':(.015,0), 'spread':(0,.01), 'joint':(.015,.01)}
SUFFIX = ('round3_1-three-tiers-matrix','round3_2-stress-barbell-wf')


@lru_cache
def policies(tier):
    return {i:p for i,p,_,_ in samples(PRESETS[tier])}


def quarterly(data, short, med, cost=COST, rate=0., spread=0.):
    """Mark sleeves to market before trading. Charge one-way turnover at quarter change."""
    weights = (short,(1-short)*med,(1-short)*(1-med))
    holdings = weights
    result = []
    for i,(day,p,*quotes) in enumerate(data):
        if i:
            prev,_,*old = data[i-1]
            holdings = [h*x/y for h,x,y in zip(holdings,quotes,old)]
            if prev < SHOCK <= day:
                for j,d in enumerate(DURATION,1):
                    holdings[j] *= 1-d*(rate+spread)
            if (day.year,(day.month-1)//3) != (prev.year,(prev.month-1)//3):
                nav = sum(holdings)
                traded = sum(abs(h-nav*w) for h,w in zip(holdings,weights))/2
                holdings = [(nav-cost*traded)*w for w in weights]
        result.append((day,[*p[:3],sum(holdings),p[4]]))
    return result


def fx_shock(data, move):
    # CNY-listed US equity ETFs already reflect FX. Shock only incremental exposure.
    return [(d,[p[0]*f,p[1]*f,*p[2:]],s,m,l*f)
            for d,p,s,m,l in data for f in (1+move if d >= SHOCK else 1.,)]


def proxy():
    raw = json.loads((ROOT/'data/market_data.json').read_text(encoding='utf-8-sig'))
    lv = dict(raw['dividend_lv']['rows'])
    common = [row for row in series(LOCAL[0]) if row[0].isoformat() in lv and row[0].year >= 2019]
    alt = [(d,[*p[:2],lv[d.isoformat()],*p[3:]],s,m,l) for d,p,s,m,l in common]
    return common,alt


def folds(start=2002, end=2026):
    for year in range(start,end-5):
        yield (f'{year}-01-01',f'{year+4}-12-31'), (f'{year+5}-01-01',f'{year+6}-12-31')


def jobs():
    for tier,window,limit in product(PRESETS,CORE,LIMITS):
        yield ('A',tier,window,limit)
    for tier,window,limit in product(('Aggressive','Conservative'),PEAKS,LIMITS):
        yield ('B',tier,window,limit)
    for window,short,med in product(LOCAL,(.4,.5,.6),(.75,.5,.25)):
        yield ('C','Conservative',window,1000,short,med)
    for tier in PRESETS:
        for window in LOCAL:
            yield ('FX',tier,window,1000)
        yield ('Proxy',tier,'2019_2026',1000)
        yield ('S2',tier,LOCAL[1],1000)
        for train,test in folds():
            yield ('WF',tier,'W',1000,train,test)


def evaluate(rows,p,s,**kwargs):
    r = simulate(rows,p,s,diagnostics=True,**kwargs)
    return {k:r[k] for k in METRICS+('underwater_at_end','accelerated','unpaid_cny',
            'haircut_cny','survival_breach_days','recovered','draws') if k in r}


def group(job):
    part,tier,window,limit,*args = job
    s = scenario(limit)
    extra = {}
    options = {}
    if part == 'B':
        data = series('W' if window.startswith('Peak1') else 'R',PEAKS[window])
        if (str(data[0][0]),str(data[-1][0])) != PEAKS[window]:
            raise ValueError(window)
        if not window.startswith('Peak1'):
            options['cash_index'] = [r[2] for r in data]
    elif part == 'Proxy':
        data,alt = proxy()
    elif part == 'WF':
        train,test = args
        training = barbell(series('W',train),.5,0)
        data = series('W',test)
        assert training[-1][0] < data[0][0]
        extra.update(train=train,test=test,train_start=str(training[0][0]),train_end=str(training[-1][0]))
    else:
        data = series(window)
    rows = barbell(data,.5,0)
    cases = {'A':(rows,s)}
    contrasts = []
    if part in ('A','WF'):
        cases = {'Pure100':(rows,s),'A':(rows,s)}
        contrasts = [('A','Pure100')]
        if part == 'A':
            cases['B'] = rows,s
            contrasts += [('B','Pure100'),('B','A')]
    elif part == 'B':
        cases = {'P0':(rows,s),'P1':(rows,replace(s,entry_months=12))}
        contrasts = [('P1','P0')]
    elif part == 'C':
        extra.update(short=args[0],med_fraction=args[1])
        cases = {k:(quarterly(data,*args,rate=r,spread=b),s) for k,(r,b) in SHOCKS.items()}
    elif part == 'FX':
        cases = {'base':(rows,s), **{k:(barbell(fx_shock(data,f),.5,0),s)
                                     for k,f in [('USD+15%',.15),('USD-15%',-.15)]}}
    elif part == 'Proxy':
        cases = {'dividend':(rows,s),'dividend_lv':(barbell(alt,.5,0),s)}
        contrasts = [('dividend_lv','dividend')]
    elif part == 'S2':
        emergency = next(d for d,_ in rows if (d.year,d.month)==STOP[2])
        options['expenses'] = {emergency:10000}
        cases = {f'B{m}':(rows,replace(s,income_stop=STOP,reserve_months=m,short_haircut=.02))
                 for m in (6,8)}
        contrasts = [('B8','B6')]
    if 'base' in cases:
        contrasts = [(k,'base') for k in cases if k!='base']
    pairs = []
    scores = {}
    fields = METRICS + (('unpaid_cny','haircut_cny','survival_breach_days') if part=='S2' else ())
    for i,p in policies(tier).items():
        hold = replace(p,tp=None,backflow=0.)
        pure = replace(hold,tact_split=0.)
        if part == 'WF':
            fit = evaluate(training,pure,s)
            scores[i] = fit['annual_twr']-fit['max_drawdown']
        pair = dict(sample_id=i)
        for key,(path,settings) in cases.items():
            policy = {'Pure100':pure,'B':p}.get(key,hold)
            pair[key] = evaluate(path,policy,settings,**options)
        pair['delta'] = {a+'-'+b:{k:pair[a][k]-pair[b][k] for k in fields} for a,b in contrasts}
        pairs.append(pair)
    if scores:
        chosen = max(scores,key=scores.get)
        extra.update(train_scores=scores,selected_id=chosen,selected=pairs[chosen-1])
    summary = {name:{k:quantiles([(r if name in cases else r['delta'])[name][k]
                                  for r in pairs]) for k in fields}
               for name in [*cases,*pairs[0]['delta']]}
    return dict(part=part,tier=tier,window=window,limit=limit,start=str(data[0][0]),
                end=str(data[-1][0]),days=len(data),summary=summary,pairs=pairs,**extra)


def hashes():
    paths = [ROOT/'engine'/f'{name}.py' for name in ('round3','round3_report','round2','round2_6','round2_7',
                                                      'interval_runner','simulator')]
    return {p.name:digest(p) for p in paths+sorted((ROOT/'data').glob('*.json'))}


def compute():
    before = hashes()
    with ProcessPoolExecutor(max_workers=10) as pool:
        groups = list(pool.map(group,jobs()))
    if hashes()!=before:
        raise RuntimeError('Inputs changed')
    return dict(sha256=before,groups=groups)


def monotonicity(groups):
    by_test = {}
    for g in groups:
        if g['part']=='WF':
            by_test.setdefault(g['start'],{})[g['tier']] = g
    results = []
    for start,tiers in by_test.items():
        for method,mode in product(('selected','median'),('Pure100','A')):
            def value(tier,key):
                g = tiers[tier]
                if method=='selected':
                    return g['selected'][mode][key]
                return g['summary'][mode][key]['P50']
            returns = [value(t,'annual_twr') for t in PRESETS]
            risks = [value(t,'max_drawdown') for t in PRESETS]
            results.append(dict(start=start,end=tiers['Balanced']['end'],method=method,mode=mode,
                                returns=returns,risks=risks,return_order=returns==sorted(returns),
                                risk_order=risks==sorted(risks),
                                joint=returns==sorted(returns) and risks==sorted(risks)))
    return results


def configuration(index,sha):
    config = dict(sha256=sha,base=asdict(scenario(1000)),fee='A_LowFee',queue_yield=.02,
                  barbell=[.5,.25,.25],riding_alpha=0,seed=SEED,samples=N,
                  sampling='shuffled strata with constrained gold; savings and short fixed unless overridden',
                  fields=FIELDS,bounds_percent_or_days=PRESETS,
                  policies={t:[dict(sample_id=i,policy=asdict(p)) for i,p in policies(t).items()]
                            for t in PRESETS},
                  modes=dict(Pure100='A with tact_split=0',A='tp=None, backflow=0',B='sampled'),
                  windows={w:WINDOWS[w] for w in (CORE if index==0 else LOCAL)})
    if index==0:
        config.update(limits=LIMITS,peaks=PEAKS,peak_mode='A',
                      entry_months={'P0_LumpSum':1,'P1_Staged12M_Accel':12})
    else:
        config.update(mode='A except WF',shock_day=str(SHOCK),duration=DURATION,
                      quarterly_cost=COST,short_shares=[.4,.5,.6],medium_fractions=[.75,.5,.25],
                      rate_spread=SHOCKS,fx_usdcny=[-.15,.15],fx_assets=['sp500','nasdaq100','IEF'],
                      proxies=['dividend','dividend_lv'],income_stop=STOP,reserve_months=[6,8],
                      emergency_cny=10000,emergency_month=STOP[2],short_haircut=.02,
                      walk_forward=list(folds()),selection='maximize train Pure100 annual_twr - max_drawdown')
    return config


def main():
    from round3_report import report
    result = compute()
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    entries = []
    for index,suffix in enumerate(SUFFIX):
        groups = [g for g in result['groups'] if (g['part'] in ('A','B')) == (index==0)]
        metrics = dict(groups=groups)
        if index:
            metrics['monotonicity'] = monotonicity(groups)
        body,title,size,summary = report(index,metrics)
        name = stamp+'-'+suffix
        folder = ROOT/'runs'/name
        folder.mkdir(exist_ok=False)
        for key,data in [('config',configuration(index,result['sha256'])),('metrics',metrics)]:
            (folder/f'{key}.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')
        (folder/'report.md').write_text(body,encoding='utf8')
        entries.append(f'|{title}|[{name}](runs/{name}/report.md)|{size}|{summary}|\n')
        print(folder)
    with (ROOT/'INDEX.md').open('a',encoding='utf8') as out:
        out.writelines(entries)


if __name__ == '__main__':
    main()
