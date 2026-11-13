"""Bounded read-only projection of the independent observer's last receipt.

Never call collect_trial_status here: probing systemd, HTTPS or backup integrity
belongs to the independent timer, not an authenticated page read.
"""
from datetime import datetime, timedelta
from pathlib import Path
import re

from django.utils import timezone

from pam.config.trial_profile import private_bytes, strict_json

UNITS = ('pam-web.service', 'pam-caddy.service', 'pam-scheduler.service',
    'pam-storage-guard.timer', 'pam-trial-monitor.timer', 'pam-test-expiry.timer',
    'pam-trial-backup-check.timer', 'pam-intraday-reference.timer')


def _instant(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp required.')
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError('Aware timestamp required.')
    return instant


def _count(value):
    return value if type(value) is int and 0 <= value <= 10**18 else None


def _category(value):
    return value if type(value) is str and re.fullmatch('[A-Z][A-Z0-9_]{0,63}', value) else None


def read_runtime_observation(profile, *, now=None):
    now = now or timezone.now()
    result = dict(status='UNKNOWN', reason='OBSERVATION_PROFILE_UNVERIFIED', sampled_at=None,
        max_age_seconds=660, valid_until=None, stop_requested=None, units=[], tls_alive='UNKNOWN', tls_not_after=None,
        memory_bytes=None, memory_limit_bytes=None, free_disk_bytes=None, quota_verified=None,
        database_integrity='UNKNOWN', backup=None)
    if profile is None:
        return result
    try:
        stop = Path(profile.config_root) / 'STOP_REQUESTED'
        if any(p.is_symlink() for p in stop.parents):
            raise ValueError('Configuration symlink rejected.')
        # A STOP symlink is still a protective stop; never read or follow it.
        result['stop_requested'] = stop.is_symlink() or stop.exists()
        path = Path(profile.monitor['report_root']) / 'latest.json'
        sample = strict_json(private_bytes(path, max_bytes=65536))
        if not isinstance(sample, dict):
            raise ValueError('Object required.')
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        result['reason'] = 'OBSERVATION_UNAVAILABLE'
        return result
    try:
        if type(sample.get('schema_version')) is not int or sample['schema_version'] != 1 or sample.get('kind') != 'TrialRuntimeStatusV1':
            raise ValueError('Observation contract invalid.')
        if sample.get('scope_sha256') != profile.scope_sha256 or sample.get('rc_manifest_sha256') != profile.rc_manifest_sha256:
            result['reason'] = 'OBSERVATION_BINDING_MISMATCH'
            return result
        from pam.config.postgresql_production import production_postgresql_selected

        backend = 'postgresql' if production_postgresql_selected(profile.config_root) else None
        if sample.get('database_backend') != backend or (backend is None and 'database_backend' in sample):
            result['reason'] = 'OBSERVATION_BINDING_MISMATCH'
            return result
        at = _instant(sample.get('sampled_at'))
        result['sampled_at'] = at.isoformat()
        # Two five-minute observation slots plus one minute scheduling grace.
        # HTTP page refresh time is never substituted for the observation time.
        if at - now > timedelta(seconds=60):
            result['reason'] = 'OBSERVATION_CLOCK_INVALID'
            return result
        if now - at > timedelta(seconds=660):
            result['reason'] = 'OBSERVATION_STALE'
            return result
        if _instant(sample.get('expires_at')) <= now:
            result['reason'] = 'OBSERVATION_EXPIRED'
            return result
        result['valid_until'] = min(at + timedelta(seconds=660), _instant(sample['expires_at'])).isoformat()
        if sample.get('status') not in ('HEALTHY', 'UNKNOWN', 'DEGRADED', 'STOP_REQUIRED'):
            raise ValueError('Observation state invalid.')
        units = sample.get('units')
        resources, storage = sample.get('resources'), sample.get('storage')
        if not all(isinstance(row, dict) for row in (units, resources, storage)):
            raise ValueError('Observation evidence invalid.')
        safe_units = []
        for unit in UNITS:
            row = units.get(unit)
            if not isinstance(row, dict):
                continue
            safe_units.append(dict(unit=unit, active=row.get('active') if type(row.get('active')) is bool else None,
                failed=row.get('failed') if type(row.get('failed')) is bool else None, restarts=_count(row.get('restarts'))))
        certificate = sample.get('tls_not_after')
        if certificate is not None:
            certificate = _instant(certificate).isoformat()
        backup = sample.get('backup_details')
        safe_backup = None
        if isinstance(backup, dict):
            restored = backup.get('last_encrypted_restore_at')
            safe_backup = dict(copy_scope='LOCAL_ONLY' if backup.get('copy_scope') == 'LOCAL_ONLY' else None,
                daily_status=_category(backup.get('daily_status')), restore_status=_category(backup.get('restore_status')),
                last_encrypted_restore_at=_instant(restored).isoformat() if restored is not None else None,
                personal_points=_count(backup.get('personal_points')), error_category=_category(backup.get('error_category')))
        result.update(status=sample['status'], reason=None, units=safe_units,
            tls_alive='ALIVE' if sample.get('tls_alive') == 'ALIVE' else 'UNKNOWN', tls_not_after=certificate,
            memory_bytes=_count(resources.get('MemoryCurrent')), memory_limit_bytes=_count(resources.get('MemoryMax')),
            free_disk_bytes=_count(storage.get('free_bytes')),
            quota_verified=resources.get('quota_verified') if type(resources.get('quota_verified')) is bool else None,
            database_integrity=sample.get('database_integrity') if sample.get('database_integrity') in ('PASSED', 'FAILED', 'INCOMPLETE') else 'UNKNOWN',
            backup=safe_backup)
        if backend == 'postgresql':
            result['database_integrity_basis'] = ('POSTGRESQL_WAL_AND_CATALOG'
                if sample.get('database_integrity_basis') == 'POSTGRESQL_WAL_AND_CATALOG' else None)
            database_unit = units.get('pam-postgresql.service')
            result['database_service'] = (dict(active=database_unit.get('active') if type(database_unit.get('active')) is bool else None,
                failed=database_unit.get('failed') if type(database_unit.get('failed')) is bool else None,
                restarts=_count(database_unit.get('restarts'))) if isinstance(database_unit, dict) else None)
            if result['database_integrity_basis'] is None and result['database_integrity'] == 'PASSED':
                result.update(status='UNKNOWN', database_integrity='UNKNOWN', reason='OBSERVATION_INVALID')
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        result['reason'] = 'OBSERVATION_INVALID'
    return result
