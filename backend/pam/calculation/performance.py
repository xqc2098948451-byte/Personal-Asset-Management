"""Total assets, ACT/365. EOD_EXTERNAL_FLOW excludes opening-day flows.
Between observed closes, link (close - net external flows) / previous close.
No synthetic observations. XIRR retains the actual dates of intervening flows.
"""
from calendar import monthrange
from datetime import date
from decimal import Decimal, localcontext

WINDOWS = ('1M', '3M', '6M', '1Y', 'YTD', 'ALL')
ONE = Decimal(1)


def window_start(end, window):
    if window == 'ALL':
        return date.min
    if window == 'YTD':
        return date(end.year - 1, 12, 31)
    months = 12 if window == '1Y' else int(window[:-1])
    year, month = divmod(end.year * 12 + end.month - 1 - months, 12)
    return date(year, month + 1, min(end.day, monthrange(year, month + 1)[1]))


def _single_crossing(terms):
    """Certify uniqueness even with many alternating deposits and expenses.

    On (0,1), dividing NPV by (1-x) gives the prefix sums as coefficients,
    with the final sum repeated forever. For x>1 reverse the polynomial.
    If all proper prefixes are negative and suffixes positive, only one
    side can cross zero, at most once (or x=1 when total is zero).
    """
    total = sum(v for _, v in terms)
    prefix = Decimal(0)
    for _, value in terms[:-1]:
        prefix += value
        if prefix >= min(total, 0):
            return False
    return True


def _roots(terms, low, high, depth=0):
    """Isolate positive daily discount factors, including tangencies.
    Divide by x^pivot at the first sign change before differentiating.
    Multiplying that derivative by x^(pivot+1) removes one sign change.
    Its zeros partition the search into monotone intervals.
    """
    pivot = next((d for d, v in terms if (v > 0) != (terms[0][1] > 0)), None)
    if pivot is None:
        return []
    if depth >= 16 or len(terms) * (depth + 1) > 50000:
        raise ArithmeticError
    critical = []
    if not _single_crossing(terms):
        critical = _roots([(d, v * (d - pivot)) for d, v in terms if d != pivot],
                          low, high, depth + 1)

    def sign(x):
        # Normalize powers to avoid overflow for long histories.
        shift = terms[-1][0] if x > 1 else terms[0][0]
        total = scale = Decimal(0)
        for d, v in terms:
            part = v * x ** (d - shift)
            total += part
            scale += abs(part)
        if abs(total) <= scale * Decimal('1e-32'):
            return 0
        return 1 if total > 0 else -1

    roots = []
    left, a = low, sign(low)
    if not a:
        roots.append(low)
    for right in [*critical, high]:
        b = sign(right)
        if not b:
            roots.append(right)
        elif a * b < 0:
            lo, hi = left, right
            for _ in range(128):
                mid = (lo + hi) / 2
                s = sign(mid)
                if not s or hi - lo < Decimal('1e-34'):
                    roots.append(mid)
                    break
                if s == a:
                    lo = mid
                else:
                    hi = mid
            else:
                raise ArithmeticError
        left, a = right, b
    return roots


def _xirr(start, end, opening, closing, flows):
    amounts = {day: -amount for day, amount in flows.items()}
    amounts[start] = -opening
    amounts[end] = amounts.get(end, 0) + closing
    terms = [((day - start).days, v) for day, v in sorted(amounts.items()) if v]
    try:
        # Bound annual growth factors to [1e-12, 1e12].
        limit = Decimal(10) ** (Decimal(12) / 365)
        roots = _roots(terms, ONE / limit, limit)
        if len(roots) > 1:
            return None, 'MULTIPLE_ROOTS'
        if roots:
            return (roots[0] ** -365 - ONE).quantize(Decimal('1e-18')), None
    except ArithmeticError:
        pass
    return None, 'NO_CONVERGENCE'


def calculate_performance(points, flows):
    """Ordered (date, Decimal or None) closes and net CNY flows by date."""
    gaps = [(b[0] - a[0]).days for a, b in zip(points, points[1:])]
    result = dict(basis='PERSONAL_TOTAL', observation_count=len(points), max_gap_days=max(gaps, default=0),
                  convention='EOD_EXTERNAL_FLOW', start_date=points[0][0] if points else None,
                  end_date=points[-1][0] if points else None, curve=[], twr=None, twr_is_approximated=False, annualized_mwr=None,
                  max_drawdown=None, peak_date=None, trough_date=None, recovery_date=None,
                  duration_days=None, unrecovered_days=None, not_evaluated_reason=None, mwr_reason=None)

    def unavailable(reason):
        return dict(result, not_evaluated_reason=reason, mwr_reason=reason)

    if len(points) < 2:
        return unavailable('INSUFFICIENT_POINTS')
    if any(a[0] >= b[0] for a, b in zip(points, points[1:])):
        return unavailable('INVALID_DATE_SPAN')
    if any(v is None or not v.is_finite() for _, v in points):
        return unavailable('MISSING_VALUATION')
    if any(v <= 0 for _, v in points[:-1]):
        return unavailable('NON_POSITIVE_BASE')

    with localcontext() as ctx:
        ctx.prec = 44
        start, opening = points[0]
        end, closing = points[-1]
        external = {day: v for day, v in flows.items() if start < day <= end and v}
        mwr, reason = _xirr(start, end, opening, closing, external)
        result.update(annualized_mwr=mwr, mwr_reason=reason)
        pending = iter(sorted(external.items()))
        event = next(pending, None)
        curve = [dict(date=start, twr=Decimal(0))]
        wealth = high = ONE
        peak = start
        worst = Decimal(0)
        worst_peak = trough = recovered = None
        previous = opening
        prev_day = start
        approximated = False
        for day, value in points[1:]:
            adjusted = value
            while event and event[0] <= day:
                if prev_day < event[0] < day:
                    approximated = True
                adjusted -= event[1]
                event = next(pending, None)
            if adjusted < 0:
                return dict(result, not_evaluated_reason='NEGATIVE_ADJUSTED_VALUE')
            wealth = wealth * adjusted / previous
            previous = value
            prev_day = day
            curve.append(dict(date=day, twr=wealth - ONE))
            if wealth >= high:
                if trough and not recovered:
                    recovered = day
                high, peak = wealth, day
            drawdown = (high - wealth) / high
            if drawdown > worst:
                worst, worst_peak, trough, recovered = drawdown, peak, day, None
        duration = ((recovered or end) - worst_peak).days if worst_peak else 0
        return dict(result, curve=curve, twr=wealth - ONE, twr_is_approximated=approximated,
                    max_drawdown=worst, peak_date=worst_peak, trough_date=trough, recovery_date=recovered,
                    duration_days=duration, unrecovered_days=duration if trough and not recovered else 0)
