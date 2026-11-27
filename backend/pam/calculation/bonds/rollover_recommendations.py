"""Rank temporary rollover candidates from accepted quotes and curve shapes."""
from decimal import Decimal, DecimalException, localcontext

from .budget import budgeted, check_budget
from .market_metrics import calculate_market_metrics
from .portfolio_trial import curve_freshness, interpolate_curve


def _quarter(day):
    return day.year, (day.month - 1) // 3 + 1


def _steepest_segments(curves):
    segments = []
    for curve_id, points in curves.items():
        for (start, start_yield), (end, end_yield) in zip(points, points[1:]):
            check_budget()
            if end > start and end_yield > start_yield:
                segments.append(dict(curve_id=curve_id, from_years=start, to_years=end,
                                     annual_slope=(end_yield - start_yield) / (end - start)))
    return sorted(segments, key=lambda row: (-row['annual_slope'], row['curve_id'], row['from_years']))[:2]


@budgeted
def rollover_recommendations(data):
    as_of = data['as_of']
    curve_date = data.get('curve_date')
    basis = curve_freshness(curve_date, as_of)
    can_ride = basis in ('SAME_DAY_CLOSE', 'PREVIOUS_CLOSE_SHAPE')
    instruments = data['instruments']
    curves = data['curves']
    holding_quarters = set()
    for holding in data['holdings']:
        check_budget()
        if holding['face']:
            item = instruments.get(holding['code'])
            maturity = item['terms'].maturity if item is not None else holding.get('maturity_date')
            if maturity is not None:
                holding_quarters.add(_quarter(maturity))

    rolling, riding = [], []
    with localcontext() as ctx:
        ctx.prec = 50
        if as_of is not None:
            for code, item in instruments.items():
                check_budget()
                terms, buy = item['terms'], item['buy']
                years = Decimal((terms.maturity - as_of).days) / 365
                can_roll = 0 < years <= Decimal('1.5')
                roll_yield = Decimal(0)
                points = curves.get(item['curve_id']) if can_ride and years > 1 else None
                if points:
                    try:
                        roll_yield = interpolate_curve(points, years) - interpolate_curve(points, years - 1)
                    except ValueError:
                        pass
                if not can_roll and roll_yield <= 0:
                    continue
                try:
                    metrics = calculate_market_metrics(terms, as_of, buy)
                except ValueError as exc:
                    if str(exc) == 'TRIAL_DEADLINE':
                        raise
                    continue
                except DecimalException:
                    continue
                candidate = dict(code=code, name=item['name'], bond_type=item['category'], buy_price=buy,
                                 maturity_date=terms.maturity, remaining_years=years,
                                 buy_ytm=metrics['ytm'], modified_duration=metrics['modified_duration'])
                if can_roll:
                    rolling.append(dict(candidate, same_quarter_overlap=_quarter(terms.maturity) in holding_quarters))
                if roll_yield > 0:
                    roll_return = metrics['modified_duration'] * roll_yield
                    riding.append(dict(candidate, curve_roll_yield=roll_yield, estimated_roll_return=roll_return,
                                       estimated_1y_total_return=metrics['ytm'] + roll_return))

        rolling.sort(key=lambda row: (-row['buy_ytm'], row['same_quarter_overlap'], row['code']))
        riding.sort(key=lambda row: (-row['estimated_1y_total_return'], -row['estimated_roll_return'], row['code']))
        segments = _steepest_segments(curves)
        check_budget()

    if not can_ride:
        status, reason = 'UNAVAILABLE', 'CURVE_STALE' if basis == 'STALE' else 'CURVE_UNAVAILABLE'
    elif riding:
        status, reason = 'READY', None
    else:
        status, reason = 'EMPTY', 'CURVE_FLAT_OR_INVERTED'
    return dict(curve_date=curve_date, curve_basis=basis, rolling=rolling[:5], riding=riding[:5],
                riding_status=status, riding_reason=reason, steepest_segments=segments)
