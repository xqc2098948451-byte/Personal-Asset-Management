"""Independent signed CNY changes on a frozen valuation. Never infer a funding leg."""
from decimal import Decimal

from .asymmetric_capital import minor, survival_floor, us_equity_cap
from .context import arithmetic

BUCKETS = ('sp500', 'nasdaq100', 'china_low_vol_dividend')
LEGS = ('cash', *BUCKETS, 'bond', 'gold')


class NegativeBalance(ValueError):
    pass


def allocation_row(amount, base, band):
    weight = amount / base if base else None
    result = dict(amount=amount, weight=weight, lower=None, upper=None, deviation_pp=None,
                  boundary_gap=None, midpoint_gap=None, status='NO_BASE' if not base else 'NO_TARGET')
    if band:
        low, high = band
        result.update(lower=low, upper=high)
        if base:
            boundary = min(max(amount, low * base), high * base)
            result.update(status='BELOW' if amount < boundary else 'ABOVE' if amount > boundary else 'IN_RANGE',
                          deviation_pp=(amount - boundary) * 100 / base,
                          boundary_gap=boundary - amount, midpoint_gap=(low + high) * base / 2 - amount)
    return result


def simulate(amounts, bands, changes, *, floor_inputs=None, include_emergency=False):
    def scenario(deltas):
        values = {key: amounts[key] + deltas.get(key, 0) for key in LEGS}
        total = amounts['personal_total'] + sum(deltas.values())
        equity = amounts['equity'] + sum(deltas.get(k, 0) for k in BUCKETS)
        if min(total, equity, *values.values()) < 0:
            raise NegativeBalance
        cash = amounts['cash_total'] + deltas.get('cash', 0)
        bond = values['bond']
        floor = None
        if floor_inputs:
            # Unspecified purchases do not qualify. Assume eligible bonds sell first.
            eligible = max(0, floor_inputs['eligible'] + min(0, minor(deltas.get('bond', Decimal(0)))))
            floor = survival_floor(minor(cash), eligible, **floor_inputs['requirements'])
            if floor['state'] == 'UNKNOWN':
                raise ValueError('Missing floor inputs')
        if floor and not include_emergency:
            cash -= Decimal(floor['cash_used_minor']) / 100
            bond -= Decimal(floor['bond_used_minor']) / 100
        elif not include_emergency:
            cash -= amounts['emergency_cash']
        cash += amounts['pending_investment']
        base = equity + bond + values['gold'] + cash
        if min(cash, bond, base) < 0:
            raise NegativeBalance
        strategic = dict(values, equity=equity, cash=cash, bond=bond)
        rows = {k: allocation_row(v, equity if k in BUCKETS else base, bands.get(k))
                for k, v in strategic.items()}
        us = values['sp500'] + values['nasdaq100']
        cap = us_equity_cap()
        return dict(personal_total=total, strategic_base=base, amounts=dict(values, equity=equity),
                    rows=rows, us_share=us / equity if equity else None, us_cap=cap,
                    over_cap=us > equity * cap if equity else None,
                    floor_shortfall=Decimal(floor['shortfall_minor']) / 100 if floor else None)

    with arithmetic():
        before = scenario({})
        if before['strategic_base'] != amounts['strategic_base']:
            raise ValueError('Inconsistent strategic base')
        after = scenario(changes)
        return dict(before=before, after=after,
                    floor_delta=after['floor_shortfall'] - before['floor_shortfall'] if floor_inputs else None,
                    floor_reason=None if floor_inputs else 'LEGACY_STRATEGY')
