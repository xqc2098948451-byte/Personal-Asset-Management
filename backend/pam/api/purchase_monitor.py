"""Read exact personal purchasing notices without changing simulation eligibility."""

from collections import defaultdict
from zoneinfo import ZoneInfo

from django.utils import timezone

from pam.market.fund_disclosure_models import FundDisclosure
from pam.market.fund_disclosure_store import MONITOR_SOURCE_PREFIX
from pam.market.nav_collection_scope import collection_nav_codes
from pam.market.purchase_monitor_collection import checks_state
from pam.market.purchase_monitor_parser import PARSER_VERSION
from pam.market.purchase_monitor_scope import universe
from .common import AssetReadError, owner_get


def active_events(rows, day):
    """A cancellation clears only the matching cap, never confirms general purchase."""
    current, caps, removed, conflicts = {}, {}, {}, {}
    relevant = [item for item in rows if item['effective_date'] <= day
                and (item['end_date'] is None or item['end_date'] >= day)]
    for item in sorted(relevant, key=lambda i: (i['effective_date'], i['published_on'], int(i['document_id']))):
        scope = (item['operation'], item['customer'], item['channel'])
        cap = scope + (item['aggregation'],)
        key = cap if item['effect'] in ('LIMITED', 'LIMIT_REMOVED') else scope
        former = conflicts.get(key) or (caps.get(cap) or removed.get(cap) if key == cap else current.get(scope))
        if former and (item['effective_date'], item['published_on']) == (former['effective_date'], former['published_on']):
            fields = ('effect', 'end_date', 'limit', 'inclusive', 'previous_effective_date')
            if any(item.get(field) != former.get(field) for field in fields):
                conflicts[key] = dict(item, effect='CONFLICT', limit=None, inclusive=None)
            continue
        conflicts.pop(key, None)
        if item['effect'] == 'LIMITED':
            caps[cap] = item
            removed.pop(cap, None)
        elif item['effect'] == 'LIMIT_REMOVED':
            before = caps.get(cap)
            if before and (before['limit'], before['inclusive'], before['effective_date']) == (
                    item['limit'], item['inclusive'], item['previous_effective_date']):
                del caps[cap]
            removed[cap] = item
        else:
            current[scope] = item
    result = [record for group in (current, caps, removed) for key, record in group.items() if key not in conflicts]
    result.extend(conflicts.values())
    return sorted(result, key=lambda i: (i['operation'], i['channel'], i['customer'], i['effect']))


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
    queued = checks_state()
    by_share, pending_by_parent = defaultdict(list), {}
    rows = FundDisclosure.objects.filter(kind='ANNOUNCEMENT', parent_code__in=included, observed_at__lte=at,
        source__identifier__startswith=MONITOR_SOURCE_PREFIX, payload__parser_version=PARSER_VERSION)
    revisions = rows.order_by('parent_code', 'document_id', '-observed_at', '-id')
    seen = set()
    for parent, document, payload in revisions.values_list('parent_code', 'document_id', 'payload').iterator(chunk_size=500):
        if (parent, document) in seen:
            continue
        seen.add((parent, document))
        if payload['source_date'] > day:
            continue
        if payload['disposition'] == 'PENDING':
            pending_by_parent[parent] = max(pending_by_parent.get(parent, ''), payload['source_date'])
            continue
        for item in payload['events']:
            if item['customer'] != 'INSTITUTION':
                by_share[item['share_code']].append(dict(item, document_id=document, published_on=payload['source_date']))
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
