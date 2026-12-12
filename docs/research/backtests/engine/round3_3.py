"""Round 3.3 fixed strategic targets with paired Mode A tactical parameters."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime
from functools import lru_cache
from itertools import product

from round3 import (ROOT, CORE, LOCAL, SHOCK, COST, SEED, N, hashes, digest, policies,
                    series, proxy, barbell, quarterly, scenario, simulate, quantiles)

TARGETS = {'Conservative': (.25, .65, .10), 'Balanced': (.50, .40, .10),
           'Aggressive': (.70, .20, .10)}
MIXES = {'Mix_LowQDII': (.35, .15, .50), 'Mix_Balanced': (.45, .20, .35),
         'Mix_UserHigh': (.50, .25, .25)}
LIMITS = (100, 300, 1000)
LV = '2019_2026_dividend_lv'
WINDOWS_A = (CORE[0], CORE[2], LOCAL[0], LV)
PROFILES = {'Short': (.65, .25, .10), 'Medium': (.50, .35, .15), 'Long': (.35, .35, .30)}
RATE = (.5, 4., 7.5)
SPREAD = (0., 4., 7.5)
JOINT = (.015, .01)
FIELDS = ('final_cny', 'annual_twr', 'max_drawdown')


def sensitivity(weights):
    rate, spread = [sum(w*d for w, d in zip(weights, vector)) for vector in (RATE, SPREAD)]
    return dict(rate_duration=rate, spread_duration=spread, rate_loss=rate*JOINT[0],
                spread_loss=spread*JOINT[1], joint_loss=rate*JOINT[0]+spread*JOINT[1])


def stressed(data, weights, joint):
    # Permanent level shift gives one mark-to-market loss before quarterly turnover.
    if joint:
        factors = [1-r*JOINT[0]-s*JOINT[1] for r, s in zip(RATE, SPREAD)]
        data = [(day, p, *(x*f for x, f in zip(q, factors))) if day >= SHOCK
                else (day, p, *q) for day, p, *q in data]
    short, med, long = weights
    return quarterly(data, short, med/(med+long))


@lru_cache(maxsize=24)
def path(window, profile=None, joint=False):
    data = proxy()[1] if window == LV else series(window)
    if profile is None:
        return barbell(data, .5, 0)
    if profile == 'Cash':
        return [(d, [*p[:3], 1., p[4]]) for d, p, *_ in data]
    return stressed(data, PROFILES[profile], joint)


class Crisis:
    """Track calendar 2008 TWR from last 2007 close, retaining W1 holdings."""
    def __init__(self, savings):
        self.savings = savings
        self.nav = self.high = 1.
        self.dd = 0.
        self.month = self.previous = None

    def append(self, row):
        day = row['day']
        if day[:4] == '2008':
            flow = self.savings if day[:7] != self.month else 0
            self.nav *= (row['worth']-flow)/self.previous
            self.high = max(self.high, self.nav)
            self.dd = max(self.dd, 1-self.nav/self.high)
        self.month, self.previous = day[:7], row['worth']


def jobs():
    for args in product(TARGETS, WINDOWS_A, LIMITS, MIXES):
        yield ('A', *args)
    for tier, window, profile in product(TARGETS, LOCAL, PROFILES):
        yield ('B', tier, window, 1000, profile)
    for tier in TARGETS:
        yield ('GFC', tier, CORE[0], 1000, None)


def group(job):
    part, tier, window, limit, variant = job
    s = scenario(limit)
    mix = variant if part == 'A' else 'Mix_Balanced'
    fields = FIELDS
    if part == 'A':
        paths = {'hold': path(window)}
    elif part == 'B':
        paths = {'base': path(window, variant), 'joint': path(window, variant, True)}
    else:
        paths = {k: path(window, k) for k in ('Cash', *PROFILES)}
        fields += ('twr_2008', 'maxdd_2008')
    pairs = []
    for i, p in policies(tier).items():
        hold = replace(p, targets=TARGETS[tier], equity_weights=MIXES[mix], tp=None, backflow=0.)
        pair = dict(sample_id=i)
        for name, rows in paths.items():
            trace = Crisis(s.savings) if part == 'GFC' else None
            r = simulate(rows, hold, s, diagnostics=True, trace=trace)
            if r['sales'] or r['backflow_cny']:
                raise AssertionError('Mode A sold')
            result = pair[name] = {k:r[k] for k in FIELDS}
            if trace:
                result.update(twr_2008=trace.nav-1, maxdd_2008=trace.dd)
            if part == 'A':
                result['queue_completion_days'] = r['queue_completion_days']
        if part != 'A':
            ref = 'base' if part == 'B' else 'Cash'
            for name in paths:
                if name != ref:
                    pair[name+'-'+ref] = {k:pair[name][k]-pair[ref][k] for k in fields}
        pairs.append(pair)
    summary = {key:{k:quantiles([p[key][k] for p in pairs]) for k in fields}
               for key in pairs[0] if key != 'sample_id'}
    if part == 'A':
        days = [p['hold']['queue_completion_days'] for p in pairs]
        # Right-censored observations rank after all observed sessions.
        summary['cleared'] = sum(d is not None for d in days)
        q = quantiles([d or len(rows)+1 for d in days])
        summary['queue_completion_days'] = {k:v if (N-1)*int(k[1:])/100 <= summary["cleared"]-1 else None for k,v in q.items()}
    return dict(part=part, tier=tier, window=window, limit=limit, variant=variant,
                start=str(rows[0][0]), end=str(rows[-1][0]), days=len(rows),
                summary=summary, pairs=pairs)


def inputs():
    return {**hashes(), 'round3_3.py':digest(ROOT/'engine/round3_3.py')}


def compute():
    before = inputs()
    with ProcessPoolExecutor(max_workers=10) as pool:
        groups = list(pool.map(group, jobs()))
    if inputs() != before:
        raise RuntimeError('Inputs changed')
    return dict(sha256=before, groups=groups)

