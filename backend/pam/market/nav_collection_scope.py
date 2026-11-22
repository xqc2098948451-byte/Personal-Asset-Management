"""Scope scheduled NAV reads to the inputs used by valuation and DCA reconciliation."""
from collections import defaultdict
from datetime import timedelta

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
    from .fund_return_contracts import share_scope
    from .trading_calendars import evaluate_dca_subscription
    from zoneinfo import ZoneInfo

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
        indices, dividend, gold = share_scope(), dividend_live_nav.catalog()['shares'], gold_catalog.catalog()['shares']
        approved = {c.code for c in fund_live_nav.nav_targets()} | set(dividend_live_nav.new_codes()) | gold.keys()
        day = slot.astimezone(ZoneInfo('Asia/Shanghai')).date()
        codes, unknown, closed = [], [], []
        for code in sorted(required & approved):
            if code in gold:
                state = evaluate_dca_subscription('gold',code,None,day).status
            elif code in dividend:
                state = evaluate_dca_subscription('equity',code,'china_low_vol_dividend',day).status
            elif code in indices:
                state = evaluate_dca_subscription('equity',code,None,day).status
            else:
                state = 'UNKNOWN'
            (codes if state=='OPEN' else closed if state=='CLOSED' else unknown).append(code)
        from . import calendar_runtime
        if required and calendar_runtime.enabled() and calendar_runtime.status()['read_error']:
            unknown = sorted(required & approved)
            codes, closed = [], []
        candidate = dict(slot=slot.isoformat(), books=book_key, codes=codes, unknown=unknown, closed=closed,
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
    lane = current()[0]
    routes = ({c.code for c in fund_live_nav.nav_targets()} if lane=='fund-nav' else
              set(dividend_live_nav.new_codes()) if lane=='dividend-nav' else gold_catalog.catalog()['shares'].keys()-{'000307'})
    commit_batch(context,'scheduled-nav-demand',dict(unmapped=saved['unmapped'] if lane=='fund-nav' else 0,
        calendar_unknown=len(routes.intersection(saved['unknown'])),closed=len(routes.intersection(saved['closed']))),BatchResult)
    return set(saved['codes'])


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


def record_scope(context, *, targets, profiles, accepted):
    from pam.jobs.scheduler import BatchResult, commit_batch
    commit_batch(context, 'scheduled-nav-scope', {
        'target_count': targets, 'profile_count': profiles, 'accepted_count': accepted,
    }, BatchResult)
