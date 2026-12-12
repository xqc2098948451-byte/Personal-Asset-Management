"""Round 3.6 paired reserve, equity and tactical experiments (Mode A)."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product
from pathlib import Path

from round3_4 import CORE, LOCAL, STOP, PROFILES, THRESHOLD, paths, samples, digest
from round3_5 import ROOT, LIMITS, MIXES, settings_for, hashes

from simulator import simulate

IDS = (1, 2, 3, 4, 5, 6, 7)
MIX = MIXES['Mix_NdxHeavy']
ARMS = {'Balanced': ('Short', 'Medium'), 'Aggressive': ('Medium', 'Long')}
MONTHS = {'Balanced': (6, 8, 9), 'Aggressive': (6, 5, 4)}
EMERGENCY = 10000
HAIRCUT = .02


def designs(tier):
    balanced = tier == 'Balanced'
    for equity, months in product((50,) if balanced else (70, 75, 80), MONTHS[tier]):
        yield f'E{equity}M{months}', months, dict(
            targets=(equity/100, (90-equity)/100, .1),
            lower=((equity-5)/100, (85-equity)/100, .05))
    if balanced:
        for split, floor, alpha, cool in product((5, 8, 10), (0, 5, 10), (10, 15, 20), (5, 10)):
            yield f'S{split}F{floor}A{alpha}C{cool}', 6, dict(
                tact_split=split/100, tact_cash_floor=floor/100,
                alpha=alpha/100, cooldown_days=cool)
    else:
        for split, alpha, trigger in product((5, 10, 15), (20, 30, 40), (8, 10, 12)):
            yield f'S{split}A{alpha}D{trigger}', 6, dict(
                tact_split=split/100, tact_cash_floor=0.,
                alpha=alpha/100, dd_trigger=-trigger/100)


class Budget:
    """Stream closing cash share of the marked tactical sleeve, without saving trades."""
    minimum = 1.

    def append(self, row):
        cash = row['cash']
        pool = cash + sum(row['positions']) + row['receivable']
        if pool:
            self.minimum = min(self.minimum, cash/pool)


def jobs():
    for tier, profiles in ARMS.items():
        yield from product([tier], profiles, LIMITS, CORE, IDS)


def group(job):
    tier, profile, limit, window, sample_id = job
    series = paths(window, PROFILES[profile])
    base = series['base']
    if window in LOCAL:
        emergency = next(d for d, _ in base if (d.year, d.month) == STOP[2])
    rows = []
    for variant, months, params in designs(tier):
        settings = replace(settings_for(limit), reserve_months=months)
        policy = replace(samples(tier)[sample_id], equity_weights=MIX, **params)
        cases = ['base']
        if window in LOCAL:
            cases.append('joint')
            if variant.startswith('E'):
                cases.append('S2')
        for case in cases:
            s2 = case == 'S2'
            scenario = replace(settings, income_stop=STOP, short_haircut=HAIRCUT) if s2 else settings
            budget = Budget() if case == 'base' else None
            r = simulate(series[case], policy, scenario, trace=budget, diagnostics=True,
                         expenses={emergency: EMERGENCY} if s2 else None)
            if r['sales'] or r['backflow_cny']:
                raise AssertionError('Unexpected Mode A sale')
            row = dict(tier=tier, profile=profile, limit=limit, window=window,
                       sample_id=sample_id, variant=variant, reserve_months=months,
                       equity=policy.targets[0], case=case, sessions=len(base),
                       **{k: r[k] for k in ('annual_twr', 'max_drawdown', 'queue_completion_days',
                                             'depleted_sessions', 'final_cny')})
            if budget:
                row['min_cash_ratio'] = budget.minimum
            if s2:
                due = sum(draw['due'] for draw in r['draws'])
                if due != len(STOP)*settings.monthly_expense + EMERGENCY:
                    raise ValueError('Incomplete S2')
                row.update(unpaid_cny=r['unpaid_cny'], due_cny=due, gap=r['unpaid_cny']/due)
            rows.append(row)
    return rows


def fingerprints():
    return {**hashes(), 'round3_6.py': digest(Path(__file__))}


def compute():
    before = fingerprints()
    with ProcessPoolExecutor(max_workers=12) as pool:
        rows = [r for batch in pool.map(group, jobs()) for r in batch]
    if fingerprints() != before:
        raise RuntimeError('Inputs changed during simulation')
    return dict(sha256=before, rows=rows)
