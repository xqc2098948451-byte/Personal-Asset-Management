"""Reviewed helper for the calendar switch. Importing it performs no operations."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import errno
import importlib.util
import json
import os
from pathlib import Path
import shlex
import sqlite3
import sqlite3.dbapi2
import stat
import subprocess
import sys

ROOT = Path('/home/pamtest/pam-wu040')
DB = ROOT / 'data/sqlite/pam-test.sqlite3'
URI = 'file:' + str(DB) + '?mode=ro'
UID = 1006
CORE = ('pam-scheduler.service', 'pam-web.service', 'pam-caddy.service')
PAUSE = ('pam-storage-guard.timer', 'pam-trial-monitor.timer',
         'pam-trial-backup-check.timer', 'pam-intraday-reference.timer')
ROLES = ('pam-web.service', 'pam-scheduler.service', 'pam-storage-guard.service',
         'pam-trial-monitor.service', 'pam-trial-backup-check.service',
         'pam-trial-restore-check.service', 'pam-intraday-reference.service')


def require(value, code):
    if not value:
        raise RuntimeError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def aware(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(result.tzinfo is not None, 'UTC_TIMESTAMP_REQUIRED')
    return result.astimezone(timezone.utc)


def checked(path):
    path = Path(path)
    require(not any(item.is_symlink() for item in (path, *path.parents)), 'CONTROL_LINK')
    value = path.stat()
    require(stat.S_ISREG(value.st_mode) and value.st_uid == UID
            and value.st_nlink == 1 and not value.st_mode & 0o077, 'CONTROL_PRIVATE')
    return path.read_bytes()


def write(path, body, *, create):
    path = Path(path)
    require(not any(item.is_symlink() for item in (path, *path.parents)), 'CONTROL_WRITE_LINK')
    temporary = path if create else path.with_name(path.name + '.calendar-next')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    if not create:
        os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def window(plan, home):
    require(Path(plan['test_root']) == ROOT and Path(plan['control_root']) == home, 'CONTROL_ROOT')
    require(os.getuid() == UID, 'CONTROL_UID')
    require(datetime.now(timezone.utc) < aware(plan['deadline']) < aware(plan['original_E']), 'CONTROL_WINDOW')
    stop = ROOT / 'config/STOP_REQUESTED'
    require(not stop.exists() and not stop.is_symlink(), 'STOP_PRESENT')
    require(0 < (aware(plan["deadline"])-aware(plan["created_at"])).total_seconds() <= 3600, "CONTROL_ORIGINAL_HOUR")
    life=json.loads(checked(ROOT/"config/test-lifetime.json"))
    require(life["starts_at"]==plan["original_S"] and life["expires_at"]==plan["original_E"], "ORIGINAL_LIFETIME")
    for name, identity in plan['controls'].items():
        require('/' not in name and '\\' not in name
                and sha256(checked(home / name)).hexdigest() == identity, 'CONTROL_BYTES_CHANGED')


def read(sql, parameters=()):
    with closing(sqlite3.connect(URI, uri=True, timeout=3)) as database:
        database.execute('PRAGMA query_only=ON')
        return database.execute(sql, parameters).fetchall()


def environment():
    for line in checked(ROOT / 'config/web.env').decode().splitlines():
        if line.strip() and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            tokens = shlex.split(value)
            require(len(tokens) == 1, 'ENV_SHAPE')
            os.environ[key] = tokens[0]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def readonly_boundary():
    """Physical SQLite read-only mode before setup, plus SQL/file audit fences."""
    original = sqlite3.connect
    connections = []
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
               sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT,
               getattr(sqlite3, 'SQLITE_RECURSIVE', -1)}

    def authorize(action, first, second, *rest):
        if action == sqlite3.SQLITE_PRAGMA:
            name = first.lower()
            value = None if second is None else str(second).upper()
            fixed = {'query_only': ('1', 'ON'), 'foreign_keys': ('1', 'ON'),
                     'journal_mode': ('DELETE',), 'legacy_alter_table': ('0', 'OFF'),
                     'recursive_triggers': ('1', 'ON')}
            if name in fixed:
                return sqlite3.SQLITE_OK if value is None or value in fixed[name] else sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK if name in ('busy_timeout', 'table_info', 'table_xinfo',
                'index_list', 'index_info', 'foreign_key_list', 'database_list',
                'quick_check', 'foreign_key_check') else sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY

    def readonly(database, *args, **kwargs):
        require(str(database) in (str(DB), URI), 'READONLY_DATABASE_TARGET')
        kwargs['uri'] = True
        handle = original(URI, *args, **kwargs)
        handle.execute('PRAGMA query_only=ON')
        handle.set_authorizer(authorize)
        connections.append(handle)
        return handle

    sqlite3.connect = sqlite3.dbapi2.connect = readonly

    def audit(event, args):
        if event.startswith('socket.') or event in ('subprocess.Popen', 'os.system'):
            raise RuntimeError('READONLY_NETWORK_OR_PROCESS_DENIED')
        if event == 'sqlite3.connect' and str(args[0]) != URI:
            raise RuntimeError('READONLY_CONNECTION_DENIED')
        if event == 'open' and ((isinstance(args[1], str) and any(c in args[1] for c in 'wax+'))
                or isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            raise RuntimeError('READONLY_FILE_WRITE_DENIED')
        if event == 'os.mkdir' and args[0] in (str(ROOT / 'data/raw-bodies'), str(ROOT / 'data/source-collection')) and args[2] == -1:
            # This shim never invokes mkdir. It lets exist_ok=True recognise
            # exactly the two already existing, private, graph-reviewed roots.
            path = Path(args[0])
            require(not any(p.is_symlink() for p in (path, *path.parents)), 'EXISTING_BODY_ROOT_LINK')
            info = os.stat(path, follow_symlinks=False)
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == UID
                    and not info.st_mode & 0o077, 'EXISTING_BODY_ROOT_PRIVATE')
            raise FileExistsError(errno.EEXIST, 'Read-only existing body root', args[0])
        if event in ('os.remove', 'os.rename', 'os.replace', 'os.mkdir', 'os.rmdir',
                     'os.symlink', 'os.link', 'os.chmod', 'os.chown', 'os.truncate', 'os.utime'):
            raise RuntimeError('READONLY_FILE_MUTATION_DENIED')

    sys.addaudithook(audit)
    return connections


def assert_readonly(connections):
    for handle in connections:
        try:
            require(handle.total_changes == 0, 'READONLY_DATABASE_WROTE')
        except sqlite3.ProgrammingError:
            pass  # Its physical connection was mode=ro from creation.


def install_native(plan, *, calendar_required=True, readonly=False):
    """Prepared loading requires each old scope and the new scope explicitly."""
    environment()
    runtime = load('_calendar_native_runtime', Path(plan['release_root']) / 'runtime.py')
    os.chdir(runtime.BASE / 'backend')
    manifest = runtime.install(plan['manifest_sha256'], prepared=True, graph_only=True)
    policy_binding(plan, manifest)
    from django.apps import apps
    from django.db import connection
    connection.ensure_connection()
    if readonly:
        connection.transaction_mode = 'DEFERRED'
    else:
        require(connection.transaction_mode == 'IMMEDIATE', 'NATIVE_WRITE_TRANSACTION_MODE')
    for name in ('CalendarDocument', 'CalendarRevision', 'CalendarCheck'):
        require(apps.get_model('market', name) is not None, 'CALENDAR_MODELS_NOT_REGISTERED')
    from pam.market import (fund_live_scope, calculation_closure_scope, daily_reference_scope,
        fund_fee_scope, intraday_reference_scope, fund_product_summary_scope, fund_return_scope,
        dividend_live_scope, dividend_return_scope, dividend_fee_scope, calendar_scope)
    from pam.jobs import collection_scope
    optional = ((collection_scope, 'collection_scope'),
        (fund_product_summary_scope, 'product_summary_scope'), (fund_return_scope, 'fund_return_scope'),
        (dividend_live_scope, 'dividend_nav_scope'), (dividend_return_scope, 'dividend_return_scope'),
        (dividend_fee_scope, 'dividend_fee_scope'))
    for scope, field in optional:
        scope.load_from_config(ROOT / 'config')
        require(scope.enabled(), 'EXISTING_SCOPE_DISABLED')
        # Validate the actual private file against its manifest, not merely an
        # in-memory install performed by prepared native loading.
        key = getattr(scope, 'KEY', getattr(scope, 'SETTING_KEY', None))
        require(key is not None and json.loads(checked(ROOT / 'config' / (key + '.json'))) == manifest[field], 'EXISTING_SCOPE_FILE')
    if calendar_required:
        calendar_scope.load_from_config(ROOT / 'config')
        require(calendar_scope.enabled() and calendar_scope.expected_manifest() == manifest['calendar_scope'], 'CALENDAR_SCOPE_IDENTITY')
    with closing(sqlite3.connect(URI, uri=True)) as database:
        fund_live_scope.install_scope(manifest['fund_scope'])
        fund_live_scope.require_setting(database)
        calculation_closure_scope.install_scope(manifest['closure_scope'])
        calculation_closure_scope.require_setting(database)
        runtime.install_daily_scope(daily_reference_scope, manifest['daily_scope'], database)
        runtime.install_fee_scope(fund_fee_scope, manifest['fee_scope'], database)
        runtime.install_intraday_scope(intraday_reference_scope, manifest['intraday_scope'], database)
        for scope, _ in optional:
            scope.require_setting(database)
        if calendar_required:
            calendar_scope.require_setting(database)
    return runtime, manifest


def ctl(*args, timeout=45):
    value = subprocess.run(['systemctl', '--user', *args], capture_output=True, text=True, timeout=timeout)
    require(value.returncode == 0, 'SYSTEMCTL_FAILED')
    return value.stdout


def fail_protected(plan, reason):
    """No rollback or blind start; this is used only by an approved execution."""
    stop = ROOT / 'config/STOP_REQUESTED'
    if not stop.exists() and not stop.is_symlink():
        write(stop, canonical({'reason': reason, 'at': datetime.now(timezone.utc).isoformat(),
            'source_commit': plan['source_commit']}), create=True)
    ctl('stop', *CORE, *PAUSE)

# A prospective proof virtualizes ONLY the absent new policy. No old scope loader,
# setting validator, SQL row, lifetime or resource declaration is bypassed.
def policy_binding(plan, manifest):
    from pam.jobs import calendar_collection_policy as policy
    value=manifest['calendar_collection_policy']
    require(value==plan['policy']==policy.expected_manifest(value['effective_from_utc']), 'POLICY_EXACT_MANIFEST')
    path=ROOT/'config/calendar-bound-collection-v2.json'
    if path.exists() or path.is_symlink():
        policy.load_from_config(ROOT/'config')
        require(json.loads(checked(path))==value, 'POLICY_FILE_IDENTITY')
        with closing(sqlite3.connect(URI,uri=True)) as db:policy.require_setting(db)
        return
    require(datetime.now(timezone.utc)<aware(value['effective_from_utc']), 'FIXED_ACTIVATION_PASSED')
    def absent(database=None):
        if database is None:
            with closing(sqlite3.connect(URI,uri=True))as db:return absent(db)
        require(database.execute('SELECT 1 FROM jobs_systemsetting WHERE key=?',('calendar-bound-collection-v2',)).fetchone()is None, 'PROSPECTIVE_POLICY_ROW_EXISTS')
        require(not path.exists() and not path.is_symlink(), 'PROSPECTIVE_POLICY_FILE_EXISTS')
        require(policy._value==value, 'PROSPECTIVE_POLICY_MANIFEST_CHANGED')
    def virtual_load(root):
        require(Path(root)==ROOT/'config', 'PROSPECTIVE_CONFIG_ROOT')
        absent()
    absent();policy.load_from_config=virtual_load
    policy.require_setting=absent
    policy.require_live_setting=absent
    policy.recheck_config=absent


def runtime_baseline(plan, *, new=False):
    """Additional closed policy/settings/lifetime checks, never prints values."""
    path=ROOT/'config/calendar-bound-collection-v2.json'
    rows=read('SELECT version,value FROM jobs_systemsetting WHERE key=\'calendar-bound-collection-v2\'')
    if new:
        require(path.exists() and json.loads(checked(path))==plan['policy'] and len(rows)==1
            and rows[0][0]==1 and json.loads(rows[0][1])==plan['policy'], 'INSTALLED_POLICY_IDENTITY')
    else:
        require(not path.exists() and not path.is_symlink() and not rows, 'NEW_POLICY_MUST_BE_ABSENT')
    life=json.loads(checked(ROOT/'config/test-lifetime.json'))
    require(life['starts_at']==plan['original_S'] and life['expires_at']==plan['original_E'], 'ORIGINAL_LIFETIME')
    # Freeze only static scope rows. Operational counters and fee progress remain
    # live until the stopped-core transaction compares all existing rows exactly.
    for key, expected in plan['scope_settings'].items():
        with closing(sqlite3.connect(URI,uri=True)) as db:
            row=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(key,)).fetchone()
        require(row is not None and row[0]==expected['version'] and sha256(row[1].encode()).hexdigest()==expected['sha256'], 'STATIC_SCOPE_SETTING_CHANGED')


def install_policy_and_cursors(plan):
    require(datetime.now(timezone.utc)<aware(plan['policy']['effective_from_utc']), 'FIXED_ACTIVATION_PASSED')
    runtime_baseline(plan,new=False)
    environment();runtime=load('_schedule_write_runtime',Path(plan['release_root'])/'runtime.py')
    os.chdir(runtime.BASE/'backend')
    manifest=runtime.install(plan['manifest_sha256'],prepared=True,graph_only=True)
    from pam.jobs import calendar_collection_policy as policy
    from pam.jobs.collection_schedule import next_slot
    from django.db import connections
    require(manifest['calendar_collection_policy']==plan['policy']==policy.expected_manifest(plan['policy']['effective_from_utc']), 'POLICY_EXACT_MANIFEST')
    connections.close_all()
    require(datetime.now(timezone.utc)<aware(plan['deadline']), 'DEPLOY_WINDOW_EXPIRED')
    # Create-only. An interrupted install leaves STOP and requires a new review;
    # no existing policy file/setting is rewritten or silently reused.
    write(ROOT/'config/calendar-bound-collection-v2.json',canonical(plan['policy'])+b'\n',create=True)
    with closing(sqlite3.connect('file:'+str(DB)+'?mode=rw',uri=True,timeout=3))as db:
        def bounded_now():
            instant=datetime.now(timezone.utc)
            require(instant<aware(plan['deadline']), 'DEPLOY_WINDOW_EXPIRED')
            return instant
        rows=contract.insert_policy_and_cursors(db,plan['policy'],next_slot,now=bounded_now)
    runtime_baseline(plan,new=True)
    return rows
