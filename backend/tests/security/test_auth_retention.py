from datetime import timedelta
from io import StringIO
import json

import pytest
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.utils import timezone

from pam.authentication.models import LoginAttempt
from pam.backup.models import BackupLease, BackupRecord, RestoreTestRecord


pytestmark = pytest.mark.django_db(transaction=True)


def run_cleanup(*args, **kwargs):
    out = StringIO()
    call_command('cleanup_expired_auth', *args, stdout=out, **kwargs)
    return json.loads(out.getvalue())


def test_auth_cleanup_previews_then_deletes_only_eligible_records(monkeypatch):
    now = timezone.now()
    monkeypatch.setattr(timezone, 'now', lambda: now)
    Session.objects.create(session_key='expired', session_data='private', expire_date=now)
    Session.objects.create(session_key='current', session_data='private', expire_date=now + timedelta(seconds=1))
    old = now - timedelta(days=2)
    LoginAttempt.objects.create(dimension='ip', identifier='stale', last_attempt_at=old)
    LoginAttempt.objects.create(dimension='ip', identifier='cooled', last_attempt_at=old, cooldown_until=now)
    LoginAttempt.objects.create(dimension='ip', identifier='blocked', last_attempt_at=old,
                                cooldown_until=now + timedelta(seconds=1))
    LoginAttempt.objects.create(dimension='ip', identifier='recent', last_attempt_at=now - timedelta(hours=24))
    LoginAttempt.objects.create(dimension='account', identifier='owner', last_attempt_at=old)

    preview = run_cleanup()
    assert preview['mode'] == 'preview'
    assert preview['eligible'] == {'sessions': 1, 'ip_buckets': 2}
    assert Session.objects.count() == 2
    assert LoginAttempt.objects.count() == 5

    result = run_cleanup('--apply')
    assert result['deleted'] == {'sessions': 1, 'ip_buckets': 2}
    assert list(Session.objects.values_list('session_key', flat=True)) == ['current']
    assert set(LoginAttempt.objects.values_list('identifier', flat=True)) == {'blocked', 'recent', 'owner'}
    assert run_cleanup('--apply')['deleted'] == {'sessions': 0, 'ip_buckets': 0}


def test_auth_cleanup_uses_failure_window_and_bounded_batches(settings, monkeypatch):
    now = timezone.now()
    monkeypatch.setattr(timezone, 'now', lambda: now)
    settings.PAM_LOGIN_FAILURE_WINDOW_SECONDS = 48 * 60 * 60
    for key in ('one', 'two'):
        Session.objects.create(session_key=key, session_data='private', expire_date=now - timedelta(hours=1))
        LoginAttempt.objects.create(dimension='ip', identifier=key, last_attempt_at=now - timedelta(days=3))
    LoginAttempt.objects.create(dimension='ip', identifier='inside_window', last_attempt_at=now - timedelta(hours=36))

    assert run_cleanup('--apply', '--batch-size', '1')['deleted'] == {'sessions': 1, 'ip_buckets': 1}
    assert run_cleanup('--apply', '--batch-size', '1')['deleted'] == {'sessions': 1, 'ip_buckets': 1}
    assert list(LoginAttempt.objects.values_list('identifier', flat=True)) == ['inside_window']


@pytest.mark.parametrize('operation', ['backup', 'restore'])
def test_auth_cleanup_waits_for_backup_or_restore(operation):
    Session.objects.create(session_key='expired', session_data='private', expire_date=timezone.now() - timedelta(days=1))
    backup = BackupRecord.objects.create()
    if operation == 'backup':
        BackupLease.objects.create(record=backup)
    else:
        RestoreTestRecord.objects.create(backup=backup)

    result = run_cleanup('--apply')
    assert result['skipped'] == 'BACKUP_OR_RESTORE_ACTIVE'
    assert result['deleted'] == {'sessions': 0, 'ip_buckets': 0}
    assert Session.objects.filter(session_key='expired').exists()
