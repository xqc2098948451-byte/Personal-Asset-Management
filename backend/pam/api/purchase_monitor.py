"""Read exact personal purchasing notices without changing simulation eligibility."""

from collections import defaultdict
from zoneinfo import ZoneInfo

from django.utils import timezone

from pam.market.purchase_notices.projection import active_events
from pam.market.nav_collection_scope import collection_nav_codes
from pam.market.purchase_monitor_collection import checks_state
from pam.market.purchase_monitor_scope import universe
from pam.market.purchase_monitor_store import latest_notices, latest_overrides, override_events
from .common import AssetReadError, owner_get


@owner_get(selectors=('pool',))
def purchase_monitor(owner_id, query):
    pool = query.get('pool', 'all')
    if pool not in ('all', 'equity', 'gold'):
        raise AssetReadError('INVALID_REQUEST')
    at = timezone.now()
    day = at.astimezone(ZoneInfo('Asia/Shanghai')).date().isoformat()
    parents = universe()
    included = {parent for parent, row in parents.items() if pool == 'all'
                or (row['pool'] == 'GOLD') == (pool == 'gold')}
    overrides = latest_overrides(included, at=at)
    queued = checks_state(overrides=overrides)
    by_share, pending_by_parent = defaultdict(list), set()
    for parent, document, payload, _ in latest_notices(included, at=at):
        if document in overrides.get(parent, {}) or payload['source_date'] > day:
            continue
        if payload['disposition'] == 'PENDING':
            pending_by_parent.add(parent)
            continue
        for item in payload['events']:
            if item['customer'] != 'INSTITUTION':
                by_share[item['share_code']].append(dict(item, document_id=document, published_on=payload['source_date']))
    for parent, documents in overrides.items():
        for override in documents.values():
            if override.published_on.isoformat() <= day:
                for item in override_events(override, parents[parent]['shares']):
                    by_share[item['share_code']].append(item)
    known_codes = {code for row in parents.values() for code in row['shares']}
    output = []
    for parent in sorted(included):
        checked = queued.get(parent, {})
        check_status = checked.get('status', 'NOT_CHECKED')
        if check_status == 'CHECKED' and checked['checked_on'] != day:
            check_status = 'CHECK_STALE'
        for code, share_class in sorted(parents[parent]['shares'].items()):
            applicable = active_events(by_share[code], day)
            reason = None
            if parent in pending_by_parent or check_status == 'CHECKED_WITH_PENDING_DOCUMENTS':
                reason = 'OFFICIAL_NOTICE_PENDING'
            elif checked.get('checked_at') and not applicable:
                reason = 'NO_EFFECTIVE_PERSONAL_NOTICE'
            output.append(dict(code=code, share_class=share_class, pool=parents[parent]['pool'],
                checked_at=checked.get('checked_at'), check_status=check_status,
                reason=reason, events=applicable))
    if pool == 'all':
        pending_codes = collection_nav_codes(owner_ids=(int(owner_id),), at=at) - known_codes
        output.extend(dict(code=code, share_class=None, pool='UNVERIFIED', checked_at=None,
                           check_status='NOT_CHECKED', reason='EID_SHARE_IDENTITY_UNVERIFIED', events=[])
                      for code in sorted(pending_codes))
    return dict(schema_version='purchase-monitor-v1', data=dict(business_date=day, shares=output))
