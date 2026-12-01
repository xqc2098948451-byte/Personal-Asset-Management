"""Scope scheduled NAV reads to the inputs used by valuation and DCA reconciliation."""
from collections import defaultdict
from datetime import time, timedelta

from django.db.models import Exists, OuterRef, Q


def active_nav_codes(*, owner_id=None, at=None):
    from pam.authentication.owner import get_owner
    from pam.core.values import utc_now
    if owner_id is None:
        owner = get_owner()
        if owner is None:
            raise ValueError('NAV_COLLECTION_OWNER_UNAVAILABLE')
        owner_id = owner.pk
    return collection_nav_codes(owner_ids=(owner_id,), at=at or utc_now())


def collection_nav_codes(*, owner_ids: tuple[int, ...], at):
    """Read only the authorized books. Public share identity is the union key."""
    from zoneinfo import ZoneInfo
    from pam.accounts.cashflow_models import CashflowEvent
    from pam.accounts.models import DCAPlanRevision, HoldingRevision
    from pam.core.values import require_utc
    from pam.core.transactions import read_transaction
    require_utc(at)
    if type(owner_ids) is not tuple or any(type(pk) is not int or pk <= 0 for pk in owner_ids):
        raise ValueError('NAV_COLLECTION_OWNER_SCOPE')
    day = at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    with read_transaction():
        holding_replaced = HoldingRevision.objects.filter(previous_revision_id=OuterRef('pk'))
        holdings = HoldingRevision.objects.filter(
            ~Exists(holding_replaced), holding__owner_id__in=owner_ids, holding__archived_at__isnull=True,
        ).exclude(operation='ARCHIVE').filter(Q(units_scaled__gt=0) | ~Q(pending_kind='NONE'))
        plan_replaced = DCAPlanRevision.objects.filter(previous_revision_id=OuterRef('pk'), as_of_date__lte=day)
        plans = DCAPlanRevision.objects.filter(
            ~Exists(plan_replaced), plan__owner_id__in=owner_ids, plan__holding__archived_at__isnull=True,
            as_of_date__lte=day, effective_date__lte=day, active=True, amount_minor__gt=0,
        )
        settled = CashflowEvent.objects.filter(simulation_id=OuterRef('pk'))
        simulations = CashflowEvent.objects.filter(
            ~Exists(settled), owner_id__in=owner_ids, kind='SIMULATED_INVESTMENT', plan__isnull=False,
        )
        return (set(holdings.values_list('holding__fund__fund_code', flat=True))
                | set(plans.values_list('plan__fund__fund_code', flat=True))
                | set(simulations.values_list('plan__fund__fund_code', flat=True)))


def scheduled_nav_codes(context, *, owner_ids, slot):
    """Freeze one authorized union for the simultaneous NAV workers before I/O."""
    from hashlib import sha256
    from pam.core.transactions import run_short_write
    from pam.jobs.scheduler import _check_context, BatchResult, commit_batch
    from pam.jobs.models import SystemSetting
    from . import dividend_live_nav, gold_catalog, fund_live_nav

    book_key = sha256(repr(tuple(sorted(set(owner_ids)))).encode()).hexdigest()
    key = 'scheduled-nav-union-v1'
    saved = SystemSetting.objects.filter(pk=key).values_list('value',flat=True).first()
    def matching(value):
        return value and value['slot'] == slot.isoformat() and value['books'] == book_key

    if not matching(saved):
        from django.db import DatabaseError
        try:
            required = collection_nav_codes(owner_ids=owner_ids, at=slot)
        except DatabaseError as exc:
            raise ValueError('NAV_COLLECTION_SCOPE_UNAVAILABLE') from exc
        approved = ({c.code for c in fund_live_nav.nav_targets()} | set(dividend_live_nav.new_codes())
                    | gold_catalog.catalog()['shares'].keys())
        # A legal collection slot can disclose a prior valuation date even
        # when subscriptions are closed or their calendar is unavailable.
        candidate = dict(slot=slot.isoformat(), books=book_key, codes=sorted(required & approved),
                         unknown=[], closed=[],
                         unmapped=len(required-approved))
        def freeze():
            _check_context(context)
            row = SystemSetting.objects.filter(pk=key).first()
            if row is not None:
                if matching(row.value):
                    return row.value
                if row.value['slot'] >= slot.isoformat():
                    raise ValueError('NAV_COLLECTION_SCOPE_MOVED')
                row.version += 1
                row.value = candidate
                row.save(update_fields=['value','version','updated_at'])
            else:
                SystemSetting.objects.create(key=key,version=1,value=candidate)
            return candidate
        saved = run_short_write(freeze,idempotent=True,max_attempts=3)
    from pam.jobs.collection_context import current
    from pam.jobs.collection_schedule import nav_catchup_slot

    lane = current()[0]
    codes = set(saved['codes']) | set(saved['unknown']) | set(saved['closed'])
    checkpoint = dict(unmapped=saved['unmapped'] if lane == 'fund-nav' else 0, calendar_unknown=0, closed=0)
    if nav_catchup_slot(slot):
        pending = catchup_nav_codes(lane, codes, slot, captured_by=slot if lane == 'fund-nav' else None)
        if lane == 'fund-nav':
            checkpoint['covered_codes'] = sorted((codes - pending) & {item.code for item in fund_live_nav.nav_targets()})
        codes = pending
    commit_batch(context, 'scheduled-nav-demand', checkpoint, BatchResult)
    return codes


def catchup_nav_codes(lane, codes, slot, *, captured_by=None):
    """Use admitted exact-share observations before requesting a catch-up."""
    from pam.jobs.collection_schedule import SHANGHAI
    from . import confirmed_funds, dividend_live_nav, fund_live_nav, gold_nav
    from .gold_catalog import catalog as gold_catalog
    from .models import MarketSource
    from .observations import select_latest

    local = slot.astimezone(SHANGHAI)
    day = local.date()
    latest_day = day - timedelta(days=local.time() == time(9, 5))
    if lane == 'fund-nav':
        catalog = confirmed_funds.catalog()['shares']
        contracts = {contract.code: contract for contract in fund_live_nav.nav_targets()}
        calendars = {}
        for code in codes & contracts.keys():
            if code == '000307':
                calendars[code] = ('cn_sge',)
            elif code in catalog:
                market = 'us_nyse' if catalog[code]['target_index'] == 'SP500' else 'us_nasdaq'
                calendars[code] = ('cn_sse', market)
            else:
                calendars[code] = ('cn_sse',)
    elif lane == 'dividend-nav':
        contracts = {code: dividend_live_nav.resolve_contract(code) for code in codes & set(dividend_live_nav.new_codes())}
        calendars = dict.fromkeys(contracts, ('cn_sse',))
    elif lane == 'gold-nav':
        shares = gold_catalog()['shares']
        contracts = {code: gold_nav.resolve_contract(code) for code in codes & shares.keys() - {'000307'}}
        calendars = {code: ('cn_sse',) if shares[code]['group'] == 'gold_qdii' else ('cn_sge',)
                     for code in contracts}
    else:
        raise ValueError('NAV_COLLECTION_LANE')

    expected_dates = {}
    pending = set()
    for code, calendar_ids in calendars.items():
        if calendar_ids not in expected_dates:
            # At 23:30 the same-date US session has yet to finish.
            through = min(latest_day, day - timedelta(days=1)) if len(calendar_ids) > 1 else latest_day
            expected_dates[calendar_ids] = _latest_business_date(calendar_ids, through, slot)
        expected = expected_dates[calendar_ids]
        contract = contracts[code]
        source = MarketSource.objects.filter(identifier=contract.spec.identifier,
                                             version=contract.spec.version).first()
        latest = (select_latest(source.pk, contract.key, through_date=day, captured_by=captured_by)
                  if source is not None and expected else None)
        if latest is None or latest.status != 'ACCEPTED' or latest.rows[0].as_of_date < expected:
            pending.add(code)
    return pending


def _latest_business_date(calendar_ids, through, slot):
    from .trading_calendars import evaluate_calendar, get_calendar

    calendars = tuple(get_calendar(identifier, at=slot) for identifier in calendar_ids)
    for offset in range(31):
        day = through - timedelta(days=offset)
        states = {evaluate_calendar(calendar, day).status for calendar in calendars}
        if 'CLOSED' in states:
            continue
        return day if states == {'OPEN'} else None
    return None


def parse_selected_navs(parse, parent, body, today, wanted):
    from django.core.exceptions import ValidationError
    from pam.jobs.collection_diagnostics import source_result
    navs = {}
    for code in sorted(wanted):
        try:
            navs[code] = parse(parent, body, observed_on=today, nav_codes={code})[code]
        except (ValueError, TypeError, KeyError, ArithmeticError, ValidationError):
            source_result(code, 'parse', 'FAILED', 'NAV_EXACT_SHARE_UNAVAILABLE')
    return navs


def nav_parents(parents, shares, selected_codes):
    by_parent = defaultdict(set)
    for code in selected_codes & shares.keys():
        by_parent[shares[code]['parent_code']].add(code)
    return {parent: by_parent[parent] for parent in parents if parent in by_parent}


def parent_nav_plan(parents, shares, selected_codes, checks, slot):
    selected = defaultdict(set)
    for code in selected_codes & shares.keys():
        selected[shares[code]['parent_code']].add(code)
    due = {}
    for parent in parents:
        last = checks.get(parent)
        if selected[parent] or last is None or slot - last[0] >= timedelta(days=7 if last[1] else 1):
            due[parent] = selected[parent]
    return due


def parent_checks(prefix, slot, *, parent_index):
    from .fund_return_models import FundReturnAttempt

    checks = {}
    attempts = FundReturnAttempt.objects.filter(request_key__startswith=prefix, slot_at__lt=slot,
        slot_at__gt=slot - timedelta(days=7))
    for key, checked, status in attempts.order_by('-slot_at').values_list('request_key', 'slot_at', 'fundreturnresult__status'):
        parent = key.split('/')[parent_index]
        checks.setdefault(parent, (checked, status in ('SUCCEEDED', 'UNCHANGED')))
    return checks


def record_scope(context, *, targets, profiles, accepted, host_blocked_shares=0):
    from pam.jobs.scheduler import BatchResult, commit_batch
    checkpoint = {
        'target_count': targets, 'profile_count': profiles, 'accepted_count': accepted,
    }
    if host_blocked_shares:
        checkpoint['host_blocked_share_count'] = host_blocked_shares
        checkpoint['reason'] = 'FUND_RETURN_GOLD_NAV_UNATTEMPTED_HOST_BLOCK'
    commit_batch(context, 'scheduled-nav-scope', checkpoint, BatchResult)
