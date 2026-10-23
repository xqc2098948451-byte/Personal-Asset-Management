"""WU021 JobRun/fence/checkpoint tests; registration never starts a scheduler."""
from dataclasses import replace
from datetime import timedelta
import socket

import pytest

from tests.collector.test_retention_foundation import env, market_template, NOW
from tests.calculation.test_publication import publication_env, capture


@pytest.fixture(autouse=True)
def no_source_network(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError('Real source IO forbidden')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


def job(e):
    from pam.jobs.valuation_refresh import register_valuation_job, ValuationRefreshJob
    from pam.jobs.scheduler import set_setting, begin_run
    from pam.jobs.lease import acquire
    from pam.jobs.market_refresh import register_market_jobs
    set_setting('wu021-runtime', {'contract': 'WU021_V1'})
    old = register_market_jobs(start_at=NOW, version_bindings={'wu021-runtime': 1})
    config = dict(owner_id=e['owner'].pk, strategy_version_id=str(e['strategy'].pk),
        valuation_date=NOW.date().isoformat(), valuation_at=NOW.isoformat(), data_status='FRESH')
    definition = register_valuation_job(start_at=NOW, version_bindings={'wu021-runtime': 1}, config=config)
    assert not definition.enabled and not any(d.enabled for d in old.values())
    definition.enabled = True  # Isolated SQLite fixture, no runtime loop.
    definition.config_version += 1
    definition.save()
    context = begin_run(definition.pk, NOW, acquire('wu021-fixture', ttl_seconds=300))
    return definition, context, ValuationRefreshJob(e['owners'])


def test_registration_does_not_start_scheduler_or_change_existing_eight(publication_env, monkeypatch):
    from pam.jobs.valuation_refresh import register_valuation_job, ValuationRefreshJob
    from pam.jobs.market_refresh import register_market_jobs
    from pam.jobs.scheduler import set_setting, SchedulerRuntime
    from pam.jobs.models import JobDefinition, JobRun
    from apscheduler.schedulers.blocking import BlockingScheduler
    import threading
    e = publication_env
    def forbidden(*a, **k):
        raise AssertionError('Scheduler activation forbidden')
    monkeypatch.setattr(SchedulerRuntime, 'run', forbidden)
    monkeypatch.setattr(BlockingScheduler, 'start', forbidden)
    monkeypatch.setattr(threading.Thread, 'start', forbidden)
    set_setting('wu021-runtime', {'contract': 'WU021_V1'})
    definitions = register_market_jobs(start_at=NOW, version_bindings={'wu021-runtime': 1})
    before = list(JobDefinition.objects.order_by('job_key').values())
    new = register_valuation_job(start_at=NOW, version_bindings={'wu021-runtime': 1}, config={})
    assert new.job_key == 'valuation-risk-refresh' and not new.enabled
    assert before == list(JobDefinition.objects.exclude(pk=new.pk).order_by('job_key').values())
    assert register_valuation_job(start_at=NOW, version_bindings={'wu021-runtime': 1}, config={}).pk == new.pk
    assert not JobRun.objects.exists()
    ValuationRefreshJob(e['owners'])


@pytest.mark.parametrize('changed', ['fence', 'config', 'bindings'])
def test_lost_authority_before_publication_cannot_publish(publication_env, changed):
    from pam.calculation.publication import calculate, publish
    from pam.calculation.models import ValuationRun, CurrentAssessment
    from pam.jobs.lease import release, FenceLost
    from pam.jobs.scheduler import set_setting, VersionChanged
    e = publication_env
    definition, context, handler = job(e)
    result = calculate(capture(e))
    if changed == 'fence':
        release(context.token)
    elif changed == 'config':
        definition.config_version += 1
        definition.save()
    else:
        set_setting('wu021-runtime', {'contract': 'WU021_V2'}, expected_version=1)
    with pytest.raises((FenceLost, VersionChanged)):
        publish(result, owners=e['owners'], job_context=context)
    assert not ValuationRun.objects.exists() and not CurrentAssessment.objects.exists()


def test_job_success_only_after_complete_publication_and_checkpoint_retry(publication_env):
    from pam.jobs.scheduler import finish_run
    from pam.jobs.models import JobRun, JobBatch
    from pam.calculation.models import ValuationRun, CurrentAssessment, InputCapture, CaptureClosure
    e = publication_env
    _, context, handler = job(e)
    outcome = handler(context)
    assert outcome.complete
    assert JobRun.objects.get(pk=context.ref.run_id).status == 'RUNNING'
    assert ValuationRun.objects.count() == CurrentAssessment.objects.count() == 1
    assert JobBatch.objects.count() == 1
    again = handler(context)
    assert again.complete and ValuationRun.objects.count() == JobBatch.objects.count() == 1
    assert CaptureClosure.objects.count() == InputCapture.objects.count() - 1
    finish_run(context, succeeded=True, latest_source_as_of=outcome.latest_source_as_of,
        last_success_data_date=outcome.last_success_data_date)
    assert JobRun.objects.get(pk=context.ref.run_id).status == 'SUCCEEDED'


def test_job_metric_calculation_failure_never_claims_succeeded(publication_env):
    from pam.calculation.models import ValuationRun
    from pam.jobs.models import JobRun, JobBatch
    e = publication_env
    _, context, handler = job(e)
    def fail(capture):
        raise RuntimeError('CALCULATION_INTEGRITY_FAILED')
    handler.calculator = fail
    with pytest.raises(RuntimeError):
        handler(context)
    assert not ValuationRun.objects.exists() and not JobBatch.objects.exists()
    assert JobRun.objects.get(pk=context.ref.run_id).status != 'SUCCEEDED'
