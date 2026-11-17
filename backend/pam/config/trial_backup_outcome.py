"""Closed backup refusals. Unknown failure never grants a service restart."""
from contextlib import contextmanager, ExitStack, closing
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sqlite3
import stat
from urllib.parse import quote
from uuid import UUID

from .trial_profile import assert_trial_operation_allowed, private_bytes, strict_json
from .storage_guard import measure_capacity, budget_allowed

REFUSED_EXIT = 75
SAFE_REFUSALS = frozenset(('TRIAL_PERSONAL_POINT_CAPACITY', 'TRIAL_MARKET_REPLACEMENT_CAPACITY',
    'TRIAL_PRIVATE_WRITE_PEAK_CAPACITY', 'TRIAL_MINIMUM_FREE_CAPACITY', 'TRIAL_EXISTING_PAIR_REQUIRED'))
FIELDS = frozenset(('kind operation_id invocation_id mode supervisor_pid scope_sha256 rc_manifest_sha256 '
    'profile_sha256 completed_at outcome worker_exit_code supervisor_exit_code failure_category '
    'own_scope_drained own_window_removed').split())


def classify_refusal(failure, profile, *, operation, started, finished):
    try:
        instant = datetime.fromisoformat(failure['failed_at'])
        if (failure['kind'] == 'PAMTrialBackupFailureV2'
                and failure['scope_sha256'] == profile.scope_sha256
                and failure['rc_manifest_sha256'] == profile.rc_manifest_sha256
                and failure['profile_sha256'] == profile.profile_sha256
                and failure['operation_id'] == str(operation)
                and started <= instant <= finished and failure['category'] in SAFE_REFUSALS):
            return failure['category']
    except (KeyError, ValueError, TypeError):
        pass
    return None


def application_failure(stderr, profile, *, operation, finished):
    """Bind the fixed error emitted by OUR command, never a shared pointer."""
    if len(stderr)>65536:return None
    try:
        # Backup preflight and shared storage emit PostgreSQL diagnostics.
        # Ignore only recognized info events, never another terminal record.
        values = []
        for line in stderr.splitlines():
            if not line.startswith(b'{'):
                continue
            value = strict_json(line)
            if type(value) is dict and value.get('event') == 'pam_postgresql':
                event_operation, component = value.get('operation'), value.get('component')
                if ((event_operation, component) == ('preflight', 'backup') or
                        (event_operation, component, value.get('phase'), value.get('state')) ==
                        ('body_storage', 'database', 'storage_hold', 'SLOW')):
                    continue
            values.append(value)
        if len(values)!=1:return None
        value=values[0]
        if (set(value)!=set('schema_version kind status category copy_scope failure_domain formal_gate5'.split())
                or type(value['schema_version']) is not int or value['schema_version']!=1
                or value['kind']!='PAMTrialBackupCheckFailure' or value['status']!='FAILED'
                or value['copy_scope']!='LOCAL_ONLY' or value['failure_domain']!='NO_INDEPENDENT_FAILURE_DOMAIN'
                or value['formal_gate5']!='BLOCKED_INDEPENDENT_COPY' or value['category'] not in SAFE_REFUSALS):
            return None
        return dict(kind='PAMTrialBackupFailureV2', operation_id=str(operation),
            profile_sha256=profile.profile_sha256, scope_sha256=profile.scope_sha256,
            rc_manifest_sha256=profile.rc_manifest_sha256, failed_at=finished.isoformat(),category=value['category'])
    except (ValueError,TypeError,KeyError):
        return None


def terminal_path(profile, invocation):
    if not isinstance(invocation, str) or re.fullmatch('[a-f0-9]{32}', invocation) is None:
        raise ValueError('BACKUP_TERMINAL_INVOCATION')
    return Path(profile.monitor['report_root']) / ('backup-terminal-' + invocation + '.json')


def validate_terminal(value, profile, invocation, *, now):
    try:
        age = (now-datetime.fromisoformat(value['completed_at'])).total_seconds()
        valid = (set(value) == FIELDS and value['kind'] == 'PAMTrialBackupTerminalV1'
            and re.fullmatch('[a-f0-9]{32}', invocation) is not None and value['invocation_id'] == invocation
            and str(UUID(value['operation_id'])) == value['operation_id']
            and value['mode'] in ('daily','weekly') and type(value['supervisor_pid']) is int and value['supervisor_pid'] > 0
            and value['scope_sha256'] == profile.scope_sha256 and value['rc_manifest_sha256'] == profile.rc_manifest_sha256
            and value['profile_sha256'] == profile.profile_sha256 and 0 <= age <= 180
            and value['outcome'] == 'REFUSED_SAFE' and type(value['worker_exit_code']) is int and value['worker_exit_code'] == 1
            and type(value['supervisor_exit_code']) is int and value['supervisor_exit_code'] == REFUSED_EXIT
            and value['failure_category'] in SAFE_REFUSALS and value['own_scope_drained'] is True
            and value['own_window_removed'] is True)
    except (KeyError, ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise ValueError('BACKUP_TERMINAL_REJECTED')
    return value


@contextmanager
def execution_lock(path):
    """Acquire the existing lock inode; never create/replace an execution lock."""
    path = Path(path)
    if any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('BACKUP_RESUME_LOCK_IDENTITY')
    before = path.stat()
    descriptor = os.open(path, os.O_RDWR | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_BINARY',0))
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or (info.st_dev,info.st_ino) != (before.st_dev,before.st_ino):
            raise ValueError('BACKUP_RESUME_LOCK_IDENTITY')
        if os.name == 'posix':
            import fcntl
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            import msvcrt
            if info.st_size < 1:raise ValueError('BACKUP_RESUME_LOCK_IDENTITY')
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        yield
    finally:
        os.close(descriptor)


def storage_safe(profile):
    from .postgresql_production import production_postgresql_selected
    from .trial_resource_policy import install_postgresql_storage_policy

    if production_postgresql_selected(profile.config_root):
        install_postgresql_storage_policy(profile.config_root)
    return budget_allowed(**measure_capacity(profile.test_root), profile=profile)


def _assert_postgresql_resume_safe(profile, now):
    from psycopg import Error
    from .postgresql_production import read_production_postgresql
    from .trial_monitor import _verify_postgresql_integrity

    try:
        with read_production_postgresql(profile.config_root, timeout_seconds=3, local_socket=True) as db:
            # This session is scoped to the exact live database. Closing it
            # releases the same exclusion lock acquired by the scheduler.
            if not db.execute('SELECT pg_catalog.pg_try_advisory_lock(%s)', (734091729156225714,)).fetchone()[0]:
                raise ValueError('BACKUP_RESUME_LIVE_STATE_UNSAFE')
            # Start the durable ownership read after acquiring the session lock.
            db.commit()
            if (db.execute('SELECT 1 FROM backup_backuplease WHERE active LIMIT 1').fetchone()
                    or db.execute('SELECT 1 FROM jobs_schedulerlease WHERE expires_at IS NULL OR expires_at>%s LIMIT 1', (now,)).fetchone()
                    or any(db.execute(f"SELECT 1 FROM {table} WHERE status='RUNNING' LIMIT 1").fetchone()
                        for table in ('jobs_jobrun', 'jobs_jobattempt'))):
                raise ValueError('BACKUP_RESUME_LIVE_STATE_UNSAFE')
            if not storage_safe(profile):
                raise ValueError('BACKUP_RESUME_STORAGE_UNSAFE')
            try:
                _verify_postgresql_integrity(db)
            except ValueError as exc:
                raise ValueError('BACKUP_RESUME_INTEGRITY_UNSAFE') from exc
            assert_trial_operation_allowed(profile, operation='start')
    except Error:
        raise ValueError('BACKUP_RESUME_LIVE_STATE_UNSAFE') from None


def assert_resume_safe(profile, *, now=None):
    """Actual live safety proof, independent of the worker's claimed outcome."""
    assert_trial_operation_allowed(profile, operation='start')
    now = now or datetime.now(timezone.utc)
    path = profile.db_path
    from .postgresql_production import production_postgresql_selected

    with ExitStack() as stack:
        stack.enter_context(execution_lock(path.with_name(path.name + '.trial-backup.lock')))
        if production_postgresql_selected(profile.config_root):
            return _assert_postgresql_resume_safe(profile, now)
        stack.enter_context(execution_lock(path.with_name(path.name + '.scheduler.lock')))
        with closing(sqlite3.connect('file:'+quote(path.as_posix(),safe='/:')+'?mode=ro',uri=True,timeout=2)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            if (db.execute('PRAGMA quick_check').fetchall() != [('ok',)]
                or db.execute('PRAGMA foreign_key_check').fetchone() is not None
                or db.execute('SELECT 1 FROM backup_backuplease WHERE active!=0 LIMIT 1').fetchone()
                or db.execute('SELECT 1 FROM jobs_schedulerlease WHERE expires_at IS NULL OR julianday(expires_at)>julianday(?) LIMIT 1',
                    (now.isoformat(),)).fetchone()
                or any(db.execute("SELECT 1 FROM "+table+" WHERE status='RUNNING' LIMIT 1").fetchone()
                    for table in ('jobs_jobrun','jobs_jobattempt'))):
                raise ValueError('BACKUP_RESUME_LIVE_STATE_UNSAFE')
        if not storage_safe(profile):
            raise ValueError('BACKUP_RESUME_STORAGE_UNSAFE')
        assert_trial_operation_allowed(profile, operation='start')


def read_terminal(profile, invocation, *, now=None):
    return validate_terminal(strict_json(private_bytes(terminal_path(profile,invocation))), profile, invocation,
        now=now or datetime.now(timezone.utc))


def assert_terminal_drained(profile, terminal):
    from . import trial_backup_bridge as bridge
    bridge.inactive()
    parent = bridge.show(bridge.UNITS[terminal['mode']])
    if parent.get('InvocationID') != terminal['invocation_id'] or parent.get('ExecMainStatus') != str(REFUSED_EXIT):
        raise ValueError('BACKUP_TERMINAL_SERVICE_BINDING')
    other = bridge.UNITS['weekly' if terminal['mode']=='daily' else 'daily']
    state = bridge.show(other)
    if state.get('ActiveState') not in ('inactive','failed') or state.get('MainPID') != '0':
        raise ValueError('BACKUP_TERMINAL_OTHER_MAINTENANCE')
    child = bridge.show(bridge.scope_name(terminal['operation_id']))
    if child.get('LoadState') == 'not-found':
        return
    if child.get('ActiveState') not in ('inactive','failed') or child.get('MainPID') != '0':
        raise ValueError('BACKUP_TERMINAL_CHILD_ACTIVE')
    group = child.get('ControlGroup')
    if group:
        if not group.startswith('/') or '..' in group.split('/'):
            raise ValueError('BACKUP_TERMINAL_CHILD_GROUP')
        processes = Path('/sys/fs/cgroup') / group.lstrip('/') / 'cgroup.procs'
        if processes.exists() and processes.read_text().strip():
            raise ValueError('BACKUP_TERMINAL_CHILD_ACTIVE')


def assert_failed_operation_drained(invocation):
    """Verify the current failed systemd invocation and absence of maintenance workers."""
    from . import trial_backup_bridge as bridge

    if not isinstance(invocation, str) or re.fullmatch('[a-f0-9]{32}', invocation) is None:
        raise ValueError('BACKUP_TERMINAL_INVOCATION')
    bridge.inactive()
    parents = [bridge.show(unit) for unit in bridge.UNITS.values()]
    bound = [unit for unit in parents if unit.get('InvocationID') == invocation]
    if (len(bound) != 1 or any(unit.get('MainPID') != '0' for unit in parents)
            or any(unit.get('ActiveState') not in ('inactive', 'failed') for unit in parents if unit not in bound)
            or bound[0].get('ActiveState') != 'deactivating'):
        raise ValueError('BACKUP_FAILED_SERVICE_BINDING')
    group = bridge.show('pam-trial.slice').get('ControlGroup', '')
    if not group.startswith('/') or not group.endswith('/pam-trial.slice') or '..' in group.split('/'):
        raise ValueError('BACKUP_FAILED_CGROUP_BINDING')
    root = Path('/sys/fs/cgroup') / group.lstrip('/')
    for scope in root.iterdir():
        if re.fullmatch(r'pam-trial-backup-worker-[0-9a-f]{32}\.scope', scope.name):
            try:
                events = (scope / 'cgroup.events').read_text().splitlines()
            except FileNotFoundError:
                if not scope.exists():
                    continue
                raise
            if 'populated 0' not in events:
                raise ValueError('BACKUP_FAILED_CHILD_ACTIVE')
    windows = bridge.control(['/usr/bin/tmux', '-S', bridge.TMUX, 'list-windows', '-a', '-F', '#{window_name}'])
    if any(re.fullmatch(r'pam-trial-backup-worker-[0-9a-f]{32}', name) for name in windows.splitlines()):
        raise ValueError('BACKUP_FAILED_WINDOW_ACTIVE')
