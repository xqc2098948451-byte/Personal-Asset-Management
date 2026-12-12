"""Round 3.8 post-trade observations. Publish via round3_8_report.py."""
import json
import math
import xml.etree.ElementTree as ET
from dataclasses import replace
from functools import lru_cache
from itertools import product

import round3_7 as r
from round3 import series, SHOCK
from round3_3 import RATE, SPREAD, JOINT

DESIGNS = (
    ('Conservative', 30, (30, 40, 30), 'Short', 9),
    ('Balanced', 55, (25, 40, 35), 'Short', 9),
    ('Aggressive', 80, (25, 40, 35), 'Long', 8),
)
BUCKETS = ('allocation.equity', 'allocation.bond', 'allocation.gold',
           'equity.sp500', 'equity.nasdaq100', 'equity.china_low_vol_dividend')
SIDES = ('lower', 'upper')
MONTHS = (3, 6, 12, 24, 36, 60, 84, 120)
CURVES = dict(CYCC000=.5, CYCC021=.2, CYCC023=.1, CYCC024=.1, CYCC84A=.1)
FIXTURES = r.ROOT.parents[2]/'backend/tests/market/fixtures/weighted_yield'
DATE = '2026-11-02'


def fingerprints():
    files = [r.ROOT/'engine'/f'round3_8{x}.py' for x in ('', '_report')]
    return {**r.fingerprints(), **{p.name: r.digest(p) for p in
            files + sorted(FIXTURES.glob('CYCC*-20261102*.json'))}}


def dot(x, y):
    return sum(a*b for a, b in zip(x, y, strict=True))


def curves():
    result = []
    for code in CURVES:
        path = FIXTURES/f'{code}-20261102.json'
        meta = json.loads(path.with_suffix('.manifest.json').read_text(encoding='utf8'))
        url = meta['request_url']
        if (r.digest(path) != meta['body_sha256'] or f'bondType={code}&' not in url
                or f'interestRateDate={DATE}&' not in url or 'maturityYield=1' not in url):
            raise ValueError(path)
        root = ET.fromstring(json.loads(path.read_text(encoding='utf8'))['data']['dataXml'])
        axis = {a.attrib['xid']: float(a.text) for a in root.find('xaxis')}
        points = {axis[a.attrib['xid']]: float(a.text)/100 for a in root.find('graphs/graph')}
        result.append([points[m/12] for m in MONTHS])
    return result


def benchmark(profile, grid):
    weights = r.PROFILES[profile]
    yields = [dot(CURVES.values(), col) for col in zip(*grid, strict=True)]
    # Annual par bonds, simple discount for sub-year bills.
    durations = [t/(1+t*y) if t < 1 else (1-(1+y)**(-t))/y
                 for m, y in zip(MONTHS, yields) for t in [m/12]]
    sleeves = []
    for d in RATE:
        j = next(i for i, v in enumerate(durations) if v >= d)
        if not j:
            raise ValueError('Unbracketed sleeve')
        share = (d-durations[j-1])/(durations[j]-durations[j-1])
        w = [0.]*len(MONTHS)
        w[j-1], w[j] = 1-share, share
        sleeves.append(w)
    tenor = [round(dot(weights, col), 6) for col in zip(*sleeves)]
    k = tenor.index(max(tenor))
    tenor[k] = round(tenor[k]+1-sum(tenor), 6)
    return dict(tenor=dict(zip(MONTHS, tenor)), curve=CURVES,
                target_years=dot(weights, RATE), duration_years=dot(tenor, durations),
                ytm=dot(tenor, yields), by_curve={c: dot(tenor, row) for c, row in zip(CURVES, grid)},
                sleeve_rates=[[dot(w, row) for w in sleeves] for row in grid])


@lru_cache
def sleeves(window, profile, case):
    # Within each quarter the index owns fixed units. Turnover costs scale all equally.
    quarter = None
    result = []
    for day, _, short, med, long in series(window):
        q = day.year, (day.month-1)//3
        prices = (short, med, long)
        if day >= SHOCK:
            if case == 'joint':
                prices = tuple(x*(1-d*JOINT[0]-s*JOINT[1])
                               for x, d, s in zip(prices, RATE, SPREAD))
            elif case == 'fx':
                prices = short, med, long*.85
        if q != quarter:
            units = [w/x for w, x in zip(r.PROFILES[profile], prices)]
            quarter = q
        nav = dot(units, prices)
        result.append(tuple(u*x/nav for u, x in zip(units, prices)))
    return result


def stats(values):
    v = sorted(values)
    def q(p):
        i = (len(v)-1)*p/100
        return v[int(i)]+(i-int(i))*(v[math.ceil(i)]-v[int(i)])
    return dict(min=v[0], **{f'P{p}': q(p) for p in (1, 10, 50, 90, 95, 99)}, max=v[-1])


def drift(values, targets):
    equity = sum(values[:3])
    shares = [x/sum(values) for x in (equity, *values[3:])] + [x/equity for x in values[:3]]
    for x, t in zip(shares, targets, strict=True):
        delta = 100*x-t
        yield max(0., -5-delta)
        yield max(0., delta-5)


DRIFTS = [f'{b}.{s}' for b in BUCKETS for s in SIDES]
FIELDS = ['duration', 'strategic_duration', 'spread_bp', 'low_bp', 'high_bp', *DRIFTS]


def replay(design, limit, window, case, bench):
    tier, e, mix, profile, months = design
    targets = (e, 90-e, 10, *mix)
    s = replace(r.settings_for(limit), reserve_months=months)
    weights = sleeves(window, profile, case)
    columns = {k: [] for k in FIELDS}
    queued = []

    def observe(i, values, reserve, queue):
        w = weights[i]
        bond = values[3]
        combined = [(bond*x+extra)/(bond+reserve) for x, extra in zip(w, (reserve, 0, 0))]
        spreads = [10000*(dot(combined, rates)-bench['ytm']) for rates in bench['sleeve_rates']]
        row = (dot(combined, RATE), dot(w, RATE), spreads[0], min(spreads), max(spreads),
               *drift(values, targets))
        for col, value in zip(columns.values(), row, strict=True):
            col.append(value)
        queued.append(sum(queue[:2]) >= r.MIN_ORDER)

    result = r.ledger(r.quotes(window, profile, case), r.policy_for(design, r.PARK),
                      s, True, case == 'S2', (), observe)
    if len(queued) != len(weights):
        raise ValueError('Misaligned dates')
    dates = series(window)
    row = dict(tier=tier, limit=limit, window=window, case=case, start=str(dates[0][0]),
               end=str(dates[-1][0]), days=len(queued), queued_days=sum(queued),
               completion=result['queue_completion_days'], us_max=result['us_max'],
               annual_twr=result['annual_twr'])
    for name, col in columns.items():
        row.update({name+'_'+k: v for k, v in stats(col).items()})
    return row, columns, queued


def summarize(bench, columns, queued):
    summary = {k: stats(v) for k, v in columns.items()}
    d = summary['duration']
    lower = math.floor(d['P10']*100)/100
    upper = math.ceil(d['P90']*100)/100
    rec = {'bond.duration.target': round(d['P50'], 4), 'bond.duration.lower': lower,
           'bond.duration.upper': upper,
           'bond.duration.lower_tolerance': max(0, math.ceil((lower-d['P1'])*100))/100,
           'bond.duration.upper_tolerance': max(0, math.ceil((d['P99']-upper)*100))/100,
           'bond.ytm.lower_tolerance': max(1, math.ceil(-summary['low_bp']['P1']))/10000,
           'bond.ytm.upper_tolerance': max(1, math.ceil(summary['high_bp']['P99']))/10000}
    for group in ('tenor', 'curve'):
        rec.update({f'bond.benchmark.{group}.{k}': v for k, v in bench[group].items()})
    red = [False]*len(queued)
    rates = {}
    for key in DRIFTS:
        tolerance = max(.5, math.ceil(summary[key]['P99']*2)/2)
        rec[key+'_tolerance'] = tolerance/100
        flags = [x > tolerance for x in columns[key]]
        red = [a or b for a, b in zip(red, flags)]
        rates[key] = sum(flags)/len(red)
    return dict(days=len(red), queued_days=sum(queued), benchmark=bench, stats=summary,
                parameters=rec, red_rates=rates, any_drift_red=sum(red)/len(red),
                queued_red_days=sum(a and b for a, b in zip(red, queued)))


def compute():
    before = fingerprints()
    grid = curves()
    rows, metrics = [], {}
    for design in DESIGNS:
        bench = benchmark(design[3], grid)
        pooled = {k: [] for k in FIELDS}
        mature = {k: [] for k in FIELDS}
        base = {k: [] for k in FIELDS}
        mature_flags = []
        queued = []
        for limit, window in product(r.LIMITS, r.CORE):
            for case in r.paths(window, r.PROFILES[design[3]]):
                row, columns, flags = replay(design, limit, window, case, bench)
                rows.append(row)
                queued.extend(flags)
                start = row['completion'] or len(flags)
                mature_flags.extend(flags[start:])
                for k in pooled:
                    pooled[k].extend(columns[k])
                    mature[k].extend(columns[k][start:])
                    if case == 'base':
                        base[k].extend(columns[k])
        info = metrics[design[0]] = summarize(bench, pooled, queued)
        info['base_stats'] = {k: stats(v) for k, v in base.items()}
        info['after_initial_queue'] = summarize(bench, mature, mature_flags)
    if fingerprints() != before:
        raise RuntimeError('Inputs changed')
    return dict(sha256=before, rows=rows, metrics=metrics)
