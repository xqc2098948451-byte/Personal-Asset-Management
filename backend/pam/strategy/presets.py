"""Policy defaults only. A preset becomes active through normal preview and confirmation."""
from decimal import Decimal

from .schema import (BENCHMARK_CURVES, BENCHMARK_TENORS, EQUITY_BUCKETS, FRESHNESS_SCOPES,
                     GOAL_REGISTRY, PARAMETER_REGISTRY_V4, TOP_LEVEL, normalize_candidate)

# Equity/bond/gold targets, short/medium/long bond weights, total reserve months.
PRESETS = {
    'CONSERVATIVE': ((40, 45, 15), (65, 10, 25), 8),
    'BALANCED': ((60, 25, 15), (50, 10, 40), 6),
    'AGGRESSIVE': ((75, 15, 10), (35, 10, 55), 6),
}


def preset(name='BALANCED'):
    targets, barbell, months = PRESETS[name]
    values = {key: True for key in PARAMETER_REGISTRY_V4 if key.startswith('settings.')}
    values.update({
        'cash.emergency.include_in_strategic_denominator': False,
        'survival.tier1_cash_months': 2, 'survival.tier2_total_months': months,
        'survival.short_bond_max_days': 365, 'asymmetric.strategic_share': '0.95',
        'asymmetric.tactical_share': '0.05', 'asymmetric.tactical_derivatives_enabled': False,
        'goal.downshift_mode': 'AUTO', 'goal.downshift_rearm_ratio': '0.95',
        'bond.ytm.mode': 'WEIGHTED_BENCHMARK',
    })
    for group, keys, weights in [('allocation', TOP_LEVEL[:3], targets), ('equity', EQUITY_BUCKETS, (50, 25, 25))]:
        for key, weight in zip(keys, weights, strict=True):
            for side, offset in [('lower', -5), ('upper', 5)]:
                values[f'{group}.{key}.{side}'] = str(Decimal(weight + offset) / 100)
    for term, weight in zip(('short', 'med', 'long'), barbell, strict=True):
        values[f'bond.barbell.{term}_share'] = str(Decimal(weight) / 100)
    for group, keys, weights in [('curve', BENCHMARK_CURVES, (50, 20, 10, 10, 10)),
                                 ('tenor', BENCHMARK_TENORS, (10, 15, 25, 25, 15, 5, 3, 2))]:
        for key, weight in zip(keys, weights, strict=True):
            values[f'bond.benchmark.{group}.{key}'] = str(Decimal(weight) / 100)
    for scope in FRESHNESS_SCOPES:
        if scope == 'qdii_nav':
            values['freshness.qdii_nav.basis'] = 'DISCLOSURE_CADENCE'
        else:
            values[f'freshness.{scope}.basis'] = 'CALENDAR_DAYS'
            values[f'freshness.{scope}.max_age'] = 31 if scope in ('cash', 'manual_holdings') else 3
    return normalize_candidate(dict(schema_version=4,
        parameters={key: dict(type=spec.type, unit=spec.unit, value=values.get(key))
                    for key, spec in PARAMETER_REGISTRY_V4.items()},
        goal={**dict.fromkeys(GOAL_REGISTRY), 'enabled': False, 'currency': 'CNY'}))
