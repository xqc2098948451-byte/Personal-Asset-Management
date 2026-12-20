"""Shared formal deployment checks and historical display schedule validation."""

from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connection

from pam.core.values import require_utc

from .intraday_reference_contracts import FORMAL_TARGETS, bucket, request_url
from .intraday_reference_scope import encoded


STORAGE_STOP_MARKER = 'STOP_REQUESTED'
TIMER = '*-*-* *:00,30:05 UTC'


def reference_manifest(origin, database, active_from):
    require_utc(active_from)
    if active_from != bucket(active_from):
        raise ValueError('FORMAL_REFERENCE_SCHEDULE_BOUNDARY')
    return {
        'kind': 'PAMFormalReferenceScheduleV2',
        'binding': {'origin': origin, 'database': database},
        'active_from': active_from.isoformat(),
        'timer': TIMER,
        'sources': {key: request_url(key, formal=True) for key in FORMAL_TARGETS},
        'interval_seconds': 1800,
        'catch_up': False,
        'display_only': True,
    }


def validate_manifest(manifest, origin, database):
    if not isinstance(manifest, dict) or not isinstance(manifest.get('active_from'), str):
        raise ValueError('FORMAL_REFERENCE_SCHEDULE_INVALID')
    active_from = datetime.fromisoformat(manifest['active_from'])
    if encoded(manifest) != encoded(reference_manifest(origin, database, active_from)):
        raise ValueError('FORMAL_REFERENCE_SCHEDULE_MISMATCH')
    return active_from


def deployment_binding():
    database = settings.DATABASES['default']
    root = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None)
    if (settings.ENVIRONMENT != 'formal' or not getattr(settings, 'PAM_MANAGED_ACCOUNTS', False)
            or connection.vendor != 'postgresql' or database['HOST'] != '127.0.0.1'
            or not database['NAME'].startswith('pam_formal_') or database['NAME'].startswith('pam_formal_restore_')
            or getattr(settings, 'PAM_MANAGED_RESTORE_DATABASE', None) is not None or not root):
        raise ValueError('FORMAL_REFERENCE_DEPLOYMENT_REQUIRED')
    return settings.ORIGIN, database['NAME'], Path(root)


def storage_stop_requested(root):
    try:
        (root / STORAGE_STOP_MARKER).lstat()
    except FileNotFoundError:
        return False
    return True


def eligible_start(at):
    require_utc(at)
    return False
