"""Actual salary and obligation payments in the owner cash book."""
from base64 import urlsafe_b64encode
from copy import deepcopy
from datetime import date
import re
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.db.models import Q

from pam.core.transactions import bump_generation, compare_generation, run_short_write
from pam.core.values import INT64_MAX, utc_now
from .cashflow import CashflowTransitionError, audit_cashflow, project_cashflow, serialize_event, snapshot_cashflow
from .errors import ConfirmationError, date_conflict
from .financial_state import digest, integer, normalize_financial_state, write_financial_state
from .funds import MONEY, encoded, number, scaled, uuid_text
from .monthly_expenses import expense_period, recurring_budget, settle_fixed_expense

OBLIGATION_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
SALARY_INCLUDED_LABEL = '逐账户实际余额校对；本月工资已含在余额'


def valid_payment_key(kind, day, key):
    if not isinstance(key, str):
        return False
    if kind == 'SALARY':
        return key == f'salary:{day:%Y-%m}'
    if kind != 'EXPENSE':
        return False
    parts = key.split(':')
    if len(parts) < 3 or not OBLIGATION_ID.fullmatch(parts[1]):
        return False
    if parts[0] == 'fixed':
        return (parts[2] in (day.isoformat()[:7], day.isoformat()[:4])
            and (len(parts) == 3 or len(parts) == 4 and re.fullmatch(r'[0-9a-f]{32}', parts[3])))
    return (parts[0] == 'debt' and len(parts) == 3 and re.fullmatch(r'[1-9][0-9]{0,2}', parts[2])
        and int(parts[2]) <= 600)


def require_uncredited_salary(owner, day):
    from .models import CashflowEvent, FinancialStateRevision

    start, month = day.replace(day=1), day.isoformat()[:7]
    if CashflowEvent.objects.filter(owner=owner, as_of_date__year=day.year, as_of_date__month=day.month).filter(
            Q(kind='SALARY') | Q(kind__in=('BASELINE', 'BALANCE_CHECK'),
                idempotency_key__startswith='cal:', label=SALARY_INCLUDED_LABEL)).exists():
        raise ConfirmationError('SALARY_ALREADY_RECORDED', 409, details={'period': month})
    included = FinancialStateRevision.objects.filter(owner=owner, payload__salary_in_balance=True).filter(
        Q(payload__salary_balance_month=month) |
        Q(payload__salary_balance_month__isnull=True, as_of_date__gte=start,
          as_of_date__year=day.year, as_of_date__month=day.month))
    if included.exists():
        raise ConfirmationError('SALARY_ALREADY_INCLUDED', 409, details={'period': month})


def _receipt_digest(hex_digest):
    return urlsafe_b64encode(bytes.fromhex(hex_digest)).decode().rstrip('=')


def _zero_installment_receipt(row, day):
    return dict(id=str(row.pk), kind='EXPENSE', as_of_date=day.isoformat(), amount_minor=0,
        label='\u8d1f\u503a\u8fd8\u6b3e', simulation_id=None, actual_revision_id=None, plan_id=None,
        plan_revision_id=None, generation=row.published_generation, financial_revision_id=str(row.pk),
        cash_position_revision_id=None)


def _repay(debt, index, amount, principal):
    expected = debt['paid_count'] + 1
    if index != expected or index > debt['count']:
        raise ConfirmationError('LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE', 409, details={
            'expected_installment': expected if expected <= debt['count'] else None,
            'submitted_installment': index,
        })
    if amount == 0 and 'schedule' not in debt:
        raise ConfirmationError('INVALID_PAYMENT_FACTS', details={'field': 'amount'})
    if 'schedule' in debt:
        installment = debt['schedule']['rows'][index - 1]
        due_principal = installment['principal_minor']
        if amount != due_principal + installment['interest_minor'] or principal not in (None, due_principal):
            field = 'amount' if amount != due_principal + installment['interest_minor'] else 'principal_minor'
            raise ConfirmationError('LIABILITY_INSTALLMENT_AMOUNT_MISMATCH', 409, details={'field': field})
        principal = due_principal
    outstanding = debt['principal_minor']
    if outstanding is not None:
        if principal is None or principal > outstanding:
            raise ConfirmationError('LIABILITY_PRINCIPAL_REQUIRED', details={'field': 'principal_minor'})
        debt['principal_minor'] = outstanding - principal
    debt['paid_count'] = index


def _write_cash_revision(event, previous, amount):
    from pam.core.audit import record_audit
    from .cash import cash_fact, write_revision
    from .confirmation import MANUAL
    from .models import AccountConfirmation

    confirmation = AccountConfirmation.objects.create(owner=event.owner, module='cash',
        period=event.as_of_date.isoformat()[:7], as_of_date=event.as_of_date, confirmed_at=event.created_at,
        source_kind='USER_MANUAL', content_hash=digest(dict(event=str(event.pk), position=str(previous.position_id),
            previous_revision=str(previous.pk), balance_minor=amount)),
        preview_id=uuid4(), idempotency_key=f'payment-cash:{event.pk}', request_hash=event.request_hash,
        published_generation=event.published_generation, purpose=MANUAL)
    revision = write_revision(previous.position, previous, {**cash_fact(previous), 'amount': encoded(amount, MONEY)},
        confirmation, 'REVISE')
    record_audit(previous.position.reference, event.owner, previous, revision, 'REVISE',
        confirmation=confirmation.reference, timestamp=confirmation.confirmed_at)
    return revision


def record_payment(owner, payment, value, client_key):
    from pam.authentication import managed_accounts
    from pam.authentication.owner import is_owner
    from .cash import settlement_cash_revision
    from .dca_deduction import cash_available_minor
    from .models import CashflowEvent, FinancialStateRevision

    if not isinstance(client_key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', client_key):
        raise ConfirmationError('INVALID_IDEMPOTENCY_KEY', details={'field': 'idempotency_key'})
    try:
        day = date.fromisoformat(value['as_of_date'])
        if day.isoformat() != value['as_of_date'] or day > utc_now().astimezone(ZoneInfo('Asia/Shanghai')).date():
            raise ValueError()
    except (TypeError, ValueError):
        raise ConfirmationError('INVALID_PAYMENT_FACTS', details={'field': 'as_of_date'}) from None
    try:
        generation = integer(value['base_generation'])
    except ValueError:
        raise ConfirmationError('INVALID_PAYMENT_FACTS', details={'field': 'base_generation'}) from None
    try:
        amount = scaled(number(value['amount'], MONEY, field='amount'), MONEY)
        if not amount and payment != 'debt':
            raise ValueError()
    except (TypeError, ValueError, OverflowError):
        raise ConfirmationError('INVALID_PAYMENT_FACTS', details={'field': 'amount'}) from None
    base_revision = uuid_text(value['base_revision'], field='base_revision')
    cash_revision_id = uuid_text(value['cash_revision_id'], field='cash_revision_id') if value.get('cash_revision_id') is not None else None
    override = uuid_text(value['cash_position_id'], field='cash_position_id') if value.get('cash_position_id') is not None else None
    month = day.isoformat()[:7]
    key = 'payment:' + digest(client_key)
    request_hash = digest(dict(payment=payment, **value))
    zero_prefix = 'zero_' + _receipt_digest(digest(client_key)) + '_'
    zero_key = zero_prefix + _receipt_digest(request_hash)
    if payment != 'salary':
        obligation_field = 'expense_id' if payment == 'fixed' else 'debt_id'
        obligation_id = value[obligation_field]
        if not isinstance(obligation_id, str) or not OBLIGATION_ID.fullmatch(obligation_id):
            raise ConfirmationError('INVALID_OBLIGATION_ID', details={'field': obligation_field})
    if payment == 'fixed' and type(value['settled']) is not bool:
        raise ConfirmationError('EXPLICIT_EXPENSE_SETTLEMENT_REQUIRED', details={'field': 'settled'})
    if payment == 'debt':
        index = value['installment_index']
        if type(index) is not int or not 1 <= index <= 600:
            raise ConfirmationError('INVALID_INSTALLMENT_INDEX', details={'field': 'installment_index'})
        try:
            principal = integer(value.get('principal_minor'), amount, nullable=True)
        except ValueError:
            raise ConfirmationError('INVALID_LIABILITY_PRINCIPAL', details={'field': 'principal_minor'}) from None

    def result(row, financial):
        return dict(serialize_event(row), financial_revision_id=str(financial.pk),
            cash_position_revision_id=str(row.cash_position_revision_id) if row.cash_position_revision_id else None)

    def mutate():
        if managed_accounts.enabled() and not is_owner(owner):
            raise ConfirmationError('OWNER_REQUIRED', 403)
        previous_event = CashflowEvent.objects.filter(owner=owner, idempotency_key=key).first()
        if previous_event:
            if previous_event.request_hash != request_hash:
                raise ConfirmationError('IDEMPOTENCY_CONFLICT', 409, details={'field': 'idempotency_key'})
            financial = FinancialStateRevision.objects.get(owner=owner,
                published_generation=previous_event.published_generation)
            return result(previous_event, financial)
        zero_receipt = FinancialStateRevision.objects.filter(owner=owner,
            idempotency_key__regex=rf'^{zero_prefix}[A-Za-z0-9_-]{{43}}$').first()
        if zero_receipt:
            if zero_receipt.idempotency_key != zero_key:
                raise ConfirmationError('IDEMPOTENCY_CONFLICT', 409, details={'field': 'idempotency_key'})
            return _zero_installment_receipt(zero_receipt, day)
        financial = FinancialStateRevision.objects.filter(owner=owner).order_by('-published_generation').first()
        if financial is None or str(financial.pk) != base_revision:
            raise ConfirmationError('STALE_FINANCIAL_REVISION', 409, details={'field': 'base_revision'})
        compare_generation(generation)
        payload = deepcopy(financial.payload)
        payload['as_of'] = max(payload['as_of'], day.isoformat())
        kind = 'SALARY' if payment == 'salary' else 'EXPENSE'
        final_expense_key = None
        event = CashflowEvent(owner=owner, kind=kind, as_of_date=day, amount_minor=amount,
            published_generation=generation + 1, idempotency_key=key, request_hash=request_hash)
        if payment == 'salary':
            require_uncredited_salary(owner, day)
            position = payload.get('salary_cash_position_id')
            if position is None:
                raise ConfirmationError('SALARY_CASH_ACCOUNT_REQUIRED', 409, details={
                    'field': 'salary_cash_position_id', 'period': month,
                })
            payment_details = {'period': month}
            payload.update(salary_in_balance=True, salary_balance_month=month)
            event.deduplication_key, event.label = f'salary:{month}', '工资入账'
        elif payment == 'fixed':
            budget = recurring_budget(payload.get('expense_budget'))
            item = next((entry for entry in budget['items'] if entry['id'] == obligation_id), None) if budget else None
            if item is None or budget['month'] > month:
                raise ConfirmationError('FIXED_EXPENSE_UNAVAILABLE', 409)
            position = override or item.get('cash_position_id')
            period = expense_period(item, month)
            payment_details = {'period': period}
            final_expense_key = event.deduplication_key = f'fixed:{obligation_id}:{period}'
            if not value['settled']:
                event.deduplication_key += ':' + base_revision.replace('-', '')
            event.label = '固定支出付款'
            settle_fixed_expense(budget, item, day, event.pk, settled=value['settled'])
            payload['expense_budget'] = budget
        else:
            debt = next((entry for entry in payload['liabilities'] if entry['id'] == obligation_id), None)
            if debt is None:
                raise ConfirmationError('LIABILITY_UNAVAILABLE', 409)
            position = override or debt.get('cash_position_id')
            event.deduplication_key, event.label = f'debt:{obligation_id}:{index}', '负债还款'
            payment_details = {'installment_index': index}
            _repay(debt, index, amount, principal)
            if amount == 0:
                # The immutable financial revision is the receipt for a
                # contractual no-op. Cashflow payment guards require a debit.
                receipt = write_financial_state(owner, financial, normalize_financial_state(payload),
                    bump_generation(generation), zero_key)
                return _zero_installment_receipt(receipt, day)
        keys = [event.deduplication_key, final_expense_key] if final_expense_key else [event.deduplication_key]
        if CashflowEvent.objects.filter(owner=owner, deduplication_key__in=keys).exists():
            raise ConfirmationError('PAYMENT_ALREADY_RECORDED', 409, details=payment_details)
        if bool(position) != bool(cash_revision_id):
            raise ConfirmationError('CASH_ACCOUNT_REVISION_REQUIRED', details={'field': 'cash_revision_id'})
        previous = settlement_cash_revision(owner, position, day, cash_revision_id) if position else None
        if previous:
            balance = previous.amount_minor + (amount if kind == 'SALARY' else -amount)
            if kind == 'EXPENSE' and amount > cash_available_minor(previous, day):
                raise ConfirmationError('INSUFFICIENT_SETTLEMENT_CASH', 409, details={
                    'field': 'amount', 'balance_scope': 'cash_account',
                })
            if not 0 <= balance <= INT64_MAX:
                raise ConfirmationError('SETTLEMENT_CASH_RANGE', 409, details={'field': 'amount'})
        snapshot = snapshot_cashflow(owner.pk, date.max)
        if snapshot['events'] and snapshot['events'][-1]['as_of_date'] > day.isoformat():
            raise date_conflict(snapshot['events'][-1]['as_of_date'], day)
        try:
            payload = normalize_financial_state(payload)
            project_cashflow({**snapshot, 'events': [*snapshot['events'], serialize_event(event)]}, day)
        except CashflowTransitionError as exc:
            raise ConfirmationError('INVALID_CASHFLOW_TRANSITION', 409, details=exc.details) from None
        except (TypeError, ValueError):
            raise ConfirmationError('INVALID_CASHFLOW_TRANSITION', 409) from None
        bump_generation(generation)
        if previous:
            event.cash_position_revision = _write_cash_revision(event, previous, balance)
        event.save()
        audit_cashflow(event)
        next_financial = write_financial_state(owner, financial, payload, event.published_generation,
            'payment_' + digest(str(event.pk)))
        return result(event, next_financial)

    return run_short_write(mutate, idempotent=True, max_attempts=3)
