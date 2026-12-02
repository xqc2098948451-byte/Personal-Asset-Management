"""Recurring fixed expenses with explicit cash-event evidence."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
import re
from uuid import UUID

from .financial_state import integer, validate_cash_position_id

POLICY = 'CONFIRMED_MONTHLY_EXPENSES_V1'
RECURRING_POLICY = 'RECURRING_FIXED_EXPENSES_V2'
_CORE = {'id', 'name', 'amount_minor'}
_EVIDENCE = {'expense_event_ids', 'calibrated_paid_minor', 'calibration_event_id'}
_RECURRING = {'cadence', 'currency', 'due_month', 'original_amount_minor', 'settled', 'paid_period'}


def wire_budget(value):
    """Send out-of-safe-range integer cents as decimal text for browser JSON."""
    if isinstance(value,dict):
        return {k:wire_budget(v) for k,v in value.items()}
    if isinstance(value,list):
        return [wire_budget(v) for v in value]
    return str(value) if type(value) is int and abs(value)>2**53-1 else value


def _monthly_period(value):
    return (isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}', value)
        and date.fromisoformat(value + '-01').isoformat()[:7] == value)


def recurring_budget(budget):
    """Read legacy rows with defaults without changing their payload or hash."""
    if budget is None:
        return None
    items = []
    for item in budget['items']:
        value = dict(cadence='MONTHLY', currency='CNY', due_month=None, settled=False,
            expense_event_ids=[], calibrated_paid_minor=0, calibration_event_id=None)
        value.update(item)
        if value['currency'] == 'CNY':
            value.setdefault('original_amount_minor', value['amount_minor'])
        if 'paid_period' not in item:
            active = value['calibrated_paid_minor'] or value['expense_event_ids']
            value['paid_period'] = expense_period(value, budget['month']) if active else None
        items.append(value)
    return dict(month=budget['month'], items=items)


def expense_period(item, month):
    return month[:4] if item['cadence'] == 'ANNUAL' else month


def payment_evidence_ids(items):
    expenses = {identity for item in items for identity in item['expense_event_ids']}
    calibrations = {item['calibration_event_id'] for item in items if item['calibration_event_id']}
    return expenses, calibrations


def _eligible_budget(budget, month, carry_legacy):
    return budget is not None and (budget['month'] == month or
        budget['month'] < month and (carry_legacy or any(set(item) & _RECURRING for item in budget['items'])))


def validate_budget(value):
    if type(value) is not dict or set(value) != {'month','items'}:
        raise ValueError('Monthly expense budget required')
    month = value['month']
    if not _monthly_period(month):
        raise ValueError('Invalid expense month')
    items = value['items']
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError('Bounded expense items required')
    ids, receipts = set(), set()
    for item in items:
        if type(item) is not dict or not _CORE <= item.keys() <= _CORE | _EVIDENCE | _RECURRING | {'cash_position_id'}:
            raise ValueError('Expense fields differ')
        validate_cash_position_id(item.get('cash_position_id'))
        if not set(item) & _RECURRING and not _EVIDENCE <= item.keys():
            raise ValueError('Legacy expense fields differ')
    for raw, item in zip(items, recurring_budget(value)['items']):
        if (not isinstance(item['id'], str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', item['id'])
                or item['id'] in ids):
            raise ValueError('Unique item identity required')
        ids.add(item['id'])
        if not isinstance(item['name'],str) or not 1 <= len(item['name'].strip()) <= 80:
            raise ValueError('Expense name required')
        amount = integer(item['amount_minor'])
        if item['cadence'] not in ('MONTHLY', 'ANNUAL') or item['currency'] not in ('CNY', 'USD'):
            raise ValueError('Invalid expense cadence or currency')
        original = integer(item.get('original_amount_minor'))
        if item['currency'] == 'CNY' and amount != original:
            raise ValueError('CNY reference and original amounts must match')
        due = item['due_month']
        if (item['cadence'] == 'MONTHLY' and due is not None or
                item['cadence'] == 'ANNUAL' and (type(due) is not int or not 1 <= due <= 12)):
            raise ValueError('Invalid expense due month')
        if type(item['settled']) is not bool:
            raise ValueError('Explicit expense settlement boolean required')
        period = item['paid_period']
        if period is not None and (not (_monthly_period(period) if item['cadence'] == 'MONTHLY' else
                isinstance(period, str) and re.fullmatch(r'[0-9]{4}', period) and period != '0000')):
            raise ValueError('Invalid expense paid period')
        if period is not None and period > expense_period(item, month):
            raise ValueError('Expense paid period is in the future')
        if period is None and (item['settled'] or item['calibrated_paid_minor'] or item['expense_event_ids']):
            raise ValueError('Expense payment state requires a period')
        if set(raw) & _RECURRING:
            integer(item['calibrated_paid_minor'])
        else:
            integer(item['calibrated_paid_minor'], amount)
        if item['calibrated_paid_minor'] and not item['calibration_event_id']:
            raise ValueError('Calibrated deductions require a balance receipt')
        if item['calibration_event_id'] is not None and (not isinstance(item['calibration_event_id'],str)
                or str(UUID(item['calibration_event_id'])) != item['calibration_event_id']):
            raise ValueError('Invalid calibration reference')
        if not isinstance(item['expense_event_ids'],list) or len(item['expense_event_ids'])>100:
            raise ValueError('Bounded expense references required')
        for event in item['expense_event_ids']:
            if not isinstance(event,str) or str(UUID(event)) != event or event in receipts:
                raise ValueError('Expense receipt may be attributed only once')
            receipts.add(event)
    if all(not (set(item) & _RECURRING) for item in items):
        integer(sum(i['amount_minor'] for i in items))
    return value


def normalize_budget(value):
    validate_budget(value)
    normalized = recurring_budget(value)
    return dict(month=value['month'], items=[
        resolved if set(raw) & _RECURRING else raw for raw, resolved in zip(value['items'], normalized['items'])])


def legacy_cash_budget(budget, day, legacy_items, events, balance_minor, remaining_dca_minor):
    month=day.isoformat()[:7]
    current=budget is not None and budget['month']==month
    lookup={e['id']:e for e in events if month+'-01' <= e['as_of_date'] <= day.isoformat()}
    items=[]
    for item in budget['items'] if current else legacy_items:
        paid=0
        if current:
            cutoff=0
            if item['calibration_event_id'] is not None:
                event=lookup.get(item['calibration_event_id'])
                if not event or event['kind'] not in ('BASELINE','BALANCE_CHECK'):
                    raise ValueError('Missing same-month balance evidence')
                paid=item['calibrated_paid_minor']
                cutoff=event['generation']
            for identity in item['expense_event_ids']:
                event=lookup.get(identity)
                if not event or event['kind']!='EXPENSE':
                    raise ValueError('Missing same-month expense receipt')
                if event['generation']>cutoff:
                    paid+=event['amount_minor']
        items.append(dict(name=item['name'],amount_minor=item['amount_minor'],
            remaining_minor=max(0,item['amount_minor']-paid)))
    total=sum(i['amount_minor'] for i in items) if current or items else None
    reserve=sum(i['remaining_minor'] for i in items) if total is not None else None
    available=None if None in (balance_minor,reserve,remaining_dca_minor) else balance_minor-reserve-remaining_dca_minor
    return dict(month=month,basis='CONFIRMED' if current else 'LEGACY_ESTIMATE' if items else 'UNKNOWN',
        items=items,total_minor=total,remaining_fixed_minor=reserve,remaining_dca_minor=remaining_dca_minor,
        balance_minor=balance_minor,available_minor=available)


def _paid_minor(item, events, through):
    period = item['paid_period']
    if period is None:
        return 0
    first = period + ('-01' if item['cadence'] == 'MONTHLY' else '-01-01')

    def receipt(identity, kinds):
        event = events.get(identity)
        if (not event or event['kind'] not in kinds or not first <= event['as_of_date'] <= through
                or not event['as_of_date'].startswith(period)):
            raise ValueError('Missing expense payment evidence for the specified period')
        return event

    calibration = item['calibration_event_id']
    cutoff = receipt(calibration, ('BASELINE', 'BALANCE_CHECK'))['generation'] if calibration else 0
    paid = item['calibrated_paid_minor']
    for identity in item['expense_event_ids']:
        event = receipt(identity, ('EXPENSE',))
        if event['generation'] > cutoff:
            paid += event['amount_minor']
    return paid


def cash_budget(budget, day, legacy_items, events, balance_minor, remaining_dca_minor, fx_rate=None, *, carry_legacy=False):
    from pam.market.fx_rates import convert_minor_to_cny

    month = day.isoformat()[:7]
    confirmed = _eligible_budget(budget, month, carry_legacy)
    configured = recurring_budget(budget)['items'] if confirmed else []
    lookup = {event['id']: event for event in events}
    rows = []
    rate = fx_rate.get('rate') if isinstance(fx_rate, dict) else fx_rate
    for item in configured:
        is_annual = item['cadence'] == 'ANNUAL'
        fx_missing = item['currency'] == 'USD' and rate is None
        amount = (item['amount_minor'] if fx_missing else
            convert_minor_to_cny(item['original_amount_minor'], item['currency'], rate))
        active_period = item['paid_period'] == expense_period(item, month)
        paid = _paid_minor(item, lookup, day.isoformat()) if active_period else 0
        settled = active_period and item['settled']
        remaining = 0
        if settled:
            status = 'PAID'
        elif not is_annual:
            status = 'PARTIAL' if paid else 'UNPAID'
            remaining = max(0, amount - paid)
        elif item['due_month'] == day.month:
            status = 'DUE_THIS_MONTH'
            remaining = max(0, amount - paid)
        else:
            status = 'OVERDUE' if item['due_month'] < day.month else 'UPCOMING'
        row = dict(id=item['id'], name=item['name'], cadence=item['cadence'], currency=item['currency'],
            original_amount_minor=item['original_amount_minor'], amount_minor=amount, due_month=item['due_month'],
            settled=settled, paid_period=item['paid_period'] if active_period else None,
            paid_minor=paid, remaining_minor=remaining, status=status, fx_missing=fx_missing)
        # Keep the frozen calculation shape for all previously accepted inputs.
        if 'cash_position_id' in item:
            row['cash_position_id'] = item['cash_position_id']
        rows.append(row)

    monthly_total = sum(row['amount_minor'] for row in rows if row['cadence'] == 'MONTHLY')
    annual = [row for row in rows if row['cadence'] == 'ANNUAL']
    due = [row for row in annual if row['due_month'] == day.month]
    annual_total = sum(row['amount_minor'] for row in annual)
    with localcontext() as context:
        context.prec = len(str(annual_total)) + 3
        annual_equivalent = int((Decimal(annual_total) / 12).to_integral_value(rounding=ROUND_HALF_UP))
    monthly_remaining = sum(row['remaining_minor'] for row in rows if row['cadence'] == 'MONTHLY')
    annual_remaining = sum(row['remaining_minor'] for row in due)
    if not confirmed:
        rows = [dict(name=item['name'], amount_minor=item['amount_minor'], remaining_minor=item['amount_minor'])
            for item in legacy_items]
        monthly_total = monthly_remaining = sum(row['amount_minor'] for row in rows) if rows else None
    annual_due = sum(row['amount_minor'] for row in due)
    reserve = None if monthly_remaining is None else monthly_remaining + annual_remaining
    available = None if None in (balance_minor, reserve, remaining_dca_minor) else balance_minor - reserve - remaining_dca_minor
    if rate is not None and not isinstance(fx_rate, dict):
        fx_rate = dict(pair='USD/CNY', rate=str(rate))
    return dict(month=month, basis='CONFIRMED' if confirmed else 'LEGACY_ESTIMATE' if rows else 'UNKNOWN',
        items=rows, fx_rate=fx_rate, fx_missing=any(row.get('fx_missing', False) for row in rows),
        monthly_total_minor=monthly_total, annual_due_total_minor=annual_due, annual_total_minor=annual_total,
        annual_monthly_equivalent_minor=annual_equivalent,
        total_minor=None if monthly_total is None else monthly_total + annual_due,
        coverage_monthly_minor=None if monthly_total is None else monthly_total + annual_equivalent,
        remaining_monthly_minor=monthly_remaining, remaining_annual_due_minor=annual_remaining,
        remaining_fixed_minor=reserve, remaining_dca_minor=remaining_dca_minor,
        balance_minor=balance_minor, available_minor=available)


def validate_evidence(owner_id, budget, as_of):
    from .models import CashflowEvent,AccountConfirmation
    items = recurring_budget(budget)['items']
    ids, calibrations = payment_evidence_ids(items)
    rows=list(CashflowEvent.objects.filter(owner_id=owner_id,pk__in=ids|calibrations).values(
        'id','kind','as_of_date','amount_minor','published_generation','idempotency_key','deduplication_key'))
    confirmation_keys={key for key in AccountConfirmation.objects.filter(owner_id=owner_id,module='cash',
        published_generation__in=[r['published_generation'] for r in rows if str(r['id']) in calibrations])
        .values_list('idempotency_key','published_generation','as_of_date')}
    validate_evidence_rows(budget,as_of,rows,{(key,gen,str(day)) for key,gen,day in confirmation_keys})


def validate_evidence_rows(budget,as_of,rows,confirmations):
    events=[dict(id=str(UUID(str(e['id']))),kind=e['kind'],as_of_date=str(e['as_of_date']),
        amount_minor=e['amount_minor'],generation=e['published_generation']) for e in rows]
    items = recurring_budget(budget)['items']
    _, calibrations = payment_evidence_ids(items)
    if any(str(UUID(str(e['id']))) in calibrations and (not e['idempotency_key'].startswith('cal:')
            or (e['idempotency_key'],e['published_generation'],str(e['as_of_date'])) not in confirmations) for e in rows):
        raise ValueError('Account calibration required')
    if as_of.isoformat()[:7] < budget['month']:
        raise ValueError('Expense month exceeds financial date')
    lookup = {event['id']: event for event in events}
    keys = {str(UUID(str(event['id']))): event.get('deduplication_key') for event in rows}
    for item in items:
        if item['paid_period'] is None and item['calibration_event_id']:
            item['paid_period'] = expense_period(item, budget['month'])
        _paid_minor(item, lookup, as_of.isoformat())
        for identity in item['expense_event_ids']:
            key = keys.get(identity)
            if key and key.split(':')[:3] != ['fixed', item['id'], item['paid_period']]:
                raise ValueError('Expense receipt belongs to another obligation')


def settle_fixed_expense(budget, item, day, event_id, *, settled):
    from .errors import ConfirmationError

    month = day.isoformat()[:7]
    period = expense_period(item, month)
    if item['paid_period'] != period:
        item.update(paid_period=period, settled=False, expense_event_ids=[],
            calibrated_paid_minor=0, calibration_event_id=None)
    if item['settled']:
        raise ConfirmationError('FIXED_EXPENSE_ALREADY_SETTLED', 409, details={'period': period})
    item['expense_event_ids'].append(str(event_id))
    item['settled'] = settled
    budget['month'] = month
