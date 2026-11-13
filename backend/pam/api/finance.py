"""Owner personal forecast assumptions; reads never produce actual cash."""
from pam.accounts.api import endpoint, _body, _response
from pam.accounts.errors import ConfirmationError
from pam.accounts.financial_state import save_financial_state
from pam.accounts.financial_models import FinancialStateRevision
from pam.core.transactions import read_transaction


def serialize(row):
    return None if row is None else dict(id=str(row.pk),payload=row.payload,content_hash=row.content_hash,
        base_generation=row.published_generation)


@endpoint('GET')
def state(request):
    if request.GET:
        raise ConfirmationError()
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from pam.accounts.dca_schedule import capture_budget
    from pam.accounts.cashflow import snapshot_cashflow
    day=datetime.now(ZoneInfo('Asia/Shanghai')).date()
    from pam.accounts.models import CashPosition,CashPositionRevision
    from pam.accounts.confirmation import current_revision
    with read_transaction():
        row=FinancialStateRevision.objects.filter(owner=request.user).order_by('-published_generation').first()
        fixed=[]
        for position in CashPosition.objects.filter(owner=request.user):
            revision=current_revision(position,CashPositionRevision,'position')
            if revision and revision.cash_kind=='FIXED_EXPENSE':fixed.append(revision.amount_minor)
        return _response(request,serialize(row),dca_budget=capture_budget(request.user.pk,day,events=snapshot_cashflow(request.user.pk,day)['events']),
            monthly_fixed_expense_minor=sum(fixed) if fixed else None)


@endpoint('POST')
def save_state(request):
    body=_body(request,{'payload','base_revision','base_generation'})
    try:
        row=save_financial_state(request.user,body['payload'],body['base_revision'],body['base_generation'],
            request.headers.get('Idempotency-Key'))
    except (TypeError,ValueError):
        raise ConfirmationError('INVALID_FINANCIAL_STATE') from None
    return _response(request,serialize(row))


def financial_state(request):
    return save_state(request) if request.method=='POST' else state(request)


from .common import asset_get
from .metrics import metric


@asset_get()
def coverage(ctx, query):
    return dict(net_assets=metric(ctx,'finance.net_assets'),
        forecast=ctx.assessment.get('financial') or dict(state='UNKNOWN',reason='FINANCIAL_POLICY_NOT_CAPTURED',payments=[])),None
