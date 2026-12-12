"""Round 3.7 pure strategic daily ledger. Publish with round3_7_report.py."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache
from itertools import product

from round3_4 import THRESHOLD
from round3_5 import (CORE, LOCAL, STOP, ROOT, PROFILES, LIMITS, paths, hashes,
                      digest, settings_for, samples)
from simulator import allocate, YEAR_DAYS, MIN_ORDER, SELL_FEE

GRID = {
    'Conservative': ((20, 25, 30), ('Short', 'Medium'), (8, 9, 10), (-15, -18, -20)),
    'Balanced': ((45, 50, 55), ('Short', 'Medium'), (8, 9), (-25,)),
    'Aggressive': ((65, 70, 75, 80), tuple(PROFILES), (6, 7, 8), (-35,)),
}
MIXES = ((30, 40, 30), (25, 40, 35), (30, 35, 35), (35, 35, 30), (50, 25, 25))
CAP = .75
PARK = .05
YIELD = .02
HAIRCUT = .02
EXTRA = 10000
KEY = ('tier', 'equity', 'mix', 'profile', 'reserve_months')


def designs():
    for tier, (equities, profiles, months, _) in GRID.items():
        yield from product([tier], equities, MIXES, profiles, months)


def jobs():
    return product(designs(), LIMITS, CORE)


def policy_for(design, split):
    tier, e, mix, _, _ = design
    return replace(samples(tier)[1], targets=(e/100, (90-e)/100, .1),
                   lower=((e-5)/100, (85-e)/100, .05), tact_split=split,
                   equity_weights=tuple(x/100 for x in mix), alpha=0.)


@lru_cache(maxsize=48)
def quotes(window, profile, case):
    rows = paths(window, PROFILES[profile])[case]
    fees = settings_for(next(iter(LIMITS))).annual_fees
    result = []
    prev = start = rows[0][0]
    for day, prices in rows:
        elapsed = (day-start).days
        px = tuple(x*(1-f/YEAR_DAYS)**elapsed for x, f in zip(prices, fees))
        month = (day.year, day.month) if (day.year, day.month) != (prev.year, prev.month) else None
        result.append((month, (1+YIELD)**((day-prev).days/YEAR_DAYS), px))
        prev = day
    return result, elapsed/YEAR_DAYS


def flows(month, liquid, short, s, stop):
    """Return cash balances, paid external flow, investable surplus and arrears."""
    if stop and month in STOP:
        due = s.monthly_expense + (EXTRA if month == STOP[2] else 0)
        cash = min(liquid, due)
        gross = min(short, (due-cash)/(1-HAIRCUT))
        paid = cash + gross*(1-HAIRCUT)
        return liquid-cash, short-gross, -paid, 0., max(0., due-paid)
    cash = min(s.savings, 2*s.monthly_expense-liquid)
    refill = min(s.savings-cash, (s.reserve_months-2)*s.monthly_expense-short)
    return liquid+cash, short+refill, s.savings, s.savings-cash-refill, 0.


def ledger(series, p, s, capped, stop, alerts, observe=None):
    rows, years = series
    liquid = 2*s.monthly_expense
    short = (s.reserve_months-2)*s.monthly_expense
    previous = s.initial
    units = [0.]*5
    queue = [0.]*5
    limits = s.bucket_limits
    nav = peak = 1.
    parked = unpaid = max_dd = us_max = trim = costs = 0.
    breaches = trims = stopped = 0
    completion = None
    hits = [0]*len(alerts)
    dd = 0.
    for i, (month, factor, px) in enumerate(rows):
        parked *= factor
        queue[0] *= factor
        queue[1] *= factor
        external = funds = 0.
        if not i:
            funds = s.initial-liquid-short
        elif month:
            liquid, short, external, funds, gap = flows(month, liquid, short, s, stop)
            unpaid += gap
            stopped += stop and month in STOP
        if funds:
            parked += funds*p.tact_split
            values = [u*x+q for u, x, q in zip(units, px, queue)]
            orders = allocate(values, funds*(1-p.tact_split), p)
            for j, amount in enumerate(orders):
                queue[j] += amount
            if not i:
                backlog = orders[:2]
        for j, amount in enumerate(queue):
            if j < 2:
                amount = min(amount, limits[j])
            if amount >= MIN_ORDER:
                queue[j] -= amount
                units[j] += amount*(1-s.buy_fees[j])/px[j]
                if j < 2 and completion is None:
                    backlog[j] = max(0., backlog[j]-amount)
        if completion is None and sum(backlog) <= 1e-8:
            completion = i+1
        us = units[0]*px[0]+units[1]*px[1]
        equity = us+units[2]*px[2]
        excess = us-CAP*equity
        if excess > 1e-8:
            breaches += 1
            if capped:
                # Solve (US-x)/(equity-fee*x) = CAP for a simultaneous switch.
                fee = 1-(1-SELL_FEE)*(1-s.buy_fees[2])
                sold = excess/(1-CAP*fee)
                units[0] *= 1-sold/us
                units[1] *= 1-sold/us
                units[2] += sold*(1-fee)/px[2]
                us -= sold
                equity -= sold*fee
                trim += sold
                costs += sold*fee
                trims += 1
        if equity:
            us_max = max(us_max, us/equity)
        if observe is not None:
            observe(i, tuple(u*x for u, x in zip(units, px)), short, tuple(queue))
        worth = liquid+short+parked+sum(queue)+equity+units[3]*px[3]+units[4]*px[4]
        nav *= (worth-external)/previous
        previous = worth
        peak = max(peak, nav)
        old, dd = dd, 1-nav/peak
        max_dd = max(max_dd, dd)
        for j, threshold in enumerate(alerts):
            if old < -threshold/100 <= dd:
                hits[j] += 1
    if (stop and stopped != len(STOP)) or (capped and us_max > CAP+1e-10):
        raise ValueError('Incomplete stress or US cap violation')
    due = len(STOP)*s.monthly_expense+EXTRA if stop else None
    return dict(annual_twr=nav**(1/years)-1, max_drawdown=max_dd, final_cny=worth,
                queue_completion_days=completion, us_max=min(CAP, us_max) if capped else us_max,
                pre_cap_days=breaches, switches=trims, switched_cny=trim, switch_cost_cny=costs,
                parked_cny=parked, unpaid_cny=unpaid if stop else None, due_cny=due,
                gap=unpaid/due if stop else None,
                **{f'alert_{-t}': n for t, n in zip(alerts, hits)})


def group(job):
    design, limit, window = job
    tier, equity, mix, profile, months = design
    s = replace(settings_for(limit), reserve_months=months)
    rows = []
    for split, capped in product((PARK, 0.), (True, False)):
        p = policy_for(design, split)
        for case in paths(window, PROFILES[profile]):
            result = ledger(quotes(window, profile, case), p, s, capped, case == 'S2', GRID[tier][-1])
            rows.append(dict(tier=tier, equity=equity, mix='/'.join(map(str, mix)), profile=profile,
                             reserve_months=months, limit=limit, window=window, tact_split=split,
                             capped=capped, case=case, **result))
    return rows


def fingerprints():
    return {**hashes(), **{name: digest(ROOT/'engine'/name)
                           for name in ('round3_7.py', 'round3_7_report.py')}}


def compute():
    before = fingerprints()
    with ProcessPoolExecutor(max_workers=12) as pool:
        rows = [r for batch in pool.map(group, jobs(), chunksize=5) for r in batch]
    if before != fingerprints():
        raise RuntimeError('Inputs changed')
    return dict(sha256=before, rows=rows)
