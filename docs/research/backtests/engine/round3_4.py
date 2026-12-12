"""Round 3.4 paired joint calibration. Run round3_4_report.py to publish."""
import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache
from itertools import product

from interval_runner import ROOT, PRESETS, N, SEED, digest, quantiles
from simulator import Policy, simulate
from round3 import CORE, LOCAL, STOP, fx_shock, scenario, series
from round3_3 import TARGETS, MIXES, LIMITS, PROFILES, FIELDS, stressed, inputs

SOURCE = ROOT.parents[2]/'backend/pam/strategy/presets.py'
PRIOR = ROOT/'runs/20261212-171944-round3_3-subbuckets-duration/config.json'
BASES = (2, 3, 5, 7, 11, 13, 17)
THRESHOLD = .01


def production():
    tree = ast.parse(SOURCE.read_text(encoding='utf-8-sig'))
    raw = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
               and n.targets[0].id == 'PRESETS')
    return {t: (tuple(x/100 for x in a), tuple(x/100 for x in b), m)
            for t in TARGETS for a, b, m in [raw[t.upper()]]}


PROD = production()


def hashes():
    return {**inputs(), **{p.name: digest(p) for p in (SOURCE, ROOT/'engine/round3_4.py',
                                                       ROOT/'engine/compare_runs.py')},
            'prior_config': digest(PRIOR)}


def radical(index, base):
    value, step = 0., 1.
    while index:
        index, digit = divmod(index, base)
        step /= base
        value += digit*step
    return value


@lru_cache
def samples(tier):
    bounds = PRESETS[tier]
    result = {}
    for i in range(1, N+1):
        params = []
        for j, base in zip((3, 4, 5, 6, 9, 10, 11), BASES, strict=True):
            low, high = bounds[j]
            u = radical(SEED+i, base)
            params.append(low+int(u*(high-low+1)) if j in (5, 11)
                          else (low+u*(high-low))/100)
        result[i] = Policy(TARGETS[tier], tuple(a/100 for a, _ in bounds[:3]),
                           *params[:4], None, 0., *params[4:])
    return result


def variants(tier):
    for mix, profile in product(MIXES, PROFILES):
        yield mix, profile
    yield 'Mix_UserHigh', 'Prod_'+tier


def jobs():
    for window, limit, tier in product(CORE, LIMITS, TARGETS):
        for mix, profile in variants(tier):
            yield tier, window, limit, mix, profile


@lru_cache(maxsize=32)
def paths(window, weights):
    data = series(window)
    rows = {'base': stressed(data, weights, False)}
    if window in LOCAL:
        rows.update(joint=stressed(data, weights, True),
                    fx=stressed(fx_shock(data, -.15), weights, False))
        rows['S2'] = rows['base']
    return rows


def group(job):
    tier, window, limit, mix, profile = job
    prod = profile.startswith('Prod_')
    target, weights, months = PROD[tier] if prod else (TARGETS[tier], PROFILES[profile], 6)
    settings = replace(scenario(limit), reserve_months=months)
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
    with ProcessPoolExecutor(max_workers=12) as pool:
        groups = list(pool.map(group, jobs()))
    if hashes() != before:
        raise RuntimeError('Inputs changed')
    return dict(sha256=before, groups=groups)
