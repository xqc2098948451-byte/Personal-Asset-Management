"""Bounded, value-free PostgreSQL diagnostics for stderr and systemd."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
import re
import socket
import subprocess
import sys
from time import monotonic
from uuid import UUID, uuid4


SQLSTATE = re.compile(r"[0-9A-Z]{5}")
TRANSACTION_TAG = re.compile(r"pam:([a-z][a-z0-9_]{0,23}):([0-9a-f]{32})")
SESSION_NAMES = frozenset({"pam-web", "pam-scheduler", "pam-collection", "pam-display",
                           "pam-backup", "pam-reference", "pam-observer", "pam-runtime"})
REASONS = {
    "40001": "SERIALIZATION_FAILURE", "40P01": "DEADLOCK", "55P03": "LOCK_TIMEOUT",
    "57014": "QUERY_CANCELLED", "28P01": "AUTHENTICATION_REJECTED",
    "42501": "INSUFFICIENT_PRIVILEGE", "25006": "READ_ONLY_TRANSACTION",
    "53100": "DISK_FULL", "53200": "OUT_OF_MEMORY", "53300": "CONNECTION_LIMIT",
    "57P01": "SERVER_SHUTDOWN", "57P03": "SERVER_STARTING", "58030": "DATABASE_IO",
}


def _worker_journal(line):
    # Collection subprocess stdout/stderr are discarded by their supervisor.
    # Only this already-sanitized event goes directly to the journal socket.
    payload = ("SYSLOG_IDENTIFIER=pam-postgresql\nPRIORITY=5\nMESSAGE=" + line + "\n").encode("ascii")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as journal:
            journal.setblocking(False)
            journal.sendto(payload, "/run/systemd/journal/socket")
    except OSError:
        pass


def _collection_run_id():
    packet = os.environ.get("PAM_COLLECTION_RUN", "")
    if not packet or len(packet) > 512:
        return None
    try:
        return str(UUID(json.loads(packet)["run_id"]))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def database_sqlstate(error):
    for candidate in (error, getattr(error, "__cause__", None)):
        value = getattr(candidate, "sqlstate", None)
        if type(value) is str and SQLSTATE.fullmatch(value):
            return value
    return None


def database_reason(sqlstate):
    if sqlstate in REASONS:
        return REASONS[sqlstate]
    if sqlstate:
        if sqlstate.startswith("08"):
            return "CONNECTION_FAILURE"
        if sqlstate.startswith("23"):
            return "CONSTRAINT_REJECTED"
        return "DATABASE_ERROR"
    return "CHECK_FAILED"


class Diagnostic:
    def __init__(self, operation, component):
        self.operation, self.component = operation, component
        self.operation_id = uuid4().hex

    @property
    def transaction_tag(self):
        tag = f"pam:{self.operation}:{self.operation_id}"
        if TRANSACTION_TAG.fullmatch(tag) is None:
            raise ValueError("Invalid PostgreSQL transaction diagnostic tag.")
        return tag

    def emit(self, phase, state, *, elapsed_ms=None, error=None, attempt=None,
             backend_pid=None, blocker=None):
        event = dict(event="pam_postgresql", at=datetime.now(timezone.utc).isoformat(),
                     operation=self.operation, component=self.component, operation_id=self.operation_id,
                     phase=phase, state=state)
        if elapsed_ms is not None:
            event["elapsed_ms"] = elapsed_ms
        if attempt is not None:
            event["attempt"] = attempt
        if backend_pid is not None:
            event["backend_pid"] = backend_pid
        if blocker is not None:
            event["blocker_pid"] = blocker[0]
            name = blocker[1] or ""
            tag = TRANSACTION_TAG.fullmatch(name)
            if tag is not None:
                event["blocker_operation"], event["blocker_operation_id"] = tag.groups()
            elif name in SESSION_NAMES:
                event["blocker_session"] = name
        if error is not None:
            sqlstate = database_sqlstate(error)
            if sqlstate is not None:
                event["sqlstate"] = sqlstate
            child_error = error.__cause__ if isinstance(error.__cause__, subprocess.SubprocessError) else error
            if isinstance(child_error, subprocess.TimeoutExpired):
                event["reason"] = "SUBPROCESS_TIMEOUT"
            elif isinstance(child_error, subprocess.CalledProcessError):
                event["reason"] = "SUBPROCESS_EXIT"
                event["exit_code"] = child_error.returncode
            else:
                event["reason"] = database_reason(sqlstate)
        run_id = _collection_run_id()
        if run_id is not None:
            event["run_id"] = run_id
        line = json.dumps(event, separators=(",", ":"))
        if os.name == "posix" and run_id is not None:
            _worker_journal(line)
        try:
            sys.stderr.write(line + "\n")
            sys.stderr.flush()
        except (OSError, ValueError):
            # Logging must not mask an operation failure or change its result.
            pass

    @contextmanager
    def stage(self, phase):
        self.emit(phase, "START")
        started = monotonic()
        try:
            yield
        except Exception as error:
            self.emit(phase, "FAILED", error=error, elapsed_ms=int((monotonic() - started) * 1000))
            raise
        else:
            self.emit(phase, "OK", elapsed_ms=int((monotonic() - started) * 1000))
