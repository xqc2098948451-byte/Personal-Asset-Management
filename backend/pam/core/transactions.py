"""Small DB-only callbacks. Fetch/parse/calculate/download before entering this boundary."""

import sqlite3
import time
from contextvars import ContextVar

from django.db import connections, transaction, OperationalError
from django.db.models import F
from pam.jobs.collection_context import current as collection_worker_context
from pam.jobs.collection_diagnostics import enabled as diagnostics_enabled, error_code, record

from .errors import GenerationOverflow, PersistenceBusy, PersistenceError, StaleGeneration
from .values import INT64_MAX, utc_now

MAX_WRITE_ATTEMPTS = 3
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
    code = getattr(error.__cause__, "sqlite_errorcode", None)
    return code is not None and (code & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


def run_short_write(mutation, *, idempotent=False, max_attempts=1, retry_delay=0.01, using="default"):
    """Root BEGIN IMMEDIATE transaction, rollback before retry, at most 3 attempts.

    A retry opt-in is an assertion by the caller that the callback is DB-only and
    replay-safe after a full rollback. Commit hooks are prohibited: execute follow-up
    work after this function returns. No retry on CAS/validation/non-lock errors.
    Each attempt uses the configured busy timeout (5s by default); delay <= 0.1s.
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
    name = str(conn.settings_dict["NAME"])
    if conn.vendor != "sqlite" or name == ":memory:" or "mode=memory" in name:
        raise ValueError("Core requires disk SQLite.")
    if conn.settings_dict.get("OPTIONS", {}).get("transaction_mode") != "IMMEDIATE":
        raise ValueError("Core requires BEGIN IMMEDIATE.")
    tracing = diagnostics_enabled()
    for attempt in range(max_attempts):
        phase = "transaction_begin"
        started = time.monotonic() if tracing else 0
        try:
            with transaction.atomic(using=using, durable=True):
                phase = "transaction_write"
                marker = _short_write_root.set((conn, conn.atomic_blocks[0]))
                try:
                    result = mutation()
                    if conn.run_on_commit:
                        # Reject before commit: hook exceptions occur after durability.
                        raise ValueError("Short write callbacks must not schedule commit hooks.")
                finally:
                    _short_write_root.reset(marker)
                phase = "transaction_commit"
            if tracing:
                elapsed = int((time.monotonic() - started) * 1000)
                if elapsed >= 250:
                    record(phase, "OK", elapsed_ms=elapsed, retry=attempt)
            return result
        except OperationalError as exc:
            locked = _is_lock_error(exc)
            retry = locked and attempt + 1 < max_attempts
            if retry and (worker := collection_worker_context()) is not None:
                remaining = (worker[2] - utc_now()).total_seconds()
                timeout = conn.settings_dict.get('OPTIONS', {}).get('timeout', 5)
                retry = remaining > timeout + retry_delay
            if tracing:
                record(phase, "RETRY" if retry else "FAILED",
                       code=error_code(exc), elapsed_ms=int((time.monotonic() - started) * 1000),
                       sqlite_code=getattr(exc.__cause__, "sqlite_errorcode", None), retry=attempt)
            if not locked:
                raise
            if not retry:
                raise PersistenceBusy() from None
            time.sleep(retry_delay)
        except Exception as exc:
            if tracing:
                record(phase, "FAILED", code=error_code(exc),
                       elapsed_ms=int((time.monotonic() - started) * 1000), retry=attempt)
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
    if read_generation(using=using) != expected:
        raise StaleGeneration()


def bump_generation(expected=None, *, using="default"):
    from .models import SystemState, SYSTEM_STATE_ID
    if expected is not None:
        _validate_generation(expected)

    def bump():
        rows = SystemState.objects.using(using).filter(pk=SYSTEM_STATE_ID, data_generation__lt=INT64_MAX)
        if expected is not None:
            rows = rows.filter(data_generation=expected)
        if rows.update(data_generation=F("data_generation") + 1) != 1:
            current = read_generation(using=using)
            if expected is not None and current != expected:
                raise StaleGeneration()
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
