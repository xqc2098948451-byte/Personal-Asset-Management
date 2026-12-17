from io import StringIO
import json

import pytest
from django.core.management import call_command, CommandError


@pytest.mark.parametrize('error,category', [(TimeoutError, 'TIMEOUT'), (RuntimeError, 'EXCEPTION'),
                                            (None, 'NO_SNAPSHOT')])
def test_due_mail_precedes_failed_sync(monkeypatch, error, category):
    from pam.jobs.management.commands import run_capital_services as command

    calls = []

    def sync():
        calls.append('sync')
        if error:
            raise error('remote details')

    monkeypatch.setattr(command, 'deliver_due', lambda: calls.append('mail') or {'failed': 0, 'sent': 1})
    monkeypatch.setattr(command, 'refresh_fmsa', sync)
    output = StringIO()
    with pytest.raises(CommandError, match='FMSA_REFRESH_FAILED'):
        call_command('run_capital_services', '--sync-fmsa', stdout=output)
    assert calls == ['mail', 'sync']
    assert json.loads(output.getvalue())['fmsa_error'] == category
    assert 'remote details' not in output.getvalue()


def test_fmsa_stages_and_heartbeat_recovery(db, monkeypatch):
    import httpx
    from django.utils import timezone
    from pam.api.system_health import _capital_services
    from pam.core.email_alerts import record_service, service_state
    from pam.market.fmsa_sync import sync_fmsa

    monkeypatch.setenv('PAM_FMSA_BASE_URL', 'https://example.invalid')
    monkeypatch.setenv('PAM_FMSA_TOKEN', 'private-token')

    def health():
        return next(row for row in _capital_services() if row['identifier'] == 'fmsa_sync')

    assert health()['failure_stage'] == 'HEARTBEAT'
    for error, stage, retryable in [(401, 'AUTH', False), (403, 'AUTH', False),
            (httpx.ReadTimeout, 'TIMEOUT', True), (httpx.ConnectError, 'CONNECT', True),
            (ValueError, 'VALIDATION', False), (503, 'NETWORK', True)]:
        def fail(request):
            if isinstance(error, int):
                return httpx.Response(error, text='private-token')
            raise error('private-token')

        assert sync_fmsa(transport=httpx.MockTransport(fail)) is None
        result = health()
        assert result['failure_stage'] == stage and result['retryable'] is retryable
        assert 'private' not in str(result)
    row = service_state('fmsa_sync')
    row.payload.update(error=['private'], last_success='private', failure_stage='private')
    row.save()
    assert health()['failure_stage'] == 'HEARTBEAT' and 'private' not in str(health())
    record_service('fmsa_sync', 'OK', timezone.now())
    assert health()['failure_stage'] is None and health()['status'] == 'HEALTHY'
    assert 'failure_stage' not in service_state('fmsa_sync').payload


def test_smtp_stages_and_retry_schedule(db, monkeypatch):
    import smtplib
    from datetime import timedelta
    from django.utils import timezone
    from pam.api.system_health import _capital_services
    from pam.core import email_alerts as mail

    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', 'true')
    now = timezone.now()
    delivery = mail.enqueue('fmsa', 'private', now=now)
    for exc, stage in [(smtplib.SMTPAuthenticationError(535, b'private'), 'AUTH'),
            (ConnectionRefusedError('private'), 'CONNECT'), (TimeoutError('private'), 'TIMEOUT'),
            (ValueError('private'), 'SMTP_FAILURE'), (RuntimeError('private'), 'SMTP_FAILURE')]:
        def fail(batch):
            raise exc
        monkeypatch.setattr(mail, '_send', fail)
        delivery.due_at = now
        delivery.save(update_fields=['due_at'])
        mail.deliver_due(now=now)
        delivery.refresh_from_db()
        row = next(r for r in _capital_services() if r['identifier'] == 'email_alerts')
        assert row['failure_stage'] == stage and 'private' not in str(row)
        assert row['retryable'] == (delivery.attempts < 5)
        assert row['next_retry_at'] == (now + timedelta(minutes=10) if delivery.attempts < 5 else None)
