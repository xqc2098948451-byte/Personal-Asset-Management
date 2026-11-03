"""A late admitted SOURCE04 batch retains a bounded execution budget."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from tests.integration.test_trial_dispatcher import trial, publication_env, env, market_template
from tests.integration.test_trial_all_sources import profile_from_trial


@pytest.mark.parametrize('operation', ['callback', 'wire', 'publication'])
def test_retained_source04_empty_catalog_does_not_expire_an_admitted_attempt(trial, monkeypatch, operation):
    # Exact public response retained from the 2026-11-03 failed run. It contains
    # no announcement and must not be diagnosed as an upstream/parser failure.
    body = b'{"iTotalRecords":0,"aaData":[],"iTotalDisplayRecords":0,"sEcho":1}'
    assert sha256(body).hexdigest() == '969272c2c2c43ade35816ecf0670d9a49984ede2541399b6cbddb945ce74189a'
    from pam.market.fund_live_collectors import validate_catalog
    assert validate_catalog('000834', json.loads(body)['aaData'], today=datetime(2026, 11, 3).date()) == []
    check_scope(trial, monkeypatch, operation=operation, start_seconds=851, now_seconds=902)


def check_scope(trial, monkeypatch, *, operation, start_seconds, now_seconds):
    from pam.jobs import trial_runtime as runtime
    from pam.jobs.models import JobDefinition, JobRun
    e, profile = profile_from_trial(trial)
    slot = datetime(2026, 11, 3, 4, tzinfo=timezone.utc)
    definition = JobDefinition.objects.create(job_key='purchase-constraint-refresh',
        handler_key='purchase-constraint-refresh', start_at=slot, interval_seconds=3600,
        config_version=2, config={}, version_bindings={})
    run = JobRun.objects.create(definition=definition, scheduled_slot=slot, status='RUNNING',
        started_at=slot + timedelta(seconds=start_seconds) if start_seconds is not None else None,
        attempt=1, config_version=2)
    context = SimpleNamespace(ref=SimpleNamespace(run_id=run.pk), config_version=2, config={}, version_bindings={})
    monkeypatch.setattr(runtime, 'validate_trial_definitions', lambda _: None)
    checked = []
    monkeypatch.setattr(runtime, '_check_context', lambda c: checked.append(c))
    monkeypatch.setattr(runtime.timezone, 'now', lambda: slot + timedelta(seconds=now_seconds))
    runtime.check_job_scope(profile, context, operation)
    assert checked == [context]


@pytest.mark.parametrize('start_seconds,now_seconds,allowed', [
    (899, 1799, True), (899, 1800, False), (900, 1800, True),
    (901, 902, False), (None, 902, False), (903, 902, False),
    (-1, 902, False), (0, 901, False), (899, 3600, False),
])
def test_source_attempt_preserves_admission_and_execution_deadlines(trial, monkeypatch, start_seconds, now_seconds, allowed):
    if allowed:
        check_scope(trial, monkeypatch, operation='wire', start_seconds=start_seconds, now_seconds=now_seconds)
    else:
        with pytest.raises(ValueError, match='hourly opportunity'):
            check_scope(trial, monkeypatch, operation='wire', start_seconds=start_seconds, now_seconds=now_seconds)
