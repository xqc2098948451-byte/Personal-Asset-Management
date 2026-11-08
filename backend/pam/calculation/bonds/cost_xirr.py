"""ACT/365 actual purchase-cost return; Decimal safeguarded Newton, 10% guess.

Only a mathematically sufficient uniqueness test permits solving. For an
interleaved stream, nonpositive proper prefix sums with nonnegative total
prove a unique nonnegative root by integration by parts. The time-reversed,
sign-reversed condition proves a unique nonpositive root. Unproven streams
remain unknown, even if Newton could find one of their possible roots.
"""
from datetime import date
from decimal import Decimal, DecimalException, localcontext

from .market_metrics import ContractualBond
from .budget import check_budget

METHOD = 'ACT_365_DECIMAL_SAFEGUARDED_NEWTON_INITIAL_0.1_V1'
MAX_ITERATIONS = 192
MAX_FLOWS = 1152  # 128 settlements + at most 1024 contractual dates.
LOWER = Decimal('-0.999999999999')
UPPER = Decimal('1000000')
TOLERANCE = Decimal('1e-24')


def purchase_cashflows(terms, lots, as_of, *, ignore_zero_lots=False):
    if type(terms) is not ContractualBond or type(as_of) is not date:
        raise ValueError('COST_XIRR_INPUT_INVALID')
    if not isinstance(lots, list) or not 1 <= len(lots) <= 128:
        raise ValueError('PURCHASE_LOTS_MISSING')
    from pam.accounts.bonds import purchase_lots
    from pam.accounts.funds import MONEY, scaled
    from pam.accounts.errors import ConfirmationError
    try:
        normalized = purchase_lots(lots, sum(scaled(x['face_amount'], MONEY) for x in lots),
            sum(scaled(x['total_cost'], MONEY) for x in lots), as_of=as_of.isoformat())
    except (ConfirmationError, KeyError, TypeError, DecimalException, ValueError):
        raise ValueError('PURCHASE_LOTS_INVALID') from None
    with localcontext() as ctx:
        ctx.prec = 50
        merged = {}
        if ignore_zero_lots:
            normalized=[item for item in normalized if scaled(item['face_amount'],MONEY) or scaled(item['total_cost'],MONEY)]
        for item in normalized:
            check_budget()
            if item['settlement_date'] is None:
                raise ValueError('SETTLEMENT_DATE_MISSING')
            day = date.fromisoformat(item['settlement_date'])
            if not terms.start <= day < terms.maturity:
                raise ValueError('SETTLEMENT_OUTSIDE_CONTRACT')
            face, cost = Decimal(item['face_amount']['value']), Decimal(item['total_cost']['value'])
            if face <= 0 or cost <= 0:
                raise ValueError('PURCHASE_AMOUNT_NONPOSITIVE')
            merged[day] = merged.get(day, Decimal(0)) - cost
            for payment, amount in terms.cashflows:
                check_budget()
                if payment > day:
                    merged[payment] = merged.get(payment, Decimal(0)) + amount * face / 100
        return tuple((day, amount) for day, amount in sorted(merged.items()) if amount)


def _unique(flows):
    values = [value for _, value in flows]
    if values[0] >= 0 or values[-1] <= 0:
        return False
    signs = [v > 0 for v in values]
    if sum(a != b for a, b in zip(signs, signs[1:])) == 1:
        return True
    total = sum(values)
    prefix, prefix_ok = Decimal(0), True
    for value in values[:-1]:
        prefix += value
        prefix_ok = prefix_ok and prefix <= 0
    suffix, suffix_ok = Decimal(0), True
    for value in reversed(values[1:]):
        suffix += value
        suffix_ok = suffix_ok and suffix >= 0
    return (total >= 0 and prefix_ok) or (total <= 0 and suffix_ok)


def _evaluate(timed, rate):
    base = 1 + rate
    value = derivative = absolute = Decimal(0)
    for years, amount in timed:
        check_budget()
        present = amount * base ** (-years)
        value += present
        absolute += abs(present)
        derivative -= present * years / base
    return value, derivative, absolute


def xirr(flows):
    if not isinstance(flows, (list, tuple)) or not 2 <= len(flows) <= MAX_FLOWS:
        raise ValueError('CASHFLOWS_INVALID')
    try:
        with localcontext() as ctx:
            ctx.prec = 50
            ctx.Emax, ctx.Emin = 9999, -9999
            merged = {}
            for day, amount in flows:
                if type(day) is not date or type(amount) is not Decimal or not amount.is_finite() or abs(amount) > Decimal('1e24'):
                    raise ValueError('CASHFLOWS_INVALID')
                merged[day] = merged.get(day, Decimal(0)) + amount
            flows = sorted((d, v) for d, v in merged.items() if v)
            if len(flows) < 2 or (flows[-1][0] - flows[0][0]).days > 366 * 512:
                raise ValueError('CASHFLOWS_INVALID')
            if not _unique(flows):
                raise ValueError('AMBIGUOUS_CASHFLOWS')
            timed = [(Decimal((d - flows[0][0]).days) / 365, v) for d, v in flows]
            lower, upper = LOWER, UPPER
            if _evaluate(timed, lower)[0] <= 0 or _evaluate(timed, upper)[0] >= 0:
                raise ValueError('COST_XIRR_NOT_BRACKETED')
            rate = Decimal('.1')
            for _ in range(MAX_ITERATIONS):
                check_budget()
                residual, derivative, absolute = _evaluate(timed, rate)
                # Both cashflow-scaled and discounted-scaled residual limits;
                # neither massive cancellation nor tiny amounts admit a false root.
                scale = min(sum(abs(v) for _, v in flows), absolute)
                if abs(residual) <= scale * TOLERANCE:
                    # After uniqueness/convergence, exact nominal break-even
                    # has the exact root zero, never a tiny signed rounding tail.
                    return Decimal(0) if sum(v for _, v in flows) == 0 else +rate
                if residual > 0:
                    lower = rate
                else:
                    upper = rate
                candidate = rate - residual / derivative if derivative else upper
                rate = candidate if lower < candidate < upper else (lower + upper) / 2
            raise ValueError('COST_XIRR_SOLVE_FAILED')
    except DecimalException:
        raise ValueError('COST_XIRR_NUMERIC_RANGE') from None


def calculate_cost_xirr(terms, lots, as_of, *, ignore_zero_lots=False):
    return xirr(purchase_cashflows(terms, lots, as_of,ignore_zero_lots=ignore_zero_lots))
