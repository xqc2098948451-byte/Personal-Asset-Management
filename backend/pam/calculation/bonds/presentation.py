"""Full-coverage presentation aggregates from one immutable valuation capture.

Remaining term uses ACT/365; bands are upper-inclusive. No current quotes or
contracts are loaded here. Duration contribution is market-value weighted;
risk share uses the captured position DV01 (CNY per basis point).
"""
from decimal import Decimal
from pam.calculation.context import arithmetic

POLICY = 'BOND_PRESENTATION_V1'
BANDS = (('UP_TO_ONE', 365), ('ONE_TO_THREE', 1095), ('THREE_TO_FIVE', 1825),
         ('FIVE_TO_SEVEN', 2555), ('SEVEN_TO_TEN', 3650), ('OVER_TEN', None))


def summarize(rows, valuation_date):
    active = [r for r in rows if r['face'] > 0]
    values_ready = bool(active) and all(r['value'] is not None and r['value'] >= 0 for r in active)
    with arithmetic():
        total = sum((r['value'] for r in active), Decimal(0)) if values_ready else None
        maturity_ready = bool(total) and all(r['maturity'] is not None and r['maturity'] >= valuation_date for r in active)
        duration_ready = bool(total) and all(r['duration'] is not None for r in active)
        risk_ready = bool(active) and all(r['dv01'] is not None and r['dv01'] >= 0 for r in active)
        risk_total = sum((r['dv01'] for r in active), Decimal(0)) if risk_ready else None
        bands = {name: Decimal(0) if maturity_ready else None for name, _ in BANDS}
        if maturity_ready:
            for r in active:
                days = (r['maturity'] - valuation_date).days
                name = next(name for name, upper in BANDS if upper is None or days <= upper)
                bands[name] += r['value'] / total
        positions = {r['key']: dict(
            duration_contribution=r['value'] * r['duration'] / total if duration_ready and r['face'] > 0 else None,
            risk_share=r['dv01'] / risk_total if risk_total and r['face'] > 0 else None) for r in rows}
    return dict(bands=tuple(bands.items()), positions=positions)
