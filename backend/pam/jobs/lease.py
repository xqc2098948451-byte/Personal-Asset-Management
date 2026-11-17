"""Scheduler process lock, durable CAS lease and monotonically increasing fencing."""

from dataclasses import dataclass
from datetime import timedelta
import os
from pathlib import Path
import re

from django.conf import settings
from django.db import connection
from django.db.models import F
from django.utils import timezone

from pam.core.transactions import lock_transaction_writes, run_short_write
from pam.core.values import INT64_MAX
from .models import SchedulerLease, SchedulerHeartbeat

POSTGRESQL_SCHEDULER_LOCK = 734091729156225714


class LeaseUnavailable(RuntimeError):
    pass


class FenceLost(RuntimeError):
    pass


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", value):
        raise ValueError("Invalid operational identifier.")
    return value


def _ttl(seconds):
    if type(seconds) is not int or not 2 <= seconds <= 300:
        raise ValueError("Lease TTL must be between 2 and 300 seconds.")
    return seconds


@dataclass(frozen=True)
class FencingToken:
    owner: str
    generation: int


def assert_fence(token):
    if not connection.in_atomic_block:
        raise ValueError("Fencing must be checked in the publishing transaction.")
    lock_transaction_writes()
    check_fence(token)


def check_fence(token):
    """Read the live lease. Publication callers must use assert_fence."""
    if not isinstance(token, FencingToken) or not SchedulerLease.objects.filter(
            pk=1, owner=token.owner, generation=token.generation, expires_at__gt=timezone.now()).exists():
        raise FenceLost("Scheduler fence is no longer valid.")


def acquire(owner, *, ttl_seconds=30):
    identifier(owner)
    _ttl(ttl_seconds)
    def claim():
        now = timezone.now()
        lease, _ = SchedulerLease.objects.get_or_create(pk=1, defaults={"owner": "", "expires_at": now})
        changed = SchedulerLease.objects.filter(pk=1, generation=lease.generation, generation__lt=INT64_MAX,
            expires_at__lte=now).update(owner=owner, generation=F("generation") + 1,
            expires_at=now + timedelta(seconds=ttl_seconds), heartbeat_at=None)
        if changed != 1:
            raise LeaseUnavailable("Scheduler lease is already held or exhausted.")
        return FencingToken(owner, lease.generation + 1)
    return run_short_write(claim, idempotent=True, max_attempts=3)


def heartbeat(token, *, ttl_seconds=30, status="HEALTHY"):
    _ttl(ttl_seconds)
    if status not in {"HEALTHY", "DEGRADED"}:
        raise ValueError("Invalid heartbeat status.")
    def beat():
        assert_fence(token)
        now = timezone.now()
        changed = SchedulerLease.objects.filter(pk=1, owner=token.owner, generation=token.generation,
            expires_at__gt=now).update(expires_at=now + timedelta(seconds=ttl_seconds), heartbeat_at=now)
        if changed != 1:
            raise FenceLost("Lease expired during heartbeat.")
        SchedulerHeartbeat.objects.update_or_create(lease_id=1, defaults={"owner": token.owner,
            "generation": token.generation, "observed_at": now, "status": status})
    return run_short_write(beat, idempotent=True, max_attempts=3, operation="scheduler_heartbeat")


def release(token):
    def relinquish():
        SchedulerLease.objects.filter(pk=1, owner=token.owner, generation=token.generation).update(expires_at=timezone.now())
    return run_short_write(relinquish, idempotent=True, max_attempts=3)


def require_scheduler_enabled():
    if connection.vendor == "postgresql" and getattr(settings, "PAM_PG_SCHEDULER_ENABLED", False) is not True:
        raise LeaseUnavailable("PostgreSQL scheduler requires explicit runtime admission.")


class ProcessLock:
    """OS-held byte/flock lock; a killed process releases it without deleting history."""
    def __init__(self, path):
        self.path = Path(path)
        self._file = None

    @classmethod
    def for_database(cls, database):
        database = Path(database).resolve(strict=True)
        return cls(database.with_name(database.name + ".scheduler.lock"))

    @classmethod
    def for_connection(cls, db):
        if db.vendor == "postgresql":
            return _PostgreSQLProcessLock(db)
        return cls.for_database(db.settings_dict["NAME"])

    def __enter__(self):
        if self._file is not None:
            raise LeaseUnavailable("Process lock is already held.")
        file = self.path.open("a+b")
        try:
            file.seek(0, os.SEEK_END)
            if file.tell() == 0:
                file.write(b"\0")
                file.flush()
            file.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            raise LeaseUnavailable("Another scheduler holds the process lock.") from None
        self._file = file
        return self

    def __exit__(self, *args):
        if self._file is not None:
            if os.name == "nt":
                import msvcrt
                self._file.seek(0)
                msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file.fileno(), fcntl.LOCK_UN)
            self._file.close()
            self._file = None


class _PostgreSQLProcessLock:
    """Hold a DB-scoped session lock on a dedicated connection outside the ORM."""
    def __init__(self, db):
        self._db = db
        self._session = None

    def __enter__(self):
        if self._session is not None:
            raise LeaseUnavailable("Process lock is already held.")
        with self._db.wrap_database_errors:
            session = self._db.Database.connect(**self._db.get_connection_params())
        try:
            session.autocommit = True
            with self._db.wrap_database_errors, session.cursor() as cursor:
                cursor.execute("SELECT pg_catalog.pg_try_advisory_lock(%s)", (POSTGRESQL_SCHEDULER_LOCK,))
                if not cursor.fetchone()[0]:
                    raise LeaseUnavailable("Another scheduler holds the process lock.")
        except BaseException:
            session.close()
            raise
        self._session = session
        return self

    def __exit__(self, *args):
        if self._session is not None:
            self._session.close()
            self._session = None
