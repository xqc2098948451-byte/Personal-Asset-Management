"""Private health data and allowlisted structured logs; no public health API."""

from dataclasses import dataclass
from datetime import timedelta
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sqlite3
import sys
import time

from django.db import OperationalError, connection
from django.utils import timezone

from pam.core.errors import PersistenceBusy
from pam.core.transactions import run_short_write
from .lease import FenceLost, identifier
from .models import JobRun, MaintenanceRecord, SchedulerHeartbeat, SchedulerLease


class JobFailure(RuntimeError):
    """Closed operational category; upstream exception text is never persisted."""
    def __init__(self, category):
        identifier(category)
        if len(category) > 32 or category != category.upper():
            raise ValueError('Invalid closed job failure category.')
        self.category = category
        super().__init__(category)


class StorageHealth:
    def __init__(self):
        self.category = "HEALTHY"
        self.last_write_elapsed_ms = None

    def classify(self, error):
        if isinstance(error, JobFailure):
            return error.category
        if isinstance(error, PersistenceBusy):
            return "DB_LOCKED"
        sqlstate = getattr(error.__cause__, "sqlstate", None)
        if sqlstate in {"55P03", "40P01", "40001"}:
            return "DB_LOCKED"
        if sqlstate == "53100":
            return "DISK_FULL"
        if sqlstate in {"25006", "42501", "58030"}:
            return "DB_IO_ERROR"
        code = getattr(error.__cause__, "sqlite_errorcode", None)
        if code is not None:
            code &= 0xFF
            if code == sqlite3.SQLITE_FULL:
                return "DISK_FULL"
            if code in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                return "DB_LOCKED"
            if code in {sqlite3.SQLITE_READONLY, sqlite3.SQLITE_PERM, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN}:
                return "DB_IO_ERROR"
        if isinstance(error, FenceLost):
            return "FENCE_LOST"
        if isinstance(error, OSError):
            return "IO_ERROR"
        if isinstance(error, OperationalError):
            return "DB_ERROR"
        # Exception text/arguments contain raw source responses and secrets.
        from .scheduler import IncompleteRun, RunUnavailable, VersionChanged
        if isinstance(error, VersionChanged):
            return "VERSION_CHANGED"
        if isinstance(error, IncompleteRun):
            return "INCOMPLETE"
        if isinstance(error, RunUnavailable):
            return "RUN_UNAVAILABLE"
        return "JOB_ERROR"

    def write(self, operation):
        started = time.monotonic()
        try:
            return operation()
        except Exception as exc:
            category = self.classify(exc)
            if category in {"DB_LOCKED", "DISK_FULL", "DB_IO_ERROR", "DB_ERROR", "IO_ERROR", "FENCE_LOST"}:
                self.category = category
            raise
        finally:
            self.last_write_elapsed_ms = round((time.monotonic() - started) * 1000)


@dataclass(frozen=True)
class HealthSummary:
    database: str
    scheduler: str
    maintenance: str
    last_maintenance: dict | None
    last_run: dict | None
    database_bytes: int | None
    write_elapsed_ms: int | None


def read_health(*, storage=None, heartbeat_deadline_seconds=15):
    if type(heartbeat_deadline_seconds) is not int or not 1 <= heartbeat_deadline_seconds <= 300:
        raise ValueError("Invalid heartbeat deadline.")
    storage = storage or StorageHealth()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        lease = SchedulerLease.objects.filter(pk=1).first()
        beat = SchedulerHeartbeat.objects.filter(lease_id=1).first()
        scheduler = "UNKNOWN"
        if lease is not None:
            now = timezone.now()
            healthy = (lease.expires_at > now and beat is not None and beat.owner == lease.owner
                and beat.generation == lease.generation and beat.observed_at >= now - timedelta(seconds=heartbeat_deadline_seconds)
                and beat.status == "HEALTHY" and storage.category == "HEALTHY")
            scheduler = "HEALTHY" if healthy else "DEGRADED"
        maintenance = MaintenanceRecord.objects.order_by("-occurred_at").first()
        latest = JobRun.objects.order_by("-scheduled_slot").first()
        last_run = None if latest is None else {
            "run_id": str(latest.id), "job_key": latest.definition.job_key, "status": latest.status,
            "scheduled_slot": latest.scheduled_slot.isoformat(), "started_at": latest.started_at.isoformat() if latest.started_at else None,
            "finished_at": latest.finished_at.isoformat() if latest.finished_at else None,
            "error_category": latest.error_category or None, "counts": latest.result or None,
            "checkpoint": latest.checkpoint or None, "version_bindings": latest.version_bindings,
        }
        if connection.vendor == 'postgresql':
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_database_size(current_database())")
                size = cursor.fetchone()[0]
        else:
            try:
                size = Path(connection.settings_dict["NAME"]).stat().st_size
            except OSError:
                size = None
        return HealthSummary(storage.category, scheduler,
            "UNKNOWN" if latest is None else ("WARNING" if latest.status == "FAILED" else latest.status),
            None if maintenance is None else {"event": maintenance.event, "release_ref": maintenance.release_ref,
                "occurred_at": maintenance.occurred_at.isoformat()}, last_run, size, storage.last_write_elapsed_ms)
    except (OperationalError, OSError) as exc:
        return HealthSummary(storage.classify(exc), "UNKNOWN", "UNKNOWN", None, None, None, storage.last_write_elapsed_ms)


def record_maintenance(*, release_ref, event, occurred_at):
    identifier(release_ref)
    if event not in {"MANUAL_MAINTENANCE", "RELEASE", "RECOVERY"} or timezone.is_naive(occurred_at):
        raise ValueError("Maintenance requires an explicit event and aware timestamp.")
    return run_short_write(lambda: MaintenanceRecord.objects.create(release_ref=release_ref, event=event, occurred_at=occurred_at))


EVENTS = {"job_failed", "job_started", "job_finished", "job_finish_failed", "heartbeat_failed",
    "scheduler_write_failed", "handler_unavailable", "lease_release_failed", "scheduler_stopped",
    "formal_collection_deferred"}
FIELDS = {"run_id", "job_key", "source_id", "attempt", "status", "error_category", "elapsed_ms"}


def configure_logging(*, path=None, stream=None):
    logger = logging.getLogger("pam.jobs." + str(id(stream) if stream is not None else id(path)))
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for old in logger.handlers[:]:
        logger.removeHandler(old)
        old.close()
    handler = (RotatingFileHandler(path, maxBytes=1048576, backupCount=3, encoding="utf-8")
        if path is not None else logging.StreamHandler(stream or sys.stdout))
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    return logger


def log_event(logger, event, **fields):
    if event not in EVENTS:
        raise ValueError("Unknown structured log event.")
    safe = {key: value for key, value in fields.items() if key in FIELDS and type(value) in {str, int, float, bool}}
    safe.update(event=event, timestamp=timezone.now().isoformat())
    logger.info(json.dumps(safe, allow_nan=False, separators=(",", ":")))
