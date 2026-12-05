"""Small DB-only callbacks. Fetch/parse/calculate/download before entering this boundary."""

import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar

from django.db import connections, transaction, OperationalError
from django.db.models import F
from pam.jobs.collection_context import current as collection_worker_context
from pam.jobs.collection_diagnostics import enabled as diagnostics_enabled, error_code, record

from .errors import GenerationOverflow, PersistenceBusy, PersistenceError, StaleGeneration
from .postgresql_diagnostics import Diagnostic, database_sqlstate
from .values import INT64_MAX, utc_now

MAX_WRITE_ATTEMPTS = 3
POSTGRESQL_LOCK_TIMEOUT_SECONDS = 5
_short_write_root = ContextVar('core_short_write_root', default=None)


def require_short_write_transaction(*, using='default'):
    """Prove the active root belongs to this helper, not an arbitrary atomic block."""
    conn = _connection(using)
    if (not conn.in_atomic_block or not conn.atomic_blocks or
            _short_write_root.get() != (conn, conn.atomic_blocks[0])):
        raise ValueError('A controlled short write transaction is required.')


def _connection(using):
    if using != "default":
        raise ValueError("Core persistence uses the single default database.")
    return connections[using]


def _validate_generation(expected):
    if type(expected) is not int or not 0 <= expected <= INT64_MAX:
        raise ValueError("Invalid generation.")


def _is_lock_error(error):
    cause = error.__cause__
    if getattr(cause, "sqlstate", None) in {"55P03", "40P01", "40001"}:
        return True
    code = getattr(cause, "sqlite_errorcode", None)
    return code is not None and (code & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


def lock_transaction_writes(*, using="default", diagnostic=None, on_wait=None):
    """Obtain the PostgreSQL writer lock before the first business read or write."""
    conn = _connection(using)
    if not conn.in_atomic_block:
        raise ValueError("Writer locking requires an active transaction.")
    if conn.vendor == "postgresql" and _short_write_root.get() != (conn, conn.atomic_blocks[0]):
        from .postgresql_guards import lock_postgresql_guard_writes

        with conn.cursor() as cursor:
            timeout = f"{POSTGRESQL_LOCK_TIMEOUT_SECONDS}s"
            if diagnostic is None:
                cursor.execute("SELECT pg_catalog.set_config('lock_timeout', %s, true)", [timeout])
            else:
                cursor.execute("SELECT pg_catalog.set_config('lock_timeout', %s, true), "
                               "pg_catalog.set_config('application_name', %s, true)",
                               [timeout, diagnostic.transaction_tag])
        lock_postgresql_guard_writes(conn, on_wait=on_wait)


@contextmanager
def read_transaction(*, using="default"):
    """Keep multi-query reads on one snapshot; nested reads inherit their transaction."""
    conn = _connection(using)
    root = not conn.in_atomic_block and conn.get_autocommit()
    with transaction.atomic(using=using):
        if root and conn.vendor == "postgresql":
            with conn.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield


def run_short_write(mutation, *, idempotent=False, max_attempts=1, retry_delay=0.01, using="default",
                    operation="short_write"):
    """Serialize root business writes and roll back before a bounded retry.

    A retry opt-in is an assertion by the caller that the callback is DB-only and
    replay-safe after a full rollback. Commit hooks are prohibited: execute follow-up
    work after this function returns. No retry on CAS/validation/non-lock errors.
    SQLite uses BEGIN IMMEDIATE. PostgreSQL acquires the guard transaction lock
    before any business reads, including read-then-write and absent-row checks.
    Each attempt bounds lock waiting (5s by default); delay <= 0.1s.
    Persist business idempotency keys in the owning WU; this is not request deduplication.
    """
    conn = _connection(using)
    if conn.in_atomic_block:
        raise ValueError("Short write requires an outermost transaction boundary.")
    if type(idempotent) is not bool or type(max_attempts) is not int or not 1 <= max_attempts <= MAX_WRITE_ATTEMPTS:
        raise ValueError("Invalid retry boundary.")
    if max_attempts > 1 and not idempotent:
        raise ValueError("Retry requires explicit idempotent mutation.")
    if type(retry_delay) not in {int, float} or not 0 <= retry_delay <= 0.1:
        raise ValueError("Invalid bounded retry delay.")
    if conn.vendor == "sqlite":
        name = str(conn.settings_dict["NAME"])
        options = conn.settings_dict.get("OPTIONS", {})
        if name == ":memory:" or "mode=memory" in name:
            raise ValueError("Core requires disk SQLite.")
        if options.get("transaction_mode") != "IMMEDIATE":
            raise ValueError("Core requires BEGIN IMMEDIATE.")
        lock_timeout = options.get("timeout", 5)
    elif conn.vendor == "postgresql":
        lock_timeout = POSTGRESQL_LOCK_TIMEOUT_SECONDS
    else:
        raise ValueError("Unsupported core database backend.")
    tracing = diagnostics_enabled()
    pg_log = Diagnostic(operation, "database") if conn.vendor == "postgresql" else None
    for attempt in range(max_attempts):
        phase = "transaction_begin"
        pg_phase = phase
        backend_pid = lock_acquired = None
        blockers = []
        started = time.monotonic() if tracing or pg_log else 0
        def emit(phase, state, since, *, error=None):
            pg_log.emit(phase, state, elapsed_ms=int((time.monotonic() - since) * 1000),
                        attempt=attempt + 1, error=error, backend_pid=backend_pid,
                        blocker=blockers[0] if phase == "writer_lock" and blockers else None)

        try:
            if not conn.get_autocommit():
                raise ValueError("Short write requires an outermost transaction boundary.")
            with transaction.atomic(using=using, durable=True):
                if pg_log:
                    backend_pid = conn.connection.info.backend_pid
                    pg_phase = "writer_lock"
                    lock_started = time.monotonic()
                lock_transaction_writes(using=using, diagnostic=pg_log,
                                        on_wait=blockers.append if pg_log else None)
                if pg_log:
                    lock_acquired = time.monotonic()
                phase = "transaction_write"
                pg_phase = phase
                marker = _short_write_root.set((conn, conn.atomic_blocks[0]))
                try:
                    result = mutation()
                    if conn.run_on_commit:
                        # Reject before commit: hook exceptions occur after durability.
                        raise ValueError("Short write callbacks must not schedule commit hooks.")
                finally:
                    _short_write_root.reset(marker)
                phase = "transaction_commit"
                pg_phase = phase
                if pg_log:
                    commit_started = time.monotonic()
            if tracing or pg_log:
                finished = time.monotonic()
                elapsed = int((finished - started) * 1000)
                if pg_log and (blockers or lock_acquired - lock_started >= .25):
                    pg_log.emit("writer_lock", "SLOW", elapsed_ms=int((lock_acquired - lock_started) * 1000),
                                attempt=attempt + 1, backend_pid=backend_pid,
                                blocker=blockers[0] if blockers else None)
                if pg_log and finished - lock_acquired >= .25:
                    emit("writer_hold", "SLOW", lock_acquired)
                if elapsed >= 250:
                    if tracing:
                        record(phase, "OK", elapsed_ms=elapsed, retry=attempt)
                    if pg_log:
                        emit("transaction_total", "SLOW", started)
                if pg_log and (commit_ms := int((finished - commit_started) * 1000)) >= 250:
                    emit(phase, "SLOW", commit_started)
            return result
        except OperationalError as exc:
            locked = _is_lock_error(exc)
            retry = locked and attempt + 1 < max_attempts
            if retry and (worker := collection_worker_context()) is not None:
                remaining = (worker[2] - utc_now()).total_seconds()
                retry = remaining > lock_timeout + retry_delay
            if tracing:
                record(phase, "RETRY" if retry else "FAILED",
                       code="DB_LOCKED" if locked else error_code(exc),
                       elapsed_ms=int((time.monotonic() - started) * 1000),
                       sqlite_code=getattr(exc.__cause__, "sqlite_errorcode", None),
                       sqlstate=database_sqlstate(exc), retry=attempt)
            if pg_log:
                emit(pg_phase, "RETRY" if retry else "FAILED",
                     lock_started if pg_phase == "writer_lock" else started, error=exc)
                if lock_acquired is not None and time.monotonic() - lock_acquired >= .25:
                    emit("writer_hold", "ROLLED_BACK", lock_acquired)
            if not locked:
                raise
            if not retry:
                raise PersistenceBusy() from None
            time.sleep(retry_delay)
        except Exception as exc:
            if tracing:
                record(phase, "FAILED", code=error_code(exc),
                       elapsed_ms=int((time.monotonic() - started) * 1000),
                       sqlstate=database_sqlstate(exc), retry=attempt)
            if pg_log and database_sqlstate(exc):
                emit(pg_phase, "FAILED", started, error=exc)
            if pg_log and lock_acquired is not None and time.monotonic() - lock_acquired >= .25:
                emit("writer_hold", "ROLLED_BACK", lock_acquired)
            raise


def read_generation(*, using="default"):
    from .models import SystemState, SYSTEM_STATE_ID
    _connection(using)
    try:
        return SystemState.objects.using(using).values_list("data_generation", flat=True).get(pk=SYSTEM_STATE_ID)
    except SystemState.DoesNotExist:
        # Never silently reset a missing generation and make old calculations look current.
        raise PersistenceError() from None


def compare_generation(expected, *, using="default"):
    """Use inside the saving short transaction; outside it this check cannot fence a write."""
    _validate_generation(expected)
    if not _connection(using).in_atomic_block:
        raise ValueError("Generation comparison requires the saving transaction.")
    lock_transaction_writes(using=using)
    check_read_generation(expected, using=using)


def check_read_generation(expected, *, using="default"):
    """Compare against the caller's read snapshot without taking a write lock."""
    _validate_generation(expected)
    current = read_generation(using=using)
    if current != expected:
        raise StaleGeneration(expected, current)


def bump_generation(expected=None, *, using="default"):
    from .models import SystemState, SYSTEM_STATE_ID
    if expected is not None:
        _validate_generation(expected)

    def bump():
        lock_transaction_writes(using=using)
        rows = SystemState.objects.using(using).filter(pk=SYSTEM_STATE_ID, data_generation__lt=INT64_MAX)
        if expected is not None:
            rows = rows.filter(data_generation=expected)
        if rows.update(data_generation=F("data_generation") + 1) != 1:
            current = read_generation(using=using)
            if expected is not None and current != expected:
                raise StaleGeneration(expected, current)
            raise GenerationOverflow()
        return read_generation(using=using)

    return bump() if _connection(using).in_atomic_block else run_short_write(bump, using=using)


def publish(expected_generation, mutation, *, using="default"):
    """Claim expected generation and commit the DB-only result together, or roll back both."""
    _validate_generation(expected_generation)

    def save():
        bump_generation(expected_generation, using=using)
        return mutation()
    return run_short_write(save, using=using)
