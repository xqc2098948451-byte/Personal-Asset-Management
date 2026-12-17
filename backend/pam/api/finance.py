"""Owner financial assumptions and explicit cash settlement commands."""
from pam.accounts.api import endpoint, _body, _response
from pam.accounts.errors import ConfirmationError
from pam.accounts.financial_state import InvalidFinancialStateField, save_financial_state
from pam.accounts.financial_models import FinancialStateRevision
from pam.core.transactions import read_transaction
from pam.accounts.monthly_expenses import wire_budget
import re


def read_money_fields(value):
    if isinstance(value, list):
        return [read_money_fields(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key.endswith('_minor') and isinstance(item, str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,18})', item):
            result[key] = int(item)
        else:
            result[key] = read_money_fields(item)
    return result



def serialize(row):
    return None if row is None else dict(id=str(row.pk),payload=wire_budget(row.payload),content_hash=row.content_hash,
        base_generation=row.published_generation)


@endpoint('GET')
def state(request):
    if request.GET:
        raise ConfirmationError()
    from pam.core.clock import business_date
    from pam.accounts.dca_schedule import capture_budget
    from pam.accounts.cashflow import snapshot_cashflow
    from pam.market.fx_rates import latest_fx_rate
    day=business_date()
    import json
    from pam.accounts.models import CashflowEvent,AccountConfirmation
    from pam.calculation.models import CurrentAssessment
    with read_transaction():
        row=FinancialStateRevision.objects.filter(owner=request.user).order_by('-published_generation').first()
        compact=CurrentAssessment.objects.filter(owner=request.user).values_list('assessment__run__compact_manifest',flat=True).first()
        frozen=wire_budget(json.loads(compact).get('financial',{}).get('cash_budget')) if compact else None
        evidence=CashflowEvent.objects.filter(owner=request.user,as_of_date__range=(day.replace(day=1),day),
            kind__in=('EXPENSE','BASELINE','BALANCE_CHECK')).exclude(
                deduplication_key__startswith='debt:').order_by('published_generation')
        confirmations=set(AccountConfirmation.objects.filter(owner=request.user,module='cash',as_of_date__range=(day.replace(day=1),day),
            idempotency_key__startswith='cal:').values_list('idempotency_key','published_generation','as_of_date'))
        receipts=[dict(id=str(e.pk),kind=e.kind,date=e.as_of_date.isoformat(),label=e.label,amount_minor=e.amount_minor)
            for e in evidence if e.kind=='EXPENSE' or (e.idempotency_key,e.published_generation,e.as_of_date) in confirmations]
        return _response(request,serialize(row),dca_budget=wire_budget(capture_budget(request.user.pk,day,events=snapshot_cashflow(request.user.pk,day)['events'])),
            monthly_fixed_expense_minor=frozen['total_minor'] if frozen and frozen['month']==day.isoformat()[:7] else None,
            published_budget=frozen,expense_evidence=wire_budget(receipts),business_date=day.isoformat(),
            fx_rate=latest_fx_rate(as_of=day))


@endpoint('POST')
def save_state(request):
    body=_body(request,{'payload','base_revision','base_generation'},max_bytes=524288)
    try:
        row=save_financial_state(request.user,read_money_fields(body['payload']),body['base_revision'],body['base_generation'],
            request.headers.get('Idempotency-Key'))
    except InvalidFinancialStateField as exc:
        raise ConfirmationError('INVALID_FINANCIAL_STATE', details={'field': exc.field}) from None
    except (TypeError,ValueError):
        raise ConfirmationError('INVALID_FINANCIAL_STATE', details={'field': 'payload'}) from None
    return _response(request,serialize(row))


def financial_state(request):
    return save_state(request) if request.method=='POST' else state(request)


@endpoint('POST')
def installment_preview(request):
    from pam.accounts.financial_state import integer
    from pam.accounts.installments import preview_schedule, rebase_schedule
    body=read_money_fields(_body(request, {'rule','opening_principal_minor','annual_rate','first_due','count','rows'},
        optional={'current_principal_minor', 'paid_count'}, max_bytes=131072))
    try:
        current = body.pop('current_principal_minor', None)
        paid = body.pop('paid_count', 0)
        schedule=preview_schedule(**body)
        if current is not None:
            schedule = rebase_schedule(dict(schedule=schedule, first_due=body['first_due'], count=body['count'],
                paid_count=integer(paid, body['count']), principal_minor=integer(current)))['schedule']
    except (ValueError,TypeError,OverflowError):
        raise ConfirmationError('INVALID_INSTALLMENT_SCHEDULE') from None
    return _response(request,wire_budget(schedule))


@endpoint('POST')
def settle_expense(request):
    return _payment_response(request, 'fixed', {'expense_id', 'settled'})


@endpoint('POST')
def repay_liability(request):
    return _payment_response(request, 'debt', {'debt_id', 'installment_index'}, optional={'principal_minor'})


def _payment_response(request, payment, fields, *, optional=frozenset()):
    from pam.accounts.cashflow_settlement import record_payment

    body = _body(request, {'as_of_date', 'amount', 'base_generation', 'base_revision'} | fields,
        optional=optional | {'cash_position_id', 'cash_revision_id'})
    result = record_payment(request.user, payment, read_money_fields(body), request.headers.get('Idempotency-Key'))
    return _response(request, wire_budget(result), generation=result['generation'], status=201)


from .common import asset_get
from .metrics import metric


@asset_get()
def coverage_timeline(ctx, query):
    from datetime import date
    from pam.calculation.liabilities import coverage_timeline as replay

    financial = ctx.assessment.get('financial') or dict(state='UNKNOWN', reason='FINANCIAL_POLICY_NOT_CAPTURED', payments=[])
    timeline = replay(ctx.manifest, financial, date.fromisoformat(ctx.valuation_date))
    return wire_budget(dict(forecast=financial, timeline=timeline)), None


@asset_get()
def coverage(ctx, query):
    return dict(net_assets=metric(ctx,'finance.net_assets'),
        forecast=wire_budget(ctx.assessment.get('financial') or dict(state='UNKNOWN',reason='FINANCIAL_POLICY_NOT_CAPTURED',payments=[]))),None
