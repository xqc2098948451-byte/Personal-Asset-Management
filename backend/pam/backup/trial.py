"""Bounded synthetic trial backups; same-host copies never satisfy formal Gate 5."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from uuid import uuid4

from django.db import connection
from django.contrib.auth import get_user_model
from django.utils import timezone

from pam.config.trial_profile import assert_trial_operation_allowed
from pam.jobs.lease import ProcessLock
from pam.jobs.models import JobAttempt, JobRun, SchedulerLease
from pam.market.evidence import BodyStore
from pam.market.models import RawBody

from .encryption import encrypt_local_package, restore_encrypted_package
from .models import BackupLease, BackupRecord
from .package import _hash, _safe_root, _write, create_local_backup
from .restore import _manifest, _regular


AGE_EXECUTABLE = Path('/home/pamtest/wu039-phase1-testdata-linux-20261026/tools/age/age')


class TrialBackupError(RuntimeError):
    """Only fixed categories, never underlying paths, input data or key material."""
    def __init__(self, category):
        super().__init__(category)
        self.category = category


def _database_binding(profile):
    if connection.vendor != 'sqlite' or connection.in_atomic_block:
        raise TrialBackupError('TRIAL_DISK_SQLITE_REQUIRED')
    database = Path(str(connection.settings_dict['NAME']))
    expected = Path(profile.db_path)
    BodyStore._check_components(database)
    _regular(database)
    if not database.is_absolute() or database != expected or database.resolve() != expected:
        raise TrialBackupError('TRIAL_DATABASE_BINDING_REJECTED')
    return database


def _quiescent(*, include_backup_lease=True):
    # Enabled definitions are configuration. Real execution ownership must be absent.
    if (SchedulerLease.objects.filter(expires_at__gt=timezone.now()).exists()
            or JobRun.objects.filter(status='RUNNING').exists()
            or JobAttempt.objects.filter(status='RUNNING').exists()
            or (include_backup_lease and BackupLease.objects.filter(active=True).exists())):
        raise TrialBackupError('TRIAL_EXECUTION_OWNERSHIP_ACTIVE')


def _tree_bytes(root):
    total = 0
    def unreadable(_error):
        raise TrialBackupError('TRIAL_STORAGE_UNREADABLE')
    for parent, directories, files in os.walk(root, followlinks=False, onerror=unreadable):
        for name in directories:
            path = Path(parent) / name
            BodyStore._check_components(path)
            if path.is_symlink():
                raise TrialBackupError('TRIAL_STORAGE_LINK_REJECTED')
        for name in files:
            path = Path(parent) / name
            _regular(path)
            total += path.stat().st_size
    return total


def _capacity(profile, packages, restores, *, reserve, new_package=False):
    maximum = profile.backup['max_ready_packages']
    budget = profile.backup['max_backup_bytes']
    if type(maximum) is not int or not 1 <= maximum <= 3 or type(budget) is not int or not 1 <= budget <= 2147483648:
        raise TrialBackupError('TRIAL_CAPACITY_CONFIGURATION_REJECTED')
    physical = sum(1 for path in packages.iterdir() if re.fullmatch('[0-9a-f]{32}', path.name) and path.is_dir())
    if new_package and max(physical, BackupRecord.objects.filter(status='READY').count()) >= maximum:
        raise TrialBackupError('TRIAL_READY_PACKAGE_CAPACITY')
    used = _tree_bytes(packages) + _tree_bytes(restores)
    if used + reserve > budget:
        raise TrialBackupError('TRIAL_BACKUP_BYTE_CAPACITY')
    if any(shutil.disk_usage(path).free < reserve + profile.limits['minimum_free_bytes']
            for path in (packages, restores)):
        raise TrialBackupError('TRIAL_MINIMUM_FREE_CAPACITY')
    return used


def _identity(profile, identity_path):
    if identity_path is None:
        return None
    path = Path(identity_path)
    if not path.is_absolute() or '..' in path.parts:
        raise TrialBackupError('TRIAL_SEPARATE_TEST_IDENTITY_REQUIRED')
    _regular(path)
    info = path.stat()
    if (path.resolve().is_relative_to(profile.test_root.resolve()) or not 0 < info.st_size <= 4096
            or (os.name == 'posix' and (stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid()))):
        raise TrialBackupError('TRIAL_SEPARATE_TEST_IDENTITY_REQUIRED')
    return path


def _summary(database):
    """Compare all business content, normalizing exactly the documented sanitation."""
    result, counts = {}, {}
    with closing(sqlite3.connect(f'file:{database.as_posix()}?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchone() != ('ok',) or db.execute('PRAGMA foreign_key_check').fetchone():
            raise TrialBackupError('TRIAL_DATABASE_INTEGRITY_FAILED')
        tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        for table in tables:
            if re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', table) is None:
                raise TrialBackupError('TRIAL_DATABASE_TABLE_REJECTED')
            columns = [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')]
            counts[table] = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if table == 'django_session':
                continue
            if any(re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', column) is None for column in columns):
                raise TrialBackupError('TRIAL_DATABASE_COLUMN_REJECTED')
            selection = []
            for column in columns:
                if (table, column) in (('jobs_jobdefinition', 'enabled'), ('backup_backuplease', 'active')):
                    selection.append('0')
                elif (table, column) == ('jobs_jobdefinition', 'config_version'):
                    selection.append('(config_version + CASE WHEN enabled != 0 THEN 1 ELSE 0 END)')
                else:
                    selection.append('"' + column + '"')
            # Stream bounded rows instead of loading a potentially large business table.
            hasher = hashlib.sha256(json.dumps(columns, separators=(',', ':')).encode())
            order = ','.join(str(index + 1) for index in range(len(columns)))
            for row in db.execute(f'SELECT {",".join(selection)} FROM "{table}" ORDER BY {order}'):
                encoded = json.dumps(list(row), separators=(',', ':'), ensure_ascii=True,
                    default=lambda value: {'sqlite_blob_hex': value.hex()}).encode()
                hasher.update(len(encoded).to_bytes(8, 'big'))
                hasher.update(encoded)
            result[table] = hasher.hexdigest()
    digest = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return digest, counts


def _verify_restore(source, target):
    marker = target / 'RESTORE_DISABLED.json'
    _regular(marker)
    if json.loads(marker.read_bytes()) != dict(scheduler=False, collectors=False, external_requests=False):
        raise TrialBackupError('TRIAL_RESTORE_SANITIZE_FAILED')
    before, original_counts = _summary(source)
    database = target / 'database.sqlite3'
    _regular(database)
    after, restored_counts = _summary(database)
    with closing(sqlite3.connect(f'file:{database.as_posix()}?mode=ro', uri=True)) as db:
        if (db.execute('SELECT COUNT(*) FROM django_session').fetchone() != (0,)
                or db.execute('SELECT COUNT(*) FROM jobs_jobdefinition WHERE enabled != 0').fetchone() != (0,)
                or db.execute('SELECT COUNT(*) FROM backup_backuplease WHERE active != 0').fetchone() != (0,)):
            raise TrialBackupError('TRIAL_RESTORE_SANITIZE_FAILED')
    if before != after:
        raise TrialBackupError('TRIAL_RESTORE_BUSINESS_HASH_MISMATCH')
    return before, after, original_counts, restored_counts


def run_trial_backup_check(profile, *, identity_path=None, store=None, verify_existing=False):
    """Run with scheduler stopped; the caller owns any later scheduler restart."""
    if getattr(profile, 'schema_version', 1) == 2:
        from .trial_v2 import run_trial_backup_v2
        return run_trial_backup_v2(profile, identity_path=identity_path, store=store, verify_existing=verify_existing)
    if verify_existing:
        raise TrialBackupError('TRIAL_V2_EXISTING_PAIR_REQUIRED')
    try:
        assert_trial_operation_allowed(profile, operation='backup')
        database = _database_binding(profile)
        owner = get_user_model().objects.get(pk=profile.synthetic_owner_id)
        identity = _identity(profile, identity_path)
        _regular(AGE_EXECUTABLE)
        if os.name == 'posix' and not os.access(AGE_EXECUTABLE, os.X_OK):
            raise TrialBackupError('TRIAL_AGE_UNAVAILABLE')
        packages = _safe_root(profile.backup['package_root'])
        restores = _safe_root(profile.backup['restore_root'])
        reports = _safe_root(profile.monitor['report_root'])
        roots = (packages, restores, reports)
        if any(left == right or left.is_relative_to(right) or right.is_relative_to(left)
                for index, left in enumerate(roots) for right in roots[index+1:]):
            raise TrialBackupError('TRIAL_STORAGE_ROOTS_OVERLAP')
        body_root = profile.data_root / 'raw-bodies'
        BodyStore._check_components(body_root)
        if not body_root.is_dir():
            raise TrialBackupError('TRIAL_PREPROVISIONED_BODY_ROOT_REQUIRED')
        if store is not None and store.root.resolve() != body_root.resolve():
            raise TrialBackupError('TRIAL_BODY_ROOT_BINDING_REJECTED')
        store = store or BodyStore(body_root)
        if os.name == 'posix':
            store.require_private_root()
        check_lock = database.with_name(database.name + '.trial-backup.lock')
        scheduler_lock = database.with_name(database.name + '.scheduler.lock')
        for path in (check_lock, scheduler_lock):
            BodyStore._check_components(path)
            if path.exists():
                _regular(path)
        with ProcessLock(check_lock), ProcessLock(scheduler_lock):
            _quiescent()
            # Reserve all package/cipher/archive/restore work together, including retained
            # failed staging. No pruning is permitted. The extra SQLite allowance covers
            # the primitive's own operational records; actual use is rechecked per phase.
            bodies = sum(RawBody.objects.filter(availability='PRESENT').values_list('size', flat=True))
            reserve = 8 * database.stat().st_size + 6 * bodies + 4 * 1024 * 1024
            _capacity(profile, packages, restores, reserve=reserve, new_package=True)
            assert_trial_operation_allowed(profile, operation='backup')
            _database_binding(profile)
            _quiescent()
            record = create_local_backup(store, packages, owner=owner)
            _capacity(profile, packages, restores, reserve=reserve // 2)
            assert_trial_operation_allowed(profile, operation='backup')
            _database_binding(profile)
            _quiescent()
            cipher = encrypt_local_package(record, packages, profile.backup['recipient'], age_executable=AGE_EXECUTABLE)
            manifest = _manifest(record, packages / record.package_name)
            report = dict(schema_version=1, kind='PAMTrialBackupCheck',
                status='BACKUP_ENCRYPTED_LOCAL_ONLY', profile_sha256=profile.profile_sha256,
                synthetic_owner_id=owner.pk,
                scope_sha256=profile.scope_sha256, rc_manifest_sha256=profile.rc_manifest_sha256,
                copy_scope='LOCAL_ONLY', failure_domain='NO_INDEPENDENT_FAILURE_DOMAIN',
                formal_gate5='BLOCKED_INDEPENDENT_COPY', intentional_scheduler_outage=True,
                scheduler_restart='CALLER_REQUIRED', backup_id=str(record.pk),
                manifest_sha256=record.manifest_sha256, encrypted_sha256=_hash(cipher),
                restore_status='NOT_RUN_IDENTITY_NOT_PROVIDED', restore_id=None, restore_target=None,
                business_sha256_before=None, business_sha256_after=None,
                snapshot_row_counts=manifest['row_counts'], restored_row_counts=None, integrity=None,
                storage_bytes=0, completed_at=None)
            if identity is not None:
                _capacity(profile, packages, restores, reserve=reserve // 2)
                assert_trial_operation_allowed(profile, operation='restore')
                _database_binding(profile)
                _quiescent()
                identity = _identity(profile, identity)
                target = 'trial-' + uuid4().hex
                attempt = restore_encrypted_package(record, packages, restores, target, identity,
                    age_executable=AGE_EXECUTABLE, owner=owner)
                before, after, counts, restored_counts = _verify_restore(packages / record.package_name / 'database.sqlite3', restores / target)
                report.update(status='PASS_LOCAL_RESTORE', restore_status=attempt.status,
                    restore_id=str(attempt.pk), restore_target=target,
                    business_sha256_before=before, business_sha256_after=after,
                    snapshot_row_counts=counts, restored_row_counts=restored_counts,
                    integrity=dict(foreign_keys=True, sqlite=True, sanitize=True))
            report['storage_bytes'] = _capacity(profile, packages, restores, reserve=0)
            report['completed_at'] = timezone.now().isoformat()
            assert_trial_operation_allowed(profile, operation='backup')
            _write(reports / ('trial-backup-' + record.pk.hex + '.json'),
                json.dumps(report, sort_keys=True, separators=(',', ':')).encode())
            return report
    except TrialBackupError:
        raise
    except Exception:
        raise TrialBackupError('TRIAL_BACKUP_CHECK_FAILED') from None
