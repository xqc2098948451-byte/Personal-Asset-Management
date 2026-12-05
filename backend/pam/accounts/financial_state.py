"""Bounded personal assumptions. Never a source of actual cash entries."""
from calendar import monthrange
from datetime import date, timezone
from pam.core.clock import SHANGHAI, business_date
from hashlib import sha256
import json
import re

from pam.core.values import INT64_MAX

POLICY = 'PERSONAL_FINANCIAL_STATE_V1'


class InvalidFinancialStateField(ValueError):
    def __init__(self, field):
        self.field = field
        super().__init__('Invalid financial state field')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def integer(value, maximum=INT64_MAX, nullable=False, *, field=None):
    if value is None and nullable:
        return value
    if type(value) is not int or not 0 <= value <= maximum:
        if field is not None:
            raise InvalidFinancialStateField(field)
        raise ValueError('Exact nonnegative bounded integer required')
    return value


def validate_cash_position_id(value):
    from uuid import UUID
    if value is None:
        return
    identity = UUID(value) if type(value) is str else None
    if identity is None or str(identity) != value or not identity.int:
        raise ValueError('Canonical cash account identity required')


def configured_cash_positions(payload):
    ids = {payload.get('salary_cash_position_id')}
    ids.update(debt.get('cash_position_id') for debt in payload['liabilities'])
    ids.update(item.get('cash_position_id') for item in payload.get('expense_budget', {}).get('items', []))
    return ids - {None}


def normalize_financial_state(value):
    keys = {'as_of', 'liabilities_confirmed', 'liabilities', 'include_cash', 'include_bonds',
        'salary_minor', 'salary_day', 'salary_in_balance', 'monthly_dca_minor',
        'remaining_dca_minor', 'remaining_dca_month'}
    if type(value) is not dict or not keys <= set(value) <= keys|{'salary_balance_month','expense_budget','salary_cash_position_id'}:
        raise ValueError('Financial state fields differ')
    value = json.loads(canonical(value))
    validate_cash_position_id(value.get('salary_cash_position_id'))
    if 'expense_budget' in value:
        from .monthly_expenses import normalize_budget
        # Keep the wire shape of legacy revisions so their CAS and replay hashes survive.
        value['expense_budget'] = normalize_budget(value['expense_budget'])
    try:
        day = date.fromisoformat(value['as_of'])
    except (TypeError, ValueError):
        raise InvalidFinancialStateField('as_of') from None
    if day.isoformat() != value['as_of']:
        raise InvalidFinancialStateField('as_of')
    for key in ('liabilities_confirmed','include_cash','include_bonds'):
        if type(value[key]) is not bool:
            raise InvalidFinancialStateField(key)
    if type(value['salary_in_balance']) is not bool and not ('salary_balance_month' in value and value['salary_in_balance'] is None):
        raise ValueError('Explicit monthly salary status required')
    if 'salary_balance_month' in value:
        salary_month=value['salary_balance_month']
        if salary_month is not None and (type(salary_month) is not str or not re.fullmatch(r'\d{4}-\d{2}',salary_month) or date.fromisoformat(salary_month+'-01').strftime('%Y-%m')!=salary_month):
            raise ValueError('Salary balance month required')
    for key in ('salary_minor','monthly_dca_minor','remaining_dca_minor'):
        integer(value[key], nullable=True, field=key)
    integer(value['salary_day'],31,nullable=True,field='salary_day')
    if value['salary_day'] == 0:
        raise InvalidFinancialStateField('salary_day')
    month = value['remaining_dca_month']
    if month is not None and (type(month) is not str or not re.fullmatch(r'\d{4}-\d{2}',month)
            or date.fromisoformat(month+'-01').strftime('%Y-%m') != month):
        raise ValueError('Budget month required')
    debts = value['liabilities']
    if type(debts) is not list or len(debts)>50 or (not value['liabilities_confirmed'] and debts):
        raise ValueError('Explicit bounded debt vector required')
    seen=set(); periods=0
    for debt in debts:
        fields = {'id','name','principal_minor','payment_minor','first_due','count','paid_count'}
        if type(debt) is not dict or not fields <= set(debt) <= fields | {'schedule', 'cash_position_id'}:
            raise ValueError('Debt fields differ')
        validate_cash_position_id(debt.get('cash_position_id'))
        if (type(debt['id']) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',debt['id'])
                or debt['id'] in seen or type(debt['name']) is not str or not 1<=len(debt['name'])<=80):
            raise ValueError('Unique debt identity/name required')
        seen.add(debt['id'])
        integer(debt['principal_minor'], nullable=True, field='liabilities.principal_minor')
        integer(debt['payment_minor'], field='liabilities.payment_minor')
        integer(debt['count'],600)
        integer(debt['paid_count'],debt['count'])
        if debt['count'] == 0 or ('schedule' not in debt and debt['payment_minor'] == 0):
            raise ValueError('Positive repayment count and amount required')
        first=date.fromisoformat(debt['first_due'])
        if first.isoformat()!=debt['first_due'] or abs((first.year-day.year)*12+first.month-day.month)>600:
            raise ValueError('Repayment date exceeds horizon')
        from .installments import verify_schedule
        final=verify_schedule(debt) if 'schedule' in debt else add_months(first,debt['count']-1)
        if (final.year-day.year)*12+final.month-day.month>600:
            raise ValueError('Repayment horizon exceeds 600 months')
        periods+=debt['count']
    if periods>2000:
        raise ValueError('Repayment expansion exceeds bound')
    value['liabilities']=sorted(debts,key=lambda d:d['id'])
    return value


def add_months(day, months):
    year,month=divmod(day.year*12+day.month-1+months,12)
    return date(year,month+1,min(day.day,monthrange(year,month+1)[1]))


def coupon_receipts(events,as_of,lookup_code):
    """Exact already-received same-day coupons, bound to immutable revisions."""
    receipts=[]
    for event in events:
        if event['kind']!='BOND_COUPON' or event['as_of_date']!=as_of.isoformat():continue
        code=lookup_code(event['actual_revision_id'])
        if code is None:raise ValueError('SETTLED_COUPON_REVISION_MISSING')
        receipts.append(dict(event_id=event['id'],actual_revision_id=event['actual_revision_id'],
            code=code,date=event['as_of_date'],amount_minor=event['amount_minor']))
    return sorted(receipts,key=lambda r:r['event_id'])


def recorded_beijing_day(instant):
    # Historical SQLite timestamp cells are naive UTC; Django's model timestamps are aware.
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(SHANGHAI).date()


def valid_revision_date(previous, current, recorded_day, floor):
    return previous <= current or (current <= recorded_day < previous and (floor is None or floor <= current))


def _schedule_basis(debt):
    return tuple(debt.get(key) for key in ('schedule', 'principal_minor', 'paid_count', 'first_due', 'count'))


def snapshot_financial_state(owner_id, valuation_date, valuation_at):
    from .financial_models import FinancialStateRevision
    row=FinancialStateRevision.objects.filter(owner_id=owner_id,as_of_date__lte=valuation_date,
        created_at__lte=valuation_at).order_by('-published_generation').first()
    return None if row is None else dict(id=str(row.pk),payload=row.payload,content_hash=row.content_hash)


def save_financial_state(owner, value, base_revision, base_generation, idempotency_key):
    from .financial_models import FinancialStateRevision
    from .errors import ConfirmationError, date_conflict
    from pam.core.transactions import run_short_write, bump_generation
    from pam.authentication import managed_accounts
    from pam.authentication.owner import is_owner
    requested=normalize_financial_state(value)
    if (type(idempotency_key) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', idempotency_key)
            or re.fullmatch(r'zero_[A-Za-z0-9_-]{43}_[A-Za-z0-9_-]{43}', idempotency_key)):
        raise ConfirmationError('INVALID_IDEMPOTENCY_KEY', details={'field': 'idempotency_key'})
    def mutate():
        if managed_accounts.enabled() and not is_owner(owner):
            raise ConfirmationError('OWNER_REQUIRED', 403)
        old=FinancialStateRevision.objects.filter(owner=owner,idempotency_key=idempotency_key).first()
        latest=old.previous_revision if old else FinancialStateRevision.objects.filter(owner=owner).order_by('-published_generation').first()
        # Older clients do not know about the monthly budget. Preserve the
        # value on the exact submitted base, including for idempotent replay.
        payload=dict(requested)
        from .installments import rebase_schedule
        prior_debts = {debt['id']: debt for debt in latest.payload['liabilities']} if latest else {}
        payload['liabilities'] = [rebase_schedule(debt) if _schedule_basis(prior_debts.get(debt['id'], {})) != _schedule_basis(debt) else debt
                                  for debt in requested['liabilities']]
        restored_budget = False
        if latest and 'expense_budget' in latest.payload:
            inherited = latest.payload['expense_budget']
            budget = payload.setdefault('expense_budget', inherited)
            if (budget == inherited and latest.as_of_date.isoformat() > payload['as_of']
                    and budget['month'] > payload['as_of'][:7]):
                # The liability editor echoes the base payload. Never convert a future
                # month's budget into a confirmation for the corrected month.
                effective_payload = FinancialStateRevision.objects.filter(owner=owner,
                    published_generation__lt=latest.published_generation, as_of_date__lte=payload['as_of']
                    ).order_by('-published_generation').values_list('payload', flat=True).first()
                previous_budget = (effective_payload or {}).get('expense_budget')
                if previous_budget and previous_budget['month'] <= payload['as_of'][:7]:
                    payload['expense_budget'] = previous_budget
                    restored_budget = True
                else:
                    del payload['expense_budget']
        hashed=digest(payload)
        if old:
            if old.content_hash!=hashed or str(old.previous_revision_id or '')!=str(base_revision or ''):
                raise ConfirmationError('IDEMPOTENCY_CONFLICT', 409, details={'field': 'idempotency_key'})
            return old
        if str(latest.pk if latest else '')!=str(base_revision or ''):
            raise ConfirmationError('STALE_FINANCIAL_REVISION', 409, details={'field': 'base_revision'})
        today = business_date()
        as_of = date.fromisoformat(payload['as_of'])
        if as_of > today:
            raise date_conflict(today, as_of, code='FINANCIAL_DATE_IN_FUTURE', status=400)
        effective = latest
        if latest and latest.as_of_date > today:
            effective = FinancialStateRevision.objects.filter(owner=owner, as_of_date__lte=today).order_by('-published_generation').first()
        if effective and as_of < effective.as_of_date:
            raise date_conflict(effective.as_of_date, as_of, code='FINANCIAL_DATE_BEFORE_CURRENT', status=400)
        if 'expense_budget' in payload:
            from .monthly_expenses import validate_evidence
            if (not restored_budget and payload['expense_budget'] != (latest.payload.get('expense_budget') if latest else None)
                    and payload['expense_budget']['month'] != payload['as_of'][:7]):
                raise ValueError('Changed budget must match the financial revision month')
            validate_evidence(owner.pk,payload['expense_budget'],date.fromisoformat(payload['as_of']))
        from .models import CashPosition
        positions = configured_cash_positions(payload)
        if CashPosition.objects.filter(owner=owner, pk__in=positions).count() != len(positions):
            raise ConfirmationError('SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE', 409)
        integer(base_generation, field='base_generation')
        return write_financial_state(owner, latest, payload, bump_generation(base_generation), idempotency_key)
    return run_short_write(mutate)


def write_financial_state(owner, previous, payload, generation, key):
    from pam.core.audit import AuditChange, append_audit
    from pam.core.references import EntityRef, RevisionRef
    from .financial_models import FinancialStateRevision

    row = FinancialStateRevision.objects.create(owner=owner, previous_revision=previous,
        payload=payload, content_hash=digest(payload), as_of_date=date.fromisoformat(payload['as_of']),
        published_generation=generation, idempotency_key=key)
    change = AuditChange(EntityRef('financial_state', row.pk),
        None if previous is None else RevisionRef('financial_state_revision', previous.pk, 1),
        RevisionRef('financial_state_revision', row.pk, 1), row.created_at, 'CREATE' if previous is None else 'REVISE')
    append_audit(owner, change)
    return row
