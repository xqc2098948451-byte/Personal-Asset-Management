"""Scheduled cash transfers and exact NAV settlement for bound DCA plans."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from zoneinfo import ZoneInfo

from django.utils import timezone as django_timezone

from pam.core.transactions import bump_generation, run_short_write
from pam.core.values import INT64_MAX, require_utc
from pam.jobs.cash_simulation import due_on
from pam.market.calendar_runtime import snapshot_context
from pam.market.trading_calendars import evaluate_dca_subscription

from .confirmation import current_revision
from .dca_confirmation import expected_confirmation
from .dca_purchase import purchase_quote
from .errors import ConfirmationError
from .models import (CashPosition, CashPositionRevision, DCACashBinding, DCADeductionRecord,
                     DCAPlan, DCAPlanRevision, Holding, HoldingRevision)


SHANGHAI = ZoneInfo('Asia/Shanghai')
CUTOFF = time(17)
STATUS = DCADeductionRecord.Status


def cutoff(day):
    return datetime.combine(day, CUTOFF, SHANGHAI).astimezone(timezone.utc)


def active_plan_revision(plan):
    if plan.holding_id and plan.holding.archived_at is not None:
        return None
    row = current_revision(plan, DCAPlanRevision, 'plan')
    return row if row and row.active and not row.removed else None


def active_cash_revision(position):
    row = current_revision(position, CashPositionRevision, 'position')
    return row if row and row.operation != 'ARCHIVE' and row.cash_kind != 'FIXED_EXPENSE' else None


def cash_account_is_bound(position):
    return any(active_plan_revision(binding.plan) for binding in
               DCACashBinding.objects.filter(cash_position=position).select_related('plan__holding'))


def cash_has_unreconciled_deductions(revision):
    anchor = _cash_anchor(revision)
    rows = DCADeductionRecord.objects.filter(cash_position_id=revision.position_id,
        deduction_date__gte=anchor.as_of_date, status__in=(STATUS.PENDING_NAV, STATUS.CONFIRMED))
    return any(_after_anchor(anchor, row.deduction_date) for row in rows)


def _purchase_quote(amount_minor, revision):
    if revision is None:
        return None
    try:
        return purchase_quote(format(Decimal(amount_minor) / 100, 'f'), revision.purchase_terms)
    except (ValueError, TypeError, KeyError):
        # Legacy terms can be absent, malformed or unusable for this amount.
        return None


def deduction_purchase_quote(row, active_revision_for=active_plan_revision):
    quote = _purchase_quote(row.amount_minor, row.plan_revision)
    if quote is not None:
        return quote
    revision = active_revision_for(row.plan)
    if revision is not None and revision.pk != row.plan_revision.pk:
        return _purchase_quote(row.amount_minor, revision)
    return None


def change_binding(owner_id, plan_id, cash_position_id, *, at=None):
    def write():
        plan = DCAPlan.objects.filter(pk=plan_id, owner_id=owner_id).select_related('holding').first()
        if plan is None:
            raise ConfirmationError('NOT_FOUND', 404)
        if cash_position_id is not None:
            position = CashPosition.objects.filter(pk=cash_position_id, owner_id=owner_id).first()
            if position is None:
                raise ConfirmationError('NOT_FOUND', 404)
            if not active_cash_revision(position):
                raise ConfirmationError('DCA_CASH_ACCOUNT_UNAVAILABLE', 409)
            revision = active_plan_revision(plan)
            if revision is None or _purchase_quote(revision.amount_minor, revision) is None:
                raise ConfirmationError('DCA_PURCHASE_TERMS_REQUIRED', 409)
        current = DCACashBinding.objects.filter(plan=plan).first()
        if current is None or current.cash_position_id != cash_position_id:
            DCACashBinding.objects.update_or_create(plan=plan, defaults={
                'cash_position_id': cash_position_id, 'bound_at': at or django_timezone.now()})
            bump_generation()
        return dict(plan_id=plan.pk, cash_position_id=cash_position_id)
    return run_short_write(write, idempotent=True, max_attempts=3)


def reverse_deduction(owner_id, identity, *, at=None):
    def write():
        row = DCADeductionRecord.objects.filter(pk=identity, plan__owner_id=owner_id, cash_position__owner_id=owner_id).first()
        if row is None:
            raise ConfirmationError('NOT_FOUND', 404)
        if row.status == STATUS.SKIPPED:
            raise ConfirmationError('DCA_DEDUCTION_NOT_REVERSIBLE', 409)
        if row.status != STATUS.REVERSED:
            row.status, row.reversed_at = STATUS.REVERSED, at or django_timezone.now()
            row.save(update_fields=['status', 'reversed_at'])
            bump_generation()
        return row
    return run_short_write(write, idempotent=True, max_attempts=3)


def _purchase_restriction(revision, day, at):
    from pam.market.fund_disclosure_store import current_events
    from pam.market.fund_disclosures import select_constraint_events
    from pam.market.models import PurchaseConstraintObservation
    from .purchase_notices import dca_notices

    code = revision.plan.fund.fund_code
    baseline = PurchaseConstraintObservation.objects.filter(share_code=code, currency='CNY',
        fetched_at__lte=at, created_at__lte=at)
    events = list(baseline.values_list('payload', flat=True))
    events.extend(event for row in current_events(at=at) for event in row.payload['events']
                  if event['share_code'] == code)
    terms = revision.purchase_terms or {}
    channel = 'MANAGER_OWN_DIRECT' if terms.get('channel') == 'MANAGER_OWN_DIRECT' else 'OTHER'
    fact = select_constraint_events(events, code=code, currency='CNY', on_date=day, channel=channel)
    if fact['status'] == 'SUSPENDED':
        return 'DCA_PURCHASE_SUSPENDED'
    notices = dca_notices(code, channel, day, at)
    if any(notice['effect'] == 'SUSPENDED' for notice in notices):
        return 'DCA_PURCHASE_SUSPENDED'
    from pam.market.execution_constraints import within_purchase_limit

    limits = [(notice['limit'], notice.get('inclusive'), (code,), notice['channel']) for notice in notices
              if notice['effect'] == 'LIMITED']
    if fact['status'] == 'LIMITED':
        limits.append((fact['limit'], fact.get('threshold_inclusive'),
            tuple(fact.get('aggregation_codes') or (code,)), fact.get('channel')))
    boundaries = []
    for limit, inclusive, codes, scope in limits:
        total = revision.amount_minor + _prior_purchase_minor(revision.plan.owner_id, day, codes, scope)
        boundaries.append(within_purchase_limit(Decimal(total) / 100, Decimal(limit), inclusive))
    if False in boundaries:
        return 'DCA_PURCHASE_LIMIT_EXCEEDED'
    if (None in boundaries or fact.get('reason') == 'CONFLICTING_DISCLOSURES'
            or any(notice['effect'] == 'CONFLICT' for notice in notices)):
        return 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    return ''


def _prior_purchase_minor(owner_id, day, codes, scope):
    from .models import CashflowEvent

    bound = DCADeductionRecord.objects.filter(plan__owner_id=owner_id, plan__fund__fund_code__in=codes,
        deduction_date=day, status__in=(STATUS.PENDING_NAV, STATUS.CONFIRMED))
    old = CashflowEvent.objects.filter(owner_id=owner_id, plan__fund__fund_code__in=codes,
        as_of_date=day, kind='SIMULATED_INVESTMENT').exclude(cashflowevent__kind='CANCEL_SIMULATION')
    if scope == 'MANAGER_OWN_DIRECT':
        bound = bound.filter(plan_revision__purchase_terms__channel=scope)
        old = old.filter(plan_revision__purchase_terms__channel=scope)
    elif scope == 'OTHER':
        bound = bound.exclude(plan_revision__purchase_terms__channel='MANAGER_OWN_DIRECT')
        old = old.exclude(plan_revision__purchase_terms__channel='MANAGER_OWN_DIRECT')
    return sum(bound.values_list('amount_minor', flat=True)) + sum(old.values_list('amount_minor', flat=True))


def _holding(plan):
    return plan.holding if plan.holding_id else Holding.objects.filter(
        owner_id=plan.owner_id, module=plan.module, fund_id=plan.fund_id).first()


def fund_bucket(plan, holding=None):
    if holding is not None:
        return holding.bucket
    if plan.module != 'equity':
        return None
    from pam.market.dividend_live_nav import new_codes
    from pam.market.confirmed_funds import catalog
    code = plan.fund.fund_code
    if code == '021707' or code in new_codes():
        return 'china_low_vol_dividend'
    share = catalog()['shares'].get(code, {})
    return {'SP500': 'sp500', 'NASDAQ100': 'nasdaq100'}.get(share.get('target_index'))


def _subscription(plan, bucket, day):
    return evaluate_dca_subscription(plan.module, plan.fund.fund_code, bucket, day).status


def _target_nav_date(plan, bucket, first, today):
    day = first
    while day <= today:
        status = _subscription(plan, bucket, day)
        if status != 'CLOSED':
            return day if status == 'OPEN' else None
        day += timedelta(days=1)
    return None


def _exact_nav(code, day, at):
    from pam.jobs.formal_inputs import _nav_contracts
    from pam.market.models import MarketSource
    from pam.market.observations import select_latest

    contract = _nav_contracts().get(code)
    if contract is None:
        return None
    source = MarketSource.objects.filter(identifier=contract.spec.identifier, version=contract.spec.version).first()
    if source is None:
        return None
    selection = select_latest(source.pk, contract.key, through_date=day, captured_by=at)
    if selection.status == 'ACCEPTED':
        row = selection.rows[0]
        if row.as_of_date == day and row.kind == 'nav' and row.payload['currency'] == 'CNY':
            return row
    return None


def deduction_confirmation_dates(row, through):
    plan = row.plan
    bucket = fund_bucket(plan, _holding(plan))
    target = _target_nav_date(plan, bucket, row.deduction_date, through)
    if target is None:
        return None, None
    schedule = expected_confirmation(plan.module, plan.fund.fund_code, bucket, target)
    return target, schedule['expected_confirmation_date']


def _settle(row, day, at):
    target, expected = deduction_confirmation_dates(row, day)
    if expected is None or day < date.fromisoformat(expected):
        return False
    nav = _exact_nav(row.plan.fund.fund_code, target, at)
    if nav is None:
        return False
    quote = deduction_purchase_quote(row)
    if quote is None:
        return False
    with localcontext() as context:
        context.prec = 64
        units = (Decimal(quote['net']) / Decimal(nav.payload['unit_nav'])).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP)
        units_micro = units * 1_000_000
    if units_micro > INT64_MAX:
        return False
    row.status = STATUS.CONFIRMED
    row.confirmation_nav_date, row.confirmation_observation_id = target, nav.pk
    row.confirmed_units_micro = int(units_micro)
    row.net_amount_minor = int(Decimal(quote['net']) * 100)
    row.fee_minor = int(Decimal(quote['fee']) * 100)
    row.confirmed_at = at
    row.save(update_fields=['status', 'confirmation_nav_date', 'confirmation_observation_id',
                            'confirmed_units_micro', 'net_amount_minor', 'fee_minor', 'confirmed_at'])
    return True


def _post_due(binding, last_day, at):
    plan = binding.plan
    if not active_plan_revision(plan) or not active_cash_revision(binding.cash_position):
        return False
    first = binding.bound_at.astimezone(SHANGHAI).date()
    if first > last_day:
        return False
    revisions = iter(DCAPlanRevision.objects.filter(plan=plan, as_of_date__lte=last_day)
                     .select_related('plan__fund').order_by('as_of_date', 'confirmation__published_generation'))
    from .dca_schedule import consumed_accrual_days
    consumed = consumed_accrual_days(plan.owner_id, plan_id=plan.pk).get(str(plan.pk), set())
    posted = set(DCADeductionRecord.objects.filter(plan=plan, deduction_date__gte=first, deduction_date__lte=last_day,
        status=STATUS.SKIPPED).values_list('deduction_date', flat=True))
    bucket = fund_bucket(plan, _holding(plan))
    changed = False
    day, revision, following = first, None, next(revisions, None)
    while day <= last_day:
        while following is not None and following.as_of_date <= day:
            revision, following = following, next(revisions, None)
        if (day not in posted and day.isoformat() not in consumed and revision
                and revision.active and not revision.removed and revision.amount_minor):
            calendar = _subscription(plan, bucket, day) if revision.frequency_kind == 'WORKDAY' else None
            if due_on(revision.frequency_kind, revision.effective_date, day, subscription_status=calendar):
                evidence_at = min(at, datetime.combine(day, time.max, SHANGHAI).astimezone(timezone.utc))
                reason = _purchase_restriction(revision, day, evidence_at)
                DCADeductionRecord.objects.create(plan=plan, plan_revision=revision, cash_position=binding.cash_position,
                    deduction_date=day, amount_minor=revision.amount_minor, created_at=at,
                    status=STATUS.SKIPPED if reason else STATUS.PENDING_NAV, skip_reason=reason)
                changed = True
        day += timedelta(days=1)
    return changed


def refresh_deductions(owner_id, *, at, guard=None):
    """Catch up dates since binding and settle extant pending rows after each refresh."""
    require_utc(at)
    today = at.astimezone(SHANGHAI).date()
    last_day = today if at >= cutoff(today) else today - timedelta(days=1)

    def write():
        if guard is not None:
            guard()
        changed = False
        with snapshot_context(at):
            for binding in DCACashBinding.objects.filter(plan__owner_id=owner_id, cash_position__owner_id=owner_id,
                    bound_at__lte=at).select_related('plan__fund', 'plan__holding', 'cash_position').order_by('pk'):
                changed = _post_due(binding, last_day, at) or changed
            for row in DCADeductionRecord.objects.filter(plan__owner_id=owner_id, status=STATUS.PENDING_NAV,
                    created_at__lte=at).select_related('plan__fund', 'plan__holding', 'plan_revision').order_by('pk'):
                changed = _settle(row, today, at) or changed
        if changed:
            bump_generation()
        return changed

    return run_short_write(write, idempotent=True, max_attempts=3)


def _after_anchor(revision, day):
    return day > revision.as_of_date or day == revision.as_of_date and revision.created_at < cutoff(day)


def _status_at(row, at):
    if row.status == STATUS.SKIPPED:
        return STATUS.SKIPPED
    if row.reversed_at is not None and (at is None or row.reversed_at <= at):
        return STATUS.REVERSED
    if row.confirmed_at is not None and (at is None or row.confirmed_at <= at):
        return STATUS.CONFIRMED
    return STATUS.PENDING_NAV


def _cash_anchor(revision):
    # Relative transfers copy the entered balance plus their own delta. Only
    # a real balance input can absorb scheduled deductions into that amount.
    return CashPositionRevision.objects.filter(position_id=revision.position_id,
        confirmation__published_generation__lte=revision.confirmation.published_generation
        ).filter(investmentsettlement__isnull=True, linked_cashflow_events__isnull=True
        ).order_by('-confirmation__published_generation').first() or revision


def cash_delta(anchor, records, *, at=None):
    return -sum(row.amount_minor for row in records
                if _status_at(row, at) in (STATUS.PENDING_NAV, STATUS.CONFIRMED)
                and _after_anchor(anchor, row.deduction_date))


def cash_available_minor(revision, day):
    rows = DCADeductionRecord.objects.filter(cash_position_id=revision.position_id,
        deduction_date__lte=day, status__in=(STATUS.PENDING_NAV, STATUS.CONFIRMED))
    return revision.amount_minor + cash_delta(_cash_anchor(revision), rows)


def capture_effects(owner_id, accounts, day, at, *, cashflow=None):
    """Freeze automatic transfers alongside the unmodified manual account inputs."""
    records = list(DCADeductionRecord.objects.filter(plan__owner_id=owner_id, cash_position__owner_id=owner_id,
        deduction_date__lte=day, created_at__lte=at).exclude(status=STATUS.SKIPPED)
        .select_related('plan__fund', 'plan__holding').order_by('deduction_date', 'pk'))
    if not records and not DCACashBinding.objects.filter(plan__owner_id=owner_id,
            cash_position__owner_id=owner_id, bound_at__lte=at).exists():
        return None
    cash_ids = [a['reference']['id'] for a in accounts if a['reference']['entity_type'] == 'cash_position_revision']
    cash = {str(revision.position_id): cash_delta(_cash_anchor(revision),
                (r for r in records if r.cash_position_id == revision.position_id), at=at)
            for revision in CashPositionRevision.objects.filter(pk__in=cash_ids).select_related('confirmation')}
    funds, holding_revisions = {}, {}
    live_holdings = {a['entity']['id'] for a in accounts if a['reference']['entity_type'] == 'holding_revision'}
    for row in records:
        status = _status_at(row, at)
        if status == STATUS.REVERSED:
            continue
        if row.plan_id not in holding_revisions:
            holding = _holding(row.plan)
            revision = current_revision(holding, HoldingRevision, 'holding') if holding else None
            holding_revisions[row.plan_id] = holding, revision
        holding, revision = holding_revisions[row.plan_id]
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
