from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest


ROUND = datetime(2026, 11, 26, 10, tzinfo=timezone.utc)


def write_plan(root, slot):
    root.chmod(0o700)
    file = root / 'formal-market-single-round.json'
    file.write_text(json.dumps({'kind': 'PAMFormalMarketSingleRoundV1', 'slot': slot}), encoding='utf-8')
    file.chmod(0o600)


def test_only_one_beijing_slot_is_admitted_then_next_day_resumes(tmp_path):
    from pam.market.formal_collection_window import slot_allowed

    assert slot_allowed(tmp_path, ROUND - timedelta(minutes=30))
    write_plan(tmp_path, ROUND.isoformat())
    assert not slot_allowed(tmp_path, ROUND - timedelta(minutes=30))
    assert slot_allowed(tmp_path, ROUND)
    assert not slot_allowed(tmp_path, ROUND + timedelta(minutes=15))
    assert not slot_allowed(tmp_path, ROUND + timedelta(hours=5, minutes=45))
    assert slot_allowed(tmp_path, ROUND + timedelta(hours=6))  # Beijing midnight
    assert slot_allowed(tmp_path, ROUND + timedelta(days=1))


def test_wrong_boundary_fails_closed(tmp_path):
    from pam.market.formal_collection_window import slot_allowed

    write_plan(tmp_path, (ROUND + timedelta(minutes=15)).isoformat())
    with pytest.raises(ValueError, match='FORMAL_SINGLE_ROUND_INVALID'):
        slot_allowed(tmp_path, ROUND)


def write_supplement(root, lanes):
    file = root / 'formal-market-supplement.json'
    file.write_text(json.dumps({'kind': 'PAMFormalMarketSupplementV1', 'date': '2026-11-26', 'lanes': lanes}),
                    encoding='utf-8')
    file.chmod(0o600)


def test_formal_supplement_admits_only_the_named_lane_and_real_slot(tmp_path):
    from pam.market.formal_collection_window import slot_allowed

    write_plan(tmp_path, ROUND.isoformat())
    calendar_slot = ROUND + timedelta(minutes=15)
    write_supplement(tmp_path, {'calendar': [calendar_slot.isoformat()]})
    assert slot_allowed(tmp_path, calendar_slot, 'calendar')
    assert not slot_allowed(tmp_path, calendar_slot, 'fund-nav')
    assert not slot_allowed(tmp_path, calendar_slot)
    assert not slot_allowed(tmp_path, calendar_slot + timedelta(hours=1), 'calendar')
    assert slot_allowed(tmp_path, ROUND + timedelta(days=1), 'calendar')


def test_supplement_slots_are_formal_only_and_retain_the_regular_schedule(tmp_path, monkeypatch, settings):
    from pam.jobs import formal_collection_scope
    from pam.jobs.collection_schedule import slots

    settings.PAM_FORMAL_OPERATIONS_ROOT = str(tmp_path)
    write_plan(tmp_path, ROUND.isoformat())
    return_slot = ROUND + timedelta(hours=2)
    write_supplement(tmp_path, {'fund-returns': [return_slot.isoformat()]})
    assert return_slot not in slots('fund-returns', ROUND.date())
    monkeypatch.setattr(formal_collection_scope, 'formal_policy_active', lambda: True)
    assert return_slot in slots('fund-returns', ROUND.date())
    assert return_slot not in slots('gold-returns', ROUND.date())
    assert len(slots('calendar', ROUND.date())) == 24
    write_plan(tmp_path, (ROUND + timedelta(days=1)).isoformat())
    assert return_slot not in slots('fund-returns', ROUND.date())
    (tmp_path / 'formal-market-single-round.json').unlink()
    assert return_slot not in slots('fund-returns', ROUND.date())


def test_supplement_refuses_non_targeted_jobs(tmp_path):
    from pam.market.formal_collection_window import slot_allowed

    write_plan(tmp_path, ROUND.isoformat())
    extra = ROUND + timedelta(hours=1)
    write_supplement(tmp_path, {'bond-quotes': [extra.isoformat()]})
    with pytest.raises(ValueError, match='FORMAL_SUPPLEMENT_INVALID'):
        slot_allowed(tmp_path, extra, 'fund-returns')


@pytest.mark.django_db
def test_formal_start_persists_an_earlier_unspent_supplement(tmp_path, monkeypatch):
    from pam.jobs import formal_collection_runtime
    from pam.jobs.models import JobDefinition, JobRun

    write_plan(tmp_path, ROUND.isoformat())
    report = ROUND + timedelta(hours=2)
    write_supplement(tmp_path, {'fund-returns': [report.isoformat()]})
    ordinary = report + timedelta(days=3)
    job = JobDefinition.objects.create(job_key='fund-return-refresh', handler_key='fund-return-refresh',
                                       start_at=ROUND, next_slot=ordinary, interval_seconds=3600)
    profile = SimpleNamespace(operations_root=tmp_path, active_from=ROUND)
    runtime = formal_collection_runtime.FormalMarketRuntime.__new__(formal_collection_runtime.FormalMarketRuntime)
    runtime.profile, runtime.token = profile, None
    runtime.due = {job.job_key: ordinary}
    monkeypatch.setattr(formal_collection_runtime, 'assert_fence', lambda token: None)
    monkeypatch.setattr(formal_collection_runtime, 'run_short_write', lambda action, **_: action())

    runtime._arm_supplement(job, ROUND)
    job.refresh_from_db()
    assert runtime.due[job.job_key] == job.next_slot == report
    assert not JobRun.objects.filter(definition=job).exists()


def test_formal_reference_pause_happens_before_any_claim(tmp_path, monkeypatch, settings):
    from pam.market import formal_reference_schedule, intraday_reference_runtime

    settings.PAM_FORMAL_OPERATIONS_ROOT = str(tmp_path)
    write_plan(tmp_path, ROUND.isoformat())
    monkeypatch.setattr(formal_reference_schedule, 'require_schedule', lambda at: ROUND)
    denied = ROUND + timedelta(minutes=30, seconds=5)
    outcome = intraday_reference_runtime.run_intraday_references(
        at=denied, guard=lambda: pytest.fail('Paused reference reached the request guard.'), formal=True)
    assert outcome == {'status': 'SKIPPED', 'requests': 0, 'items': [], 'reason': 'FORMAL_SINGLE_ROUND_PAUSED'}


@pytest.mark.django_db
def test_paused_market_slot_advances_without_starting_a_worker(tmp_path, monkeypatch):
    from pam.jobs import collection_worker
    from pam.jobs.formal_collection_runtime import FormalMarketRuntime
    from pam.jobs.models import JobDefinition, JobRun

    write_plan(tmp_path, ROUND.isoformat())
    slot = ROUND - timedelta(minutes=45)
    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                       start_at=slot, next_slot=slot, interval_seconds=3600)
    runtime = FormalMarketRuntime.__new__(FormalMarketRuntime)
    runtime.profile = SimpleNamespace(operations_root=tmp_path, data_root=None)
    runtime.token = None
    runtime.due = {job.job_key: slot}
    runtime.running = runtime.running_slots = runtime._finished_workers = runtime._diagnostic_waits = {}
    runtime.supervisor = SimpleNamespace(active={})
    monkeypatch.setattr(runtime, 'guard', lambda: None)
    monkeypatch.setattr(runtime, '_refresh_calendar_due', lambda now: None)
    monkeypatch.setattr(collection_worker, 'assert_fence', lambda token: None)
    monkeypatch.setattr(collection_worker, 'run_short_write', lambda action, **_: action())
    monkeypatch.setattr(collection_worker, 'begin_run', lambda *args, **kwargs: pytest.fail('Paused slot was claimed.'))

    assert runtime.dispatch_due(slot + timedelta(seconds=2)) == ()
    job.refresh_from_db()
    assert job.next_slot == slot + timedelta(hours=1)
    run = JobRun.objects.get(definition=job, scheduled_slot=slot)
    assert (run.status, run.error_category, run.attempt) == ('SKIPPED', 'FORMAL_SINGLE_ROUND_PAUSED', 0)
