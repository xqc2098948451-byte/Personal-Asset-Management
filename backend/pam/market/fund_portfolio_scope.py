"""Read the authorized books only. No NAV watch lists or simulation inputs."""
import re
from collections import defaultdict
from zoneinfo import ZoneInfo

from django.db.models import Exists, OuterRef


def held_equity_share_codes(*, owner_ids, at):
    from pam.accounts.dca_effects import capture_effects
    from pam.accounts.models import Holding, HoldingRevision
    from pam.core.transactions import read_transaction
    from pam.core.values import require_utc

    require_utc(at)
    if type(owner_ids) is not tuple or any(type(i) is not int or i <= 0 for i in owner_ids):
        raise ValueError('PORTFOLIO_OWNER_SCOPE')
    day = at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    codes = set()
    accounts = defaultdict(list)
    with read_transaction():
        # Include archived IDs in the binding set so their attached deductions
        # cannot reappear as independent plans in capture_effects.
        books = Holding.objects.filter(owner_id__in=owner_ids, module='equity')
        for owner, pk in books.values_list('owner_id', 'pk'):
            accounts[owner].append(dict(reference=dict(entity_type='holding_revision'),
                                        entity=dict(id=str(pk))))
        effective = HoldingRevision.objects.filter(as_of_date__lte=day, created_at__lte=at)
        active = effective.filter(
            ~Exists(effective.filter(previous_revision_id=OuterRef('pk'))),
            holding__in=books.filter(archived_at__isnull=True), units_scaled__gt=0,
        ).exclude(operation='ARCHIVE')
        codes.update(active.values_list('holding__fund__fund_code', flat=True))
        for owner in set(owner_ids):
            effects = capture_effects(owner, accounts[owner], day, at)
            for fund in (effects or {}).get('funds', {}).values():
                if (fund['module'] == 'equity' and not fund['manual_holding']
                        and fund['units_micro'] > 0 and fund['confirmed_ref']):
                    codes.add(fund['fund_code'])
    return sorted(c for c in codes if isinstance(c, str) and re.fullmatch('[0-9]{6}', c))


def pending_portfolio_codes(*, owner_ids, at, is_current, parents=None, targets=None):
    """Supply verified mappings and a store predicate is_current(code, at)."""
    required = set()
    for share in held_equity_share_codes(owner_ids=owner_ids, at=at):
        parent = (parents or {}).get(share, share)
        required.update((share, parent))
        target = (targets or {}).get(parent) or (targets or {}).get(share)
        if target:
            required.add(target)
    if any(type(c) is not str or not re.fullmatch('[0-9]{6}', c) for c in required):
        raise ValueError('PORTFOLIO_DEPENDENCY')
    return sorted(c for c in required if not is_current(c, at))
