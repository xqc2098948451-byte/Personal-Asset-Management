"""Funding evidence for a positive change to an immutable holding cost."""

from datetime import date

from pam.core.clock import business_date
from pam.core.values import utc_now

from .errors import ConfirmationError, date_conflict
from .funds import MONEY, exact_keys, scaled, uuid_text


def normalize_source(value):
    if not isinstance(value, dict):
        raise ConfirmationError('INVALID_FUNDING_SOURCE')
    kind = value.get('kind')
    fields = {
        'HISTORICAL': ('anchor_id',) if 'anchor_id' in value else (),
        'CASH': ('position_id', 'revision_id'),
        'PENDING_INVESTMENT': ('simulation_id',),
        'DCA_RESERVE': ('deduction_id',),
    }.get(kind) if isinstance(kind, str) else None
    if fields is None:
        raise ConfirmationError('INVALID_FUNDING_SOURCE')
    exact_keys(value, ('kind', *fields))
    return {'kind': kind, **{key: uuid_text(value[key], field=key) for key in fields}}


def baseline_date(owner):
    from .models import CashflowEvent

    return CashflowEvent.objects.filter(owner=owner, kind='BASELINE').values_list('as_of_date', flat=True).first()


def as_cash_settlement(candidate, summary):
    from .funds import encoded

    if 'cash_settlement' in candidate:
        return candidate
    source = candidate.get('funding_source', {})
    if source.get('kind') != 'CASH':
        return None
    if len(summary['holdings']) != 1 or candidate['carry_forward'] or candidate['dca_changes']:
        raise ConfirmationError('SINGLE_INVESTMENT_SETTLEMENT_REQUIRED')
    change = summary['holdings'][0]
    old = scaled(change['old']['total_cost'], MONEY) if change['old'] else 0
    delta = scaled(change['new']['total_cost'], MONEY) - old
    if delta <= 0:
        raise ConfirmationError('FUNDING_SOURCE_WITHOUT_COST_INCREASE')
    return dict(candidate, cash_settlement=dict(kind='BUY', amount=encoded(delta, MONEY),
        buy_from={key: source[key] for key in ('position_id', 'revision_id')}))


def resolve_funding(candidate, summary, owner, *, historical_check=False):
    from .cashflow import project_cashflow, snapshot_cashflow
    from .models import CashflowEvent

    increases = {}
    for change in summary.get('holdings', []):
        if change['operation'] in ('CREATE', 'REVISE'):
            old = scaled(change['old']['total_cost'], MONEY) if change['old'] else 0
            delta = scaled(change['new']['total_cost'], MONEY) - old
            if delta > 0:
                increases[change['holding_id']] = delta
    source = candidate.get('funding_source')
    if 'cash_settlement' in candidate or historical_check:
        return None, None
    if not increases:
        if source and source['kind'] != 'HISTORICAL':
            raise ConfirmationError('FUNDING_SOURCE_WITHOUT_COST_INCREASE')
        return None, None
    if not source:
        raise ConfirmationError('HOLDING_FUNDING_SOURCE_REQUIRED', details={'field': 'funding_source'})

    day = date.fromisoformat(candidate['as_of'])
    today = business_date()
    if day > today:
        raise date_conflict(today, day, code='SETTLEMENT_DATE_IN_FUTURE', status=400)
    kind = source['kind']
    if kind == 'HISTORICAL' and 'anchor_id' not in source:
        cutoff = baseline_date(owner)
        if cutoff is None or day > cutoff:
            raise ConfirmationError('HISTORICAL_FUNDING_REQUIRES_CASH_ANCHOR', 409)
        return dict(source, baseline_date=cutoff.isoformat()), None
    if len(increases) != 1 or len(summary['holdings']) != 1:
        raise ConfirmationError('SINGLE_INVESTMENT_SETTLEMENT_REQUIRED')

    identity, amount = next(iter(increases.items()))
    change = summary['holdings'][0]
    if kind in ('DCA_RESERVE', 'PENDING_INVESTMENT') and change['new'].get('in_transit', {}).get('kind') != 'NONE':
        raise ConfirmationError('SETTLEMENT_PENDING_POSITION')
    if kind == 'DCA_RESERVE':
        require_holding_reserve(owner, candidate['module'], day, change, amount, source['deduction_id'])
        return source, identity

    snapshot = snapshot_cashflow(owner.pk, date.max)
    if snapshot['events'] and snapshot['events'][-1]['as_of_date'] > candidate['as_of']:
        raise date_conflict(snapshot['events'][-1]['as_of_date'], day)
    projected = project_cashflow(snapshot, day)
    if projected['state'] != 'READY':
        raise ConfirmationError('CASH_BASELINE_UNSET', 409)
    if kind == 'PENDING_INVESTMENT':
        simulation = CashflowEvent.objects.select_related('plan__fund').filter(
            owner=owner, pk=source['simulation_id'], kind='SIMULATED_INVESTMENT').first()
        if (simulation is None or str(simulation.pk) not in projected['pending_simulation_ids']
                or simulation.amount_minor != amount or not simulation.plan_id
                or simulation.plan.module != candidate['module']
                or simulation.plan.fund.fund_code != change['new'].get('fund_code')):
            raise ConfirmationError('INVALID_CASHFLOW_RECONCILIATION', 409)
        return source, identity

    if kind == 'HISTORICAL':
        from .dca_deduction import cash_available_minor
        from .models import CashPositionRevision

        # A real account calibration must have already removed exactly this
        # amount. A book-only balance check cannot fund a holding addition.
        last = snapshot['events'][-1]
        if (last['id'] != source['anchor_id'] or last['kind'] != 'BALANCE_CHECK'
                or last['as_of_date'] != candidate['as_of'] or projected['pending_simulation_ids']
                or projected['last_check']['difference'] * 100 != -amount):
            raise ConfirmationError('STALE_CASHFLOW_ANCHOR', 409)
        anchor = CashflowEvent.objects.get(pk=source['anchor_id'], owner=owner)
        calibration = CashPositionRevision.objects.filter(confirmation__owner=owner, confirmation__module='cash',
            confirmation__idempotency_key=anchor.idempotency_key, confirmation__request_hash=anchor.request_hash,
            confirmation__published_generation=anchor.published_generation, previous_revision__isnull=False
            ).select_related('previous_revision__confirmation')
        if not anchor.idempotency_key.startswith('cal:') or sum(
                cash_available_minor(row.previous_revision, day) - row.amount_minor for row in calibration) != amount:
            raise ConfirmationError('HISTORICAL_FUNDING_REQUIRES_CASH_ANCHOR', 409)
        return dict(source, cash_after_minor=int(projected['balance'] * 100)), identity

    # CASH is translated into the existing signed settlement protocol.
    raise ConfirmationError('INVALID_FUNDING_SOURCE')


def reserve_receipts(owner_id):
    from .models import FundCalculationCheck

    return FundCalculationCheck.objects.filter(holding_revision__holding__owner_id=owner_id,
        payload__funding_source__kind='DCA_RESERVE')


def protect_consumed_reserve(sender, instance, raw, using, **kwargs):
    if not raw and instance.status == sender.Status.REVERSED and reserve_receipts(instance.plan.owner_id).using(using).filter(
            payload__funding_source__deduction_id=str(instance.pk)).exists():
        raise ConfirmationError('DCA_RESERVE_ALREADY_CONSUMED', 409)


def funding_options(owner, module):
    from django.db.models import Exists, OuterRef
    from .models import CashflowEvent, DCADeductionRecord

    baseline = baseline_date(owner)
    last = CashflowEvent.objects.filter(owner=owner).order_by('-published_generation').first()
    anchor = (dict(id=str(last.pk), as_of=last.as_of_date.isoformat()) if last and last.kind == 'BALANCE_CHECK'
              and last.idempotency_key.startswith('cal:') else None)
    pending = CashflowEvent.objects.filter(owner=owner, kind='SIMULATED_INVESTMENT', plan__module=module,
        plan__owner=owner).filter(~Exists(CashflowEvent.objects.filter(simulation_id=OuterRef('pk'))))
    consumed = reserve_receipts(owner.pk).values_list('payload__funding_source__deduction_id', flat=True)
    reserves = DCADeductionRecord.objects.filter(plan__owner=owner, cash_position__owner=owner,
        plan__module=module, status=DCADeductionRecord.Status.CONFIRMED).exclude(pk__in=list(consumed))
    return dict(baseline_date=baseline.isoformat() if baseline else None, anchor=anchor,
        pending=[dict(id=str(row.pk), date=row.as_of_date.isoformat(), code=row.plan.fund.fund_code,
                      amount_minor=str(row.amount_minor)) for row in pending.select_related('plan__fund')[:50]],
        reserves=[dict(id=str(row.pk), date=row.confirmation_nav_date.isoformat(), code=row.plan.fund.fund_code,
                       amount_minor=str(row.amount_minor)) for row in reserves.select_related('plan__fund').order_by('-deduction_date')[:50]])


def require_holding_reserve(owner, module, day, change, amount, identity):
    from .dca_deduction import cutoff
    from .funds import UNITS
    from .models import DCADeductionRecord, HoldingRevision

    now = utc_now()
    candidates = DCADeductionRecord.objects.filter(plan__owner=owner, cash_position__owner=owner,
        plan__module=module, plan__fund__fund_code=change['new'].get('fund_code'),
        status=DCADeductionRecord.Status.CONFIRMED, confirmed_at__lte=now, deduction_date__lte=day)
    previous = HoldingRevision.objects.filter(pk=change['old_revision']).first() if change['old_revision'] else None
    consumed = set(reserve_receipts(owner.pk).values_list('payload__funding_source__deduction_id', flat=True))
    available = [row for row in candidates if str(row.pk) not in consumed and cutoff(row.deduction_date) <= now
                 and (previous is None or previous.as_of_date < row.deduction_date
                      or previous.created_at < cutoff(row.deduction_date))]
    if len(available) != 1 or str(available[0].pk) != identity:
        raise ConfirmationError('DCA_RESERVE_UNAVAILABLE', 409)
    row = available[0]
    old_units = previous.units_scaled if previous else 0
    if (row.amount_minor != amount or row.confirmation_nav_date > day
            or scaled(change['new']['units'], UNITS) - old_units != row.confirmed_units_micro
            or row.plan.holding_id and str(row.plan.holding_id) != change['holding_id']):
        raise ConfirmationError('DCA_RESERVE_UNAVAILABLE', 409)


def write_funding(confirmation, revision, funding):
    from pam.core.transactions import require_short_write_transaction
    from .cashflow import audit_cashflow
    from .funds import digest
    from .models import CashflowEvent

    require_short_write_transaction()
    if funding['kind'] == 'DCA_RESERVE':
        return  # The immutable FundCalculationCheck records the absorbed deduction.
    if funding['kind'] == 'PENDING_INVESTMENT':
        simulation = CashflowEvent.objects.get(pk=funding['simulation_id'], owner=confirmation.owner)
        facts = dict(kind='RECONCILE_INVESTMENT', simulation=simulation, actual_revision_id=revision.pk,
            plan_id=simulation.plan_id, plan_revision_id=simulation.plan_revision_id, amount_minor=simulation.amount_minor)
    else:
        facts = dict(kind='BALANCE_CHECK', amount_minor=funding['cash_after_minor'], label='投资成本与现金校对对账')
    row = CashflowEvent.objects.create(owner=confirmation.owner, as_of_date=confirmation.as_of_date,
        created_at=confirmation.confirmed_at, published_generation=confirmation.published_generation,
        idempotency_key=f'holding-funding:{confirmation.pk}', request_hash=digest(funding), **facts)
    audit_cashflow(row)
