"""Scope scheduled NAV reads to the inputs used by valuation and DCA reconciliation."""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Exists, OuterRef, Q


def active_nav_codes(*, owner_id=None):
    from pam.accounts.cashflow_models import CashflowEvent
    from pam.accounts.models import DCAPlanRevision, HoldingRevision
    from pam.authentication.owner import get_owner
    from pam.core.transactions import read_transaction

    with read_transaction():
        if owner_id is None:
            owner = get_owner()
            if owner is None:
                raise ValueError('NAV_COLLECTION_OWNER_UNAVAILABLE')
            owner_id = owner.pk
        holding_replaced = HoldingRevision.objects.filter(previous_revision_id=OuterRef('pk'))
        holdings = HoldingRevision.objects.filter(
            ~Exists(holding_replaced), holding__owner_id=owner_id, holding__archived_at__isnull=True,
        ).exclude(operation='ARCHIVE').filter(Q(units_scaled__gt=0) | ~Q(pending_kind='NONE'))
        plan_replaced = DCAPlanRevision.objects.filter(previous_revision_id=OuterRef('pk'))
        plans = DCAPlanRevision.objects.filter(
            ~Exists(plan_replaced), plan__owner_id=owner_id, plan__holding__archived_at__isnull=True, active=True,
        )
        settled = CashflowEvent.objects.filter(simulation_id=OuterRef('pk'))
        simulations = CashflowEvent.objects.filter(
            ~Exists(settled), owner_id=owner_id, kind='SIMULATED_INVESTMENT', plan__isnull=False,
        )
        return (set(holdings.values_list('holding__fund__fund_code', flat=True))
                | set(plans.values_list('plan__fund__fund_code', flat=True))
                | set(simulations.values_list('plan__fund__fund_code', flat=True)))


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
