"""Resolve effective official purchase-monitor notices for an exact share."""
from datetime import datetime
from itertools import groupby

from pam.accounts.purchase_notices import _monitor_parents


def active_events(rows, day):
    """Resolve personal rules per route, then reunite unchanged all-channel events."""
    groups = {}
    for item in rows:
        if item['effective_date'] <= day and (not item['end_date'] or item['end_date'] >= day):
            key = item.get('share_code'), item['operation'], item['customer'] == 'INSTITUTION'
            groups.setdefault(key, []).append(item)
    result = []
    for group in groups.values():
        direct = 'MANAGER_OWN_DIRECT'
        split = any(i['channel'] in ('DIRECT_ONLINE', 'DIRECT_COUNTER') for i in group)
        routes = ('DIRECT_ONLINE', 'DIRECT_COUNTER') if split else (direct,)
        channels = {'ALL': (*routes, 'OTHER'), direct: routes}
        selected = {}
        for channel in channels['ALL']:
            applicable = [i for i in group if channel in channels.get(i['channel'], (i['channel'],))]
            for item in _resolve(applicable):
                key = (item['document_id'], item['effect'], item['channel'], item['customer'], _cap_key(item))
                selected.setdefault(key, (item, []))[1].append(channel)
        for item, active in selected.values():
            if tuple(active) == channels.get(item['channel'], (item['channel'],)):
                result.append(item)
            elif tuple(active) == routes:
                result.append(dict(item, channel=direct))
            else:
                result.extend(dict(item, channel=c) for c in active)
    return sorted(result, key=lambda i: (i['operation'], i['channel'], i['customer'], i['effect']))


def _stamp(item):
    return item['effective_date'], item['published_on']


def _cap_key(item):
    if item['aggregation']:
        return item['aggregation'], tuple(sorted(item.get('aggregation_codes') or ()))
    return None


def _matches(cap, removal):
    return (cap['limit'], cap['inclusive'], cap['effective_date']) == (
        removal['limit'], removal['inclusive'], removal['previous_effective_date'])


def _resolve(rows):
    """A cancellation clears only the matching cap, never confirms general purchase."""
    state, caps, removed = None, {}, {}
    rows.sort(key=lambda i: (_stamp(i), int(i['document_id'])))
    for _, batch in groupby(rows, _stamp):
        changes = {}
        for item in batch:
            key = _cap_key(item)
            former = changes.get(key)
            fields = ('effect', 'end_date', 'limit', 'inclusive', 'previous_effective_date')
            if former and any(item.get(field) != former.get(field) for field in fields):
                item = dict(item, effect='CONFLICT', limit=None, inclusive=None)
            changes[key] = item
        reset = changes.pop(None, None)
        if reset:
            # A simultaneous, inconsistent release cannot prove the old cap ended.
            if any(v['effect'] != 'LIMIT_REMOVED' or k in caps and not _matches(caps[k], v)
                   for k, v in changes.items()):
                state = dict(reset, effect='CONFLICT')
            else:
                state = reset
                caps.clear()
                removed.clear()
        for key, item in changes.items():
            if item['effect'] == 'LIMIT_REMOVED':
                if key in caps and _matches(caps[key], item):
                    del caps[key]
                removed[key] = item
            else:
                if state and state['effect'] == 'OPEN':
                    state = None
                caps[key] = item
                removed.pop(key, None)
    return ([state] if state else []) + list(caps.values()) + list(removed.values())


def _needs_review(check, day, at):
    if check.get('status') != 'CHECKED' or check.get('pending_documents') or check.get('pending_from') or check.get('cursor'):
        return True
    reviewed = check.get('checked_on') or check.get('reviewed_on')
    if not isinstance(reviewed, str) or reviewed < day:
        return True
    if check.get('checked_at'):
        try:
            checked_at = datetime.fromisoformat(check['checked_at'])
            return checked_at.tzinfo is None or checked_at > at
        except (TypeError, ValueError):
            return True
    return False


def dca_notices(code, channel, day, at):
    from pam.market.purchase_monitor_collection import checks_state
    from pam.market.purchase_monitor_store import latest_notices, latest_overrides

    parent = _monitor_parents().get(code)
    if parent is None:
        return ()
    day = day.isoformat()
    overrides = latest_overrides([parent], at=at)
    check = checks_state(overrides=overrides, parent_code=parent).get(parent)
    pending = check is not None and _needs_review(check, day, at)
    events = []
    for _, document, payload, _ in latest_notices([parent], at=at):
        if payload['source_date'] > day or document in overrides.get(parent, {}):
            continue
        if payload['disposition'] == 'PENDING':
            pending = True
            continue
        events.extend(dict(item, document_id=document, published_on=payload['source_date'])
                      for item in payload['events'] if item['share_code'] == code and item['operation'] == 'DCA'
                      and item['customer'] in ('ALL', 'PERSONAL'))
    result = [item for item in active_events(events, day) if item['channel'] in ('ALL', channel)]
    if pending or (check is None and result):
        result.append(dict(share_code=code, operation='DCA', channel=channel, effect='UNKNOWN'))
    return result
