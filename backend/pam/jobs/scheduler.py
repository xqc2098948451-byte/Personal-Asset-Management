"""DB execution/recovery protocol with an independent APScheduler trigger loop."""

from dataclasses import asdict, dataclass
from contextlib import nullcontext
from datetime import date, timedelta
import json
import threading
from time import monotonic
import uuid

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.blocking import BlockingScheduler
from django.conf import settings
from django.db import close_old_connections, connections
from django.db.models import Q
from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.core.values import INT64_MAX
from .collection_diagnostics import WORKER_MESSAGES
from .error_summary import ERROR_SUMMARY_KEY, failure_summary
from .lease import (FencingToken, LeaseUnavailable, ProcessLock, acquire, assert_fence, heartbeat,
                    identifier, release, require_scheduler_enabled)
from .models import JobAttempt, JobBatch, JobDefinition, JobRun, SystemSetting


class RunUnavailable(RuntimeError):
    pass


class VersionChanged(RuntimeError):
    pass


class IncompleteRun(RuntimeError):
    pass


@dataclass(frozen=True)
class JobRunRef:
    run_id: uuid.UUID
    attempt: int


@dataclass(frozen=True)
class JobContext:
    ref: JobRunRef
    token: FencingToken
    config_version: int
    version_bindings: dict
    checkpoint: dict
    config: dict


@dataclass(frozen=True)
class BatchResult:
    """Counts returned by the DB-only mutation from actual affected rows/results.

    File results belong to a future durable intent protocol, never predicted IO.
    This primitive does not confer market deletion permission or GC eligibility.
    """
    candidates: int = 0
    accepted: int = 0
    rejected: int = 0
    deleted_observations: int = 0
    pruned_bodies: int = 0
    pruned_bytes: int = 0
    protected: int = 0
    skipped: int = 0

    def validated(self):
        result = asdict(self)
        if any(type(value) is not int or not 0 <= value <= INT64_MAX for value in result.values()):
            raise ValueError("Batch results require bounded actual nonnegative integer counts.")
        return result


@dataclass(frozen=True)
class JobOutcome:
    """A handler must explicitly attest completeness; None never means success."""
    complete: bool
    latest_source_as_of: object = None
    last_success_data_date: object = None


def _json(value, *, limit=4096):
    if not isinstance(value, dict):
        raise ValueError("Checkpoint/config requires a JSON object.")
    encoded = json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)
    if len(encoded.encode("utf-8")) > limit:
        raise ValueError("Checkpoint/config exceeds its bounded byte budget.")
    return json.loads(encoded)


def _versions(bindings):
    if not isinstance(bindings, dict) or len(bindings) > 32:
        raise ValueError("Version bindings must be a bounded mapping.")
    for key, version in bindings.items():
        identifier(key)
        if type(version) is not int or not 1 <= version <= INT64_MAX:
            raise VersionChanged("Unknown or invalid version.")
        if not SystemSetting.objects.filter(pk=key, version=version).exists():
            raise VersionChanged("Operational version changed or is unknown.")


def set_setting(key, value, *, expected_version=None):
    identifier(key)
    if any(word in key.lower() for word in ("password", "secret", "balance", "session", "csrf", "token")):
        raise ValueError("SystemSetting is restricted to non-secret operational configuration.")
    value = _json(value)
    def save():
        current = SystemSetting.objects.filter(pk=key).first()
        if current is None:
            if expected_version is not None:
                raise VersionChanged("Expected setting is missing.")
            return SystemSetting.objects.create(key=key, value=value)
        if expected_version != current.version or current.version >= INT64_MAX:
            raise VersionChanged("Setting version changed or is exhausted.")
        current.version += 1
        current.value = value
        current.save(update_fields=["version", "value", "updated_at"])
        return current
    return run_short_write(save, idempotent=True, max_attempts=3)


def _check_context(context, *, versions=True):
    assert_fence(context.token)
    return _read_context(context, versions=versions)


def _read_context(context, *, versions=True):
    run = JobRun.objects.select_related("definition").get(pk=context.ref.run_id)
    if (run.status != "RUNNING" or run.attempt != context.ref.attempt or run.owner != context.token.owner
            or run.fencing_generation != context.token.generation):
        raise RunUnavailable("Run attempt is no longer active.")
    if versions:
        if (run.config_version != context.config_version or run.definition.config_version != context.config_version
                or run.version_bindings != context.version_bindings):
            raise VersionChanged("Job configuration/version binding changed.")
        _versions(run.version_bindings)
    return run


def check_context_readonly(context):
    """Check a collection's eligibility without reserving the business writer."""
    from django.db import connection
    from pam.core.transactions import read_transaction
    from .lease import check_fence

    if connection.in_atomic_block:
        raise ValueError("Collection eligibility requires its own read snapshot.")
    with read_transaction():
        check_fence(context.token)
        return _read_context(context)


def begin_run(definition_id, scheduled_slot, token, *, versions=None, check_schedule=False, startup=False,
              advance_slot=None):
    if timezone.is_naive(scheduled_slot):
        raise ValueError("Scheduled slot must have a timezone.")
    if type(check_schedule) is not bool or type(startup) is not bool:
        raise ValueError("Schedule checks require explicit booleans.")
    def begin():
        assert_fence(token)
        job = JobDefinition.objects.get(pk=definition_id)
        if not job.enabled:
            raise RunUnavailable("Job is disabled.")
        identifier(job.job_key)
        identifier(job.handler_key)
        config = _json(job.config)
        bindings = dict(job.version_bindings if versions is None else versions)
        if any(bindings.get(key) != version for key, version in job.version_bindings.items()):
            raise VersionChanged("Required definition version bindings cannot be dropped or replaced.")
        _versions(bindings)
        run, _ = JobRun.objects.get_or_create(definition=job, scheduled_slot=scheduled_slot,
            defaults={"config_version": job.config_version, "version_bindings": bindings})
        if run.config_version != job.config_version or run.version_bindings != bindings:
            raise VersionChanged("Retry must preserve original version bindings.")
        if run.status not in {"QUEUED", "FAILED"} or run.attempt >= job.max_attempts:
            raise RunUnavailable("Slot is active, terminal, or exhausted.")
        if JobRun.objects.filter(definition=job, status="RUNNING").exists():
            raise RunUnavailable("Only one active attempt per job is allowed.")
        now = timezone.now()
        if (check_schedule and run.status == "QUEUED" and not JobBatch.objects.filter(run=run).exists()
                and ((now - run.scheduled_slot).total_seconds() > job.misfire_grace_seconds
                    or (startup and job.missed_policy == "SKIP"))):
            raise RunUnavailable("Unstarted scheduled slot is no longer eligible.")
        run.attempt += 1
        run.status, run.owner, run.fencing_generation = "RUNNING", token.owner, token.generation
        run.started_at, run.finished_at, run.error_category = now, None, ""
        fields = ["attempt", "status", "owner", "fencing_generation", "started_at", "finished_at", "error_category"]
        if ERROR_SUMMARY_KEY in run.checkpoint:
            run.checkpoint.pop(ERROR_SUMMARY_KEY)
            fields.append("checkpoint")
        run.save(update_fields=fields)
        JobAttempt.objects.create(run=run, number=run.attempt, owner=token.owner, fencing_generation=token.generation, started_at=now)
        if advance_slot is not None:
            advance_slot()
        assert_fence(token)
        return JobContext(JobRunRef(run.id, run.attempt), token, run.config_version, dict(bindings), _json(run.checkpoint), config)
    return run_short_write(begin, idempotent=True, max_attempts=3)


def commit_batch(context, batch_key, checkpoint, mutation):
    """Atomic publication/checkpoint/result; duplicates never invoke the mutation.

    The callback MUST be bounded, DB-only and return actual affected counts.
    Parsing/network/file IO and eligibility calculation precede this transaction.
    The caller owns specific data-generation/FK/protection comparisons in addition
    to the operational version bindings checked here, in this same transaction.
    """
    identifier(batch_key)
    checkpoint = _json(checkpoint)
    def publish():
        run = _check_context(context)
        existing = JobBatch.objects.filter(run=run, batch_key=batch_key).first()
        if existing is not None:
            if existing.checkpoint != checkpoint:
                raise ValueError("Idempotency key reused for a different checkpoint.")
            return BatchResult(**existing.result)
        actual = mutation()
        if not isinstance(actual, BatchResult):
            raise ValueError("Mutation must return actual BatchResult.")
        result = actual.validated()
        # Recheck after callback as well: long/invalid callbacks cannot publish on
        # an expired fence or on a version they changed themselves.
        _check_context(context)
        totals = {key: run.result.get(key, 0) + count for key, count in result.items()}
        BatchResult(**totals).validated()
        JobBatch.objects.create(run=run, batch_key=batch_key, checkpoint=checkpoint,
            result=result, committed_at=timezone.now())
        run.result, run.checkpoint = totals, checkpoint
        run.save(update_fields=["result", "checkpoint"])
        _check_context(context)
        return actual
    return run_short_write(publish, idempotent=True, max_attempts=3, operation="collection_publish")


def batch_committed(context, key):
    return JobBatch.objects.filter(run_id=context.ref.run_id, batch_key=key).exists()


def commit_publication(context, key, checkpoint, operation, measure, *, commit=commit_batch):
    """Return the mutation's value only if this invocation committed it."""
    staged = None

    def mutation():
        nonlocal staged
        value = operation()
        counts = measure(value)
        staged = counts, value
        return counts

    committed = commit(context, key, checkpoint, mutation)
    # A fresh commit returns the callback's object. A replay loads counts from
    # the database, even if this invocation staged a value before a rollback.
    if staged is not None and committed is staged[0]:
        return True, staged[1]
    return False, None


def checkpoint_outcome(context):
    """Only dates from committed batches may advance the recorded success date."""
    checkpoints = JobBatch.objects.filter(run_id=context.ref.run_id).values_list('checkpoint', flat=True)
    dates = (date.fromisoformat(value['data_date']) for value in checkpoints if value.get('data_date'))
    return JobOutcome(True, last_success_data_date=max(dates, default=None))


def finish_run(context, *, succeeded, error_category="", error=None, latest_source_as_of=None, last_success_data_date=None):
    if type(succeeded) is not bool:
        raise ValueError("Completeness must be explicit.")
    if error_category:
        identifier(error_category)
        if len(error_category) > 32:
            raise ValueError("Invalid error category.")
    summary = None
    if not succeeded and error is not None:
        pattern = WORKER_MESSAGES.get(error_category)
        summary = (error if pattern and isinstance(error, str) and pattern.fullmatch(error)
                   else failure_summary(error, error_category or "INCOMPLETE"))
    def finish():
        run = _check_context(context, versions=succeeded)
        if succeeded and (error_category or run.result.get("rejected", 0)):
            raise IncompleteRun("Incomplete publication cannot be reported as SUCCEEDED.")
        now = timezone.now()
        run.status = "SUCCEEDED" if succeeded else "FAILED"
        run.finished_at, run.error_category = now, "" if succeeded else (error_category or "INCOMPLETE")
        if latest_source_as_of is not None:
            run.latest_source_as_of = latest_source_as_of
        if succeeded and last_success_data_date is not None:
            run.last_success_data_date = last_success_data_date
        fields = ["status", "finished_at", "error_category", "latest_source_as_of", "last_success_data_date"]
        if summary:
            # A full checkpoint must still be usable when the slot is retried.
            try:
                run.checkpoint = _json({**run.checkpoint, ERROR_SUMMARY_KEY: summary})
            except ValueError:
                # Preserve resumable data. The run and attempt retain the failure category.
                pass
            else:
                fields.append("checkpoint")
        run.save(update_fields=fields)
        JobAttempt.objects.filter(run=run, number=run.attempt, status="RUNNING").update(
            status=run.status, finished_at=now, error_category=run.error_category)
        if succeeded:
            fields = {"last_success_at": now}
            if last_success_data_date is not None:
                fields["last_success_data_date"] = last_success_data_date
            JobDefinition.objects.filter(pk=run.definition_id).update(**fields)
        assert_fence(context.token)
    return run_short_write(finish, idempotent=True, max_attempts=3)


def finish_outcome(context, outcome):
    return finish_run(context, succeeded=outcome.complete, latest_source_as_of=outcome.latest_source_as_of,
                      last_success_data_date=outcome.last_success_data_date)


class LeaseFenceExecutor:
    """Execute a claimed attempt using the existing lease and version checks."""

    def __init__(self, *, write=None):
        self.write = write

    def claim(self, definition_id, slot, token, *, begin=None, **options):
        claim = begin if begin is not None else begin_run
        return self._persist(lambda: claim(definition_id, slot, token, **options))

    def execute(self, context, handler, *, after=None, handler_stage=nullcontext,
                finish_stage=nullcontext, invalid=None):
        with handler_stage():
            outcome = handler(context)
        if after is not None:
            after()
        if not isinstance(outcome, JobOutcome) or invalid is None and type(outcome.complete) is not bool:
            raise invalid or IncompleteRun('Handler did not explicitly attest completeness.')
        with finish_stage():
            self._persist(lambda: finish_outcome(context, outcome))
        return outcome

    def fail(self, context, error, category, *, only_running=False, finish_stage=nullcontext):
        if only_running and not JobRun.objects.filter(pk=context.ref.run_id, status='RUNNING').exists():
            return
        with finish_stage():
            self._persist(lambda: finish_run(context, succeeded=False, error_category=category, error=error))

    def _persist(self, callback):
        return callback() if self.write is None else self.write(callback)


def recover_interrupted(token):
    """Only a fresh live owner can close old attempts; committed batches survive."""
    def recover():
        assert_fence(token)
        runs = JobRun.objects.filter(status="RUNNING").exclude(owner=token.owner, fencing_generation=token.generation)
        now = timezone.now()
        ids = list(runs.values_list("id", flat=True)[:100])
        JobAttempt.objects.filter(run_id__in=ids, status="RUNNING").update(status="FAILED", finished_at=now, error_category="INTERRUPTED")
        return runs.filter(pk__in=ids).update(status="FAILED", finished_at=now, error_category="INTERRUPTED")
    return run_short_write(recover, idempotent=True, max_attempts=3)


def reconcile_slots(token, *, now=None, startup=True, job_keys=None):
    """At most one run per definition per scan; arithmetic coalesces old slots.

    A SKIPPED/QUEUED record carries the count of omitted earlier slots; no massive
    historical backfill. Each job owns a short transaction, giving other writers
    a boundary between jobs. The latest slot may be retried only under its original
    configuration/version; a changed policy never silently rebinds old work.
    """
    now = now or timezone.now()
    count = 0
    definitions = JobDefinition.objects.filter(enabled=True)
    if job_keys is not None:
        definitions = definitions.filter(job_key__in=job_keys)
    for job_id in definitions.values_list("id", flat=True):
        def reconcile():
            assert_fence(token)
            job = JobDefinition.objects.get(pk=job_id)
            base = job.next_slot or job.start_at
            if not job.enabled or base > now:
                return 0
            omitted = int((now - base).total_seconds()) // job.interval_seconds
            slot = base + timedelta(seconds=omitted * job.interval_seconds)
            skipped = (startup and job.missed_policy == "SKIP") or (now - slot).total_seconds() > job.misfire_grace_seconds
            JobRun.objects.get_or_create(definition=job, scheduled_slot=slot, defaults={
                "config_version": job.config_version, "version_bindings": job.version_bindings,
                "coalesced_slots": omitted, "status": "SKIPPED" if skipped else "QUEUED",
                "error_category": "MISSED_SLOT" if skipped else "", "finished_at": now if skipped else None})
            job.next_slot = slot + timedelta(seconds=job.interval_seconds)
            job.save(update_fields=["next_slot"])
            return 1
        count += run_short_write(reconcile, idempotent=True, max_attempts=3)
    return count


def reconcile_pending(definition_id, token, *, startup=False, run_id=None):
    """Bounded reconciliation of persisted pending evidence before selection.

    A version change closes automatic recovery without changing the old binding,
    checkpoint, committed counts or attempt evidence. A newer slot is independent.
    """
    def reconcile():
        assert_fence(token)
        job = JobDefinition.objects.get(pk=definition_id)
        pending = JobRun.objects.filter(definition=job, scheduled_slot__lte=timezone.now(),
            status__in=["QUEUED", "FAILED"]).exclude(error_category="VERSION_CHANGED")
        if run_id is not None:
            pending = pending.filter(pk=run_id)
        changed = 0
        now = timezone.now()
        for run in pending.order_by("scheduled_slot")[:100]:
            try:
                if (run.config_version != job.config_version or any(
                        run.version_bindings.get(key) != version for key, version in job.version_bindings.items())):
                    raise VersionChanged("Persisted run versions differ from its current definition.")
                _versions(run.version_bindings)
            except VersionChanged:
                run.status = "FAILED" if run.attempt else "SKIPPED"
                run.error_category = "VERSION_CHANGED"
                if run.finished_at is None:
                    run.finished_at = timezone.now()
                run.save(update_fields=["status", "error_category", "finished_at"])
                changed += 1
                continue
            if (run.status == "QUEUED" and not JobBatch.objects.filter(run=run).exists()
                    and ((now - run.scheduled_slot).total_seconds() > job.misfire_grace_seconds
                        or (startup and job.missed_policy == "SKIP"))):
                run.status, run.error_category, run.finished_at = "SKIPPED", "MISSED_SLOT", now
                run.save(update_fields=["status", "error_category", "finished_at"])
                changed += 1
        assert_fence(token)
        return changed
    return run_short_write(reconcile, idempotent=True, max_attempts=3)


def verify_scheduler_database(*, component="scheduler"):
    if connections['default'].vendor == 'postgresql':
        from pam.config.postgresql_preflight import verify_limited_database, verify_local_database
        from pam.core.postgresql_diagnostics import Diagnostic

        with Diagnostic("scheduler", component).stage("admission"):
            require_scheduler_enabled()
        check = verify_limited_database if getattr(settings, 'PAM_PG_PRODUCTION', False) else verify_local_database
        check(component=component)
    else:
        require_scheduler_enabled()


class SchedulerRuntime:
    """No listeners or web hooks. Handlers are explicitly registered reviewed code."""
    interval_job_keys = None
    def __init__(self, *, handlers=None, ttl_seconds=30, heartbeat_seconds=5, log_path=None):
        from .health import StorageHealth, configure_logging
        if type(heartbeat_seconds) is not int or not 1 <= heartbeat_seconds < ttl_seconds / 2:
            raise ValueError("Heartbeat must be shorter than half the lease TTL.")
        self.handlers = dict(handlers or {})
        self.ttl_seconds, self.heartbeat_seconds = ttl_seconds, heartbeat_seconds
        self.scheduler = BlockingScheduler(timezone="UTC", jobstores={"default": MemoryJobStore()},
            executors={"default": ThreadPoolExecutor(max_workers=1),
                       "market": ThreadPoolExecutor(max_workers=1)},
            job_defaults={"max_instances": 1, "coalesce": True, "misfire_grace_time": 120})
        self.logger = configure_logging(path=log_path)
        self.storage = StorageHealth()
        self.token = None
        self._lock = None
        self._stop = threading.Event()
        self._heartbeat_thread = None
        self._heartbeat_failure = None

    @staticmethod
    def _executor(job):
        from .collection_schedule import JOB_LANES
        from pam.config.trial_sources import SOURCE_JOB_KEYS

        for key in (job.job_key, job.handler_key):
            if (key in SOURCE_JOB_KEYS or key == 'market-data-retention'
                    or key in JOB_LANES and JOB_LANES[key] != 'valuation'):
                return 'market'
        return 'default'

    def prepare(self):
        from .health import log_event
        from pathlib import Path
        verify_scheduler_database()
        db = connections["default"]
        if db.vendor == "sqlite" and (Path(db.settings_dict["NAME"]).absolute().parent / "RESTORE_DISABLED.json").exists():
            raise LeaseUnavailable("An isolated restore cannot run scheduled jobs.")
        # DB must exist and migrations must have been explicitly applied by the
        # operator; startup never creates/migrates a database.
        try:
            self._acquire_lease(db, self.storage.write)
            self._prepare_definitions()
            self._recover_attempts(self.storage.write)
            self.storage.write(lambda: reconcile_slots(self.token, job_keys=self.interval_job_keys))
            for job in self._interval_definitions():
                identifier(job.job_key)
                if job.handler_key not in self.handlers:
                    # Unknown handlers produce no false collector/source success.
                    log_event(self.logger, "handler_unavailable", job_key=job.job_key, error_category="UNKNOWN_HANDLER")
                self.scheduler.add_job(self._tick, "interval", seconds=job.interval_seconds, executor=self._executor(job),
                    start_date=job.next_slot or job.start_at, id=job.job_key, args=[job.id],
                    max_instances=1, coalesce=True, misfire_grace_time=job.misfire_grace_seconds)
        except BaseException:
            self.close()
            raise

    def _acquire_lease(self, db, write):
        lock = ProcessLock.for_connection(db)
        lock.__enter__()
        self._lock = lock
        self.token = write(lambda: acquire(uuid.uuid4().hex, ttl_seconds=self.ttl_seconds))
        write(lambda: heartbeat(self.token, ttl_seconds=self.ttl_seconds))

    def _recover_attempts(self, write):
        while write(lambda: recover_interrupted(self.token)):
            pass

    def _prepare_definitions(self):
        """An explicitly selected runtime can prepare its own definitions under the lease."""

    def _interval_definitions(self):
        definitions = JobDefinition.objects.filter(enabled=True)
        if self.interval_job_keys is not None:
            definitions = definitions.filter(job_key__in=self.interval_job_keys)
        return definitions

    def _heartbeat(self):
        from .health import log_event
        close_old_connections()
        last_success = monotonic()
        retrying_lock = False
        try:
            while not self._stop.wait(self.heartbeat_seconds):
                try:
                    started = monotonic()
                    recovering = retrying_lock and self.storage.category == 'DB_LOCKED'
                    self.storage.write(lambda: heartbeat(self.token, ttl_seconds=self.ttl_seconds,
                        status="HEALTHY" if recovering or self.storage.category == "HEALTHY" else "DEGRADED"))
                    if recovering and self.storage.category == 'DB_LOCKED':
                        self.storage.category = 'HEALTHY'
                    retrying_lock = False
                    last_success = started
                except Exception as exc:
                    category = self.storage.classify(exc)
                    if category == 'DB_LOCKED' and monotonic() + self.heartbeat_seconds < last_success + self.ttl_seconds:
                        retrying_lock = True
                        log_event(self.logger, 'heartbeat_failed', error_category=category, status='DEFERRED')
                        continue
                    self._heartbeat_failure = category
                    log_event(self.logger, "heartbeat_failed", error_category=category)
                    self._stop.set()
                    if self.scheduler.running:
                        self.scheduler.shutdown(wait=False)
                    break
        finally:
            connections.close_all()

    def _tick(self, definition_id):
        from .health import log_event
        if self._stop.is_set():
            return
        close_old_connections()
        try:
            self.storage.write(lambda: reconcile_slots(self.token, startup=False, job_keys=self.interval_job_keys))
            self._execute_pending(definition_id)
        except Exception as exc:
            log_event(self.logger, "scheduler_write_failed", error_category=self.storage.classify(exc))
        finally:
            connections.close_all()

    def _execute_pending(self, definition_id, *, startup=False):
        from .health import log_event
        job = JobDefinition.objects.get(pk=definition_id)
        handler = self.handlers.get(job.handler_key)
        if handler is None:
            return
        self.storage.write(lambda: reconcile_pending(definition_id, self.token, startup=startup))
        # Only the most recent eligible interrupted/queued slot, at most one per
        # tick; retries are bounded by max_attempts in begin_run.
        pending = JobRun.objects.filter(definition=job, scheduled_slot__lte=timezone.now(),
            config_version=job.config_version, status__in=["QUEUED", "FAILED"],
            attempt__lt=job.max_attempts).exclude(error_category="VERSION_CHANGED")
        # Eligibility cannot rely only on the first bounded reconciliation page:
        # later expired rows are deferred, never executed while awaiting marking.
        pending = pending.filter(~Q(status="QUEUED") | Q(batches__isnull=False)
            | Q(scheduled_slot__gte=timezone.now()-timedelta(seconds=job.misfire_grace_seconds))).distinct()
        if startup and job.missed_policy == "SKIP":
            pending = pending.filter(~Q(status="QUEUED") | Q(batches__isnull=False))
        resume = pending.filter(status="FAILED").filter(Q(error_category="INTERRUPTED") | Q(batches__isnull=False)).distinct().order_by("scheduled_slot").first()
        run = resume or pending.order_by("-scheduled_slot").first()
        if run is None:
            return
        started = monotonic()
        executor = LeaseFenceExecutor(write=self.storage.write)
        try:
            context = executor.claim(job.id, run.scheduled_slot, self.token, versions=run.version_bindings,
                                     check_schedule=True, startup=startup)
        except (VersionChanged, RunUnavailable) as exc:
            # An operator may advance versions before the writer lock is acquired.
            # Recheck this exact still-pending run under the fence;
            # earlier valid rows must not hide it behind a bounded page.
            # Persist recovery refusal and defer to the next tick;
            # one obsolete run must not terminate the entire startup process.
            self.storage.write(lambda: reconcile_pending(definition_id, self.token, startup=startup, run_id=run.id))
            log_event(self.logger, "job_failed", job_key=job.job_key, run_id=str(run.id),
                error_category=self.storage.classify(exc), elapsed_ms=int((monotonic() - started) * 1000))
            return
        log_event(self.logger, "job_started", job_key=job.job_key, run_id=str(run.id), attempt=context.ref.attempt)
        try:
            outcome = executor.execute(context, handler)
            log_event(self.logger, "job_finished", job_key=job.job_key, run_id=str(run.id),
                status="SUCCEEDED" if outcome.complete else "FAILED", elapsed_ms=int((monotonic() - started) * 1000))
        except Exception as exc:
            category = self.storage.classify(exc)
            log_event(self.logger, "job_failed", job_key=job.job_key, run_id=str(run.id),
                error_category=category, elapsed_ms=int((monotonic() - started) * 1000))
            try:
                executor.fail(context, exc, category)
            except Exception as finish_error:
                log_event(self.logger, "job_finish_failed", run_id=str(run.id), error_category=self.storage.classify(finish_error))

    def _start_heartbeat(self):
        self._heartbeat_thread = threading.Thread(target=self._heartbeat, name="scheduler-heartbeat", daemon=True)
        self._heartbeat_thread.start()

    def _market_startup(self, definition_id):
        from .health import log_event
        close_old_connections()
        try:
            if not self._stop.is_set():
                self._execute_pending(definition_id, startup=True)
        except Exception as exc:
            log_event(self.logger, "scheduler_write_failed", error_category=self.storage.classify(exc))
        finally:
            connections.close_all()

    def run(self, *, once=False):
        if self.token is None:
            self.prepare()
        self._start_heartbeat()
        try:
            for job in self._interval_definitions():
                if self._stop.is_set():
                    break
                if not once and self._executor(job) == 'market':
                    # Same single worker as periodic market ticks: no concurrent
                    # startup/interval claims for the same definition.
                    self.scheduler.add_job(self._market_startup, 'date', args=[job.id],
                                           executor='market', misfire_grace_time=None)
                else:
                    self._execute_pending(job.id, startup=True)
            if not once and not self._stop.is_set():
                self.scheduler.start()
        finally:
            self.close()
        self._raise_heartbeat_failure()

    def _raise_heartbeat_failure(self):
        if self._heartbeat_failure is not None:
            raise RuntimeError(f"SCHEDULER_HEARTBEAT_{self._heartbeat_failure}")

    def close(self):
        from .health import log_event
        self._stop.set()
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
        if self._heartbeat_thread is not None and self._heartbeat_thread is not threading.current_thread():
            self._heartbeat_thread.join(timeout=self.heartbeat_seconds + 1)
        if self.token is not None:
            try:
                release(self.token)
            except Exception as exc:
                log_event(self.logger, "lease_release_failed", error_category=self.storage.classify(exc))
            self.token = None
        if self._lock is not None:
            self._lock.__exit__(None, None, None)
            self._lock = None
