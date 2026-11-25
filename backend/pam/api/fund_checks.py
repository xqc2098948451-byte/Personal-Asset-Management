from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pam.accounts.models import DCAPlanRevision, FundCalculationCheck
from pam.accounts.dca_confirmation import expected_confirmation
from pam.jobs.cash_simulation import due_on
from pam.market.trading_calendars import evaluate_dca_subscription
from .system import system_get


def read_checks(owner_id):
    rows = FundCalculationCheck.objects.filter(holding_revision__holding__owner_id=owner_id).order_by('-created_at', '-id')[:120]
    return dict(rule_status='USER_RULE_UNVERIFIED', rows=[dict(**row.payload, id=str(row.pk),
        checked_at=row.created_at) for row in rows], upcoming=upcoming(owner_id))


def upcoming(owner_id, today=None):
    today = today or datetime.now(ZoneInfo('Asia/Shanghai')).date()
    latest = {}
    for row in DCAPlanRevision.objects.filter(plan__owner_id=owner_id).select_related('plan__fund', 'plan__holding', 'confirmation').order_by('confirmation__published_generation'):
        if row.as_of_date <= today:
            latest[row.plan_id] = row
    result = []
    for row in latest.values():
        plan = row.plan
        if not row.active or not row.amount_minor or plan.holding_id and plan.holding.archived_at:
            continue
        bucket = plan.holding.bucket if plan.holding_id else None
        scheduled = None
        for offset in range(31):
            day = today + timedelta(days=offset)
            if day < row.effective_date:
                continue
            decision = evaluate_dca_subscription(plan.module, plan.fund.fund_code, bucket, day)
            if decision.status == 'UNKNOWN':
                scheduled = expected_confirmation(plan.module, plan.fund.fund_code, bucket, day)
                break
            if decision.status == 'OPEN' and due_on(row.frequency_kind, row.effective_date, day, subscription_status=decision.status):
                scheduled = expected_confirmation(plan.module, plan.fund.fund_code, bucket, day)
                break
        result.append(dict(plan_id=str(plan.pk), fund_code=plan.fund.fund_code, module=plan.module,
            amount=str(row.amount_minor // 100) + '.' + str(row.amount_minor % 100).zfill(2),
            confirmation=scheduled, fee_status='FEE_UNCONFIRMED' if row.purchase_terms is None else 'FEE_CONFIRMED'))
    return result


fund_checks = system_get(read_checks, 'FUND_CHECKS', account_scoped=True)

from pam.accounts.api import endpoint, _response


@endpoint('GET')
def holding_day(request, holding_id):
    from pam.accounts.confirmation import current_revision, serialize_confirmation
    from pam.accounts.dated_fund_checks import basis_for, receipt
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.funds import business_date, uuid_text
    from pam.accounts.models import AccountConfirmation, DatedFundCheck, Holding, HoldingRevision
    from pam.core.transactions import read_transaction

    query = request.GET
    if any(len(query.getlist(key)) != 1 for key in query):
        raise ConfirmationError()
    with read_transaction():
        holding = Holding.objects.select_related('fund').filter(pk=holding_id, owner=request.user).first()
        if holding is None:
            raise ConfirmationError('NOT_FOUND', 404)
        if set(query) == {'preview_id'}:
            preview = uuid_text(query['preview_id'])
            historical = DatedFundCheck.objects.filter(holding=holding, preview_id=preview).first()
            current = AccountConfirmation.objects.filter(owner=request.user, preview_id=preview,
                holding_revisions__holding=holding).first()
            return _response(request, {'receipt': receipt(historical) if historical else
                serialize_confirmation(current, facts=False) if current else None})
        if set(query) not in ({'as_of'}, {'as_of', 'nav_date'}):
            raise ConfirmationError()
        day = date.fromisoformat(business_date(query['as_of']))
        nav = date.fromisoformat(business_date(query['nav_date'])) if 'nav_date' in query else None
        latest = current_revision(holding, HoldingRevision, 'holding')
        if latest is None:
            raise ConfirmationError('NOT_FOUND', 404)
        return _response(request, basis_for(holding, latest, day, nav))
