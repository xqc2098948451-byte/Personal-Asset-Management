"""Project the formal observer's protected receipt without probing the host."""

from datetime import UTC, timedelta
from decimal import Decimal
from functools import lru_cache
import os
from pathlib import Path
import stat
from time import monotonic

from django.utils import timezone

from .formal_evidence import read_formal_evidence
from .runtime_observation import _count, _instant


FORMAL_UNITS = ('pam-formal-db.service', 'pam-formal-https.service',
                'pam-formal-scheduler.service', 'pam-formal-web.service')
MAX_AGE = timedelta(minutes=10)
UNIT_STATES = {'active', 'inactive', 'failed', 'activating', 'deactivating'}


def _unit(value):
    return value if isinstance(value, str) and value in UNIT_STATES else None


def read_formal_runtime(root, origin, *, now=None):
    now = now or timezone.now()
    result = dict(status='UNKNOWN', reason='OBSERVATION_UNAVAILABLE', sampled_at=None, units={},
        https_reachable=None, tls_not_after=None, memory_available_bytes=None, memory_total_bytes=None,
        disk_free_bytes=None, disk_total_bytes=None, storage_guard=None, storage_guard_reason=None, alerts=[], stop_requested=None)
    if root is None:
        return result
    try:
        row = read_formal_evidence(Path(root), 'runtime.json')
        if not isinstance(row, dict) or row.get('kind') != 'FormalRuntimeObservationV1':
            return {**result, 'reason': 'OBSERVATION_INVALID'}
        if not origin or row.get('origin') != origin:
            return {**result, 'reason': 'OBSERVATION_BINDING_MISMATCH'}
        sampled = _instant(row['sampled_at'])
        result['sampled_at'] = sampled.isoformat()
        if sampled > now:
            return {**result, 'reason': 'OBSERVATION_CLOCK_INVALID'}
        if sampled + MAX_AGE <= now:
            return {**result, 'reason': 'OBSERVATION_STALE'}
        return _project(row, now, result)
    except FileNotFoundError:
        return result
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return {**result, 'reason': 'OBSERVATION_INVALID'}


def _project(row, now, result):
    states = row.get('units')
    if not isinstance(states, dict):
        return {**result, 'reason': 'OBSERVATION_INVALID'}
    units = {name: _unit(states.get(name)) for name in FORMAL_UNITS}
    https = row.get('https_reachable')
    https = https if type(https) is bool else None
    cert = _instant(row['tls_not_after']) if row.get('tls_not_after') is not None else None
    guard = _unit(row.get('storage_guard'))
    stop = row.get('stop_requested')
    stop = stop if type(stop) is bool else None
    alerts = []
    if stop:
        alerts.append('STOP_REQUESTED')
    if cert and cert - now <= timedelta(days=7):
        alerts.append('FORMAL_TLS_EXPIRED' if cert <= now else 'FORMAL_TLS_EXPIRING')
    if https is False:
        alerts.append('FORMAL_HTTPS_UNREACHABLE')
    if any(value != 'active' for value in units.values()):
        alerts.append('FORMAL_SERVICE_UNAVAILABLE')
    if guard != 'active':
        alerts.append('FORMAL_STORAGE_GUARD_INACTIVE')
    guard_reason = {'failed': 'SERVICE_FAILED', 'active': None, None: 'CHECK_PENDING'}.get(guard, 'TIMER_INACTIVE')
    if guard == 'failed' and row.get('storage_guard_reason') == 'TIMER_INACTIVE':
        guard_reason = 'TIMER_INACTIVE'
    if stop:
        guard_reason = 'STOP_REQUESTED'
    free = _count(row.get('disk_free_bytes'))
    if free is not None and free < 10 * 1024**3:
        guard_reason = 'LOW_DISK_SPACE'
        alerts.append('LOW_DISK_SPACE')
    for resource, key in (('memory', 'memory_available_bytes'), ('disk', 'disk_free_bytes')):
        total, available = _count(row.get(resource + '_total_bytes')), _count(row.get(key))
        if total and available is not None and 4 * available <= total:
            alerts.append('FORMAL_' + resource.upper() + '_USAGE_HIGH')
    status, reason = 'HEALTHY', None
    if stop is True:
        status, reason = 'DEGRADED', 'STOP_REQUESTED'
    elif cert is not None and cert <= now:
        status, reason, https = 'DEGRADED', 'FORMAL_TLS_EXPIRED', False
    elif guard_reason == 'LOW_DISK_SPACE':
        status, reason = 'DEGRADED', guard_reason
    elif https is False or any(value not in (None, 'active') for value in units.values()):
        status, reason = 'DEGRADED', 'FORMAL_SERVICE_UNAVAILABLE'
    elif guard is not None and guard != 'active':
        status, reason = 'DEGRADED', 'FORMAL_STORAGE_GUARD_INACTIVE'
    elif https is None or cert is None or None in units.values() or guard is None or stop is None:
        status, reason = 'UNKNOWN', 'OBSERVATION_RESULT_INCOMPLETE'
    return {**result, 'status': status, 'reason': reason, 'units': units, 'https_reachable': https,
        'tls_not_after': cert.isoformat() if cert else None, 'stop_requested': stop,
        'storage_guard': guard, 'storage_guard_reason': guard_reason, 'alerts': alerts,
        **{key: _count(row.get(key)) for key in ('memory_available_bytes', 'memory_total_bytes',
                                               'disk_free_bytes', 'disk_total_bytes')}}


def _usage(free, total):
    if not total or free is None or free > total:
        return None
    return (Decimal(total - free) * 100 / total).quantize(Decimal('0.01'))


@lru_cache(maxsize=384)
def _hour(root, hour, ttl):
    try:
        day = root / 'runtime-history' / hour.date().isoformat()
        rows = read_formal_evidence(day, f'{hour.hour:02}.json')
        if not isinstance(rows, list) or len(rows) > 48:
            return ()
        points = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            at = _instant(row['sampled_at']).astimezone(UTC)
            if at.replace(minute=0, second=0, microsecond=0) != hour:
                continue
            projected = _project(row, at, {'status': 'UNKNOWN'})
            points[at] = dict(at=at, status=projected['status'],
                memory_usage_pct=_usage(projected.get('memory_available_bytes'), projected.get('memory_total_bytes')),
                disk_usage_pct=_usage(projected.get('disk_free_bytes'), projected.get('disk_total_bytes')))
        return tuple(points[key] for key in sorted(points))
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return ()


def read_runtime_history(root, start, end):
    if not root or not timedelta(0) < end - start <= timedelta(days=7):
        return []
    root = Path(root)
    try:
        for directory in (root, root / 'runtime-history'):
            info = directory.lstat()
            if not stat.S_ISDIR(info.st_mode) or directory.is_junction():
                return []
            if os.name == 'posix' and (info.st_uid not in (0, os.geteuid()) or stat.S_IMODE(info.st_mode) != 0o700):
                return []
    except OSError:
        return []
    hour = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    ttl = int(monotonic() // 30)
    points = []
    while hour <= end:
        points.extend(dict(p) for p in _hour(root, hour, ttl) if start <= p['at'] <= end)
        hour += timedelta(hours=1)
    return points


def runtime_band(points, start, end):
    """For a missed cadence leave the unobserved interval explicitly unknown."""
    band = []

    def add(left, right, status):
        if left >= right:
            return
        if band and band[-1]['status'] == status:
            band[-1]['end'] = right
        else:
            band.append(dict(start=left, end=right, status=status))

    add(start, points[0]['at'] if points else end, 'UNKNOWN')
    for i, point in enumerate(points):
        at = point['at']
        until = points[i + 1]['at'] if i + 1 < len(points) else end
        if until - at >= MAX_AGE:
            missed = at + timedelta(minutes=5)
            add(at, missed, point['status'])
            add(missed, until, 'UNKNOWN')
        else:
            add(at, until, point['status'])
    return band
