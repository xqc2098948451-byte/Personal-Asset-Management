from datetime import datetime, timedelta, timezone

import importlib.util
import pytest
from django.utils import timezone as django_timezone

from tests.history.helpers import (env, market_template, history_env, confirmations, cash,
    snapshot, CAPTURED)


def job(e, *, config=None, slot=CAPTURED):
    from pam.jobs.snapshot import register_snapshot_job, MonthlySnapshotJob
    from pam.jobs.scheduler import set_setting, begin_run
    from pam.jobs.lease import acquire
    set_setting('wu022-runtime', {'contract': 'WU022_V1'})
    definition = register_snapshot_job(start_at=CAPTURED, version_bindings={'wu022-runtime': 1},
        config=config or dict(owner_id=e['owner'].pk))
    assert not definition.enabled
    definition.enabled = True  # Synthetic fixture only; no timer/process starts.
    definition.config_version += 1
    definition.save()
    context = begin_run(definition.pk, slot, acquire('wu022-fixture', ttl_seconds=300))
    return definition, context, MonthlySnapshotJob(e['owners'], clock=lambda: CAPTURED)


def test_snapshot_job_module_exists():
    assert importlib.util.find_spec('pam.jobs.snapshot') is not None, 'WU022 monthly job is missing'


def test_job_default_disabled_and_registration_has_no_side_effects(history_env, monkeypatch):
    from pam.jobs.snapshot import register_snapshot_job
    from pam.jobs.scheduler import set_setting, SchedulerRuntime
    from pam.jobs.models import JobRun
    from apscheduler.schedulers.blocking import BlockingScheduler
    def forbidden(*a, **k):
        pytest.fail('Scheduler must remain stopped')
    monkeypatch.setattr(BlockingScheduler, 'start', forbidden)
    monkeypatch.setattr(SchedulerRuntime, 'run', forbidden)
    set_setting('wu022-runtime', {'contract': 'WU022_V1'})
    kwargs = dict(start_at=CAPTURED, version_bindings={'wu022-runtime': 1}, config=dict(owner_id=history_env['owner'].pk))
    definition = register_snapshot_job(**kwargs)
    assert definition.job_key == 'monthly-snapshot' and not definition.enabled
    assert register_snapshot_job(**kwargs).pk == definition.pk
    assert not JobRun.objects.exists()


def test_actual_snapshot_and_checkpoint_share_one_commit_and_retry(history_env):
    from pam.jobs.models import JobRun, JobBatch
    from pam.history.models import MonthlySnapshot
    from pam.history.snapshots import snapshot_checkpoint, validate_snapshot_integrity
    _, context, handler = job(history_env)
    result = handler(context)
    assert result.complete
    row = MonthlySnapshot.objects.get()
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.checkpoint == snapshot_checkpoint(row) == JobBatch.objects.get().checkpoint
    assert run.result['accepted'] == 1 and row.coverage_status == 'INCOMPLETE'
    assert validate_snapshot_integrity(row, owner_id=history_env['owner'].pk)
    again = handler(context)
    run.refresh_from_db()
    assert again.snapshot_status == 'EXISTING' and run.result['accepted'] == 1
    assert MonthlySnapshot.objects.count() == JobBatch.objects.count() == 1


def test_missed_slot_uses_persisted_period_not_execution_today(history_env):
    from pam.history.models import MonthlySnapshot
    _, context, handler = job(history_env)
    handler.clock = lambda: datetime(2026, 12, 8, tzinfo=timezone.utc)
    assert handler(context).complete
    row = MonthlySnapshot.objects.get()
    assert row.period == '2026-10' and row.captured_at.month == 12
    assert row.coverage_status == 'INCOMPLETE'


@pytest.mark.parametrize('stage', ['item', 'batch', 'checkpoint', 'version', 'fence'])
def test_every_publication_failure_rolls_back_all_rows(history_env, monkeypatch, stage):
    from pam.history.models import MonthlySnapshot, MonthlySnapshotItem
    from pam.jobs.models import JobBatch, JobRun, JobDefinition, SchedulerLease
    from pam.jobs.lease import FenceLost
    from pam.jobs.scheduler import VersionChanged
    _, context, handler = job(history_env)
    def fail(*a, **k):
        raise RuntimeError('INJECTED_WU022_PUBLICATION_FAILURE')
    if stage in ('item', 'batch'):
        model = MonthlySnapshotItem if stage == 'item' else JobBatch
        monkeypatch.setattr(model.objects, 'create', fail)
    elif stage == 'checkpoint':
        original = JobRun.save
        def save(self, *a, **k):
            if 'checkpoint' in k.get('update_fields', ()):
                fail()
            return original(self, *a, **k)
        monkeypatch.setattr(JobRun, 'save', save)
    else:
        original = MonthlySnapshotItem.save
        def save(self, *a, **k):
            result = original(self, *a, **k)
            if stage == 'version':
                JobDefinition.objects.update(config_version=3)
            else:
                SchedulerLease.objects.update(expires_at=django_timezone.now()-timedelta(seconds=1))
            return result
        monkeypatch.setattr(MonthlySnapshotItem, 'save', save)
    with pytest.raises((RuntimeError, FenceLost, VersionChanged)):
        handler(context)
    assert not MonthlySnapshot.objects.exists() and not MonthlySnapshotItem.objects.exists() and not JobBatch.objects.exists()
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.checkpoint == run.result == {} and run.status == 'RUNNING'


def test_changed_inputs_after_initial_return_amendment_without_recounting(history_env):
    from pam.jobs.models import JobRun
    from pam.history.models import MonthlySnapshot
    _, context, handler = job(history_env)
    handler(context)
    row = MonthlySnapshot.objects.get()
    before = (row.payload_hash, row.manifest_hash)
    confirmations(history_env)
    result = handler(context)
    row.refresh_from_db()
    assert result.snapshot_status == 'AMENDMENT_REQUIRED'
    assert before == (row.payload_hash, row.manifest_hash)
    assert JobRun.objects.get(pk=context.ref.run_id).result['accepted'] == 1


def test_explicit_target_period_overrides_execution_and_slot_month(history_env):
    from pam.history.models import MonthlySnapshot
    _, context, handler = job(history_env, config=dict(owner_id=history_env['owner'].pk, target_period='2026-09'))
    result = handler(context)
    assert result.complete and MonthlySnapshot.objects.get().period == '2026-09'


def test_manual_winner_between_job_prepare_and_commit_uses_actual_existing_checkpoint(history_env, monkeypatch):
    from pam.history import snapshots
    from pam.history.models import MonthlySnapshot
    from pam.jobs.models import JobRun
    _, context, handler = job(history_env)
    prepare = snapshots._prepare
    won = []
    def racing_prepare(*a, **k):
        candidate = prepare(*a, **k)
        if not won:
            won.append(True)
            won.append(snapshot(history_env).snapshot)
        return candidate
    monkeypatch.setattr(snapshots, '_prepare', racing_prepare)
    result = handler(context)
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert result.snapshot_id == won[1].pk
    assert run.checkpoint['snapshot_id'] == str(won[1].pk)
    assert run.result['accepted'] == 0 and run.result['skipped'] == 1
    assert MonthlySnapshot.objects.count() == 1
