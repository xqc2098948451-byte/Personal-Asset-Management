"""Owner-scoped state. Assessment replay never reads live reservations."""
import json
from decimal import Decimal
from uuid import UUID

from django.utils import timezone

from pam.accounts.models import CashflowEvent, DCADeductionRecord, DCAPlan
from pam.market.models import MarketState
from pam.core.email_alerts import safe_enqueue
from pam.core.transactions import bump_generation, read_generation
from pam.strategy.errors import StrategyError
from pam.strategy.models import CapitalState, FmsaSnapshot, SavingsReservation
from pam.history.models import DailyAssetSnapshot
from pam.strategy.service import current_activation
from ..asymmetric_capital import split_savings
from ..context import arithmetic
from ..models import CurrentAssessment


def portfolio_history(owner_id, day, at, *, has_state=None):
    # Chain daily returns net of external flows, retaining only the last peak ratio.
    rows = DailyAssetSnapshot.objects.filter(owner_id=owner_id, business_date__lt=day,
        updated_at__lte=at).order_by('business_date').values_list(
            'business_date', 'total_assets')
    previous = None
    ratio = Decimal(1)
    flows = {}
    for when, kind, amount in CashflowEvent.objects.filter(owner_id=owner_id, created_at__lte=at,
            as_of_date__lte=day, kind__in=('SALARY', 'INCOME', 'EXPENSE')).values_list(
                'as_of_date', 'kind', 'amount_minor'):
        flows[when] = flows.get(when, 0) + (-amount if kind == 'EXPENSE' else amount)
    pending = sorted(flows.items(), reverse=True)
    for when, total in rows:
        if total is None:
            return dict(valid=False)
        external = 0
        while pending and pending[-1][0] <= when:
            external += pending.pop()[1]
        try:
            total = Decimal(total)
            if not total.is_finite() or total <= 0:
                return dict(valid=False)
            if previous is not None:
                adjusted = total - Decimal(external) / 100
                if adjusted <= 0:
                    return dict(valid=False)
                ratio = min(Decimal(1), ratio * adjusted / previous)
        except ArithmeticError:
            return dict(valid=False)
        previous = total
    if previous and previous > 0:
        return dict(previous=str(previous), ratio=str(ratio), flow_minor=sum(v for _, v in pending))

    if has_state is None:
        has_state = CapitalState.objects.filter(owner_id=owner_id).exists()
    # Only true onboarding can use the first-observation exemption.
    if has_state or DailyAssetSnapshot.objects.filter(owner_id=owner_id, business_date__lte=day).exists():
        return dict(valid=False)


def capture_capital(owner_id, day, at, accounts):
    from .capital_inputs import clean_fmsa
    snapshot = FmsaSnapshot.objects.filter(fetched_at__lte=at).order_by('-fetched_at', '-pk').first()
    state = CapitalState.objects.filter(owner_id=owner_id).first()
    reserved = sum(split['tactical_minor'] for split in SavingsReservation.objects.filter(
        owner_id=owner_id).values_list('split', flat=True))
    from pam.accounts.dca_deduction import _status_at, STATUS, fund_bucket
    from pam.market.purchase_notices.projection import dca_notices
    from pam.market.purchase_rules import purchase_channel

    spent, by_channel, buckets, channels = {}, {}, {}, {}
    plans = {str(plan.pk): plan for plan in DCAPlan.objects.filter(owner_id=owner_id).select_related('holding', 'fund')}
    for row in accounts:
        entity, data = row['entity'], row['data']
        code = entity.get('fund_code')
        if row['reference']['entity_type'] == 'holding_revision':
            channels.setdefault(code, set())
        elif (row['reference']['entity_type'] == 'dca_plan_revision' and data['active']
              and data['amount_minor'] > 0 and max(data['as_of_date'], data['effective_date']) <= day.isoformat()):
            plan = plans[entity['id']]
            bucket = fund_bucket(plan, plan.holding)
            if bucket:
                buckets.setdefault(code, set()).add(bucket)
            channels.setdefault(code, set()).add(purchase_channel(data.get('purchase_terms')))
    notices = {code: {channel: list(dca_notices(code, channel, day, at))
                      for channel in sorted(values or {'OTHER'})} for code, values in channels.items()}

    def add(code, terms, amount):
        totals = by_channel.setdefault(purchase_channel(terms), {})
        totals[code] = totals.get(code, 0) + amount
        spent[code] = spent.get(code, 0) + amount

    for row in DCADeductionRecord.objects.filter(plan__owner_id=owner_id, deduction_date=day,
            created_at__lte=at).select_related('plan__fund', 'plan_revision'):
        if _status_at(row, at) in (STATUS.PENDING_NAV, STATUS.CONFIRMED):
            add(row.plan.fund.fund_code, row.plan_revision.purchase_terms, row.amount_minor)
    simulations = CashflowEvent.objects.filter(owner_id=owner_id, as_of_date=day, created_at__lte=at,
        kind='SIMULATED_INVESTMENT', plan__isnull=False).exclude(
            cashflowevent__kind='CANCEL_SIMULATION', cashflowevent__created_at__lte=at)
    for values in simulations.values_list('plan__fund__fund_code', 'plan_revision__purchase_terms', 'amount_minor'):
        add(*values)
    with arithmetic():
        history = portfolio_history(owner_id, day, at, has_state=state is not None)
    return dict(phase=state.phase if state else 'ACTIVE', queue=state.queue if state else {},
                reserved_minor=reserved, spent=spent, spent_by_channel=by_channel, notices=notices,
                plan_buckets={code: sorted(values) for code, values in buckets.items()},
                history=history, fmsa=clean_fmsa(snapshot, day, at) if snapshot else None)


def publish_capital(owner_id, assessment_id, report):
    state, _ = CapitalState.objects.select_for_update().get_or_create(owner_id=owner_id)
    if state.phase != report['previous_phase']:
        raise ValueError('STALE_CAPITAL_PHASE')
    state.phase = report['phase']
    state.can_confirm = report['can_confirm']
    state.assessment_id = assessment_id
    if report['plan'] is not None:
        state.queue = report['plan']['q1_minor']
    state.save()
    triggers = {
        'survival': report['floor'].get('state') == 'SHORTFALL',
        'drawdown': report.get('drawdown_alert') is True,
        'downshift': state.phase == 'DOWNSHIFT',
        'rearm_pending': state.phase == 'REARM_PENDING',
        'qdii': report.get('anomaly') is True,
        'q1': report.get('resumed') is True,
    }
    for rule, triggered in triggers.items():
        if triggered:
            safe_enqueue(rule, str(owner_id))


def _eligible_events(owner_id, activation, run):
    return CashflowEvent.objects.filter(owner_id=owner_id, kind__in=('SALARY', 'INCOME'),
        created_at__gt=activation.effective_at, created_at__lte=run.valuation_at,
        as_of_date__lte=run.valuation_date, amount_minor__gt=0)


def snapshot(owner_id):
    state = CapitalState.objects.filter(owner_id=owner_id).first()
    current = CurrentAssessment.objects.select_related('assessment__run').filter(owner_id=owner_id).first()
    if not state or not current or current.assessment_id != state.assessment_id:
        raise StrategyError('NOT_FOUND', 404)
    run = current.assessment.run
    compact = json.loads(run.compact_manifest)
    report = compact.get('financial', {}).get('capital')
    if report is None:
        raise StrategyError('NOT_FOUND', 404)
    activation = current_activation(owner_id)
    valid = (run.data_generation == read_generation() and run.valuation_date == timezone.localdate()
             and run.strategy_version_id == activation.strategy_version_id
             and MarketState.objects.filter(pk=1, data_generation=compact['market_generation'], integrity_ok=True).exists())
    params = json.loads(run.input_manifest)['strategy_configuration']['parameters']
    reserved = set(SavingsReservation.objects.filter(owner_id=owner_id).values_list('event_key', flat=True))
    events = _eligible_events(owner_id, activation, run).order_by('as_of_date', 'created_at', 'pk')
    pending = [dict(event_key=str(e.pk), as_of_date=e.as_of_date.isoformat(), kind=e.kind,
                    label=e.label, amount_minor=e.amount_minor) for e in events if str(e.pk) not in reserved]
    return run, dict(assessment_id=str(state.assessment_id), report=report, phase=state.phase,
                     current=valid, can_confirm=valid and state.can_confirm,
                     downshift_mode=params['goal.downshift_mode']['value'], pending_savings=pending)


def command(owner_id, body):
    state = CapitalState.objects.select_for_update().filter(owner_id=owner_id).first()
    action = body['action']
    if action == 'RESERVE':
        try:
            key = str(UUID(str(body['event_id'])))
        except (TypeError, ValueError):
            raise StrategyError('INVALID_EVENT') from None
        amount = body['net_minor']
        if type(amount) is not int or amount <= 0:
            raise StrategyError('INVALID_AMOUNT')
        prior = SavingsReservation.objects.filter(owner_id=owner_id, event_key=key).first()
        if prior:
            if sum(prior.split.values()) != amount:
                raise StrategyError('EVENT_CONFLICT', 409)
            return prior.split
    pointer = CurrentAssessment.objects.select_related('assessment__run').filter(owner_id=owner_id).first()
    activation = current_activation(owner_id)
    if not state or not pointer or str(state.assessment_id) != body['assessment_id'] or pointer.assessment_id != state.assessment_id:
        raise StrategyError('STALE_ASSESSMENT', 409)
    run = pointer.assessment.run
    if (run.strategy_version_id != activation.strategy_version_id or run.data_generation != read_generation()
            or run.valuation_date != timezone.localdate()):
        raise StrategyError('STALE_ASSESSMENT', 409)
    manifest = json.loads(run.input_manifest)
    if not MarketState.objects.filter(pk=1, data_generation=manifest['market_generation'], integrity_ok=True).exists():
        raise StrategyError('STALE_ASSESSMENT', 409)
    params = manifest['strategy_configuration']['parameters']
    if action == 'REARM' and state.phase == 'REARM_PENDING' and state.can_confirm:
        state.phase = 'ACTIVE'
    elif action == 'PAUSE' and params['goal.downshift_mode']['value'] == 'MANUAL':
        state.phase = 'DOWNSHIFT'
    elif action == 'RESERVE':
        event = _eligible_events(owner_id, activation, run).filter(pk=key, amount_minor__gte=amount).first()
        report = json.loads(run.compact_manifest)['financial']['capital']
        floor = report['floor']
        if not event or floor['state'] == 'UNKNOWN':
            raise StrategyError('INVALID_SAVINGS_EVENT', 409)
        # The posted receipt is already included in available cash. Reconstruct its marginal coverage.
        cash_metric = run.metrics.get(metric_key='allocation.cash_total')
        if cash_metric.value is None:
            raise StrategyError('CASH_UNAVAILABLE', 409)
        before = max(0, int(Decimal(cash_metric.value) * 100) - amount)
        gap = max(0, floor['tier1_minor'] - before, floor['tier2_minor'] - before - floor['eligible_bond_minor'])
        split = split_savings(amount, gap, Decimal(params['asymmetric.tactical_share']['value']),
                              state.phase != 'ACTIVE' or report.get('drawdown_alert', False))
        SavingsReservation.objects.create(owner_id=owner_id, event_key=key, split=split)
        bump_generation(run.data_generation)
        return split
    else:
        raise StrategyError('INVALID_PHASE', 409)
    state.can_confirm = False
    state.save()
    bump_generation(run.data_generation)
    return {'phase': state.phase}
