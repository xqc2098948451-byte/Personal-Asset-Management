"""Frozen CNY minor-unit contractual dates and payments, independent of net worth."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
import re

from pam.core.values import INT64_MAX
from .financial_state import add_months, integer

VERSION = 'MONTHLY_NOMINAL_HALF_UP_V1'


def preview_schedule(rule, opening_principal_minor, annual_rate, first_due, count, rows=None):
    principal = integer(opening_principal_minor)
    count = integer(count, 600)
    first = date.fromisoformat(first_due)
    if not count or first.isoformat() != first_due:
        raise ValueError('Invalid first installment')
    if rule == 'CONTRACT':
        if annual_rate is not None or not isinstance(rows, list) or len(rows) != count:
            raise ValueError('Explicit contractual rows required')
        previous = None
        for row in rows:
            if type(row) is not dict or set(row) != {'date','principal_minor','interest_minor'}:
                raise ValueError('Invalid contractual row')
            due = date.fromisoformat(row['date'])
            if due.isoformat() != row['date'] or (previous is not None and due <= previous):
                raise ValueError('Contractual dates must increase')
            amount = integer(row['principal_minor']) + integer(row['interest_minor'])
            integer(amount)
            previous = due
        if rows[0]['date'] != first_due or sum(r['principal_minor'] for r in rows) != principal:
            raise ValueError('Contractual principal or date differs')
    else:
        if rule not in ('LEVEL_PAYMENT', 'LEVEL_PRINCIPAL', 'INTEREST_ONLY') or rows is not None or not principal:
            raise ValueError('Unknown repayment rule or empty principal')
        if type(annual_rate) is not str or not re.fullmatch(r'(?:0|[1-9]\d{0,2})(?:\.\d{1,6})?', annual_rate):
            raise ValueError('Exact nominal annual percentage required')
        with localcontext() as ctx:
            ctx.prec = 64
            rate = Decimal(annual_rate)/1200
            rounded = lambda amount: int(amount.to_integral_value(rounding=ROUND_HALF_UP))
            level_principal = rounded(Decimal(principal)/count)
            payment = rounded(principal * rate / (1 - (1 + rate) ** -count)) if rate else level_principal
            outstanding, rows = principal, []
            for index in range(count):
                interest = rounded(outstanding * rate)
                principal_part = (payment - interest if rule == 'LEVEL_PAYMENT' else
                                  level_principal if rule == 'LEVEL_PRINCIPAL' else 0)
                principal_part = outstanding if index == count - 1 else min(outstanding, max(0, principal_part))
                integer(principal_part + interest, INT64_MAX)
                rows.append(dict(date=add_months(first,index).isoformat(),
                                 principal_minor=principal_part, interest_minor=interest))
                outstanding -= principal_part
    return dict(version=VERSION, rule=rule, opening_principal_minor=principal,
                annual_rate=annual_rate, rows=rows)


def verify_schedule(debt):
    schedule = debt['schedule']
    if type(schedule) is not dict or set(schedule) != {'version','rule','opening_principal_minor','annual_rate','rows'}:
        raise ValueError('Unknown repayment contract')
    replay = preview_schedule(schedule['rule'], schedule['opening_principal_minor'], schedule['annual_rate'],
        debt['first_due'], debt['count'], schedule['rows'] if schedule['rule'] == 'CONTRACT' else None)
    if replay != schedule or debt['payment_minor'] != 0:
        raise ValueError('Repayment contract differs from preview')
    return date.fromisoformat(schedule['rows'][-1]['date'])


def rebase_schedule(debt):
    """Freeze a revised unpaid schedule against current principal."""
    outstanding = debt['principal_minor']
    schedule = debt.get('schedule')
    if schedule is None or outstanding is None:
        return debt
    paid = debt['paid_count']
    rows = schedule['rows'][paid:]
    if not rows:
        if outstanding:
            raise ValueError('A completed schedule must have zero outstanding principal')
        return debt
    if outstanding == sum(row['principal_minor'] for row in rows):
        return debt
    revised = []
    with localcontext() as ctx:
        ctx.prec = 64
        rate = Decimal(schedule['annual_rate']) / 1200 if schedule['annual_rate'] is not None else None
        for index, row in enumerate(rows):
            principal = outstanding if index == len(rows) - 1 else min(outstanding, row['principal_minor'])
            interest = row['interest_minor'] if rate is None else int(
                (outstanding * rate).to_integral_value(rounding=ROUND_HALF_UP))
            revised.append({**row, 'principal_minor': principal, 'interest_minor': interest})
            outstanding -= principal
    frozen = [*schedule['rows'][:paid], *revised]
    return {**debt, 'schedule': preview_schedule('CONTRACT', sum(row['principal_minor'] for row in frozen),
        None, debt['first_due'], debt['count'], frozen)}
