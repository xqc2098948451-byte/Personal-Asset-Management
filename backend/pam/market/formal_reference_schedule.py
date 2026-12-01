"""Binding for the four existing display-only feeds in a formal database."""

from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection

from pam.core.values import require_utc
from pam.jobs.models import SystemSetting

from .intraday_reference_contracts import FORMAL_TARGETS, bucket, request_url
from .intraday_reference_scope import encoded


FILENAME = 'formal-reference-schedule.json'
SETTING_KEY = 'formal-reference-schedule-v2'
STOP_MARKER = 'FORMAL_REFERENCE_STOP'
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


def require_schedule(at):
    from pam.api.formal_evidence import read_formal_evidence

    require_utc(at)
    origin, database, root = deployment_binding()
    if storage_stop_requested(root) or (root / STOP_MARKER).exists() or (root / STOP_MARKER).is_symlink():
        raise ValueError('FORMAL_REFERENCE_STOP_REQUESTED')
    try:
        manifest = read_formal_evidence(root, FILENAME)
    except OSError as exc:
        raise ValueError('FORMAL_REFERENCE_SCHEDULE_UNAVAILABLE') from exc
    active_from = validate_manifest(manifest, origin, database)
    bound = SystemSetting.objects.filter(pk=SETTING_KEY, version=1).values_list('value', flat=True).first()
    if encoded(bound) != encoded(manifest) or at < active_from:
        raise ValueError('FORMAL_REFERENCE_SCHEDULE_NOT_ACTIVE')
    return active_from


def eligible_start(at):
    return require_utc(at) - bucket(at) < timedelta(minutes=1)
