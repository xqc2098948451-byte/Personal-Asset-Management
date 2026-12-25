"""Resolve effective official purchase-monitor notices for an exact share."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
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
    documents = check.get('pending_documents', {})
    if check.get('cursor') or not isinstance(documents, dict):
        return True
    if check.get('status') == 'CHECKED_WITH_PENDING_DOCUMENTS':
        if not documents:
            return True
    elif check.get('status') != 'CHECKED' or documents or check.get('pending_from'):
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


def superseded_pending(day, documents, disclosures, active, receipt, channel, at):
    """Use only the selected personal DCA route, after overrides and conflict resolution."""
    dates = [item.get('published') if isinstance(item, dict) else None for item in documents.values()]
    dates.extend(source for source, _ in disclosures)
    cutoff = (day - timedelta(days=30)).isoformat()
    try:
        if not dates or any(date.fromisoformat(d).isoformat() != d or d > cutoff for d in dates):
            return False
    except (TypeError, ValueError):
        return False
    if any(item['effect'] in ('CONFLICT', 'UNKNOWN') for item in active):
        return False
    newest = max(dates)
    if any(item['effect'] in ('OPEN', 'LIMITED', 'SUSPENDED') and item['published_on'] > newest
           for item in active):
        return True
    if not receipt or receipt.get('result') not in ('PUBLISHED', 'UNCHANGED_RECONFIRMED'):
        return False
    channels = receipt.get('channels')
    if not channel or not isinstance(channels, dict):
        return False
    scope = channels.get(channel)
    if not isinstance(scope, dict):
        return False
    stamp = receipt.get('checked_at')
    return (scope.get('state') in ('OPEN', 'LIMITED', 'SUSPENDED')
            and isinstance(stamp, datetime) and stamp.tzinfo is not None and stamp <= at
            and stamp.astimezone(ZoneInfo('Asia/Shanghai')).date() >= day
            and all(isinstance(observed, datetime) and observed.tzinfo is not None and observed <= stamp
                    for _, observed in disclosures))


def dca_projection(code, channel, day, at, check, notices, overrides, receipt=None):
    """Return active rules and the same review decision for scheduling and execution."""
    current = day.isoformat()
    events, disclosures = [], []
    for _, document, payload, observed in notices:
        if document in overrides:
            continue
        if payload['disposition'] == 'PENDING':
            disclosures.append((payload.get('source_date'), observed))
        elif payload['disposition'] == 'PARSED' and payload['source_date'] <= current:
            events.extend(dict(item, document_id=document, published_on=payload['source_date'])
                          for item in payload['events'] if item['share_code'] == code and item['operation'] == 'DCA'
                          and item['customer'] in ('ALL', 'PERSONAL'))
    active = [item for item in active_events(events, current) if item['channel'] in ('ALL', channel)]
    if check is None:
        return active, bool(active or disclosures)
    if _needs_review(check, current, at):
        return active, True
    documents = check.get('pending_documents', {})
    if not documents and not disclosures:
        return active, False
    return active, not superseded_pending(day, documents, disclosures, active, receipt, channel, at)


def dca_notices(code, channel, day, at):
    from pam.market import announcement_checks
    from pam.market.purchase_monitor_collection import checks_state
    from pam.market.purchase_monitor_scope import universe
    from pam.market.purchase_monitor_store import latest_notices, latest_overrides

    parent = _monitor_parents().get(code)
    if parent is None:
        return ()
    overrides = latest_overrides([parent], at=at)
    check = checks_state(overrides=overrides, parent_code=parent).get(parent)
    notices = list(latest_notices([parent], at=at))
    receipt = None
    if (universe()[parent]['pool'] == 'US_EQUITY' and check
            and (check.get('pending_documents') or any(p['disposition'] == 'PENDING' for _, _, p, _ in notices))):
        receipt = announcement_checks.latest(at, code=code).get(code)
    result, pending = dca_projection(code, channel, day, at, check, notices, overrides.get(parent, {}), receipt)
    if pending:
        result.append(dict(share_code=code, operation='DCA', channel=channel, effect='UNKNOWN'))
    return result
