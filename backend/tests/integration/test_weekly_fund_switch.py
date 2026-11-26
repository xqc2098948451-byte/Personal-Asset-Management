from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest


def test_reviewed_switch_is_forward_idempotent_and_stop_preserves_receipts(strategy_disk,tmp_path,monkeypatch):
    from pam.jobs import collection_scope as scope, weekly_fund_policy as weekly
    from pam.jobs.models import JobDefinition, JobRun, SchedulerLease
    from pam.jobs.trial_runtime import snapshot_trial_definitions
    from pam.jobs.weekly_fund_switch import plan,execute
    at=datetime(2026,11,23,11,3,tzinfo=timezone.utc)
    for attr in ('_value','_binding','_stop'):
        monkeypatch.setattr(weekly,attr,None)
    monkeypatch.setattr(weekly, 'WEEKEND_EFFECTIVE_FROM', weekly.TRIAL_END)
    monkeypatch.setattr(weekly, 'STAGGERED_EFFECTIVE_FROM', weekly.TRIAL_END)
    for key in sorted(weekly.BOUND | {'valuation-risk-refresh'}):
        JobDefinition.objects.create(job_key=key,handler_key=key,start_at=at-timedelta(days=10),
            interval_seconds=3600,next_slot=at-timedelta(minutes=3))
    before=snapshot_trial_definitions(static=True)
    manifest=weekly.expected_manifest('2026-11-22T16:00:00+00:00')
    def candidate(stop=False):
        spec=plan(before,manifest,stop=stop)
        return spec,sha256(scope.encoded(spec)).hexdigest()
    initial,digest=candidate()
    def apply(spec,review):return execute(tmp_path,spec,reviewed_sha256=review,now=lambda:at)
    with pytest.raises(ValueError,match='DIGEST'):apply(initial,'0'*64)
    SchedulerLease.objects.create(expires_at=at+timedelta(seconds=1))
    with pytest.raises(ValueError,match='ACTIVE'):apply(initial,digest)
    at += timedelta(seconds=2)
    assert set(apply(initial,digest)) == weekly.BOUND | weekly.EXTRA.keys()
    assert apply(initial,digest) == []
    fee=JobDefinition.objects.get(job_key='valuation-risk-refresh')
    assert fee.next_slot < at and fee.config_version==1
    definition=JobDefinition.objects.get(job_key='fund-universe-refresh')
    assert definition.next_slot is None  # The next weekly slot would exceed the trial end.
    assert not JobDefinition.objects.exclude(pk=fee.pk).filter(next_slot__lte=at).exists()
    extra=JobDefinition.objects.get(job_key='dividend-metadata-refresh')
    history=JobRun.objects.create(definition=extra, scheduled_slot=at, config_version=1,status='FAILED')
    stopped,stop_hash=candidate(True)
    assert set(apply(stopped,stop_hash))==weekly.BOUND|weekly.EXTRA.keys()
    assert apply(stopped,stop_hash)==[]
    history.refresh_from_db()
    assert history.status=='FAILED' and JobDefinition.objects.filter(enabled=True).count()==1
    assert not JobDefinition.objects.filter(enabled=False,next_slot__isnull=False).exists()
    weekly.require_setting()


def test_cutover_keeps_exact_future_first_slot(strategy_disk,tmp_path,monkeypatch):
    from pam.jobs import collection_scope as scope, weekly_fund_policy as weekly
    from pam.jobs.models import JobDefinition
    from pam.jobs.trial_runtime import snapshot_trial_definitions
    from pam.jobs.weekly_fund_switch import plan,execute
    from pam.jobs import collection_schedule as schedule
    from types import SimpleNamespace
    at=datetime(2026,11,23,10,59,tzinfo=timezone.utc)
    activation=at+timedelta(minutes=1)
    for attr in ('_value','_binding','_stop'):
        monkeypatch.setattr(weekly,attr,None)
    monkeypatch.setattr(schedule,'evaluate_calendar',lambda *_:SimpleNamespace(status='OPEN'))
    for key in sorted(weekly.BOUND):
        JobDefinition.objects.create(job_key=key,handler_key=key,start_at=at-timedelta(days=2),interval_seconds=3600)
    candidate=plan(snapshot_trial_definitions(static=True),weekly.expected_manifest(activation.isoformat()),stop=False)
    digest=sha256(scope.encoded(candidate)).hexdigest()
    execute(tmp_path,candidate,reviewed_sha256=digest,now=lambda:at)
    assert JobDefinition.objects.get(job_key='fund-universe-refresh').next_slot == activation


def test_restarts_finish_orphan_activation_and_stop_without_double_spending(strategy_disk,tmp_path,monkeypatch):
    from pam.jobs import collection_scope as scope, weekly_fund_policy as weekly,weekly_fund_switch as switch
    from pam.jobs.models import JobDefinition,JobRun,SystemSetting
    from pam.jobs.trial_runtime import snapshot_trial_definitions
    at=datetime(2026,11,23,11,3,tzinfo=timezone.utc)
    def cold_start():
        for attr in ('_value','_binding','_stop'):
            monkeypatch.setattr(weekly,attr,None)
        weekly.load_from_config(tmp_path)
    cold_start()
    for key in sorted(weekly.BOUND):
        JobDefinition.objects.create(job_key=key,handler_key=key,start_at=at-timedelta(days=3),interval_seconds=3600)
    original=snapshot_trial_definitions(static=True)
    manifest=weekly.expected_manifest('2026-11-22T16:00:00+00:00')
    original_write=switch.run_short_write
    def break_transaction(install):
        def failure_after_install():
            install()
            raise RuntimeError('synthetic mid-transaction interruption')
        return original_write(failure_after_install)
    for stop in (False,True):
        candidate=switch.plan(original,manifest,stop=stop)
        digest=sha256(scope.encoded(candidate)).hexdigest()
        def apply():return switch.execute(tmp_path,candidate,reviewed_sha256=digest,now=lambda:at)
        monkeypatch.setattr(switch,'run_short_write',break_transaction)
        with pytest.raises(RuntimeError,match='interruption'):
            apply()
        assert (tmp_path/(candidate['key']+'.json')).is_file()
        assert snapshot_trial_definitions(static=True)==candidate['before']
        assert not SystemSetting.objects.filter(pk=candidate['key']).exists()
        cold_start()
        with pytest.raises(ValueError,match='SETTING_MISMATCH'):
            weekly.require_setting()
        monkeypatch.setattr(switch,'run_short_write',original_write)
        assert set(apply())==weekly.BOUND|weekly.EXTRA.keys()
        saved=dict(JobDefinition.objects.values_list('job_key','next_slot'))
        cold_start()
        weekly.require_setting()
        assert apply()==[] and dict(JobDefinition.objects.values_list('job_key','next_slot'))==saved
        assert not JobRun.objects.exists()
