"""Policy defaults only. A preset becomes active through normal preview and confirmation."""
from decimal import Decimal

from .schema import (BENCHMARK_CURVES, BENCHMARK_TENORS, EQUITY_BUCKETS, FRESHNESS_SCOPES,
                     GOAL_REGISTRY, PARAMETER_REGISTRY_V4, TOP_LEVEL, normalize_candidate)

# Equity/bond/gold targets, equity buckets, short/medium/long bond weights, total reserve months.
PRESETS = {
    'CONSERVATIVE': ((30, 60, 10), (30, 40, 30), (65, 25, 10), 9),
    'BALANCED': ((55, 35, 10), (25, 40, 35), (65, 25, 10), 9),
    'AGGRESSIVE': ((80, 10, 10), (25, 40, 35), (35, 35, 30), 8),
}

# Round 3.8, in BENCHMARK_TENORS order. Keep all four percentage decimals.
SHORT_TENORS = ('0', '0.645951', '0.004049', '0', '0.106248', '0.143752', '0.06441', '0.03559')
LONG_TENORS = ('0', '0.34782', '0.00218', '0', '0.148747', '0.201253', '0.19323', '0.10677')
DURATION = {
    'CONSERVATIVE': ('1.9538', '1.90', '2.00', '0.03', '0.05'),
    'BALANCED': ('1.8982', '1.80', '1.97', '0.03', '0.06'),
    'AGGRESSIVE': ('3.0067', '2.58', '3.38', '0.10', '0.28'),
}
# Lower/upper steady-state tolerances in basis points, allocation then equity buckets.
STEADY_BPS = {
    'CONSERVATIVE': ((50, 1400), (1650, 50), (50, 350), (850, 50), (700, 950), (50, 1950)),
    'BALANCED': ((150, 700), (800, 50), (50, 250), (550, 50), (650, 1150), (500, 1650)),
    'AGGRESSIVE': ((450, 50), (50, 50), (50, 350), (550, 50), (600, 1150), (500, 1550)),
}

US_EQUITY_CAP = Decimal('0.75')
DRAWDOWN_THRESHOLDS = {
    'CONSERVATIVE': Decimal('-0.20'), 'BALANCED': Decimal('-0.25'), 'AGGRESSIVE': Decimal('-0.35'),
}


def equity_tier(lower, upper):
    # v4 stores bands, not a preset ID. Resolve legacy/custom bands by nearest target.
    midpoint = (Decimal(lower) + Decimal(upper)) * 50
    return min(PRESETS, key=lambda name: abs(PRESETS[name][0][0] - midpoint))


def preset(name='BALANCED'):
    targets, equity, barbell, months = PRESETS[name]
    values = {key: True for key in PARAMETER_REGISTRY_V4 if key.startswith('settings.')}
    values.update({
        'cash.emergency.include_in_strategic_denominator': False,
        'survival.tier1_cash_months': 2, 'survival.tier2_total_months': months,
        'survival.short_bond_max_days': 365, 'asymmetric.strategic_share': '0.95',
        'asymmetric.tactical_share': '0.05', 'asymmetric.tactical_derivatives_enabled': False,
        'goal.downshift_mode': 'AUTO', 'goal.downshift_rearm_ratio': '0.95',
        'bond.ytm.mode': 'WEIGHTED_BENCHMARK',
        'bond.ytm.lower_tolerance': '0.0025', 'bond.ytm.upper_tolerance': '0.0025',
    })
    for group, keys, weights in [('allocation', TOP_LEVEL[:3], targets), ('equity', EQUITY_BUCKETS, equity)]:
        for key, weight in zip(keys, weights, strict=True):
            for side, offset in [('lower', -5), ('upper', 5)]:
                values[f'{group}.{key}.{side}'] = str(Decimal(weight + offset) / 100)
    bands = [f'allocation.{k}' for k in TOP_LEVEL[:3]] + [f'equity.{k}' for k in EQUITY_BUCKETS]
    for band, pair in zip(bands, STEADY_BPS[name], strict=True):
        for side, bps in zip(('lower', 'upper'), pair, strict=True):
            values[f'{band}.{side}_tolerance'] = str(Decimal(bps) / 10000)
    parts = ('target', 'lower', 'upper', 'lower_tolerance', 'upper_tolerance')
    for part, value in zip(parts, DURATION[name], strict=True):
        values[f'bond.duration.{part}'] = value
    for term, weight in zip(('short', 'med', 'long'), barbell, strict=True):
        values[f'bond.barbell.{term}_share'] = str(Decimal(weight) / 100)
    for key, weight in zip(BENCHMARK_CURVES, (50, 20, 10, 10, 10), strict=True):
        values[f'bond.benchmark.curve.{key}'] = str(Decimal(weight) / 100)
    tenors = LONG_TENORS if name == 'AGGRESSIVE' else SHORT_TENORS
    for key, weight in zip(BENCHMARK_TENORS, tenors, strict=True):
        values[f'bond.benchmark.tenor.{key}'] = weight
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
