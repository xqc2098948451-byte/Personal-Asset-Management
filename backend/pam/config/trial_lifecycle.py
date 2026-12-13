"""Database-independent, immutable calendar-month start and stop boundary."""
from calendar import monthrange
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .trial_profile import closed, digest, private_bytes, strict_json

REQUIRED_GATES = ('TRIAL_G1_RELEASE', 'TRIAL_G2_RUNTIME', 'TRIAL_G3_SOURCES',
    'TRIAL_G4_PERSISTENCE', 'TRIAL_G5_LOCAL_RESTORE', 'TRIAL_G6_UI', 'TRIAL_G7_FAULTS')
SHANGHAI = timezone(timedelta(hours=8), 'Asia/Shanghai')


def shanghai_day_iso(instant):
    return instant.astimezone(SHANGHAI).date().isoformat()


@dataclass(frozen=True)
class LifetimeWindow:
    starts_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class StopRequest:
    marker_written: bool
    stop_requested: bool


def calendar_month_end(start_utc, *, zone='Asia/Shanghai'):
    if start_utc.utcoffset() is None or zone != 'Asia/Shanghai':
        raise ValueError('Aware Asia/Shanghai trial clock required.')
    start = start_utc.astimezone(SHANGHAI)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    end = start.replace(year=year, month=month, day=min(start.day, monthrange(year, month)[1]))
    return end.astimezone(timezone.utc)


def atomic_private_json(path, record):
    atomic_private_bytes(path, json.dumps(record, sort_keys=True, separators=(',', ':')).encode())


def atomic_private_bytes(path, data):
    path = Path(path)
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Refuse symlink output.')
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            os.chmod(temporary, 0o600)
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _window(profile, record):
    if getattr(profile, 'schema_version', 1) == 2:
        from .trial_v2 import lifetime_window
        return lifetime_window(profile, record)
    closed(record, 'schema_version profile test_root profile_sha256 scope_sha256 rc_manifest_sha256 acceptance_evidence_sha256 owner_decision_sha256 starts_at expires_at timezone state')
    for key in ('profile_sha256', 'scope_sha256', 'rc_manifest_sha256', 'acceptance_evidence_sha256', 'owner_decision_sha256'):
        digest(record[key])
    if (type(record['schema_version']) is not int or record['schema_version'] != 2 or record['profile'] != 'TRIAL_MONTH_V1'
        or record['test_root'] != str(profile.test_root) or record['scope_sha256'] != profile.scope_sha256
        or record['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or record['owner_decision_sha256'] != profile.authority['owner_decision_sha256']
        or record['timezone'] != 'Asia/Shanghai' or record['state'] != 'RUNNING'):
        raise ValueError('Trial lifetime binding rejected.')
    start, end = (datetime.fromisoformat(record[key]) for key in ('starts_at', 'expires_at'))
    if start.utcoffset() != timedelta(0) or end.utcoffset() != timedelta(0) or end != calendar_month_end(start):
        raise ValueError('Trial end must be the exact next calendar month.')
    if not timedelta(0) < end - start <= timedelta(days=31):
        raise ValueError('Trial elapsed hard bound exceeded.')
    return LifetimeWindow(start, end)


def validate_trial_lifetime(profile, record, *, now, allow_expired=False):
    window = _window(profile, record)
    start_record = strict_json(private_bytes(profile.config_root / 'trial-start.json'))
    if record != start_record:
        raise ValueError('Immutable trial start event mismatch.')
    if now.utcoffset() is None or now < window.starts_at or (not allow_expired and now >= window.expires_at):
        raise ValueError('Trial lifetime expired or has not started.')
    return window


def _acceptance_hash(profile, evidence, *, now=None):
    if getattr(profile, 'schema_version', 1) == 2:
        from .trial_v2 import validate_admission
        return validate_admission(profile, evidence, now=now or datetime.now(timezone.utc))
    closed(evidence, 'schema_version kind scope_sha256 rc_manifest_sha256 owner_decision_sha256 gates formal_gate5 formal_gate6 formal_gate7 production_authorized')
    if (evidence['schema_version'] != 1 or evidence['kind'] != 'TrialAcceptanceEvidenceV1'
        or evidence['scope_sha256'] != profile.scope_sha256 or evidence['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or evidence['owner_decision_sha256'] != profile.authority['owner_decision_sha256']
        or evidence['formal_gate5'] != 'BLOCKED_INDEPENDENT_COPY' or evidence['formal_gate6'] != 'NOT_FORMALLY_PASSED'
        or evidence['formal_gate7'] != 'NOT_FORMALLY_PASSED' or evidence['production_authorized'] is not False
        or type(evidence['gates']) is not dict or set(evidence['gates']) != set(REQUIRED_GATES)):
        raise ValueError('Required trial acceptance is incomplete or unbound.')
    from .trial_evidence import validate_gate_receipts
    validate_gate_receipts(profile, evidence['gates'], now=now or datetime.now(timezone.utc))
    return sha256(json.dumps(evidence, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def commit_trial_start(profile, acceptance_evidence, *, clock):
    from .trial_profile import load_trial_profile
    current = load_trial_profile(profile.config_root, profile.test_root, now=clock())
    if current.scope_sha256 != profile.scope_sha256 or current.profile_sha256 != profile.profile_sha256:
        raise ValueError('Trial profile changed before admission.')
    if getattr(profile, 'schema_version', 1) == 2:
        from .trial_profile import assert_trial_operation_allowed
        assert_trial_operation_allowed(profile, operation='start', now=clock())
    acceptance_hash = _acceptance_hash(profile, acceptance_evidence, now=clock())
    marker = profile.config_root / 'STOP_REQUESTED'
    if marker.exists() or marker.is_symlink():
        raise ValueError('Trial STOP requested.')
    target = profile.config_root / 'trial-start.json'
    # A retained lock after interruption fails closed; never invent a later S.
    lock = profile.config_root / 'trial-start.lock'
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.close(descriptor)
        if target.exists():
            record = strict_json(private_bytes(target))
            window = _window(profile, record)
            if record['acceptance_evidence_sha256'] != acceptance_hash:
                raise ValueError('Trial acceptance changed after start.')
        else:
            start = clock()
            if start.utcoffset() is None:
                raise ValueError('Actual aware start clock required.')
            start = start.astimezone(timezone.utc)
            window = LifetimeWindow(start, calendar_month_end(start))
            record = dict(schema_version=2, profile='TRIAL_MONTH_V1', test_root=str(profile.test_root),
                profile_sha256=profile.profile_sha256, scope_sha256=profile.scope_sha256,
                rc_manifest_sha256=profile.rc_manifest_sha256, acceptance_evidence_sha256=acceptance_hash,
                owner_decision_sha256=profile.authority['owner_decision_sha256'], starts_at=start.isoformat(),
                expires_at=window.expires_at.isoformat(), timezone='Asia/Shanghai', state='RUNNING')
            if getattr(profile, 'schema_version', 1) == 2:
                record.update(schema_version=3, profile='TRIAL_MONTH_V2', contract_sha256=profile.contract_sha256)
            atomic_private_json(target, record)
        # Replaying after a failed second write repairs only the SAME start/end.
        atomic_private_json(profile.config_root / 'test-lifetime.json', record)
        calendar = window.expires_at.strftime('%Y-%m-%d %H:%M:%S')
        if window.expires_at.microsecond:
            calendar += '.' + f'{window.expires_at.microsecond:06d}'
        calendar += ' UTC'
        atomic_private_json(profile.config_root / 'trial-expiry.json',
            {'expires_at': record['expires_at'], 'on_calendar': calendar})
        timer = '[Unit]\nDescription=PAM immutable calendar-month expiry\n\n[Timer]\nOnCalendar=' + calendar + '\nPersistent=yes\nUnit=pam-test-expiry.service\n\n[Install]\nWantedBy=timers.target\n'
        atomic_private_bytes(profile.config_root / 'pam-test-expiry.timer', timer.encode())
        return window
    finally:
        lock.unlink()


def request_trial_stop(profile, *, reason, observed_at):
    if reason not in ('DB_UNAVAILABLE', 'STORAGE_FULL', 'EXPIRED', 'GUARD_FAILED', 'BUDGET_EXCEEDED', 'INTEGRITY_FAILED', 'UNAUTHORIZED', 'OPERATOR_STOP', 'MONITOR_FAILED'):
        raise ValueError('Closed trial stop reason required.')
    written = False
    try:
        atomic_private_json(profile.config_root / 'STOP_REQUESTED', dict(reason=reason,
            observed_at=observed_at.isoformat(), scope_sha256=profile.scope_sha256))
        written = True
    except (OSError, ValueError):
        pass
    # The stop actor also stops the requesting monitor/guard. Queueing avoids
    # waiting for our own service to exit; host acceptance verifies inactivity.
    subprocess.run(['systemctl', '--user', '--no-block', 'start', 'pam-test-expiry.service'], check=True, timeout=10)
    return StopRequest(written, True)
