"""Owner-scoped commands for the automatic DCA ledger."""
from datetime import timedelta

from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone

from pam.accounts.api import _body, endpoint
from pam.accounts.dca_deduction import (SHANGHAI, STATUS, active_plan_revision,
                                        change_binding, deduction_confirmation_dates, deduction_purchase_quote,
                                        reverse_deduction)
from pam.accounts.errors import ConfirmationError
from pam.accounts.funds import uuid_text
from pam.accounts.models import CashPositionRevision, DCACashBinding, DCADeductionRecord, DCAPlan
from pam.accounts.confirmation import current_revision
from pam.core.transactions import read_generation, read_transaction
from pam.market.calendar_runtime import snapshot_context


def _response(request, data):
    response = JsonResponse(dict(schema_version='dca-deductions-v1', request_id=request.request_id,
                                 data_generation=read_generation(), data=data))
    response['Cache-Control'] = 'no-store'
    return response


def _record(row, *, cash_revisions=None, forecast_through=None, active_revision_for=active_plan_revision):
    revision = (cash_revisions[row.cash_position_id] if cash_revisions is not None
                else current_revision(row.cash_position_id, CashPositionRevision, 'position'))
    expected_date = pending_reason = None
    if row.status == STATUS.PENDING_NAV:
        if forecast_through is not None:
            _, expected_date = deduction_confirmation_dates(row, forecast_through)
        if deduction_purchase_quote(row, active_revision_for) is None:
            pending_reason = 'MISSING_PURCHASE_TERMS'
    return dict(id=row.pk, plan_id=row.plan_id, fund_code=row.plan.fund.fund_code, cash_position_id=row.cash_position_id,
        cash_account_name=revision.storage_label or revision.cash_kind, deduction_date=row.deduction_date,
        amount_minor=str(row.amount_minor), status=row.status, skip_reason=row.skip_reason or None,
        pending_reason=pending_reason,
        confirmation_nav_date=row.confirmation_nav_date, expected_confirmation_date=expected_date,
        confirmed_date=row.confirmed_at.astimezone(SHANGHAI).date() if row.confirmed_at is not None else None,
        confirmed_units_micro=str(row.confirmed_units_micro) if row.confirmed_units_micro is not None else None,
        net_amount_minor=str(row.net_amount_minor) if row.net_amount_minor is not None else None,
        fee_minor=str(row.fee_minor) if row.fee_minor is not None else None,
        created_at=row.created_at, reversed_at=row.reversed_at,
        reversible=row.status in (STATUS.PENDING_NAV, STATUS.CONFIRMED))


@endpoint('GET')
def deductions(request):
    if request.GET:
        raise ConfirmationError()
    owner = request.user
    at = timezone.now()
    today = at.astimezone(SHANGHAI).date()
    with read_transaction(), snapshot_context(at):
        bindings = dict(DCACashBinding.objects.filter(plan__owner=owner, cash_position__owner=owner)
                        .values_list('plan_id', 'cash_position_id'))
        plans, active_revisions = [], {}
        for plan in DCAPlan.objects.filter(owner=owner).select_related('fund', 'holding').order_by('pk'):
            revision = active_plan_revision(plan)
            if revision is not None:
                active_revisions[plan.pk] = revision
                plans.append(dict(plan_id=plan.pk, fund_code=plan.fund.fund_code,
                    frequency_kind=revision.frequency_kind, amount_minor=str(revision.amount_minor),
                    cash_position_id=bindings.get(plan.pk)))
        cash_accounts = []
        chain = CashPositionRevision.objects.filter(position__owner=owner)
        predecessors = chain.filter(previous_revision__isnull=False).values('previous_revision_id')
        cash_revisions = {r.position_id: r for r in chain.exclude(pk__in=predecessors).order_by('position_id')}
        for revision in cash_revisions.values():
            if revision.operation != 'ARCHIVE' and revision.cash_kind != 'FIXED_EXPENSE':
                cash_accounts.append(dict(id=revision.position_id, name=revision.storage_label or revision.cash_kind,
                                          cash_kind=revision.cash_kind))
        records = DCADeductionRecord.objects.filter(
            Q(deduction_date__range=(today - timedelta(days=29), today)) | Q(status=STATUS.PENDING_NAV),
            plan__owner=owner, cash_position__owner=owner,
        ).select_related('plan__fund', 'plan__holding', 'plan_revision').order_by('-deduction_date', 'pk')
        forecast_through = today + timedelta(days=365)
        return _response(request, dict(plans=plans, cash_accounts=cash_accounts,
            records=[_record(row, cash_revisions=cash_revisions, forecast_through=forecast_through,
                             active_revision_for=lambda plan: active_revisions.get(plan.pk)) for row in records]))


@endpoint('POST')
def binding(request):
    body = _body(request, {'plan_id', 'cash_position_id'}, optional={'expected_cash_position_id'})
    for field in ('plan_id', 'cash_position_id', 'expected_cash_position_id'):
        if field == 'plan_id' or body.get(field) is not None:
            uuid_text(body[field], field=field)
    return _response(request, change_binding(request.user.pk, **body))


@endpoint('POST')
def reverse(request, deduction_id):
    body = _body(request, set(), optional={'expected_status'}) if request.body else {}
    return _response(request, _record(reverse_deduction(request.user.pk, deduction_id, **body)))
