"""Independent regular-period ACT/ACT (Bond) oracles, no production imports."""
from datetime import date
from decimal import Decimal as D, localcontext

import QuantLib as ql

# Double conversion, yield inversion, and face scaling have different error budgets.
TOLERANCES = dict(price='2e-10', accrued='2e-11', ytm='2e-9', duration='2e-8',
                  dv01='2e-8', market_value='1e-8', residual='1e-19', scaled='1e-23')


def compare_metric(case, field, expected, actual, conventions):
    tol = D(TOLERANCES[field])
    diff = None if actual is None else abs(D(str(actual)) - expected)
    if diff is not None and diff <= tol:
        return None
    return dict(case=case, field=field, expected=str(expected), actual=str(actual),
                abs_diff=str(diff), rel_diff=str(diff / abs(expected)) if expected and diff is not None else None,
                tolerance=str(tol), ql_version=ql.__version__, conventions=conventions)


def build_discrepancy_report(comparisons):
    return next((failure for failure in comparisons if failure), None)


def schedule(frequency):
    return tuple(date(year, month, 1) for year in range(2023, 2027)
                 for month in range(1, 13, 12 // frequency)) + (date(2027, 1, 1),)


def dcf(dates, day, coupon, frequency, rate, fixed=False):
    with localcontext() as ctx:
        ctx.prec = 50
        i = next(i for i, d in enumerate(dates) if d > day)
        fraction = D((dates[i] - day).days) / (dates[i] - dates[i-1]).days
        payment = 100 * coupon / frequency
        times = [(fraction + j, payment + (100 if d == dates[-1] else 0))
                 for j, d in enumerate(dates[i:])]
        accrued = (1-fraction)*payment
        if fixed:
            accrued = 100 * coupon * (day-dates[i-1]).days / 365
            times = [(D((d-day).days)*frequency/365,
                      100*coupon*(d-dates[j-1]).days/365 + (100 if d == dates[-1] else 0))
                     for j, d in enumerate(dates[i:], i)]

        def pv(y):
            return sum(cf / (1 + y / frequency) ** t for t, cf in times)

        base = 1 + rate / frequency
        sensitivity = sum(t * cf / base ** (t + 1) for t, cf in times) / frequency
        return dict(price=pv(rate), accrued=accrued, duration=sensitivity/pv(rate),
                    dv01=(pv(rate-D('.0001')) - pv(rate+D('.0001'))) / 2)


def qdate(day):
    return ql.Date(day.day, day.month, day.year)


def reference(dates, day, coupon, frequency, rate, fixed=False):
    calendar = ql.NullCalendar()
    tenor = ql.Annual if frequency == 1 else ql.Semiannual
    grid = ql.Schedule(qdate(dates[0]), qdate(dates[-1]), ql.Period(tenor), calendar,
                       ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Forward, False)
    assert list(grid) == list(map(qdate, dates))
    counter = ql.Actual365Fixed() if fixed else ql.ActualActual(ql.ActualActual.Bond, grid)
    if coupon:
        bond = ql.FixedRateBond(0, 100, grid, [float(coupon)], counter, ql.Unadjusted, 100, grid[0])
    else:
        bond = ql.ZeroCouponBond(0, calendar, 100, grid[-1], ql.Unadjusted, 100, grid[0])
    settlement = qdate(day)
    accrued = bond.accruedAmount(settlement)

    def price(y):
        clean = ql.BondFunctions.cleanPrice(bond, float(y), counter, ql.Compounded, tenor, settlement)
        return D(str(clean + accrued))

    duration = ql.BondFunctions.duration(bond, float(rate), counter, ql.Compounded, tenor,
                                        ql.Duration.Modified, settlement)
    return dict(price=price(rate), accrued=D(str(accrued)), duration=D(str(duration)),
                dv01=(price(rate-D('.0001'))-price(rate+D('.0001')))/2)


def comparability(period_months, remaining, day_count='ACT_ACT_BOND'):
    if day_count != 'ACT_ACT_BOND' or not period_months or period_months == 12 and remaining == 1:
        return 'NON_COMPARABLE'
    return 'COMPARABLE'
