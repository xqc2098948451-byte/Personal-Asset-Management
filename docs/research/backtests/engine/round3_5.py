"""Round 3.5 independent daily QDII caps. Publish with round3_5_report.py."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product

from round3_4 import (ROOT, SOURCE, TARGETS, PROD, PROFILES, CORE, LOCAL, STOP, FIELDS,
                      MIXES as PRIOR_MIXES, samples, paths, scenario, inputs, digest, quantiles)
from simulator import simulate

MIXES = {**PRIOR_MIXES, 'Mix_NdxTilted': (.25, .35, .40), 'Mix_NdxHeavy': (.30, .40, .30)}
LIMITS = {'100_300': (100, 300), '100_500': (100, 500), '300_1000': (300, 1000)}


def settings_for(limit):
    caps = LIMITS[limit]
    return replace(scenario(sum(caps)), bucket_limits=caps)


def hashes():
    sources = (SOURCE, ROOT/'engine/round3_4.py', ROOT/'engine/round3_5.py')
    return {**inputs(), **{p.name: digest(p) for p in sources}}


def variants(tier):
    for mix, profile in product(MIXES, PROFILES):
        yield mix, profile
    yield 'Mix_UserHigh', 'Prod_'+tier


def jobs():
    for window, limit, tier in product(CORE, LIMITS, TARGETS):
        for mix, profile in variants(tier):
            yield tier, window, limit, mix, profile


def group(job):
    tier, window, limit, mix, profile = job
    prod = profile.startswith('Prod_')
    target, weights, months = PROD[tier] if prod else (TARGETS[tier], PROFILES[profile], 6)
    settings = replace(settings_for(limit), reserve_months=months)
    rows = paths(window, weights)
    base = rows['base']
    if window in LOCAL:
        emergency = next(d for d, _ in base if (d.year, d.month) == STOP[2])
        stop = replace(settings, income_stop=STOP, short_haircut=.02)
    pairs = []
    for i, p in samples(tier).items():
        policy = replace(p, targets=target, equity_weights=MIXES[mix],
                         lower=tuple(round(x-.05, 4) for x in target) if prod else p.lower)
        pair = dict(sample_id=i)
        for name, path in rows.items():
            s2 = name == 'S2'
            r = simulate(path, policy, stop if s2 else settings, diagnostics=True,
                         expenses={emergency: 10000} if s2 else None)
            if r['sales'] or r['backflow_cny']:
                raise AssertionError('Mode A sold')
            result = pair[name] = {k: r[k] for k in FIELDS}
            if s2:
                result.update({k: r[k] for k in ('unpaid_cny', 'survival_breach_days',
                                                 'haircut_cny', 'recovered')})
            if name == 'base':
                result['queue_completion_days'] = r['queue_completion_days']
            else:
                pair[name+'-base'] = {k: result[k]-pair['base'][k] for k in FIELDS}
        pairs.append(pair)
    summary = {name: {k: quantiles([p[name][k] for p in pairs]) for k in FIELDS}
               for name in pairs[0] if name != 'sample_id'}
    summary['cleared'] = sum(p['base']['queue_completion_days'] is not None for p in pairs)
    return dict(tier=tier, window=window, limit=limit, mix=mix, profile=profile,
                start=str(base[0][0]), end=str(base[-1][0]), days=len(base),
                summary=summary, pairs=pairs)


def compute():
    before = hashes()
    with ProcessPoolExecutor(max_workers=14) as pool:
        groups = list(pool.map(group, jobs()))
    if hashes() != before:
        raise RuntimeError('Inputs changed')
    return dict(sha256=before, groups=groups)
