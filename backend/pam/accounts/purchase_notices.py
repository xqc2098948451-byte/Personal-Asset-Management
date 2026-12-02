"""Resolve effective official purchase-monitor notices for an exact share."""
from functools import lru_cache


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


@lru_cache(maxsize=1)
def _monitor_parents():
    from pam.market.purchase_monitor_scope import universe
    return {code: parent for parent, entry in universe().items() for code in entry['shares']}


def dca_notices(code, channel, day, at):
    from pam.market.fund_disclosure_store import MONITOR_SOURCE_PREFIX
    from pam.market.models import FundDisclosure
    from pam.market.purchase_monitor_parser import SUPPORTED_PARSER_VERSIONS

    parent = _monitor_parents().get(code)
    if parent is None:
        return ()
    day = day.isoformat()
    rows = FundDisclosure.objects.filter(kind='ANNOUNCEMENT', parent_code=parent, observed_at__lte=at,
        source__identifier__startswith=MONITOR_SOURCE_PREFIX, payload__parser_version__in=SUPPORTED_PARSER_VERSIONS)
    seen, events = set(), []
    for document, payload in rows.order_by('document_id', '-observed_at', '-id').values_list('document_id', 'payload'):
        if document in seen:
            continue
        seen.add(document)
        if payload['source_date'] > day or payload['disposition'] == 'PENDING':
            continue
        events.extend(dict(item, document_id=document, published_on=payload['source_date'])
            for item in payload['events'] if item['share_code'] == code and item['operation'] == 'DCA'
            and item['customer'] in ('ALL', 'PERSONAL') and item['channel'] in ('ALL', channel))
    return active_events(events, day)
