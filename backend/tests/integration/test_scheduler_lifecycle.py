"""WU-019: real SQLite/process boundaries; dummy publications are fixtures only."""

from datetime import timedelta
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import pytest
from django.db import connection, connections
from django.utils import timezone


@pytest.fixture
def disk(strategy_disk):
    return strategy_disk


def test_scheduler_foundation_exists():
    assert importlib.util.find_spec("pam.jobs") is not None, "WU-019 scheduler foundation is absent"


def definition(**kwargs):
    from pam.jobs.models import JobDefinition
    return JobDefinition.objects.create(job_key="fixture", handler_key="fixture", start_at=kwargs.pop("start_at", timezone.now()),
        interval_seconds=60, **kwargs)


def start(job, token, slot=None, **kwargs):
    from pam.jobs.scheduler import begin_run
    return begin_run(job.pk, slot or job.start_at, token, **kwargs)


def expire():
    from pam.jobs.models import SchedulerLease
    SchedulerLease.objects.update(expires_at=timezone.now() - timedelta(seconds=1))


def test_sqlite_cas_second_owner_refused_and_generation_never_reused(disk):
    from pam.jobs.lease import acquire, release, heartbeat, LeaseUnavailable, FenceLost
    from pam.jobs.models import SchedulerHeartbeat
    first = acquire("first")
    with pytest.raises(LeaseUnavailable):
        acquire("second")
    heartbeat(first)
    assert SchedulerHeartbeat.objects.get().owner == "first"
    expire()
    second = acquire("second")
    assert second.generation == first.generation + 1
    with pytest.raises(FenceLost):
        heartbeat(first)
    release(first)
    with pytest.raises(LeaseUnavailable):
        acquire("third")
    release(second)
    third = acquire("third")
    assert third.generation == second.generation + 1


def test_duplicate_slot_is_one_logical_run_with_distinct_retry_attempts(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobRun, JobAttempt
    from pam.jobs.scheduler import finish_run, RunUnavailable
    job, token = definition(), acquire("first")
    context = start(job, token)
    with pytest.raises(RunUnavailable):
        start(job, token)
    finish_run(context, succeeded=False, error_category="SOURCE_ERROR")
    retry = start(job, token)
    assert retry.ref.run_id == context.ref.run_id
    assert retry.ref.attempt == 2
    finish_run(retry, succeeded=True)
    with pytest.raises(RunUnavailable):
        start(job, token)
    assert JobRun.objects.count() == 1
    assert list(JobAttempt.objects.order_by("number").values_list("status", flat=True)) == ["FAILED", "SUCCEEDED"]


def test_expired_or_replaced_fence_cannot_publish_or_finish(disk):
    from pam.jobs.lease import acquire, FenceLost
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run
    from pam.jobs.models import JobBatch, JobRun, SystemSetting
    token = acquire("first")
    context = start(definition(), token)
    expire()
    for action in (lambda: commit_batch(context, "batch", {"offset": 1},
                    lambda: (SystemSetting.objects.create(key="fixture.side-effect", value={}), BatchResult(accepted=1))[1]),
                   lambda: finish_run(context, succeeded=True)):
        with pytest.raises(FenceLost):
            action()
    assert not SystemSetting.objects.exists() and not JobBatch.objects.exists()
    assert JobRun.objects.get().status == "RUNNING"
    acquire("second")
    with pytest.raises(FenceLost):
        commit_batch(context, "batch", {}, lambda: BatchResult())


def test_checkpoint_committed_once_and_failed_batch_rolls_back_exact_counts(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobBatch, JobRun, SystemSetting
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run
    context = start(definition(), acquire("first"))
    def publish():
        count = int(SystemSetting.objects.get_or_create(key="fixture.result", defaults={"value": {}})[1])
        return BatchResult(candidates=4, accepted=count, rejected=1, protected=2)
    first = commit_batch(context, "page-1", {"offset": 4}, publish)
    duplicate = commit_batch(context, "page-1", {"offset": 4}, lambda: pytest.fail("replayed committed batch"))
    assert duplicate == first
    def failing():
        SystemSetting.objects.create(key="fixture.rollback", value={})
        raise OSError("synthetic IO failure; secret/amount must not be persisted")
    with pytest.raises(OSError):
        commit_batch(context, "page-2", {"offset": 8}, failing)
    run = JobRun.objects.get()
    assert run.checkpoint == {"offset": 4}
    assert run.result == {"candidates": 4, "accepted": 1, "rejected": 1, "deleted_observations": 0,
        "pruned_bodies": 0, "pruned_bytes": 0, "protected": 2, "skipped": 0}
    assert JobBatch.objects.count() == 1
    assert not SystemSetting.objects.filter(key="fixture.rollback").exists()
    finish_run(context, succeeded=False, error_category="IO_ERROR")
    assert JobRun.objects.get().status == "FAILED"


def test_restart_marks_running_interrupted_and_resumes_same_checkpoint(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.scheduler import commit_batch, BatchResult, recover_interrupted, finish_run
    from pam.jobs.models import JobRun, JobAttempt
    job, first = definition(), acquire("first")
    old = start(job, first)
    commit_batch(old, "one", {"cursor": "a"}, lambda: BatchResult(accepted=3))
    connections.close_all()  # emulate the old process losing its DB connection, without a graceful finish
    expire()
    second = acquire("second")
    assert recover_interrupted(second) == 1
    run = JobRun.objects.get()
    assert run.status == "FAILED" and run.error_category == "INTERRUPTED"
    resumed = start(job, second)
    assert resumed.checkpoint == {"cursor": "a"} and resumed.ref.attempt == 2
    commit_batch(resumed, "one", {"cursor": "a"}, lambda: pytest.fail("replayed committed work"))
    commit_batch(resumed, "two", {"cursor": "b"}, lambda: BatchResult(accepted=2))
    finish_run(resumed, succeeded=True)
    assert JobRun.objects.get().result["accepted"] == 5
    assert list(JobAttempt.objects.values_list("error_category", flat=True)) == ["INTERRUPTED", ""]


@pytest.mark.parametrize("kind", ["policy", "protection", "config", "missing"])
def test_checkpoint_and_resume_fail_closed_on_changed_or_unknown_versions(disk, kind):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition, SystemSetting
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run, VersionChanged, set_setting
    from pam.jobs.scheduler import recover_interrupted
    set_setting("retention.policy", {"fixture": True})
    set_setting("market.protection", {"fixture": True})
    job, token = definition(), acquire("first")
    versions = {"retention.policy": 1, "market.protection": 1}
    if kind == "missing":
        with pytest.raises(VersionChanged):
            start(job, token, versions={"unknown": 1})
        return
    context = start(job, token, versions=versions)
    commit_batch(context, "one", {}, lambda: BatchResult(accepted=1))
    if kind == "config":
        JobDefinition.objects.filter(pk=job.pk).update(config_version=2)
    else:
        set_setting("retention.policy" if kind == "policy" else "market.protection", {"changed": True}, expected_version=1)
    with pytest.raises(VersionChanged):
        commit_batch(context, "two", {}, lambda: pytest.fail("published stale version"))
    with pytest.raises(VersionChanged):
        finish_run(context, succeeded=True)
    expire()
    second = acquire("second")
    recover_interrupted(second)
    with pytest.raises(VersionChanged):
        start(job, second, versions=versions)


def test_checkpoint_budgets_retry_limit_and_invalid_result_are_enforced(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run, RunUnavailable
    job, token = definition(max_attempts=2), acquire("first")
    context = start(job, token)
    with pytest.raises(ValueError):
        commit_batch(context, "large", {"payload": "x" * 5000}, lambda: BatchResult())
    with pytest.raises(ValueError):
        commit_batch(context, "negative", {}, lambda: BatchResult(accepted=-1))
    finish_run(context, succeeded=False, error_category="SOURCE_ERROR")
    finish_run(start(job, token), succeeded=False, error_category="SOURCE_ERROR")
    with pytest.raises(RunUnavailable):
        start(job, token)


@pytest.mark.parametrize("policy,grace,expected", [("LATEST", 120, "QUEUED"), ("LATEST", 1, "SKIPPED"), ("SKIP", 120, "SKIPPED")])
def test_missed_slots_are_bounded_and_persistent_not_an_unbounded_backlog(disk, policy, grace, expected):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import reconcile_slots
    now = timezone.now()
    job = definition(missed_policy=policy, misfire_grace_seconds=grace)
    job.start_at = now - timedelta(days=90, seconds=30)
    job.next_slot = job.start_at
    job.config_version += 1
    job.save()
    assert reconcile_slots(acquire("first"), now=now) == 1
    run = JobRun.objects.get()
    assert run.status == expected
    assert run.scheduled_slot == now - timedelta(seconds=30)
    assert run.coalesced_slots == 90 * 24 * 60
    job.refresh_from_db()
    assert job.next_slot == now + timedelta(seconds=30)


def test_health_uses_lease_heartbeat_db_and_explicit_maintenance_only(disk):
    from pam.jobs.lease import acquire, heartbeat
    from pam.jobs.health import read_health, record_maintenance
    from pam.jobs.models import MaintenanceRecord
    assert read_health().scheduler == "UNKNOWN"
    token = acquire("first")
    heartbeat(token)
    assert read_health().scheduler == "HEALTHY"
    assert read_health().last_maintenance is None and MaintenanceRecord.objects.count() == 0
    record_maintenance(release_ref="fixture-release", event="MANUAL_MAINTENANCE", occurred_at=timezone.now())
    assert read_health().last_maintenance["release_ref"] == "fixture-release"
    expire()
    assert read_health().scheduler == "DEGRADED"


def test_real_sqlite_locked_and_full_are_unhealthy_and_never_success(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.health import read_health, StorageHealth
    from pam.jobs.scheduler import commit_batch, BatchResult
    from pam.jobs.models import JobRun
    from pam.core.errors import PersistenceBusy
    context = start(definition(), acquire("first"))
    connection.cursor().execute("PRAGMA busy_timeout=20")
    other = sqlite3.connect(disk, timeout=0.02)
    other.execute("BEGIN IMMEDIATE")
    state = StorageHealth()
    try:
        with pytest.raises(PersistenceBusy):
            state.write(lambda: commit_batch(context, "locked", {}, lambda: BatchResult()))
        assert read_health(storage=state).database == "DB_LOCKED"
    finally:
        other.rollback()
        other.close()
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA page_count")
        pages = cursor.fetchone()[0]
        cursor.execute(f"PRAGMA max_page_count={pages}")
    from django.db import OperationalError
    from pam.jobs.models import SystemSetting
    with pytest.raises(OperationalError):
        state.write(lambda: commit_batch(context, "full", {},
            lambda: (SystemSetting.objects.create(key="fixture.large", value={"x": "x" * 1000000}), BatchResult(accepted=1))[1]))
    assert read_health(storage=state).database == "DISK_FULL"
    assert JobRun.objects.get().status == "RUNNING" and JobRun.objects.get().result == {}


def test_structured_logs_allowlisted_and_do_not_emit_exception_values(disk):
    import io
    from pam.jobs.health import configure_logging, log_event
    stream = io.StringIO()
    logger = configure_logging(stream=stream)
    log_event(logger, "job_failed", run_id=7, job_key="fixture", error_category="IO_ERROR",
        balance="123456", password="very-secret", session="secret-session", exception=RuntimeError("raw-header"))
    record = json.loads(stream.getvalue())
    assert record["event"] == "job_failed" and record["run_id"] == 7
    for secret in ("123456", "very-secret", "secret-session", "raw-header", "balance"):
        assert secret not in stream.getvalue()


def test_two_real_processes_cannot_take_same_lock_or_db_lease(disk, tmp_path):
    from pam.jobs.lease import ProcessLock, acquire
    lock = ProcessLock.for_database(disk)
    script = """
import django,sys
django.setup()
from pam.jobs.lease import ProcessLock, acquire, LeaseUnavailable
try:
    with ProcessLock.for_database(sys.argv[1]):
        acquire('child')
except LeaseUnavailable:
    print('REFUSED')
    sys.exit(3)
sys.exit(0)
"""
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "pam.config.settings", "PAM_DB_PATH": str(disk), "PAM_ENVIRONMENT": "test"}
    with lock:
        acquire("parent")
        result = subprocess.run([sys.executable, "-c", script, str(disk)], env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 3 and result.stdout.strip() == "REFUSED", result.stderr
    # Different lock path cannot bypass the canonical DB fence.
    result = subprocess.run([sys.executable, "-c", script, str(disk)], env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 3 and result.stdout.strip() == "REFUSED", result.stderr


def test_apscheduler_only_triggers_serial_bounded_jobs_and_web_stays_alive(disk):
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.jobstores.memory import MemoryJobStore
    from pam.jobs.scheduler import SchedulerRuntime
    job = definition()
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: None})
    runtime.prepare()
    try:
        assert isinstance(runtime.scheduler, BlockingScheduler)
        assert isinstance(runtime.scheduler._jobstores["default"], MemoryJobStore)
        scheduled = runtime.scheduler.get_job(job.job_key)
        assert scheduled.max_instances == 1 and scheduled.coalesce is True and scheduled.misfire_grace_time == job.misfire_grace_seconds
        assert runtime.scheduler._executors["default"]._pool._max_workers == 1
        from django.test import Client
        assert Client().get("/alive/").json() == {"status": "alive"}
    finally:
        runtime.close()


def test_caller_cannot_drop_definition_required_policy_protection_bindings(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.scheduler import set_setting, VersionChanged
    set_setting("retention.policy", {})
    set_setting("market.protection", {})
    job = definition(version_bindings={"retention.policy": 1, "market.protection": 1})
    token = acquire("first")
    with pytest.raises(VersionChanged):
        start(job, token, versions={})
    with pytest.raises(VersionChanged):
        start(job, token, versions={"retention.policy": 1})


def test_runtime_resumes_interrupted_checkpoint_before_a_new_queued_slot(disk):
    from pam.jobs.lease import acquire, release
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import commit_batch, BatchResult, SchedulerRuntime, JobOutcome
    token, job = acquire("first"), definition(start_at=timezone.now() - timedelta(seconds=60))
    old = start(job, token)
    commit_batch(old, "one", {"cursor": 1}, lambda: BatchResult(accepted=1))
    release(token)
    newer = JobRun.objects.create(definition=job, scheduled_slot=job.start_at + timedelta(seconds=60),
        config_version=1, status="QUEUED")
    seen = []
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), JobOutcome(complete=True))[1]})
    runtime.prepare()
    try:
        runtime._execute_pending(job.id)
        assert seen == [old.ref.run_id]
        newer.refresh_from_db()
        assert newer.status == "QUEUED"
        assert JobRun.objects.get(pk=old.ref.run_id).status == "SUCCEEDED"
    finally:
        runtime.close()


def test_execution_history_and_fencing_generation_cannot_be_deleted_or_rewritten(disk):
    from django.db import IntegrityError
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobAttempt, JobBatch, JobRun, SchedulerLease, MaintenanceRecord, SystemSetting
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run, set_setting
    from pam.jobs.health import record_maintenance
    token = acquire("first")
    job = definition()
    context = start(job, token)
    commit_batch(context, "one", {}, lambda: BatchResult(accepted=1))
    finish_run(context, succeeded=True)
    record_maintenance(release_ref="fixture", event="MANUAL_MAINTENANCE", occurred_at=timezone.now())
    set_setting("retention.policy", {"days": 1})
    operations = [lambda: JobRun.objects.update(status="FAILED"), lambda: JobRun.objects.all().delete(),
        lambda: JobAttempt.objects.update(error_category="HIDDEN"), lambda: JobAttempt.objects.all().delete(),
        lambda: JobBatch.objects.update(result={"accepted": 99}), lambda: JobBatch.objects.all().delete(),
        lambda: SchedulerLease.objects.all().delete(), lambda: SchedulerLease.objects.update(generation=0),
        lambda: MaintenanceRecord.objects.update(release_ref="other"), lambda: MaintenanceRecord.objects.all().delete(),
        lambda: SystemSetting.objects.update(value={"days": 2}), lambda: SystemSetting.objects.all().delete(),
        lambda: type(job).objects.filter(pk=job.pk).update(config={"changed": True})]
    for operation in operations:
        with pytest.raises(IntegrityError):
            operation()
    assert JobRun.objects.get().status == "SUCCEEDED"


def test_partial_or_unattested_handler_cannot_be_reported_succeeded(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run, IncompleteRun, SchedulerRuntime
    context = start(definition(), acquire("first"))
    commit_batch(context, "partial", {}, lambda: BatchResult(accepted=1, rejected=1))
    with pytest.raises(IncompleteRun):
        finish_run(context, succeeded=True)
    finish_run(context, succeeded=False, error_category="INCOMPLETE")
    assert JobRun.objects.get().status == "FAILED"


def test_a_fresh_slot_cannot_overlap_another_running_slot_and_version_mutation_rolls_back(disk):
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobRun, SystemSetting
    from pam.jobs.scheduler import commit_batch, BatchResult, RunUnavailable, VersionChanged, set_setting
    token, job = acquire("first"), definition()
    set_setting("market.protection", {})
    context = start(job, token, versions={"market.protection": 1})
    with pytest.raises(RunUnavailable):
        start(job, token, job.start_at + timedelta(seconds=60))
    def changed_version():
        SystemSetting.objects.filter(key="market.protection").update(version=2, value={"changed": True})
        return BatchResult(accepted=1)
    with pytest.raises(VersionChanged):
        commit_batch(context, "stale", {}, changed_version)
    assert SystemSetting.objects.get().version == 1
    assert JobRun.objects.get().result == {}


def test_actual_process_kill_restart_heartbeat_and_exact_resume_results(disk, tmp_path):
    from pam.jobs.models import JobRun, SchedulerHeartbeat, JobAttempt
    job = definition()
    marker, logfile = tmp_path / "ready.txt", tmp_path / "scheduler.log"
    env = {**os.environ, "PAM_DB_PATH": str(disk), "PAM_ENVIRONMENT": "test", "DJANGO_SETTINGS_MODULE": "pam.config.settings"}
    child = subprocess.Popen([sys.executable, "-m", "tests.scheduler_worker", "crash", str(marker), str(logfile)],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 12
        while not marker.exists() and time.monotonic() < deadline and child.poll() is None:
            time.sleep(0.05)
        assert marker.exists(), child.communicate(timeout=1) if child.poll() is not None else "worker never committed"
        first_beat = SchedulerHeartbeat.objects.get().observed_at
        deadline = time.monotonic() + 4
        while SchedulerHeartbeat.objects.get().observed_at == first_beat and time.monotonic() < deadline:
            time.sleep(0.05)
        assert SchedulerHeartbeat.objects.get().observed_at > first_beat
        assert JobRun.objects.get().status == "RUNNING"
    finally:
        child.kill()
        child.communicate(timeout=5)
    # Real process death releases the host lock, but cannot erase a still-live DB
    # lease. Let its actual 4-second TTL expire before the controlled restart.
    time.sleep(4.1)
    restart = subprocess.run([sys.executable, "-m", "tests.scheduler_worker", "resume", str(marker), str(logfile)],
        env=env, capture_output=True, text=True, timeout=12)
    assert restart.returncode == 0, restart.stderr
    run = JobRun.objects.get()
    assert run.status == "SUCCEEDED" and run.attempt == 2 and run.result["accepted"] == 2
    assert run.checkpoint == {"cursor": 2}
    assert list(JobAttempt.objects.values_list("status", "error_category")) == [("FAILED", "INTERRUPTED"), ("SUCCEEDED", "")]
    events = [json.loads(line) for line in logfile.read_text(encoding="utf-8").splitlines()]
    assert [event["event"] for event in events] == ["job_started", "job_started", "job_finished"]
    assert all("balance" not in event and "password" not in event for event in events)


def test_skip_missed_policy_still_executes_current_trigger(disk):
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import SchedulerRuntime, JobOutcome
    job = definition(missed_policy="SKIP")
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: JobOutcome(complete=True)})
    runtime.prepare()
    try:
        job.refresh_from_db()
        job.next_slot = timezone.now()
        job.save(update_fields=["next_slot"])
        runtime._tick(job.id)
        assert JobRun.objects.filter(status="SUCCEEDED").count() == 1
    finally:
        runtime.close()


def test_runtime_unknown_or_none_handler_does_not_claim_collector_working(disk):
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import SchedulerRuntime
    job = definition()
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: None})
    runtime.prepare()
    try:
        runtime._execute_pending(job.id)
        run = JobRun.objects.get()
        assert run.status == "FAILED" and run.error_category == "INCOMPLETE"
        job.refresh_from_db()
        assert job.last_success_at is None and job.last_success_data_date is None
    finally:
        runtime.close()


@pytest.mark.parametrize("change", ["policy", "config", "unknown"])
def test_changed_versions_block_only_original_checkpoint_and_allow_fresh_slot(disk, change):
    from pam.jobs.lease import acquire, release
    from pam.jobs.models import JobDefinition, JobRun, JobAttempt, JobBatch
    from pam.jobs.scheduler import set_setting, commit_batch, BatchResult, finish_run, SchedulerRuntime, JobOutcome
    set_setting("policy", {"old": True})
    job = definition(start_at=timezone.now()-timedelta(minutes=2), version_bindings={"policy": 1})
    token = acquire("first")
    old = start(job, token)
    commit_batch(old, "one", {"cursor": 1}, lambda: BatchResult(accepted=1))
    finish_run(old, succeeded=False, error_category="IO_ERROR")
    release(token)
    if change == "policy":
        set_setting("policy", {"new": True}, expected_version=1)
        job.version_bindings = {"policy": 2}
    elif change == "unknown":
        # Existing checkpoint continues to require policy:1; newly reviewed job
        # explicitly has no such input. It must not rebind the original run.
        set_setting("policy", {"new": True}, expected_version=1)
        job.version_bindings = {}
    else:
        job.config = {"new": True}
    job.config_version = 2
    job.save()
    seen = []
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), JobOutcome(complete=True))[1]})
    runtime.prepare()
    try:
        runtime._execute_pending(job.id)
        original = JobRun.objects.get(pk=old.ref.run_id)
        assert original.status == "FAILED" and original.error_category == "VERSION_CHANGED"
        assert original.config_version == 1 and original.version_bindings == {"policy": 1}
        assert original.checkpoint == {"cursor": 1} and original.result["accepted"] == 1 and original.attempt == 1
        assert JobAttempt.objects.get(run=original).error_category == "IO_ERROR"
        assert JobBatch.objects.get(run=original).result["accepted"] == 1
        assert len(seen) == 1 and seen[0] != original.id
        fresh = JobRun.objects.get(pk=seen[0])
        assert fresh.config_version == 2 and fresh.status == "SUCCEEDED"
        runtime._execute_pending(job.id)
        assert len(seen) == 1
    finally:
        runtime.close()


@pytest.mark.parametrize("binding_changed", [False, True])
def test_runtime_preserves_extra_checkpoint_bindings_and_rejects_changed_versions(disk, binding_changed):
    from pam.jobs.lease import acquire, release
    from pam.jobs.models import JobRun, JobAttempt, JobBatch
    from pam.jobs.scheduler import set_setting, commit_batch, BatchResult, finish_run, SchedulerRuntime, JobOutcome
    set_setting("policy", {"current": True})
    job = definition(start_at=timezone.now()-timedelta(minutes=2), version_bindings={})
    token = acquire("first")
    old = start(job, token, versions={"policy": 1})
    commit_batch(old, "one", {"cursor": 1}, lambda: BatchResult(accepted=1))
    finish_run(old, succeeded=False, error_category="IO_ERROR")
    release(token)
    original_batch = JobBatch.objects.get(run_id=old.ref.run_id)
    original_attempt = JobAttempt.objects.get(run_id=old.ref.run_id, number=1)
    if binding_changed:
        set_setting("policy", {"current": False}, expected_version=1)
    seen = []
    def handler(context):
        seen.append(context.ref.run_id)
        if context.ref.run_id == old.ref.run_id:
            assert context.version_bindings == {"policy": 1} and context.checkpoint == {"cursor": 1}
            def forbidden_replay():
                pytest.fail("Already committed checkpoint batch must not execute again")
            assert commit_batch(context, "one", context.checkpoint, forbidden_replay).accepted == 1
        else:
            assert context.version_bindings == {} and context.checkpoint == {}
        return JobOutcome(complete=True)
    runtime = SchedulerRuntime(handlers={"fixture": handler})
    runtime.prepare()
    try:
        runtime._execute_pending(job.id)
        original = JobRun.objects.get(pk=old.ref.run_id)
        assert original.version_bindings == {"policy": 1} and original.checkpoint == {"cursor": 1}
        assert original.result == original_batch.result
        if binding_changed:
            assert original.status == "FAILED" and original.error_category == "VERSION_CHANGED" and original.attempt == 1
            assert len(seen) == 1 and seen[0] != original.id
        else:
            assert seen == [original.id] and original.status == "SUCCEEDED" and original.attempt == 2
            assert JobRun.objects.filter(definition=job, status="QUEUED").count() == 1
            assert JobAttempt.objects.get(run=original, number=2).status == "SUCCEEDED"
            runtime._execute_pending(job.id)
            assert len(seen) == 2 and seen[1] != original.id
        assert JobRun.objects.get(pk=seen[-1]).status == "SUCCEEDED"
        runtime._execute_pending(job.id)
        assert len(seen) == (1 if binding_changed else 2)
        original_attempt.refresh_from_db()
        assert original_attempt.status == "FAILED" and original_attempt.error_category == "IO_ERROR"
        assert original_attempt.finished_at is not None
        preserved_batch = JobBatch.objects.get(run=original)
        assert preserved_batch.pk == original_batch.pk and preserved_batch.committed_at == original_batch.committed_at
        assert preserved_batch.checkpoint == {"cursor": 1} and preserved_batch.result == original_batch.result
    finally:
        runtime.close()


@pytest.mark.parametrize("history_attempts", [1, 3], ids=["uncommitted", "exhausted"])
@pytest.mark.parametrize("invalid_kind", ["stale_checkpoint", "unknown_queued"])
def test_selected_invalid_run_beyond_valid_history_page_is_excluded_without_starvation(disk, history_attempts, invalid_kind):
    from pam.jobs.lease import acquire, release
    from pam.jobs.models import JobRun, JobAttempt, JobBatch
    from pam.jobs.scheduler import set_setting, begin_run, commit_batch, BatchResult, finish_run, SchedulerRuntime, JobOutcome
    set_setting("policy", {"old": True})
    now = timezone.now()
    job = definition(start_at=now-timedelta(minutes=200), version_bindings={})
    token = acquire("first", ttl_seconds=300)
    history = []
    # Real public APIs create immutable failed attempts. These 100 valid rows
    # remain pending and cannot be removed to make reconciliation advance.
    for index in range(100):
        slot = job.start_at+timedelta(minutes=index)
        for _ in range(history_attempts):
            context = begin_run(job.pk, slot, token)
            finish_run(context, succeeded=False, error_category="IO_ERROR")
        history.append(context.ref.run_id)
    old = begin_run(job.pk, now-timedelta(minutes=20), token, versions={"policy": 1})
    commit_batch(old, "one", {"cursor": 1}, lambda: BatchResult(accepted=1))
    finish_run(old, succeeded=False, error_category="IO_ERROR")
    release(token)
    original_batch = JobBatch.objects.get(run_id=old.ref.run_id)
    original_attempt = JobAttempt.objects.get(run_id=old.ref.run_id, number=1)
    if invalid_kind == "stale_checkpoint":
        set_setting("policy", {"new": True}, expected_version=1)
    seen = []
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), JobOutcome(complete=True))[1]})
    runtime.prepare()
    try:
        fresh = JobRun.objects.get(definition=job, status="QUEUED")
        if invalid_kind == "unknown_queued":
            # An invalid persisted queued input is never treated as a valid
            # committed checkpoint. Do not bypass immutable setting guards.
            unknown = JobRun.objects.create(definition=job, scheduled_slot=timezone.now(),
                config_version=1, version_bindings={"unknown": 1}, status="QUEUED")
        for _ in range(2 if invalid_kind == "stale_checkpoint" else 3):
            runtime._execute_pending(job.id)
        original = JobRun.objects.get(pk=old.ref.run_id)
        assert original.version_bindings == {"policy": 1} and original.checkpoint == {"cursor": 1}
        assert original.result == original_batch.result
        if invalid_kind == "stale_checkpoint":
            assert original.status == "FAILED" and original.error_category == "VERSION_CHANGED" and original.attempt == 1
            assert seen == [fresh.id]
        else:
            assert original.status == "SUCCEEDED" and original.attempt == 2
            assert seen == [original.id, fresh.id]
            unknown.refresh_from_db()
            assert unknown.status == "SKIPPED" and unknown.error_category == "VERSION_CHANGED" and unknown.attempt == 0
            assert unknown.version_bindings == {"unknown": 1} and unknown.checkpoint == {}
            assert not JobAttempt.objects.filter(run=unknown).exists() and not JobBatch.objects.filter(run=unknown).exists()
        fresh.refresh_from_db()
        assert fresh.status == "SUCCEEDED" and fresh.version_bindings == {}
        assert JobRun.objects.filter(pk__in=history, status="FAILED", error_category="IO_ERROR", attempt=history_attempts).count() == 100
        assert JobAttempt.objects.filter(run_id__in=history, status="FAILED", error_category="IO_ERROR").count() == 100*history_attempts
        assert not JobBatch.objects.filter(run_id__in=history).exists()
        original_attempt.refresh_from_db()
        assert original_attempt.status == "FAILED" and original_attempt.error_category == "IO_ERROR"
        preserved_batch = JobBatch.objects.get(run=original)
        assert preserved_batch.pk == original_batch.pk and preserved_batch.committed_at == original_batch.committed_at
        assert preserved_batch.result == original_batch.result and preserved_batch.checkpoint == {"cursor": 1}
    finally:
        runtime.close()


@pytest.mark.parametrize("policy", ["SKIP", "LATEST"])
def test_preexisting_expired_queued_slot_is_skipped_without_handler_or_attempt(disk, policy):
    from pam.jobs.models import JobRun, JobAttempt
    from pam.jobs.scheduler import SchedulerRuntime, JobOutcome
    now = timezone.now()
    job = definition(start_at=now-timedelta(hours=1), missed_policy=policy, misfire_grace_seconds=120)
    old = JobRun.objects.create(definition=job, scheduled_slot=now-timedelta(minutes=20), config_version=1, status="QUEUED")
    seen = []
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), JobOutcome(complete=True))[1]})
    runtime.prepare()
    try:
        # Startup LATEST may also create one fresh slot. It must never execute
        # this already-persisted 20-minute-old unstarted slot.
        runtime._execute_pending(job.id)
        old.refresh_from_db()
        assert old.status == "SKIPPED" and old.error_category == "MISSED_SLOT"
        assert old.id not in seen and old.attempt == 0 and not JobAttempt.objects.filter(run=old).exists()
    finally:
        runtime.close()


def test_expired_committed_checkpoint_is_resumed_with_empty_cursor_not_skipped(disk):
    from pam.jobs.lease import acquire, release
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import commit_batch, BatchResult, finish_run, SchedulerRuntime, JobOutcome
    job = definition(start_at=timezone.now()-timedelta(minutes=20), missed_policy="SKIP", misfire_grace_seconds=120)
    token = acquire("first")
    old = start(job, token)
    commit_batch(old, "one", {}, lambda: BatchResult(accepted=1))
    finish_run(old, succeeded=False, error_category="IO_ERROR")
    release(token)
    seen = []
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), JobOutcome(complete=True))[1]})
    runtime.prepare()
    try:
        runtime._execute_pending(job.id)
        assert seen == [old.ref.run_id]
        original = JobRun.objects.get(pk=old.ref.run_id)
        assert original.status == "SUCCEEDED" and original.attempt == 2 and original.result["accepted"] == 1
    finally:
        runtime.close()


def test_more_than_one_bounded_page_of_expired_queued_slots_never_executes_old_work(disk):
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import SchedulerRuntime, JobOutcome
    now = timezone.now()
    job = definition(start_at=now-timedelta(hours=1), missed_policy="SKIP", misfire_grace_seconds=120)
    JobRun.objects.bulk_create([JobRun(definition=job, scheduled_slot=now-timedelta(minutes=20, seconds=offset),
        config_version=1, status="QUEUED") for offset in range(105)])
    seen = []
    runtime = SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), JobOutcome(complete=True))[1]})
    runtime.prepare()
    try:
        runtime._execute_pending(job.id)
        assert seen == [] and not JobRun.objects.filter(status="SUCCEEDED").exists()
        assert JobRun.objects.filter(status="QUEUED").count() == 5
        runtime._execute_pending(job.id)
        assert seen == [] and not JobRun.objects.filter(status="QUEUED").exists()
    finally:
        runtime.close()


def test_runtime_rechecks_grace_inside_start_transaction_after_selection_delay(disk, monkeypatch):
    from pam.jobs.models import JobRun
    from pam.jobs import scheduler
    job = definition(misfire_grace_seconds=2)
    seen, delays = [], []
    runtime = scheduler.SchedulerRuntime(handlers={"fixture": lambda context: (seen.append(context.ref.run_id), scheduler.JobOutcome(complete=True))[1]})
    runtime.prepare()
    original_begin = scheduler.begin_run
    def delayed_begin(*args, **kwargs):
        delays.append(True)
        time.sleep(2.1)  # real scheduling/lock delay; keep the real DB begin implementation
        return original_begin(*args, **kwargs)
    monkeypatch.setattr(scheduler, "begin_run", delayed_begin)
    try:
        runtime._execute_pending(job.id)
        assert delays == [True] and seen == []
        run = JobRun.objects.get()
        assert run.status == "SKIPPED" and run.attempt == 0 and run.error_category == "MISSED_SLOT"
    finally:
        runtime.close()
