"""Owner-scoped state. Assessment replay never reads live reservations."""
import json
from decimal import Decimal
from uuid import UUID

from django.utils import timezone

from pam.accounts.models import CashflowEvent, DCADeductionRecord, DCAPlan
from pam.market.models import MarketState
from pam.core.email_alerts import notify
from pam.core.transactions import bump_generation, read_generation
from pam.strategy.errors import StrategyError
from pam.strategy.models import CapitalState, FmsaSnapshot, SavingsReservation
from pam.history.models import DailyAssetSnapshot
from pam.strategy.service import current_activation
from ..asymmetric_capital import split_savings
from ..context import arithmetic
from ..models import CurrentAssessment


def portfolio_history(owner_id, day, at):
    # Chain daily returns net of external flows, retaining only the last peak ratio.
    rows = DailyAssetSnapshot.objects.filter(owner_id=owner_id, business_date__lt=day,
        updated_at__lte=at, total_assets__isnull=False).order_by('business_date').values_list(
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


def capture_capital(owner_id, day, at):
    from ..asymmetric_capital import clean_fmsa
    snapshot = FmsaSnapshot.objects.filter(fetched_at__lte=at).order_by('-fetched_at', '-pk').first()
    state = CapitalState.objects.filter(owner_id=owner_id).first()
    reserved = sum(split['tactical_minor'] for split in SavingsReservation.objects.filter(
        owner_id=owner_id).values_list('split', flat=True))
    spent = {}
    from pam.accounts.dca_deduction import _status_at, STATUS, fund_bucket
    buckets = {plan.fund.fund_code: fund_bucket(plan, plan.holding) for plan in
               DCAPlan.objects.filter(owner_id=owner_id).select_related('holding', 'fund')}
    for row in DCADeductionRecord.objects.filter(plan__owner_id=owner_id, deduction_date=day,
            created_at__lte=at).select_related('plan__fund'):
        if _status_at(row, at) in (STATUS.PENDING_NAV, STATUS.CONFIRMED):
            code = row.plan.fund.fund_code
            spent[code] = spent.get(code, 0) + row.amount_minor
    simulations = CashflowEvent.objects.filter(owner_id=owner_id, as_of_date=day, created_at__lte=at,
        kind='SIMULATED_INVESTMENT', plan__isnull=False).exclude(
            cashflowevent__kind='CANCEL_SIMULATION', cashflowevent__created_at__lte=at)
    for code, amount in simulations.values_list('plan__fund__fund_code', 'amount_minor'):
        spent[code] = spent.get(code, 0) + amount
    with arithmetic():
        history = portfolio_history(owner_id, day, at)
    return dict(phase=state.phase if state else 'ACTIVE', queue=state.queue if state else {},
                reserved_minor=reserved, spent=spent, plan_buckets=buckets,
                history=history, fmsa=clean_fmsa(snapshot) if snapshot else None)


def publish_capital(owner_id, assessment_id, report):
    state, _ = CapitalState.objects.select_for_update().get_or_create(owner_id=owner_id)
    if state.phase != report['previous_phase']:
        raise ValueError('STALE_CAPITAL_PHASE')
    alerts = []
    if report['floor']['state'] == 'SHORTFALL':
        alerts.append('survival')
    if report['phase'] != state.phase and report['phase'] != 'ACTIVE':
        alerts.append(report['phase'].lower())
    state.phase = report['phase']
    state.can_confirm = report['can_confirm']
    state.assessment_id = assessment_id
    if report['plan'] is not None:
        state.queue = report['plan']['q1_minor']
        if report['resumed']:
            alerts.append('q1')
        if report['anomaly'] or state.queue:
            alerts.append('qdii')
    state.save()
    for rule in alerts:
        notify(rule, str(owner_id))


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
        event = CashflowEvent.objects.filter(pk=key, owner_id=owner_id, kind__in=('SALARY', 'INCOME'),
            created_at__gt=activation.effective_at, created_at__lte=run.valuation_at,
            as_of_date__lte=run.valuation_date, amount_minor__gte=amount).first()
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
