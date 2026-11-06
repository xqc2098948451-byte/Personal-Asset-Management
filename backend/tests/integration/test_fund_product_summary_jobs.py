"""The forward daily job must be recognized without rewriting old trial jobs."""
from datetime import timedelta
import pytest

from tests.integration.test_trial_dispatcher import trial, publication_env, env, market_template
from tests.integration.test_trial_all_sources import profile_from_trial, ALL_JOBS


def enable_scope(profile,monkeypatch):
    from pam.market import fund_product_summary_scope as scope
    monkeypatch.setattr(scope,'_sealed',None)
    profile.profile_sha256=scope.BASE_PROFILE
    profile.rc_manifest_sha256=scope.BASE_RC
    scope.install_scope(scope.expected_manifest())
    return scope


def test_forward_job_is_daily_and_preserves_existing_hourly_jobs(trial,monkeypatch):
    from pam.jobs import trial_runtime as runtime
    _,profile=profile_from_trial(trial)
    scope=enable_scope(profile,monkeypatch)
    expected=runtime._expected(profile)
    assert set(expected) == ALL_JOBS | {scope.JOB_KEY}
    daily=expected[scope.JOB_KEY]
    assert daily['interval_seconds'] == 86400 and daily['max_attempts'] == 1
    assert daily['version_bindings'] == {scope.SETTING_KEY:1}
    assert all(expected[key]['interval_seconds'] == 3600 for key in ALL_JOBS-{'valuation-risk-refresh'})


def test_daily_handler_uses_fenced_collector_and_surfaces_failure(trial,monkeypatch):
    from types import SimpleNamespace
    from pam.jobs import fund_product_summary as jobs
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.market import fund_product_summary_runtime as runtime
    _,profile=profile_from_trial(trial)
    scope=enable_scope(profile,monkeypatch)
    calls=[]
    # The actual collection is exercised by collection tests; this boundary
    # verifies a failed source never becomes a successful scheduler outcome.
    monkeypatch.setattr(jobs,'check_job_scope',lambda p,c,op:calls.append(op))
    monkeypatch.setattr(jobs,'_fenced_context',lambda c:None)
    monkeypatch.setattr(scope,'require_live_setting',lambda:None)
    monkeypatch.setattr(runtime,'run_product_summaries',lambda **kwargs:{'attempted':1,'succeeded':0,'failed':1})
    context=SimpleNamespace(config={'codes':list(scope.expected_manifest()['codes'])})
    with pytest.raises(MarketJobFailure,match='SOURCE_FAILED'):
        jobs.product_summary_handler(profile,object(),object())(context)
    assert 'callback' in calls and 'publication' in calls


def test_forward_daily_job_preserves_sealed_activation_in_both_validators(trial,monkeypatch):
    from django.core.management import call_command
    from pam.jobs import trial_runtime as runtime
    from pam.jobs.models import JobDefinition,SystemSetting
    from pam.config import trial_sources
    from pam.config.trial_v2 import hash_json
    from tests.collector.test_retention_foundation import NOW
    e,profile,_=trial
    runtime.configure_trial_jobs(profile,start_at=NOW,activate=True)
    _,profile=profile_from_trial(trial)
    from pam.market import fund_product_summary_scope as scope
    profile.profile_sha256=scope.BASE_PROFILE;profile.rc_manifest_sha256=scope.BASE_RC;profile.contract_sha256='2'*64
    profile.carry={'setting_value_sha256':hash_json(SystemSetting.objects.get(pk='trial-runtime').value)}
    profile.admission.update(records_root=str(e['db'].parent/'activation'),source_activation={'sha256':'4'*64})
    monkeypatch.setattr(runtime,'_validate_amendment',lambda p:None)
    monkeypatch.setattr(runtime,'_validate_predecessor_database',lambda p:None)
    monkeypatch.setattr(trial_sources,'source_amendment',lambda p:None)
    runtime.register_confirmed_source_jobs(profile,registered_at=NOW+timedelta(days=1))
    runtime.activate_confirmed_source_jobs(profile,activated_at=NOW+timedelta(days=1,minutes=17),preimage=runtime.snapshot_trial_definitions())
    original=SystemSetting.objects.get(pk='source-activation').value
    scope=enable_scope(profile,monkeypatch)
    call_command('prepare_fund_product_summaries',start_at='2026-11-06T02:00:00+00:00',verbosity=0)
    runtime.validate_trial_definitions(profile)
    trial_sources.validate_source_database(profile)
    assert SystemSetting.objects.get(pk='source-activation').value == original
    daily=JobDefinition.objects.get(job_key=scope.JOB_KEY)
    daily.interval_seconds=3600;daily.config_version+=1;daily.save(update_fields=['interval_seconds','config_version'])
    with pytest.raises(ValueError):trial_sources.validate_source_database(profile)
