"""One idempotent immutable command calibrating all real cash locations."""
from datetime import date
from uuid import uuid4

from .errors import ConfirmationError, date_conflict
from .funds import MONEY, KEY, number, scaled, uuid_text
from .financial_state import digest


def _calibrate_expenses(budget, supplied, day, event_id):
    from pam.market.fx_rates import convert_minor_to_cny, latest_fx_rate
    from .monthly_expenses import expense_period, recurring_budget

    month = day.isoformat()[:7]
    if budget is None or budget['month'] > month or type(supplied) is not dict or len(supplied) > 100:
        raise ConfirmationError('INVALID_MONTHLY_EXPENSE_CALIBRATION')
    budget = recurring_budget(budget)
    items = {item['id']: item for item in budget['items']}
    if not supplied.keys() <= items.keys():
        raise ConfirmationError('INVALID_MONTHLY_EXPENSE_CALIBRATION')
    for item in items.values():
        if item['paid_period'] != expense_period(item, month):
            item.update(paid_period=None, settled=False, expense_event_ids=[],
                calibrated_paid_minor=0, calibration_event_id=None)
    fx = latest_fx_rate(as_of=day) if any(items[key]['currency'] == 'USD' for key in supplied) else None
    for identity, entry in supplied.items():
        item = items[identity]
        settled, update_reference = False, False
        amount = entry
        if type(entry) is dict and set(entry) != {'value', 'unit', 'scale'}:
            if (set(entry) not in ({'amount', 'settled'}, {'amount', 'settled', 'update_reference'})
                    or type(entry['settled']) is not bool or type(entry.get('update_reference', False)) is not bool):
                raise ConfirmationError('INVALID_MONTHLY_EXPENSE_CALIBRATION')
            amount, settled = entry['amount'], entry['settled']
            update_reference = entry.get('update_reference', False)
        if amount is not None:
            paid = scaled(number(amount, MONEY), MONEY)
            reference = item['amount_minor']
            if fx and item['currency'] == 'USD':
                reference = convert_minor_to_cny(item['original_amount_minor'], 'USD', fx['rate'])
            if not settled and paid > reference:
                raise ConfirmationError('INVALID_MONTHLY_EXPENSE_CALIBRATION')
            item.update(calibration_event_id=event_id, calibrated_paid_minor=paid)
            if update_reference and item['currency'] == 'CNY' and paid > 0:
                item.update(amount_minor=paid, original_amount_minor=paid)
        elif entry is None:
            raise ConfirmationError('INVALID_MONTHLY_EXPENSE_CALIBRATION')
        item.update(settled=settled, paid_period=expense_period(item, month))
    budget['month'] = month
    return budget


def account_differences(confirmation):
    from .models import CashPositionRevision
    rows=CashPositionRevision.objects.filter(confirmation=confirmation).select_related('previous_revision').order_by('position_id')
    return [dict(position_id=str(r.position_id),revision_id=str(r.pk),previous_revision_id=str(r.previous_revision_id),
        name=r.storage_label or '未命名存放位置',before_minor=str(r.previous_revision.amount_minor),
        actual_minor=str(r.amount_minor),difference_minor=str(r.amount_minor-r.previous_revision.amount_minor))
        for r in rows if r.previous_revision_id]


def calibrate(owner, value, *, today):
    from pam.authentication import managed_accounts
    from pam.authentication.owner import is_owner
    from .models import AccountConfirmation,CashPosition,CashPositionRevision,CashflowEvent,FinancialStateRevision
    from .confirmation import current_revision,MANUAL
    from .cash import write_revision,cash_fact
    from .cashflow import project_cashflow,snapshot_cashflow,serialize_event
    from .cashflow_settlement import SALARY_INCLUDED_LABEL
    from .financial_state import normalize_financial_state
    from pam.core.transactions import run_short_write,bump_generation
    from pam.core.audit import record_audit,AuditChange
    from pam.core.references import EntityRef,RevisionRef
    from pam.core.models import CoreAudit
    required={'as_of_date','salary_in_balance','accounts','base_generation','idempotency_key'}
    if type(value) is not dict or set(value) not in (required,required|{'fixed_expense_paid'}):
        raise ConfirmationError('INVALID_CASH_CALIBRATION')
    from pam.core.values import INT64_MAX
    if type(value['base_generation']) is not int or not 0<=value['base_generation']<=INT64_MAX:
        raise ConfirmationError('INVALID_CASH_CALIBRATION')
    try:day=date.fromisoformat(value['as_of_date'])
    except (TypeError,ValueError):raise ConfirmationError('INVALID_CASHFLOW_DATE') from None
    if day.isoformat()!=value['as_of_date'] or day>today or type(value['salary_in_balance']) is not bool:
        raise ConfirmationError('EXPLICIT_DATED_SALARY_STATUS_REQUIRED')
    key=value['idempotency_key']
    if not isinstance(key,str) or not KEY.fullmatch(key) or len(key)>90:
        raise ConfirmationError('INVALID_IDEMPOTENCY_KEY')
    if type(value['accounts']) is not list or not 1<=len(value['accounts'])<=100:
        raise ConfirmationError('ALL_CASH_ACCOUNTS_REQUIRED')
    amounts={}
    for row in value['accounts']:
        if type(row) is not dict or set(row)!={'position_id','revision_id','amount'}:
            raise ConfirmationError('INVALID_CASH_CALIBRATION')
        identity=uuid_text(row['position_id']);uuid_text(row['revision_id'])
        if identity in amounts:raise ConfirmationError('ALL_CASH_ACCOUNTS_REQUIRED')
        amounts[identity]=(row['revision_id'],number(row['amount'], MONEY, field='accounts.amount'))
    request_hash=digest(value)
    def result(confirmation):
        event=CashflowEvent.objects.get(owner=owner,idempotency_key='cal:'+key)
        return dict(confirmation_id=str(confirmation.pk),balance_minor=event.amount_minor,
            as_of_date=day.isoformat(),salary_in_balance=value['salary_in_balance'],generation=confirmation.published_generation,
            account_differences=account_differences(confirmation))
    def mutate():
        if managed_accounts.enabled() and not is_owner(owner):
            raise ConfirmationError('OWNER_REQUIRED', 403)
        old=AccountConfirmation.objects.filter(owner=owner,idempotency_key='cal:'+key).first()
        if old:
            if old.request_hash!=request_hash:raise ConfirmationError('IDEMPOTENCY_CONFLICT',409)
            return result(old)
        revisions={}
        for position in CashPosition.objects.filter(owner=owner):
            row=current_revision(position,CashPositionRevision,'position')
            if row and row.operation!='ARCHIVE' and row.cash_kind!='FIXED_EXPENSE':revisions[str(position.pk)]=row
        if set(amounts)!=set(revisions):raise ConfirmationError('ALL_CASH_ACCOUNTS_REQUIRED',409)
        for identity,row in revisions.items():
            if str(row.pk) != amounts[identity][0]:
                raise ConfirmationError('STALE_REVISION', 409, details={'field': 'accounts.revision_id'})
            if day < row.as_of_date:
                raise date_conflict(row.as_of_date, day)
        snapshot=snapshot_cashflow(owner.pk,date.max)
        if snapshot['events'] and day<date.fromisoformat(snapshot['events'][-1]['as_of_date']):
            raise date_conflict(snapshot['events'][-1]['as_of_date'], day)
        projected=project_cashflow(snapshot,day)
        if projected['pending_simulation_ids']:raise ConfirmationError('CASH_PENDING_RECONCILIATION_REQUIRED',409)
        total=sum(scaled(amount,MONEY) for _,amount in amounts.values())
        if total>INT64_MAX:raise ConfirmationError('INVALID_CASHFLOW_AMOUNT')
        generation=bump_generation(value['base_generation'])
        confirmation=AccountConfirmation.objects.create(owner=owner,module='cash',period=day.strftime('%Y-%m'),as_of_date=day,
            source_kind='USER_MANUAL',content_hash=digest(dict(accounts=value['accounts'],as_of=day.isoformat())),
            preview_id=uuid4(),idempotency_key='cal:'+key,request_hash=request_hash,published_generation=generation,purpose=MANUAL)
        for identity,row in revisions.items():
            fact={**cash_fact(row),'amount':amounts[identity][1]}
            new=write_revision(row.position,row,fact,confirmation,'REVISE')
            record_audit(row.position.reference,owner,row,new,'REVISE',confirmation=confirmation.reference,timestamp=confirmation.confirmed_at)
        event=CashflowEvent(owner=owner,kind='BASELINE' if projected['state']=='UNSET' else 'BALANCE_CHECK',as_of_date=day,
            amount_minor=total,label=SALARY_INCLUDED_LABEL if value['salary_in_balance'] else '逐账户实际余额校对；本月工资未到账',
            idempotency_key='cal:'+key,request_hash=request_hash,published_generation=generation)
        try:project_cashflow(dict(snapshot,events=[*snapshot['events'],serialize_event(event)]),day)
        except ValueError:raise ConfirmationError('INVALID_CASHFLOW_TRANSITION',409) from None
        event.save()
        change=AuditChange(EntityRef('cashflow_event',event.pk),None,RevisionRef('cashflow_event_revision',event.pk,1),event.created_at,'CREATE')
        CoreAudit.objects.create(actor=owner,created_at=event.created_at,schema_version=1,payload=change.canonical_json(),content_hash=change.content_hash)
        previous=FinancialStateRevision.objects.filter(owner=owner).order_by('-published_generation').first()
        payload=previous.payload.copy() if previous else dict(as_of=day.isoformat(),liabilities_confirmed=False,liabilities=[],
            include_cash=True,include_bonds=True,salary_minor=None,salary_day=None,salary_in_balance=None,
            monthly_dca_minor=None,remaining_dca_minor=None,remaining_dca_month=None)
        if date.fromisoformat(payload['as_of']) > today:
            raise ConfirmationError('FINANCIAL_DATE_IN_FUTURE')
        payload.update(as_of=max(payload['as_of'],day.isoformat()),salary_in_balance=value['salary_in_balance'],salary_balance_month=day.strftime('%Y-%m'))
        budget = payload.get('expense_budget')
        if 'fixed_expense_paid' in value or (budget and budget['month'] < day.isoformat()[:7]):
            payload['expense_budget'] = _calibrate_expenses(budget, value.get('fixed_expense_paid', {}), day, str(event.pk))
        try:
            payload=normalize_financial_state(payload)
        except (TypeError, ValueError):
            raise ConfirmationError('INVALID_MONTHLY_EXPENSE_CALIBRATION') from None
        state=FinancialStateRevision.objects.create(owner=owner,previous_revision=previous,payload=payload,content_hash=digest(payload),
            as_of_date=date.fromisoformat(payload['as_of']),published_generation=generation,idempotency_key='cal_'+digest(key))
        change=AuditChange(EntityRef('financial_state',state.pk),None if previous is None else RevisionRef('financial_state_revision',previous.pk,1),
            RevisionRef('financial_state_revision',state.pk,1),state.created_at,'CREATE' if previous is None else 'REVISE')
        CoreAudit.objects.create(actor=owner,created_at=state.created_at,schema_version=1,payload=change.canonical_json(),content_hash=change.content_hash)
        return result(confirmation)
    return run_short_write(mutate,idempotent=True,max_attempts=3)
