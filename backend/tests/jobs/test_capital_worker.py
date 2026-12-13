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
