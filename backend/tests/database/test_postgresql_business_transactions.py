"""Database-level transaction boundaries on the opt-in local PostgreSQL settings."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from threading import Barrier, Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.db import OperationalError, connection, connections, transaction
from django.utils import timezone


@pytest.fixture
def postgresql(django_db_blocker):
    if connection.vendor != 'postgresql':
        pytest.skip('Requires the isolated PostgreSQL rehearsal settings.')
    assert os.environ.get('DJANGO_SETTINGS_MODULE') == 'pam.config.postgresql_settings'
    with django_db_blocker.unblock():
        yield


def in_separate_connection(operation):
    try:
        return operation()
    finally:
        connections.close_all()


def test_postgresql_blocker_diagnostic_correlates_writer_pid(postgresql, capsys):
    import json
    from pam.core.transactions import run_short_write

    holding, release = Event(), Event()

    def holder():
        holding.set()
        assert release.wait(4)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(in_separate_connection, lambda: run_short_write(holder, operation="test_holder"))
        try:
            if not holding.wait(2) and first.done():
                first.result()
            assert holding.wait(2)
            second = pool.submit(in_separate_connection, lambda: run_short_write(lambda: None, operation="test_waiter"))
            with pytest.raises(TimeoutError):
                second.result(timeout=.35)
        finally:
            release.set()
        first.result(timeout=2)
        second.result(timeout=2)

    events = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    held = next(event for event in events if event["phase"] == "writer_hold")
    waited = next(event for event in events if event["phase"] == "writer_lock")
    assert held["operation"] == "test_holder"
    assert waited["operation"] == "test_waiter"
    assert waited["blocker_pid"] == held["backend_pid"]
    assert waited["blocker_operation_id"] == held["operation_id"]


def test_worker_readonly_context_does_not_take_the_writer_lock(postgresql, monkeypatch):
    from types import SimpleNamespace

    from pam.core.transactions import run_short_write
    from pam.jobs import lease, scheduler

    holding, release = Event(), Event()

    def holder():
        holding.set()
        assert release.wait(4)

    def check(context):
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            assert cursor.fetchone() == ("on",)
        return context

    token = object()
    context = SimpleNamespace(token=token)
    def check_lease(value):
        assert value is token
        check(context)

    monkeypatch.setattr(lease, "check_fence", check_lease)
    monkeypatch.setattr(scheduler, "_read_context", check)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(in_separate_connection, lambda: run_short_write(holder))
        try:
            assert holding.wait(2)
            reader = pool.submit(in_separate_connection, lambda: scheduler.check_context_readonly(context))
            assert reader.result(timeout=2) is context
        finally:
            release.set()
        first.result(timeout=2)


def test_controlled_writes_serialize_and_rollback_releases_the_lock(postgresql):
    from pam.core.transactions import require_short_write_transaction, run_short_write

    first_entered, release_first, second_started, second_entered = (Event() for _ in range(4))

    def first():
        require_short_write_transaction()
        first_entered.set()
        assert release_first.wait(3)
        raise ValueError('synthetic rollback')

    def second():
        second_started.set()
        return run_short_write(second_entered.set)

    with ThreadPoolExecutor(max_workers=2) as pool:
        blocked = pool.submit(in_separate_connection, lambda: run_short_write(first))
        try:
            if not first_entered.wait(2) and blocked.done():
                blocked.result()
            assert first_entered.wait(2)
            next_write = pool.submit(in_separate_connection, second)
            assert second_started.wait(2)
            assert not second_entered.wait(0.2)
        finally:
            release_first.set()
        with pytest.raises(ValueError, match='synthetic rollback'):
            blocked.result(timeout=2)
        next_write.result(timeout=2)
        assert second_entered.is_set()


def test_postgresql_lock_timeout_retries_after_rolling_back_callback(postgresql, capsys):
    import json

    from django.contrib.sessions.models import Session
    from pam.core.transactions import run_short_write
    from pam.jobs.collection_diagnostics import error_code

    lock_acquired, timed_out = Event(), Event()
    attempts = 0
    session_key = f'pg-retry-{uuid4().hex[:24]}'
    lock = -5831027  # Independent lock for this synthetic contention case.

    def hold_lock():
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [lock])
            lock_acquired.set()
            assert timed_out.wait(3)

    def write():
        nonlocal attempts
        attempts += 1
        Session.objects.create(session_key=session_key, session_data=str(attempts), expire_date=timezone.now())
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '200ms'")
            try:
                cursor.execute('SELECT pg_advisory_xact_lock(%s)', [lock])
            except OperationalError as exc:
                assert error_code(exc) == 'DB_LOCKED'
                timed_out.set()
                raise

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            holder = pool.submit(in_separate_connection, hold_lock)
            assert lock_acquired.wait(2)
            run_short_write(write, idempotent=True, max_attempts=3, retry_delay=0.1)
            holder.result(timeout=2)
        assert Session.objects.get(pk=session_key).session_data == '2'
        events = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
        retry, = [event for event in events if event["state"] == "RETRY"]
        assert (retry["phase"], retry["sqlstate"], retry["reason"], retry["attempt"]) == (
            "transaction_write", "55P03", "LOCK_TIMEOUT", 1)
    finally:
        try:
            run_short_write(lambda: Session.objects.filter(pk=session_key).delete())
        finally:
            connection.close()


def test_read_transaction_is_stable_across_a_concurrent_commit(postgresql):
    from pam.core.transactions import read_transaction

    def sql_value(query):
        with connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchone()[0]

    def commit_new_transaction():
        with transaction.atomic():
            return sql_value('SELECT pg_current_xact_id()::text')

    with ThreadPoolExecutor(max_workers=1) as pool, read_transaction():
        original = sql_value('SELECT pg_current_snapshot()::text')
        assert sql_value('SHOW transaction_read_only') == 'on'
        pool.submit(in_separate_connection, commit_new_transaction).result(timeout=3)
        assert sql_value('SELECT pg_current_snapshot()::text') == original


def test_scheduler_process_lock_survives_closing_the_orm_connection(postgresql):
    from pam.jobs.lease import LeaseUnavailable, ProcessLock

    with ProcessLock.for_connection(connection):
        connection.close()
        with pytest.raises(LeaseUnavailable):
            with ProcessLock.for_connection(connection):
                pytest.fail('A second scheduler entered before the first released its lock.')
    with ProcessLock.for_connection(connection):
        assert connection.vendor == 'postgresql'


def test_scheduler_rejects_database_before_locking_without_guard_preflight(postgresql, settings, monkeypatch):
    from pam.config import postgresql_preflight
    from pam.jobs.scheduler import SchedulerRuntime

    settings.PAM_PG_SCHEDULER_ENABLED = True

    def reject_database(*, component):
        assert component == "scheduler"
        raise ValueError('synthetic preflight failure')

    monkeypatch.setattr(postgresql_preflight, 'verify_local_database', reject_database)
    runtime = SchedulerRuntime()
    with pytest.raises(ValueError, match='synthetic preflight failure'):
        runtime.prepare()
    assert runtime.token is None and runtime._lock is None


def test_collection_binding_and_pdf_lock_use_explicit_data_root(postgresql, settings, tmp_path):
    from pam.jobs.collection_pdf_admission import _connection_lock_path
    from pam.jobs.lease import LeaseUnavailable
    from pam.jobs.postgresql_runtime import verify_trial_database

    profile = SimpleNamespace(data_root=tmp_path.resolve(), profile_sha256='b' * 64, schema_version=2)
    settings.PAM_PG_COLLECTION_DATA_ROOT = str(profile.data_root)
    settings.PAM_PG_TRIAL_PROFILE_SHA256 = profile.profile_sha256
    settings.PAM_PG_SCHEDULER_ENABLED = True
    assert verify_trial_database(profile) is None
    assert _connection_lock_path(connection) == profile.data_root / '.collection-pdf.lock'

    settings.PAM_PG_TRIAL_PROFILE_SHA256 = 'c' * 64
    with pytest.raises(ValueError, match='Trial PostgreSQL profile binding differs'):
        verify_trial_database(profile)
    settings.PAM_PG_COLLECTION_DATA_ROOT = str(profile.data_root / 'absent')
    with pytest.raises(ValueError, match='COLLECTION_PDF_LOCK_PATH'):
        _connection_lock_path(connection)
    settings.PAM_PG_SCHEDULER_ENABLED = False
    with pytest.raises(LeaseUnavailable):
        verify_trial_database(profile)


def test_postgresql_setting_compare_and_swap_has_one_winner(postgresql):
    from pam.jobs.scheduler import VersionChanged, set_setting
    from pam.jobs.models import SystemSetting

    key = f'pg-business-{uuid4().hex}'
    set_setting(key, {'writer': 'initial'})

    def edit(writer):
        try:
            return set_setting(key, {'writer': writer}, expected_version=1).version
        except VersionChanged:
            return 'stale'

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(in_separate_connection, lambda: edit('first'))
        second = pool.submit(in_separate_connection, lambda: edit('second'))
        outcomes = {first.result(timeout=8), second.result(timeout=8)}
    assert outcomes == {2, 'stale'}
    setting = SystemSetting.objects.get(pk=key)
    assert setting.version == 2 and setting.value['writer'] in {'first', 'second'}


def test_postgresql_replaced_fence_refuses_old_owner(postgresql):
    from pam.jobs.lease import FenceLost, acquire, heartbeat, release
    from pam.jobs.models import SchedulerLease

    first = acquire(f'pg-fence-{uuid4().hex}')
    try:
        assert SchedulerLease.objects.filter(pk=1, generation=first.generation).update(
            expires_at=timezone.now() - timedelta(seconds=1)) == 1
        second = acquire(f'pg-fence-{uuid4().hex}')
        try:
            assert second.generation == first.generation + 1
            with pytest.raises(FenceLost):
                heartbeat(first)
            heartbeat(second)
        finally:
            release(second)
    finally:
        release(first)


def test_postgresql_valuation_duplicate_and_generation_fence(postgresql):
    from django.contrib.auth import get_user_model

    from pam.calculation.models import CurrentAssessment, ValuationRun
    from pam.calculation.publication import StaleGenerationRetryable, calculate, capture_inputs, publish
    from pam.core.transactions import bump_generation
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion

    owner = get_user_model().objects.get(username='owner')
    strategy = StrategyVersion.objects.get(source='INITIAL')
    owners = OwnerRegistry()
    now = timezone.now()

    def capture(at):
        return capture_inputs(owner_id=owner.pk, strategy_version_id=strategy.pk, valuation_date=at.date(),
            valuation_at=at, owners=owners, data_status='MISSING')

    first, duplicate = capture(now), capture(now)
    assert first.input_hash == duplicate.input_hash
    prepared = calculate(first), calculate(duplicate)
    start = Barrier(2)

    def run(calculation):
        start.wait(timeout=3)
        return publish(calculation, owners=owners)

    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = [pool.submit(in_separate_connection, lambda item=item: run(item)) for item in prepared]
        initial, replay = [write.result(timeout=8) for write in writes]
    assert initial.run_id == replay.run_id and {initial.replayed, replay.replayed} == {True, False}
    assert ValuationRun.objects.filter(input_hash=first.input_hash).count() == 1

    stale = calculate(capture(now + timedelta(microseconds=1)))
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(in_separate_connection, bump_generation).result(timeout=5)
    with pytest.raises(StaleGenerationRetryable):
        publish(stale, owners=owners)
    assert not ValuationRun.objects.filter(input_hash=stale.input_hash).exists()
    assert CurrentAssessment.objects.get(owner=owner).assessment.run_id == initial.run_id
