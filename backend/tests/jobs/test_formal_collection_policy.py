from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from django.core.management import CommandError, call_command

from pam.jobs import calendar_collection_policy, formal_collection_scope, weekly_fund_policy
from pam.jobs.collection_schedule import next_slot, slots
from tests.collector.test_retention_foundation import env, market_template


def test_sixteen_collectors_exclude_private_and_superseded_lanes():
    keys = formal_collection_scope.JOBS
    assert len(keys) == 16
    assert {'calendar-refresh', 'bond-quote-refresh', 'fund-nav-refresh'} <= keys
    assert not keys & {'valuation-risk-refresh', 'formal-account-refresh', 'bond-contract-refresh'}


def test_common_storage_stop_blocks_both_formal_collection_paths(tmp_path, monkeypatch):
    from pam.market import formal_reference_schedule

    at = datetime(2026, 12, 1, 1, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(formal_reference_schedule, 'deployment_binding',
                        lambda: ('https://formal.example', 'fixture-db', tmp_path))
    (tmp_path / 'STOP_REQUESTED').touch()
    with pytest.raises(formal_collection_scope.CollectionStopped, match='FORMAL_COLLECTION_STOPPED'):
        formal_collection_scope.require_collection(at)
    with pytest.raises(ValueError, match='FORMAL_REFERENCE_STOP_REQUESTED'):
        formal_reference_schedule.require_schedule(at)


def test_fx_admission_keeps_the_existing_formal_manifest(env, tmp_path, monkeypatch):
    from pam.api import formal_evidence
    from pam.jobs.management.commands import configure_formal_collection as command
    from pam.jobs.models import SystemSetting
    from pam.market import formal_reference_schedule

    active = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    manifest = {'active_from': active.isoformat(), 'jobs': sorted(formal_collection_scope.JOBS)}
    base = formal_collection_scope.SETTING_KEY
    SystemSetting.objects.create(pk=base, value=manifest, version=1)
    binding = lambda: ('https://formal.example', 'fixture-db', tmp_path)
    monkeypatch.setattr(formal_reference_schedule, 'deployment_binding', binding)
    monkeypatch.setattr(formal_evidence, 'read_formal_evidence', lambda *_: manifest)
    monkeypatch.setattr(formal_collection_scope, 'admission_manifest', lambda *_: manifest)
    monkeypatch.setattr(command, 'deployment_binding', binding)
    monkeypatch.setattr(command, 'os', SimpleNamespace(name='posix'))
    monkeypatch.setattr(command, 'utc_now', lambda: active)
    monkeypatch.setattr(command, '_scheduler_inactive', lambda: None)

    assert formal_collection_scope.require_collection(active).job_keys == formal_collection_scope.JOBS
    for _ in range(2):
        call_command('configure_formal_collection', 'enable-fx', database='fixture-db')
    assert SystemSetting.objects.get(pk=base).value == manifest
    assert formal_collection_scope.require_collection(active).job_keys == formal_collection_scope.JOBS | {'fx-rate-refresh'}


def test_formal_cadence_extends_beyond_trial_without_changing_trial(monkeypatch, tmp_path):
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    monkeypatch.setattr(weekly_fund_policy, '_value', {'effective_from_utc': '2026-11-26T12:00:00+00:00'})
    monkeypatch.setattr(calendar_collection_policy, '_value', {'effective_from_utc': '2026-11-26T12:00:00+00:00'})
    active = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    profile = formal_collection_scope.FormalMarketProfile(active, tmp_path)
    monday = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    assert calendar_collection_policy.effective_deadline('fund-fees', monday) < monday
    with profile.policy_context():
        assert weekly_fund_policy.weekend_active_at(monday)
        assert not slots('fund-fees', monday.date())
        assert next_slot('fund-fees', monday) == datetime(2026, 12, 5, 10, tzinfo=timezone.utc)
        saturday = next_slot('fund-fees', monday)
        assert calendar_collection_policy.effective_deadline('fund-fees', saturday) == saturday + timedelta(minutes=50)
        with calendar_collection_policy.validation_policy(None):
            assert calendar_collection_policy.effective_deadline('fund-fees', saturday) < saturday
    assert not weekly_fund_policy.weekend_active_at(monday)


def test_rollback_version_is_allowed_but_configuration_drift_is_rejected():
    fields = {'enabled': True, 'config_version': 2, 'config': {'sources': ['nasdaq']}}
    job = SimpleNamespace(enabled=False, config_version=3, config={'sources': ['nasdaq']})
    assert formal_collection_scope.definition_matches(job, fields)
    job.config['sources'].append('unexpected')
    assert not formal_collection_scope.definition_matches(job, fields)


@pytest.mark.parametrize('activity,wait_reason', [
    ('database', 'FORMAL_RELEASE_COLLECTION_RUNNING'),
    ('unit', 'FORMAL_RELEASE_COLLECTION_UNIT_ACTIVE'),
    ('soon', 'FORMAL_RELEASE_COLLECTION_DUE_SOON'),
    ('idle', None),
])
def test_release_gate_does_not_allow_restart_across_collection_work(env, monkeypatch, activity, wait_reason):
    from pam.jobs.management.commands import check_formal_release_idle as gate
    from pam.jobs.models import JobDefinition, JobRun

    at = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(gate, 'utc_now', lambda: at)
    monkeypatch.setattr(gate, 'deployment_binding', lambda: None)
    unit = 'pam-formal-collection-fund-returns-test.service loaded active running job' if activity == 'unit' else ''
    monkeypatch.setattr(gate.subprocess, 'check_output', lambda *args, **kwargs: unit)
    job = JobDefinition.objects.create(job_key='fund-return-refresh', handler_key='fund-return-refresh',
        start_at=at, interval_seconds=3600,
        next_slot=at + timedelta(seconds=60 if activity == 'soon' else 3600))
    if activity == 'database':
        JobRun.objects.create(definition=job, scheduled_slot=at, status='RUNNING', started_at=at, config_version=1)
    if wait_reason:
        with pytest.raises(CommandError, match=wait_reason):
            call_command('check_formal_release_idle')
    else:
        call_command('check_formal_release_idle')

def test_announcement_admission_is_forward_only_and_reversible(env, tmp_path, monkeypatch):
    from pam.api import formal_evidence
    from pam.jobs.management.commands import configure_formal_collection as command
    from pam.jobs.models import JobDefinition, SystemSetting
    from pam.market import formal_reference_schedule

    initial = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    now = datetime(2026, 12, 1, 9, 17, tzinfo=timezone.utc)
    manifest = {'active_from': initial.isoformat(), 'jobs': sorted(formal_collection_scope.JOBS)}
    key = formal_collection_scope.SETTING_KEY
    SystemSetting.objects.create(pk=key, value=manifest, version=1)
    binding = lambda: ('https://formal.example', 'fixture-db', tmp_path)
    monkeypatch.setattr(formal_reference_schedule, 'deployment_binding', binding)
    monkeypatch.setattr(formal_evidence, 'read_formal_evidence', lambda *_: manifest)
    monkeypatch.setattr(formal_collection_scope, 'admission_manifest', lambda *_: manifest)
    monkeypatch.setattr(command, 'deployment_binding', binding)
    monkeypatch.setattr(command, 'os', SimpleNamespace(name='posix'))
    monkeypatch.setattr(command, 'utc_now', lambda: now)
    monkeypatch.setattr(command, '_scheduler_inactive', lambda: None)

    new_keys = {'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh'}
    legacy_key = 'purchase-constraint-refresh'
    legacy = JobDefinition.objects.create(job_key=legacy_key, handler_key=legacy_key,
        start_at=initial, interval_seconds=3600, next_slot=now + timedelta(hours=1))
    assert not formal_collection_scope.require_collection(now).job_keys & new_keys
    call_command('configure_formal_collection', 'enable-announcement-split', database='fixture-db')
    admitted = formal_collection_scope.require_collection(now)
    assert admitted.job_keys == formal_collection_scope.JOBS | new_keys
    assert admitted.announcement_split_from == now
    legacy.refresh_from_db()
    assert legacy.enabled and legacy.next_slot is None and legacy.config_version == 1
    for job in new_keys:
        JobDefinition.objects.create(job_key=job, handler_key=job, start_at=now, interval_seconds=3600,
                                     next_slot=now + timedelta(hours=1))

    call_command('configure_formal_collection', 'enable-announcement-split', database='fixture-db')
    assert formal_collection_scope.require_collection(now) == admitted

    from pam.jobs.collection_schedule import ROLLING_ANNOUNCEMENT_JOBS

    call_command('configure_formal_collection', 'enable-rolling-announcement-split', database='fixture-db')
    rolling = formal_collection_scope.require_collection(now)
    assert rolling.job_keys == admitted.job_keys | ROLLING_ANNOUNCEMENT_JOBS.keys()
    assert rolling.rolling_announcement_from == now
    for job in ROLLING_ANNOUNCEMENT_JOBS:
        JobDefinition.objects.create(job_key=job, handler_key=job, start_at=now, interval_seconds=3600,
                                     next_slot=now + timedelta(hours=1))
    with pytest.raises(CommandError, match='Disable the rolling announcement split first'):
        call_command('configure_formal_collection', 'disable-announcement-split', database='fixture-db')
    call_command('configure_formal_collection', 'disable-rolling-announcement-split', database='fixture-db')
    assert formal_collection_scope.require_collection(now) == admitted
    assert not JobDefinition.objects.filter(job_key__in=ROLLING_ANNOUNCEMENT_JOBS, enabled=True).exists()
    assert not JobDefinition.objects.filter(job_key__in=ROLLING_ANNOUNCEMENT_JOBS, next_slot__isnull=False).exists()

    call_command('configure_formal_collection', 'disable-announcement-split', database='fixture-db')
    assert formal_collection_scope.require_collection(now).job_keys == formal_collection_scope.JOBS
    assert not JobDefinition.objects.filter(job_key__in=new_keys, enabled=True).exists()
    assert not JobDefinition.objects.filter(job_key__in=new_keys, next_slot__isnull=False).exists()
    assert SystemSetting.objects.get(pk=key).value == manifest


def test_fund_portfolio_admission_is_idempotent_and_reversible(env, tmp_path, monkeypatch):
    from pam.api import formal_evidence
    from pam.jobs.management.commands import configure_formal_collection as command
    from pam.jobs.models import JobDefinition, SystemSetting
    from pam.market import formal_reference_schedule, fund_portfolio_policy

    active = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    manifest = {'active_from': active.isoformat(), 'jobs': sorted(formal_collection_scope.JOBS)}
    SystemSetting.objects.create(pk=formal_collection_scope.SETTING_KEY, value=manifest, version=1)
    binding = lambda: ('https://formal.example', 'fixture-db', tmp_path)
    monkeypatch.setattr(formal_reference_schedule, 'deployment_binding', binding)
    monkeypatch.setattr(formal_evidence, 'read_formal_evidence', lambda *_: manifest)
    monkeypatch.setattr(formal_collection_scope, 'admission_manifest', lambda *_: manifest)
    monkeypatch.setattr(command, 'deployment_binding', binding)
    monkeypatch.setattr(command, 'os', SimpleNamespace(name='posix'))
    monkeypatch.setattr(command, 'utc_now', lambda: active)
    monkeypatch.setattr(command, '_scheduler_inactive', lambda: None)

    assert fund_portfolio_policy.JOB not in formal_collection_scope.require_collection(active).job_keys
    for _ in range(2):
        call_command('configure_formal_collection', 'enable-fund-portfolio', database='fixture-db')
    admitted = formal_collection_scope.require_collection(active)
    assert fund_portfolio_policy.JOB in admitted.job_keys
    assert admitted.portfolio_binding == fund_portfolio_policy.expected_manifest(manifest)['market_admission_sha256']

    JobDefinition.objects.create(
        job_key=fund_portfolio_policy.JOB,
        handler_key=fund_portfolio_policy.JOB,
        start_at=active,
        interval_seconds=1800,
        next_slot=active + timedelta(minutes=30),
    )
    fund_portfolio_policy.wakeup()
    assert SystemSetting.objects.filter(pk=fund_portfolio_policy.WAKE).exists()

    call_command('configure_formal_collection', 'disable-fund-portfolio', database='fixture-db')
    call_command('configure_formal_collection', 'disable-fund-portfolio', database='fixture-db')
    disabled = formal_collection_scope.require_collection(active)
    assert fund_portfolio_policy.JOB not in disabled.job_keys
    assert disabled.portfolio_binding is None
    assert SystemSetting.objects.get(pk=fund_portfolio_policy.KEY).value == fund_portfolio_policy.disabled_manifest(manifest)
    assert SystemSetting.objects.get(pk=fund_portfolio_policy.WAKE).value is False
    assert not JobDefinition.objects.filter(job_key=fund_portfolio_policy.JOB, enabled=True).exists()
    assert not JobDefinition.objects.filter(job_key=fund_portfolio_policy.JOB, next_slot__isnull=False).exists()

    call_command('configure_formal_collection', 'enable-fund-portfolio', database='fixture-db')
    restored = formal_collection_scope.require_collection(active)
    assert fund_portfolio_policy.JOB in restored.job_keys
    assert restored.portfolio_binding == admitted.portfolio_binding
    reloaded = JobDefinition.objects.get(job_key=fund_portfolio_policy.JOB)
    assert reloaded.enabled is True
    assert reloaded.version_bindings[fund_portfolio_policy.KEY] == 3
    fund_portfolio_policy.wakeup()
    assert SystemSetting.objects.get(pk=fund_portfolio_policy.WAKE).value is True
