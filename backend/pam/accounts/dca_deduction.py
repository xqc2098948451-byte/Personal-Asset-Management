"""Scheduled cash transfers and exact NAV settlement for bound DCA plans."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from functools import cache
from uuid import UUID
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
DEDUCTION_CUTOFF_ROLLOVER_DATE = date(2026, 12, 22)
CUTOFF_V2 = time(23, 25)
STATUS = DCADeductionRecord.Status
_UNSET = object()


def cutoff(day):
    when = CUTOFF_V2 if day >= DEDUCTION_CUTOFF_ROLLOVER_DATE else CUTOFF
    return datetime.combine(day, when, SHANGHAI).astimezone(timezone.utc)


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


def change_binding(owner_id, plan_id, cash_position_id, *, expected_cash_position_id=_UNSET, at=None):
    if isinstance(cash_position_id, str):
        cash_position_id = UUID(cash_position_id)
    if isinstance(expected_cash_position_id, str):
        expected_cash_position_id = UUID(expected_cash_position_id)

    def write():
        plan = DCAPlan.objects.filter(pk=plan_id, owner_id=owner_id).select_related('holding').first()
        if plan is None:
            raise ConfirmationError('NOT_FOUND', 404)
        current = DCACashBinding.objects.filter(plan=plan).first()
        current_id = current.cash_position_id if current else None
        if expected_cash_position_id is not _UNSET and current_id != expected_cash_position_id:
            raise ConfirmationError('DCA_BINDING_CONFLICT', 409)
        if cash_position_id is not None:
            position = CashPosition.objects.filter(pk=cash_position_id, owner_id=owner_id).first()
            if position is None:
                raise ConfirmationError('NOT_FOUND', 404)
            if not active_cash_revision(position):
                raise ConfirmationError('DCA_CASH_ACCOUNT_UNAVAILABLE', 409)
            revision = active_plan_revision(plan)
            if revision is None or _purchase_quote(revision.amount_minor, revision) is None:
                raise ConfirmationError('DCA_PURCHASE_TERMS_REQUIRED', 409)
        if current is None or current.cash_position_id != cash_position_id:
            DCACashBinding.objects.update_or_create(plan=plan, defaults={
                'cash_position_id': cash_position_id, 'bound_at': at or django_timezone.now()})
            bump_generation()
        return dict(plan_id=plan.pk, cash_position_id=cash_position_id)
    return run_short_write(write, idempotent=True, max_attempts=3)


def reverse_deduction(owner_id, identity, *, expected_status=_UNSET, at=None):
    def write():
        row = DCADeductionRecord.objects.filter(pk=identity, plan__owner_id=owner_id, cash_position__owner_id=owner_id).first()
        if row is None:
            raise ConfirmationError('NOT_FOUND', 404)
        if expected_status is not _UNSET and row.status != expected_status:
            raise ConfirmationError('DCA_DEDUCTION_STATE_CONFLICT', 409)
        if row.status == STATUS.SKIPPED:
            raise ConfirmationError('DCA_DEDUCTION_NOT_REVERSIBLE', 409)
        if row.status != STATUS.REVERSED:
            row.status, row.reversed_at = STATUS.REVERSED, at or django_timezone.now()
            row.save(update_fields=['status', 'reversed_at'])
            bump_generation()
        return row
    return run_short_write(write, idempotent=True, max_attempts=3)


def _purchase_restriction(revision, day, at, *, gated=False):
    from pam.market.fund_disclosure_store import current_events, disclosure_index
    from pam.market.models import PurchaseConstraintObservation
    from pam.market.purchase_rules import purchase_channel, resolve_purchase
    from pam.market.purchase_notices.projection import dca_notices
    from .models import CashflowEvent

    code, owner = revision.plan.fund.fund_code, revision.plan.owner_id
    baseline = PurchaseConstraintObservation.objects.filter(share_code=code, currency='CNY',
        fetched_at__lte=at, created_at__lte=at).order_by('-created_at', '-snapshot_version').first()
    events = disclosure_index(current_events(at=at), day).get(code, [])
    if baseline:
        events.append(baseline.payload)
    channel = purchase_channel(revision.purchase_terms)
    spent = {}
    bound = DCADeductionRecord.objects.filter(plan__owner_id=owner, deduction_date=day,
        status__in=(STATUS.PENDING_NAV, STATUS.CONFIRMED))
    old = CashflowEvent.objects.filter(owner_id=owner, as_of_date=day,
        kind='SIMULATED_INVESTMENT').exclude(cashflowevent__kind='CANCEL_SIMULATION')
    for query in (bound, old):
        for member, terms, amount in query.values_list('plan__fund__fund_code', 'plan_revision__purchase_terms', 'amount_minor'):
            amounts = spent.setdefault(purchase_channel(terms), {})
            amounts[member] = amounts.get(member, 0) + amount
    # Legacy simulations and monitor-only pools have no mandatory SOURCE04 baseline.
    from pam.market.fund_return_contracts import share_scope
    return resolve_purchase(code, channel, day, events, dca_notices(code, channel, day, at),
        spent, amount_minor=revision.amount_minor, allow_untracked=not gated or code not in share_scope())['reason']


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


def _announcement_gate(at):
    """Keep receipt reads local to one guarded refresh, including catch-up dates."""
    from pam.jobs import collection_schedule as schedule
    from pam.jobs.calendar_collection_policy import window_seconds
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market import announcement_checks, purchase_monitor_collection as monitor
    from pam.market.purchase_monitor_scope import universe
    from pam.market.purchase_monitor_store import latest_notices, latest_overrides
    from pam.market.purchase_notices.projection import dca_projection
    from .purchase_notices import _monitor_parents

    jobs = {key: lane for key, lane in schedule.JOB_LANES.items() if lane in schedule.ANNOUNCEMENT_LANES}

    @cache
    def overrides():
        return latest_overrides(universe(), at=at)

    @cache
    def checks():
        return monitor.checks_state(overrides=overrides())

    @cache
    def receipt(code):
        return announcement_checks.latest(at, code=code).get(code)

    @cache
    def running():
        return {jobs[key] for key in JobRun.objects.filter(definition__job_key__in=jobs,
                scheduled_slot__lte=at, status='RUNNING').values_list('definition__job_key', flat=True)}

    @cache
    def starts():
        # The account executor does not inherit the collector's policy ContextVars.
        return {jobs[key]: start for key, start in JobDefinition.objects.filter(
            job_key__in=jobs, enabled=True).values_list('job_key', 'start_at')}

    @cache
    def notices(parent):
        return list(latest_notices([parent], at=at))

    def ready(code, day, channel=None):
        parent = _monitor_parents().get(code)
        if parent is None:
            return False
        pool = universe()[parent]['pool']
        check = checks().get(parent)
        stamp = item = None
        if pool == 'US_EQUITY':
            from pam.market.fund_return_contracts import share_scope
            group = share_scope().get(code, {}).get('target_index')
            if group not in schedule.ANNOUNCEMENT_GROUP_LANES:
                return False
            dedicated = schedule.ANNOUNCEMENT_GROUP_LANES[group]
            item = receipt(code)
            if not item or item.get('result') not in ('PUBLISHED', 'UNCHANGED_RECONFIRMED'):
                return False
            if item.get('channels', {}).get(channel, item).get('state') == 'UNKNOWN':
                return False
            stamp = item.get('checked_at')
            if (not isinstance(stamp, datetime) or stamp.tzinfo is None
                    or stamp > at or stamp.astimezone(SHANGHAI).date() < day):
                return False
        else:
            dedicated = schedule.ROLLING_ANNOUNCEMENT_LANES[pool]
            if not check:
                return False
        _, pending = dca_projection(code, channel, day, at, check, notices(parent),
                                    overrides().get(parent, {}), item)
        if pending:
            return False
        if check is not None:
            try:
                if pool != 'US_EQUITY':
                    reviewed = date.fromisoformat(check.get('reviewed_on'))
                    if not day <= reviewed <= at.astimezone(SHANGHAI).date():
                        return False
                    if check.get('checked_at'):
                        stamp = datetime.fromisoformat(check['checked_at'])
                        if stamp.tzinfo is None or stamp.astimezone(SHANGHAI).date() < reviewed:
                            return False
                for field in ('checked_at', 'attempt_at'):
                    if check.get(field) and datetime.fromisoformat(check[field]) > at:
                        return False
            except (TypeError, ValueError):
                return False
        lanes = (dedicated, schedule.ANNOUNCEMENT_LANE)
        if day.weekday() < 5:
            for lane in lanes:
                last = datetime.combine(day, schedule.announcement_times(lane, day)[-1], SHANGHAI)
                last = last.astimezone(timezone.utc)
                if last + timedelta(seconds=window_seconds(lane, last)) > at:
                    return False
                # A missed final pass must not silently reuse the morning receipt.
                if (lane == dedicated and lane in starts() and starts()[lane] <= last
                        and (stamp is None or stamp < last)):
                    return False
        return running().isdisjoint(lanes)

    return ready


def _post_due(binding, last_day, at, *, announcement_ready=None):
    plan = binding.plan
    if not active_plan_revision(plan) or not active_cash_revision(binding.cash_position):
        return False
    first = binding.bound_at.astimezone(SHANGHAI).date()
    if first > last_day:
        return False
    revisions = iter(DCAPlanRevision.objects.filter(plan=plan, as_of_date__lte=last_day)
                     .select_related('plan__fund').order_by('as_of_date', 'confirmation__published_generation'))
    from pam.market.purchase_rules import purchase_channel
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
            gated = announcement_ready is not None and day >= DEDUCTION_CUTOFF_ROLLOVER_DATE
            if (due_on(revision.frequency_kind, revision.effective_date, day, subscription_status=calendar)
                    and (not gated or announcement_ready(plan.fund.fund_code, day, purchase_channel(revision.purchase_terms)))):
                # Late evidence can describe an earlier day. Both notice selectors
                # still enforce publication and effective dates against that day.
                evidence_at = at if gated else min(at, datetime.combine(day, time.max, SHANGHAI).astimezone(timezone.utc))
                reason = _purchase_restriction(revision, day, evidence_at, gated=gated)
                DCADeductionRecord.objects.create(plan=plan, plan_revision=revision, cash_position=binding.cash_position,
                    deduction_date=day, amount_minor=revision.amount_minor, created_at=at,
                    status=STATUS.SKIPPED if reason else STATUS.PENDING_NAV, skip_reason=reason)
                changed = True
        day += timedelta(days=1)
    return changed


def refresh_deductions(owner_id, *, at, guard=None, require_announcement_ready=False):
    """Catch up dates since binding and settle extant pending rows after each refresh."""
    require_utc(at)
    today = at.astimezone(SHANGHAI).date()
    last_day = today if at >= cutoff(today) else today - timedelta(days=1)

    def write():
        from pam.jobs.formal_collection_scope import formal_policy_active

        if guard is not None:
            guard()
        changed = False
        gated = last_day >= DEDUCTION_CUTOFF_ROLLOVER_DATE and (require_announcement_ready or formal_policy_active())
        ready = _announcement_gate(at) if gated else None
        with snapshot_context(at):
            for binding in DCACashBinding.objects.filter(plan__owner_id=owner_id, cash_position__owner_id=owner_id,
                    bound_at__lte=at).select_related('plan__fund', 'plan__holding', 'cash_position').order_by('pk'):
                changed = _post_due(binding, last_day, at, announcement_ready=ready) or changed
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
    from .dca_effects import capture_effects as capture
    return capture(owner_id, accounts, day, at, cashflow=cashflow)
