"""Project the formal observer's protected receipt without probing the host."""

from datetime import timedelta
from pathlib import Path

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
        disk_free_bytes=None, disk_total_bytes=None, storage_guard=None, stop_requested=None)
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
        status, reason = 'HEALTHY', None
        if stop is True:
            status, reason = 'DEGRADED', 'STOP_REQUESTED'
        elif cert is not None and cert <= now:
            status, reason, https = 'DEGRADED', 'FORMAL_TLS_EXPIRED', False
        elif https is False or any(value not in (None, 'active') for value in units.values()):
            status, reason = 'DEGRADED', 'FORMAL_SERVICE_UNAVAILABLE'
        elif guard is not None and guard != 'active':
            status, reason = 'DEGRADED', 'FORMAL_STORAGE_GUARD_INACTIVE'
        elif https is None or cert is None or None in units.values() or guard is None or stop is None:
            status, reason = 'UNKNOWN', 'OBSERVATION_RESULT_INCOMPLETE'
        return {**result, 'status': status, 'reason': reason, 'units': units, 'https_reachable': https,
            'tls_not_after': cert.isoformat() if cert else None, 'stop_requested': stop,
            'storage_guard': guard,
            **{key: _count(row.get(key)) for key in ('memory_available_bytes', 'memory_total_bytes',
                                                   'disk_free_bytes', 'disk_total_bytes')}}
    except FileNotFoundError:
        return result
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return {**result, 'reason': 'OBSERVATION_INVALID'}
