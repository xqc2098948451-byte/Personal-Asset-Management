"""Batch capture of scheduled transfers for immutable valuation inputs."""
from collections import defaultdict

from .dca_deduction import STATUS, _after_anchor, _status_at, cash_delta, cutoff, fund_bucket
from .models import CashPositionRevision, DCACashBinding, DCADeductionRecord, Holding, HoldingRevision


def capture_effects(owner_id, accounts, day, at, *, cashflow=None):
    """Freeze automatic transfers alongside the unmodified manual account inputs."""
    records = list(DCADeductionRecord.objects.filter(plan__owner_id=owner_id, cash_position__owner_id=owner_id,
        deduction_date__lte=day, created_at__lte=at).exclude(status=STATUS.SKIPPED)
        .select_related('plan__fund', 'plan__holding').order_by('deduction_date', 'pk'))
    if not records and not DCACashBinding.objects.filter(plan__owner_id=owner_id,
            cash_position__owner_id=owner_id, bound_at__lte=at).exists():
        return None
    cash_ids = [a['reference']['id'] for a in accounts if a['reference']['entity_type'] == 'cash_position_revision']
    from django.db.models import OuterRef, Subquery

    grouped = defaultdict(list)
    for row in records:
        grouped[row.cash_position_id].append(row)
    anchors = CashPositionRevision.objects.filter(position_id=OuterRef('position_id'),
        confirmation__published_generation__lte=OuterRef('confirmation__published_generation'),
        investmentsettlement__isnull=True, linked_cashflow_events__isnull=True
        ).order_by('-confirmation__published_generation')
    revisions = list(CashPositionRevision.objects.filter(pk__in=cash_ids).annotate(
        anchor_id=Subquery(anchors.values('pk')[:1])))
    by_id = CashPositionRevision.objects.in_bulk({r.anchor_id for r in revisions if r.anchor_id})
    cash = {str(r.position_id): cash_delta(by_id.get(r.anchor_id, r), grouped[r.position_id], at=at)
            for r in revisions}

    fallback = {}
    missing = {r.plan.fund_id for r in records if not r.plan.holding_id}
    for holding in Holding.objects.filter(owner_id=owner_id, fund_id__in=missing).order_by('pk'):
        fallback.setdefault((holding.module, holding.fund_id), holding)
    holdings = {r.plan_id: r.plan.holding or fallback.get((r.plan.module, r.plan.fund_id)) for r in records}
    chain = HoldingRevision.objects.filter(holding_id__in={h.pk for h in holdings.values() if h})
    leaves = chain.exclude(pk__in=chain.filter(previous_revision__isnull=False).values('previous_revision_id'))
    holding_revisions = {r.holding_id: r for r in leaves}
    funds = {}
    live_holdings = {a['entity']['id'] for a in accounts if a['reference']['entity_type'] == 'holding_revision'}
    for row in records:
        status = _status_at(row, at)
        if status == STATUS.REVERSED:
            continue
        holding = holdings[row.plan_id]
        revision = holding_revisions.get(holding.pk) if holding else None
        # A catch-up write can occur after a manual confirmation that already
        # covers the business deduction. Compare to its scheduled cutoff.
        if (status == STATUS.CONFIRMED and revision and revision.as_of_date >= row.deduction_date
                and cutoff(row.deduction_date) <= revision.created_at <= at):
            continue
        holding_id = str(holding.pk) if holding else None
        key = holding_id if holding_id in live_holdings else str(row.plan_id)
        fund = funds.setdefault(key, dict(module=row.plan.module, fund_code=row.plan.fund.fund_code,
            fund_id=str(row.plan.fund_id), bucket=fund_bucket(row.plan, holding),
            manual_holding=key in live_holdings, units_micro=0, cost_minor=0, pending_minor=0,
            pending_ref=None, confirmed_ref=None))
        reference = dict(id=str(row.pk), date=row.deduction_date.isoformat())
        if status == STATUS.PENDING_NAV:
            fund['pending_minor'] += row.amount_minor
            fund['pending_ref'] = reference
        else:
            fund['units_micro'] += row.confirmed_units_micro
            fund['cost_minor'] += row.amount_minor
            fund['confirmed_ref'] = reference
    effects = dict(cash=cash, funds=funds)
    if cashflow is not None:
        from .models import CashflowEvent

        anchor_id = next((event['id'] for event in reversed(cashflow['events'])
            if event['kind'] in ('BASELINE', 'BALANCE_CHECK')), None)
        anchor = CashflowEvent.objects.get(pk=anchor_id, owner_id=owner_id) if anchor_id else None
        active = (STATUS.PENDING_NAV, STATUS.CONFIRMED)
        effects['cash_book_net_minor'] = sum(r.amount_minor for r in records if _status_at(r, at) in active)
        effects['cash_book_absorbed_minor'] = sum(r.amount_minor for r in records
            if anchor and not _after_anchor(anchor, r.deduction_date) and _status_at(r, anchor.created_at) in active)
    return effects
