"""Daily split backup and seven-day checks of the EXISTING pair.

Uses the original lock/lease-owning primitives. This module never owns a test
identity, removes PERSONAL points, or releases runtime observation bodies.
"""
from datetime import datetime, timedelta, timezone as utc_timezone
import errno
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import sys
from time import monotonic
from traceback import walk_tb
from uuid import UUID, uuid4

from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone

from pam.config.trial_lifecycle import SHANGHAI, atomic_private_json
from pam.config.trial_profile import assert_trial_operation_allowed, private_bytes, strict_json
from pam.config.storage_guard import directory_bytes, measure_capacity
from pam.config.trial_resource_policy import actual_private_limit, minimum_free_bytes, postgresql_backup_uses_disk
from pam.core.postgresql_diagnostics import database_sqlstate
from pam.jobs.lease import ProcessLock
from pam.market.body_intents import storage_lock
from pam.market.evidence import BodyStore
from pam.market.models import RawBody

from .models import BackupRecord, RestoreTestRecord
from .package import _hash, _safe_root, _reconcile_abandoned_lease
from .restore import _regular
from .split_market import SplitBackupResult, create_split_backup, _capacity_check
from .split_encryption import (encrypt_split_package, restore_encrypted_personal,
    restore_encrypted_split, _cipher_receipt)
from .split_restore import bounded_restore_databases
from .retirement import (publish_verified_market_current, read_daily_publication_predecessor,
    verify_market_current, retire_market_package)
from .trial import TrialBackupError, _database_binding, _quiescent, _tree_bytes, AGE_EXECUTABLE


_DIAGNOSTIC_ERROR_TYPES = frozenset('''
    BackupBusy BackupInvalid DatabaseError DoesNotExist EncryptionError FileExistsError
    FileNotFoundError IntegrityError KeyError LeaseUnavailable MarketLifecycleError MemoryError
    OperationalError OSError PermissionError ProgrammingError RestoreInvalid RuntimeError
    TimeoutError TimeoutExpired TrialBackupError TypeError ValueError
'''.split())
_DIAGNOSTIC_CODE_MODULE = re.compile(r'pam\.(?:(?:backup|config)\.[a-z0-9_]{1,64}|jobs\.lease)')
_REPORT_RESERVE = 64 * 1024**2


def _diagnostic_error_chain(error):
    errors = []
    seen = set()
    while error is not None and len(errors) < 6 and id(error) not in seen:
        seen.add(id(error))
        name = type(error).__name__
        entry = {'type': name if name in _DIAGNOSTIC_ERROR_TYPES else 'Exception'}
        if isinstance(error, OSError) and type(error.errno) is int and error.errno in errno.errorcode:
            entry['errno'] = error.errno
        if isinstance(error, sqlite3.Error):
            code = getattr(error, 'sqlite_errorcode', None)
            if type(code) is int and 0 <= code <= 65535:
                entry['sqlite_errorcode'] = code
        sqlstate = database_sqlstate(error)
        if sqlstate is not None:
            entry['sqlstate'] = sqlstate
        for frame, line in walk_tb(error.__traceback__):
            module = frame.f_globals.get('__name__', '')
            if _DIAGNOSTIC_CODE_MODULE.fullmatch(module):
                entry.update(module=module, line=line)
        errors.append(entry)
        error = error.__cause__ or error.__context__
    return errors


class _BackupDiagnostics:
    def __init__(self):
        self.started = self.phase_started = monotonic()
        self.phase = 'AUTHORIZE'
        self.phases = []

    def _phase_time(self, now):
        return {'phase': self.phase, 'duration_ms': int((now - self.phase_started) * 1000)}

    def enter(self, phase):
        now = monotonic()
        self.phases.append(self._phase_time(now))
        self.phase = phase
        self.phase_started = now

    def emit(self, *, verify_existing, outcome, error=None):
        now = monotonic()
        record = dict(schema_version=1, kind='PAMTrialBackupDiagnostic',
            at=datetime.now(utc_timezone.utc).isoformat(), mode='weekly' if verify_existing else 'daily',
            outcome=outcome, phase=self.phase, elapsed_ms=int((now - self.started) * 1000),
            phases=[*self.phases, self._phase_time(now)], errors=_diagnostic_error_chain(error))
        try:
            # The bridge reserves bare JSON stderr lines for the control receipt.
            print('PAM_BACKUP_DIAGNOSTIC ' + json.dumps(record, separators=(',', ':')), file=sys.stderr, flush=True)
        except (OSError, ValueError):
            # A broken diagnostic stream must not change the backup outcome.
            pass


def _business_day(instant):
    if instant.utcoffset() is None:
        raise ValueError('A backup snapshot must have an explicit UTC offset.')
    return instant.astimezone(SHANGHAI).date().isoformat()


def local_day():
    return _business_day(timezone.now())


def _age_executable():
    _regular(AGE_EXECUTABLE)
    return AGE_EXECUTABLE


def _identity(profile, identity_path):
    """Metadata-only validation of the sole authorized V2 temporary copy."""
    if identity_path is None:
        return None
    path = Path(identity_path)
    expected = profile.test_root / 'data/trial-exercise/keys/wu042-test-identity.txt'
    if path != expected or not path.is_absolute() or '..' in path.parts:
        raise TrialBackupError('TRIAL_V2_FIXED_TEST_IDENTITY_REQUIRED')
    _regular(path)  # includes every parent: no symlink/reparse/hardlink
    info = path.stat()
    if (path.resolve() != expected or not 1 <= info.st_size <= 4096
        or (os.name == 'posix' and (stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid()))):
        raise TrialBackupError('TRIAL_V2_FIXED_TEST_IDENTITY_REQUIRED')
    return path


def _body_store(profile, store):
    root = profile.data_root / 'raw-bodies'
    BodyStore._check_components(root)
    if not root.is_dir() or (store is not None and store.root.resolve() != root.resolve()):
        raise TrialBackupError('TRIAL_BODY_ROOT_BINDING_REJECTED')
    store = store or BodyStore(root)
    store.require_private_root()
    return store


def _components(packages):
    for path in packages.iterdir():
        if re.fullmatch('[0-9a-f]{32}', path.name):
            try:
                value = strict_json(private_bytes(path / 'manifest.json', max_bytes=4*1024*1024))
                yield path, value['component'], value
            except (ValueError, OSError, KeyError, TypeError):
                # An incomplete staging allocation still costs a point and bytes.
                yield path, 'UNKNOWN', {}


def _personal_count(packages):
    return sum(component != 'MARKET_LATEST' for _, component, _ in _components(packages))


def _recoverable_local_day_pair(packages, owner, *, day, backend=None, recipient=None):
    """Identify the one durable same-day pair. Only daily encryption may resume a plaintext component."""
    today = []
    components = list(_components(packages))
    records = BackupRecord.objects.filter(owner=owner, pk__in=[UUID(path.name) for path, _, _ in components])
    allocations = {record.pk.hex: record for record in records.only('pk', 'snapshot_at', 'status')}
    for path, component, manifest in components:
        record = allocations.get(path.name)
        try:
            if record is None or record.snapshot_at is None:
                raise ValueError('Unbound backup allocation.')
            recorded_day = _business_day(record.snapshot_at)
            if component == 'UNKNOWN' and recorded_day < day and record.status in ('RETIRING', 'RETIRED'):
                # The journal can already have removed the previous market manifest.
                continue
            instant = datetime.fromisoformat(manifest['snapshot_at'])
            if _business_day(instant) != recorded_day or instant != record.snapshot_at:
                raise ValueError('Backup allocation timestamp differs.')
        except (KeyError, TypeError, ValueError) as exc:
            raise TrialBackupError('TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED') from exc
        if recorded_day == day:
            today.append((path, component, manifest))
    if not today:
        return None
    primary = [item for item in today if item[1] == 'PERSONAL']
    market = [item for item in today if item[1] == 'MARKET_LATEST']
    if len(primary) != 1 or len(market) != 1 or len(today) != 2:
        raise TrialBackupError('TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED')
    primary_path, _, pm = primary[0]
    market_path, _, mm = market[0]
    try:
        primary_id, market_id = UUID(pm['backup_id']), UUID(mm['backup_id'])
        if (primary_path.name != primary_id.hex or market_path.name != market_id.hex
            or mm['personal_backup_id'] != pm['backup_id']
            or pm.get('source_backend') != backend or mm.get('source_backend') != backend
            or mm['personal_manifest_sha256'] != sha256(private_bytes(primary_path / 'manifest.json', max_bytes=4*1024*1024)).hexdigest()
            or any(pm[key] != mm[key] for key in ('snapshot_id', 'snapshot_at',
                'source_snapshot_sha256', 'personal_hash'))):
            raise ValueError('Pending pair binding differs.')
        primary_record = BackupRecord.objects.get(pk=primary_id, owner=owner, status='READY')
        market_record = BackupRecord.objects.get(pk=market_id, owner=owner, status='READY')
        if (primary_record.manifest_sha256 != mm['personal_manifest_sha256']
            or market_record.manifest_sha256 != sha256(private_bytes(market_path / 'manifest.json', max_bytes=4*1024*1024)).hexdigest()
            or primary_record.snapshot_at != market_record.snapshot_at
            or primary_record.snapshot_at != datetime.fromisoformat(pm['snapshot_at'])
            or pm['snapshot_id'] != str(primary_id)
            or primary_record.package_name != primary_id.hex or market_record.package_name != market_id.hex):
            raise ValueError('Pending pair durable records differ.')
        complete = []
        for record in (primary_record, market_record):
            encrypted = bool(record.encrypted_sha256)
            if encrypted != bool(record.recipient_fingerprint):
                raise ValueError('Incomplete durable encryption binding.')
            paths = (packages / (record.pk.hex + '.age'), packages / (record.pk.hex + '.age.json'))
            if any(p.is_symlink() or p.exists() != encrypted for p in paths):
                raise ValueError('Unbound or missing ciphertext artifacts.')
            if encrypted and recipient and record.recipient_fingerprint != sha256(recipient.encode('ascii')).hexdigest():
                raise ValueError('Encrypted component belongs to another recipient.')
            complete.append(encrypted)
        if not all(complete):
            if recipient is None or complete[1]:
                raise ValueError('Invalid order for pending encryption.')
            if complete[0]:
                # Prove the first component before writing anything for its sibling.
                _, receipt = _cipher_receipt(primary_record, packages)
                if receipt['component'] != 'PERSONAL':
                    raise ValueError('Pending primary cipher component differs.')
    except (KeyError, ValueError, OSError, BackupRecord.DoesNotExist) as exc:
        raise TrialBackupError('TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED') from exc
    return SplitBackupResult(primary_record, market_record, pm['snapshot_id'],
        pm['source_snapshot_sha256'], pm['personal_hash'], mm['market_hash'])


def _interrupted_restore_end(profile, reports, attempt, pair):
    """Match one operator-reviewed attempt to its original worker and cleanup receipts."""
    path = profile.config_root / 'backup-restore-interruption' / (str(attempt.pk) + '.json')
    approval = strict_json(private_bytes(path))
    operation = UUID(approval['operation_id'])
    if not (approval['kind'] == 'PAMTrialRestoreInterruptionV1'
            and approval['restore_id'] == str(attempt.pk)
            and approval['personal_backup_id'] == str(pair.personal_record.pk)
            and approval['market_backup_id'] == str(pair.market_record.pk) == str(attempt.backup_id)):
        raise ValueError('Interrupted restore identity differs.')
    folder = reports / ('backup-native-' + operation.hex)
    def bound_receipt(name, pin):
        raw = private_bytes(folder / name)
        if sha256(raw).hexdigest() != approval[pin]:
            raise ValueError('Native receipt hash differs.')
        receipt = strict_json(raw)
        if receipt['operation_id'] != str(operation) or type(receipt['exit_code']) is not int or receipt['exit_code'] != 1:
            raise ValueError('Native receipt operation differs.')
        return receipt

    worker = bound_receipt('result.json', 'worker_sha256')
    cleanup = bound_receipt('supervisor-result.json', 'supervisor_sha256')
    diagnostic = worker['diagnostic']
    if not (worker['kind'] == 'PAMTrialBackupBridgeResultV2' and worker['mode'] == 'daily'
            and worker['profile_sha256'] == profile.profile_sha256 and worker['rc_manifest_sha256'] == profile.rc_manifest_sha256
            and diagnostic['phase'] == 'RUN_APPLICATION' and diagnostic['category'] == 'BACKUP_APPLICATION_TIMEOUT'
            and type(diagnostic['elapsed_ms']) is int and 0 < diagnostic['elapsed_ms'] <= 24 * 3600 * 1000
            and cleanup['own_scope_drained'] is True and cleanup['own_window_removed'] is True):
        raise ValueError('Timeout or cleanup evidence differs.')
    personal = RestoreTestRecord.objects.filter(pk=UUID(approval['personal_restore_id']),
        backup=pair.personal_record, owner_id=attempt.owner_id, status='PASS', finished_at__isnull=False).first()
    finished = datetime.fromisoformat(worker['finished_at'])
    drained = datetime.fromisoformat(cleanup['finished_at'])
    if not (personal and all(personal.integrity.get(key) == getattr(pair, key)
            for key in ('snapshot_id', 'source_snapshot_sha256', 'personal_hash'))
            and finished - timedelta(milliseconds=diagnostic['elapsed_ms']) <= personal.started_at
            <= personal.finished_at <= attempt.started_at <= finished <= drained <= timezone.now()):
        raise ValueError('Restore evidence outside the failed operation.')
    return drained


def _reconcile_interrupted_restore(profile, packages, reports, owner, *, postgresql, verify_existing):
    active = list(RestoreTestRecord.objects.filter(status='RUNNING').select_related('backup')[:2])
    if not active:
        return
    category = 'TRIAL_RESTORE_OWNERSHIP_UNPROVEN'
    attempt = active[0]
    if (verify_existing or len(active) != 1 or attempt.owner_id != owner.pk or attempt.backup.owner_id != owner.pk
            or attempt.backup.status != 'READY' or attempt.backup.snapshot_at is None
            or attempt.finished_at is not None or attempt.integrity != {} or attempt.error_category):
        raise TrialBackupError(category)
    try:
        day = _business_day(attempt.backup.snapshot_at)
        pair = _recoverable_local_day_pair(packages, owner, day=day, backend='postgresql' if postgresql else None)
        if pair is None:
            raise ValueError('Interrupted package pair missing.')
        drained = _interrupted_restore_end(profile, reports, attempt, pair)
    except (ValueError, TypeError, KeyError, OSError, TrialBackupError) as exc:
        raise TrialBackupError(category) from exc
    count = RestoreTestRecord.objects.filter(pk=attempt.pk, owner=owner, backup=pair.market_record,
        started_at=attempt.started_at, status='RUNNING', finished_at__isnull=True, integrity={}, error_category=''
        ).update(status='FAILED', error_category='INTERRUPTED_BACKUP_TIMEOUT', finished_at=drained)
    if count != 1:
        raise TrialBackupError(category)


def _capacity(profile, packages, restores, *, reserve, new_point=False):
    postgresql = connection.vendor == 'postgresql'
    if new_point and not postgresql:
        if _personal_count(packages) >= profile.backup['max_personal_points']:
            raise TrialBackupError('TRIAL_PERSONAL_POINT_CAPACITY')
        if sum(component == 'MARKET_LATEST' for _, component, _ in _components(packages)) >= profile.backup['market_replacement_limit']:
            raise TrialBackupError('TRIAL_MARKET_REPLACEMENT_CAPACITY')
    # Entire host-private allocation, including failures, logs and database. The
    # per-primitive exact reservation remains active inside the borrowed budget.
    # Retained qualification trees may contain links: the approved guard counts
    # those entries without following them. Live package/input guards stay strict.
    if postgresql:
        used = measure_capacity(profile.test_root)['private_bytes']
    else:
        used = sum(directory_bytes(profile.test_root / name) for name in ('data', 'config', 'secrets')
            if (profile.test_root / name).exists())
    # Test fixtures may place reports outside data; production contract never does.
    report_root = Path(profile.monitor['report_root'])
    for path in (packages, restores, report_root):
        if not any(path.is_relative_to(profile.test_root / name) for name in ('data', 'config', 'secrets')):
            used += _tree_bytes(path)
    # Reports remain in the business budget even when backup files do not.
    private_reserve = (min(reserve, _REPORT_RESERVE)
                       if postgresql and postgresql_backup_uses_disk(packages, restores, profile=profile) else reserve)
    if used + private_reserve > actual_private_limit(profile):
        raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
    if any(shutil.disk_usage(path).free < reserve + minimum_free_bytes(profile) for path in (packages, restores)):
        raise TrialBackupError('TRIAL_MINIMUM_FREE_CAPACITY')
    return used


def _validate_carried_report(raw, report, carry):
    """Exact reviewed provenance carry, never rewrite old success evidence."""
    fields={'report_sha256','scope_sha256','contract_sha256','rc_manifest_sha256','profile_sha256',
        'current_revision_sha256','personal_backup_id','market_backup_id','snapshot_id',
        'source_snapshot_sha256','personal_hash','market_hash'}
    try:
        if type(carry) is not dict or set(carry)!=fields or sha256(raw).hexdigest()!=carry['report_sha256']:
            raise ValueError('Carry original report differs')
        if any(report[k]!=carry[k] for k in ('scope_sha256','contract_sha256','rc_manifest_sha256','profile_sha256')):
            raise ValueError('Carry original release binding differs')
        current=report['current']
        mappings={'current_revision_sha256':'revision_sha256','market_backup_id':'backup_id',
            **{k:k for k in ('personal_backup_id','snapshot_id','source_snapshot_sha256','personal_hash','market_hash')}}
        if any(carry[k]!=current[v] for k,v in mappings.items()):
            raise ValueError('Carry original pair differs')
    except (ValueError,KeyError,TypeError) as exc:
        raise TrialBackupError('TRIAL_BACKUP_REPORT_CARRY_REJECTED') from exc
    return report


def _load_report(profile):
    path = Path(profile.monitor['report_root']) / 'trial-backup-v2.json'
    if not path.exists():
        return None
    raw = private_bytes(path, max_bytes=4*1024*1024)
    report = strict_json(raw)
    if report.get('kind') != 'PAMTrialBackupCheckV2':
        raise TrialBackupError('TRIAL_BACKUP_REPORT_BINDING_REJECTED')
    if any(report.get(k)!=getattr(profile,k) for k in ('scope_sha256','rc_manifest_sha256','contract_sha256')):
        try:
            from pam.config.trial_sources import validated_backup_carry
        except ImportError:
            raise TrialBackupError('TRIAL_BACKUP_REPORT_BINDING_REJECTED') from None
        _validate_carried_report(raw,report,validated_backup_carry(profile))
    identity = str(UUID(report['operation_id']))
    immutable = strict_json(private_bytes(path.parent / ('trial-backup-v2-' + identity + '.json'), max_bytes=4*1024*1024))
    if immutable != report:
        raise TrialBackupError('TRIAL_BACKUP_IMMUTABLE_REPORT_DIFFERS')
    return report


def _existing(packages, owner):
    head = packages / '.market-current/current.json'
    if head.exists():
        return verify_market_current(packages, owner=owner)
    return None


def _pair(current):
    return SplitBackupResult(BackupRecord.objects.get(pk=current['personal_backup_id']),
        BackupRecord.objects.get(pk=current['backup_id']), current['snapshot_id'],
        current['source_snapshot_sha256'], current['personal_hash'], current['market_hash'])


def _existing_restore_budget(current, packages):
    """Bound two retained targets and the maximum simultaneous scratch, not a new backup.

    Four D: retained PERSONAL + COMBINED main DB + rollback + statement journal.
    SQLite main files are capped at verified D on all five writing connections;
    TEMP spills are memory-only. Fixed uncompressed age-v2 tar/extract scratch
    is bounded by twice the two verified cipher sizes. Body staging is one B.
    """
    if current is None:
        raise TrialBackupError('TRIAL_EXISTING_PAIR_REQUIRED')
    files = current['target_files']
    database_bytes = files['database.sqlite3']['size']
    sizes = [v['size'] for k,v in files.items() if k.startswith('bodies/')]
    if (type(database_bytes) is not int or database_bytes <= 0
            or any(type(v) is not int or v < 0 for v in sizes)):
        raise TrialBackupError('TRIAL_EXISTING_RESTORE_BUDGET_INVALID')
    pair = _pair(current)
    cipher_bytes = sum(_cipher_receipt(record, packages)[1]['cipher_size']
        for record in (pair.personal_record, pair.market_record))
    return database_bytes, 4 * database_bytes + 2 * cipher_bytes + sum(sizes) + 64 * 1024**2


def _check_existing(profile, current, packages, restores, owner, identity, executable):
    assert_trial_operation_allowed(profile, operation='restore')
    result = _pair(current)
    name = 'weekly-' + uuid4().hex
    personal = restore_encrypted_personal(result.personal_record, packages, restores, name + '-personal', identity,
        owner=owner, age_executable=executable)
    combined = restore_encrypted_split(result, packages, restores, name, identity, owner=owner, age_executable=executable)
    # High-level APIs close native decryption, schema, source and PERSONAL hash.
    if personal.status != 'PASS' or combined.status != 'PASS':
        raise TrialBackupError('TRIAL_EXISTING_PAIR_RESTORE_FAILED')
    from .retirement import _target_files
    target_files = _target_files(combined.target, current)
    return dict(checked_at=combined.record.finished_at.isoformat(), rc_manifest_sha256=profile.rc_manifest_sha256,
        personal_restore_id=str(personal.pk), combined_restore_id=str(combined.record.pk),
        personal_cipher_sha256=result.personal_record.encrypted_sha256, market_cipher_sha256=result.market_record.encrypted_sha256,
        personal_backup_id=str(result.personal_record.pk), market_backup_id=str(result.market_record.pk),
        snapshot_id=result.snapshot_id, source_snapshot_sha256=result.source_snapshot_sha256,
        personal_hash=result.personal_hash, market_hash=result.market_hash,
        personal_integrity_sha256=_integrity_hash(personal.integrity), combined_integrity_sha256=_integrity_hash(combined.integrity),
        combined_target=str(combined.target), target_files=target_files)


def _integrity_hash(value):
    from pam.config.trial_v2 import hash_json
    return hash_json(value)


def verified_encrypted_history(profile, check):
    """Historical receipt survives normal retirement; no old cipher retention."""
    if check is None:
        return None
    if check['rc_manifest_sha256'] != profile.rc_manifest_sha256:
        return None  # restore-impacting release change requires a fresh check
    for kind, backup_key in (('personal', 'personal_backup_id'), ('combined', 'market_backup_id')):
        record = RestoreTestRecord.objects.get(pk=check[kind + '_restore_id'], backup_id=check[backup_key],
            owner_id=profile.synthetic_owner_id, status='PASS')
        if (_integrity_hash(record.integrity) != check[kind + '_integrity_sha256']
            or record.finished_at is None or record.finished_at > timezone.now()
            or record.integrity.get('encrypted_restore', {}).get('kind') != ('PERSONAL' if kind == 'personal' else 'COMBINED')):
            raise TrialBackupError('TRIAL_ENCRYPTED_HISTORY_REJECTED')
        for key in ('snapshot_id', 'source_snapshot_sha256', 'personal_hash'):
            if record.integrity.get(key) != check[key]:
                raise TrialBackupError('TRIAL_ENCRYPTED_HISTORY_BINDING_REJECTED')
        transport = record.integrity['encrypted_restore']
        if transport.get('personal_cipher_sha256') != check['personal_cipher_sha256'] or (
            kind == 'combined' and transport.get('market_cipher_sha256') != check['market_cipher_sha256']):
            raise TrialBackupError('TRIAL_ENCRYPTED_HISTORY_CIPHER_REJECTED')
        if kind == 'combined' and record.finished_at.isoformat() != check['checked_at']:
            raise TrialBackupError('TRIAL_ENCRYPTED_HISTORY_TIME_REJECTED')
    return check


def _reclaim_retired_target(old, restores, packages, current, owner):
    """Only the exact successful old MARKET scratch preimage, after retirement."""
    with storage_lock():
        # Caller already verified current through the original public lock.
        from .retirement import _verify_market_current_locked
        if _verify_market_current_locked(packages, owner=owner)['revision_sha256'] != current['revision_sha256']:
            raise TrialBackupError('TRIAL_CURRENT_CHANGED_BEFORE_SCRATCH_RECLAIM')
        BackupRecord.objects.get(pk=old['backup_id'], status='RETIRED', owner=owner)
        target = Path(old['target'])
        BodyStore._check_components(target)
        if target.parent != restores or target == Path(current['target']):
            raise TrialBackupError('TRIAL_RETIRED_TARGET_BINDING_REJECTED')
        if not target.exists():
            return  # The prior attempt may have completed scratch reclaim before its receipt write.
        marker = strict_json(private_bytes(target / 'RESTORE_DISABLED.json'))
        if marker != dict(scheduler=False, collectors=False, external_requests=False, backup_publication=False, market_state='ATTACHED'):
            raise TrialBackupError('TRIAL_RETIRED_TARGET_NOT_DISABLED')
        expected = old['target_files']
        actual = {p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()}
        if actual != set(expected):
            raise TrialBackupError('TRIAL_RETIRED_TARGET_MEMBERS_DIFFER')
        expected_dirs = {'bodies'}  # original combined target closure includes this even when empty
        for name in expected:
            parent = Path(name).parent
            while str(parent) != '.':
                expected_dirs.add(parent.as_posix())
                parent = parent.parent
        actual_dirs = set()
        for path in target.rglob('*'):
            BodyStore._check_components(path)
            if path.is_dir():
                actual_dirs.add(path.relative_to(target).as_posix())
        if actual_dirs != expected_dirs:
            raise TrialBackupError('TRIAL_RETIRED_TARGET_DIRECTORIES_DIFFER')
        for name, fingerprint in expected.items():
            path = target / name
            _regular(path)
            if path.stat().st_size != fingerprint['size'] or _hash(path) != fingerprint['sha256']:
                raise TrialBackupError('TRIAL_RETIRED_TARGET_PREIMAGE_DIFFER')
        # Keep journal/DB audit metadata. No recursive delete, unknown member or
        # PERSONAL backup package is ever eligible for this exact scratch loop.
        directories = {target, *(target / name for name in expected_dirs)}
        for name in expected:
            path = target / name
            parent = path.parent
            while parent != target:
                directories.add(parent)
                parent = parent.parent
            path.unlink()
        for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
            directory.rmdir()


def _run_trial_backup_v2(profile, diagnostics, *, identity_path=None, store=None, verify_existing=False):
    assert_trial_operation_allowed(profile, operation='backup')
    diagnostics.enter('BIND_INPUTS')
    postgresql = connection.vendor == 'postgresql'
    if postgresql:
        from pam.config.postgresql_preflight import verify_limited_database
        from pam.config.trial_resource_policy import install_postgresql_storage_policy
        from pam.jobs.postgresql_runtime import verify_trial_database

        verify_trial_database(profile, require_scheduler=False)
        verify_limited_database(component='backup')
        install_postgresql_storage_policy(profile.config_root)
        database = Path(profile.db_path)  # stable local backup process lock
    else:
        database = _database_binding(profile)
    owner = get_user_model().objects.get(pk=profile.synthetic_owner_id)
    from pam.config.trial_v2 import backup_paths

    packages, restores = map(_safe_root, backup_paths(profile, postgresql=postgresql))
    reports = _safe_root(profile.monitor['report_root'])
    roots = (packages, restores, reports)
    if any(a == b or a.is_relative_to(b) or b.is_relative_to(a) for i, a in enumerate(roots) for b in roots[i+1:]):
        raise TrialBackupError('TRIAL_STORAGE_ROOTS_OVERLAP')
    store = _body_store(profile, store)
    executable = _age_executable()
    identity = _identity(profile, identity_path)
    started = timezone.now()
    diagnostics.enter('EXECUTION_LOCKS')
    with ProcessLock(database.with_name(database.name + '.trial-backup.lock')), ProcessLock.for_connection(connection):
        # Both execution locks exclude a live backup/scheduler process. Check
        # their durable ownership before taking the shared storage lock; only
        # then can the existing abandoned-lease recovery distinguish a killed
        # backup from an active owner. V1 keeps its original strict preflight.
        diagnostics.enter('CHECK_EXECUTION_OWNERSHIP')
        _quiescent(include_backup_lease=False)
        with storage_lock():
            _quiescent(include_backup_lease=False)
            _reconcile_abandoned_lease(packages)
            _reconcile_interrupted_restore(profile, packages, reports, owner,
                postgresql=postgresql, verify_existing=verify_existing)
        _quiescent()
        diagnostics.enter('CHECK_EXISTING_BACKUP')
        prior = _load_report(profile)
        previous = prior if prior and prior.get('database_backend') == ('postgresql' if postgresql else None) else None
        carried_check = verified_encrypted_history(profile, prior.get('last_encrypted_check')) if prior else None
        check = carried_check if previous else None
        current = _existing(packages, owner)
        today = local_day()
        report_day = today
        # SQLite and PostgreSQL share the report directory, with separate package journals.
        prior_revision = previous['current']['revision_sha256'] if previous and previous.get('current') else None
        if prior_revision and current is None:
            raise TrialBackupError('TRIAL_DAILY_CURRENT_DIFFERS')
        current_revision = current['revision_sha256'] if current else None
        resume_published = current is not None and current_revision != prior_revision
        completed_today = previous and previous['local_day'] == today
        legacy_day = not postgresql and prior and previous is None and prior['local_day'] == today
        if verify_existing and (previous is None or current is None or resume_published):
            # A weekly receipt must never stand in for incomplete daily publication.
            raise TrialBackupError('TRIAL_EXISTING_PAIR_REQUIRED')
        pending = (None if verify_existing or legacy_day or completed_today else _recoverable_local_day_pair(
            packages, owner, day=today, backend='postgresql' if postgresql else None,
            recipient=None if resume_published else profile.backup['recipient']))
        if resume_published:
            report_day = _business_day(datetime.fromisoformat(current['snapshot_at']))
            if (report_day > today or (prior_revision and current['previous_revision_sha256'] != prior_revision)
                or (previous and previous['local_day'] >= report_day)
                or (report_day == today and (not pending or current['backup_id'] != str(pending.market_record.pk)))):
                raise TrialBackupError('TRIAL_DAILY_CURRENT_DIFFERS')
        # Original primitives acquire their own non-reentrant body lock once.
        diagnostics.enter('CAPACITY_PREFLIGHT')
        restore_bound = None
        if verify_existing:
            if identity is not None:
                restore_bound, reserve = _existing_restore_budget(current, packages)
            else:
                # No target/decrypt, but immutable/latest reports and native
                # output still consume bounded private disk space.
                reserve = _REPORT_RESERVE
        elif postgresql:
            reserve = _REPORT_RESERVE
        else:
            reserve = (0 if pending or resume_published else 12 * database.stat().st_size +
                10 * sum(RawBody.objects.filter(availability='PRESENT').values_list('size', flat=True)) + _REPORT_RESERVE)
        used = _capacity(profile, packages, restores, reserve=reserve,
            new_point=not (pending or resume_published or verify_existing or legacy_day or completed_today))
        if (verify_existing and not postgresql_backup_uses_disk(packages, restores, profile=profile)
                and used + reserve > actual_private_limit(profile)):
            raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
        status = 'EXISTING_PAIR_CHECK_ONLY' if verify_existing else 'BACKUP_ENCRYPTED_LOCAL_ONLY'
        # A resumed SQLite pair skips the allocation-sized preflight because its
        # plaintext already exists. Reserve its remaining writes against the whole site.
        pending_encryption = pending is not None and not pending.market_record.encrypted_sha256
        capacity_token = _capacity_check.set(
            (lambda size: _capacity(profile, packages, restores, reserve=size + _REPORT_RESERVE))
            if postgresql or pending_encryption else None)
        try:
            old = None
            if not verify_existing and completed_today and previous.get('current'):
                diagnostics.enter('CHECK_CURRENT_DAY_BACKUP')
                if current is None or resume_published:
                    raise TrialBackupError('TRIAL_DAILY_CURRENT_DIFFERS')
                status = ('CARRIED_BACKUP_LOCAL_DAY' if previous['rc_manifest_sha256']!=profile.rc_manifest_sha256
                    else 'ALREADY_BACKED_UP_LOCAL_DAY')
            elif resume_published:
                diagnostics.enter('CHECK_CURRENT_DAY_BACKUP')
                old = read_daily_publication_predecessor(packages, restores,
                    expected_current=current_revision, owner=owner)
            elif not verify_existing:
                if pending:
                    diagnostics.enter('CHECK_CURRENT_DAY_BACKUP')
                    result = pending
                else:
                    diagnostics.enter('CREATE_SPLIT_BACKUP')
                    # Never create another point after an incomplete allocation.
                    if any(_business_day(datetime.fromisoformat(m['snapshot_at'])) == today
                        for _, kind, m in _components(packages) if kind == 'PERSONAL'):
                        raise TrialBackupError('TRIAL_LOCAL_DAY_POINT_ALREADY_ALLOCATED')
                    assert_trial_operation_allowed(profile, operation='backup')
                    if postgresql:
                        verify_trial_database(profile, require_scheduler=False)
                    else:
                        _database_binding(profile)
                    result = create_split_backup(store, packages, owner=owner, profile=profile,
                        check_daily_peak=postgresql)
                    report_day = _business_day(result.personal_record.snapshot_at)
                if not result.personal_record.encrypted_sha256:
                    diagnostics.enter('ENCRYPT_PERSONAL')
                    assert_trial_operation_allowed(profile, operation='backup')
                    encrypt_split_package(result.personal_record, packages, profile.backup['recipient'], age_executable=executable)
                if not result.market_record.encrypted_sha256:
                    diagnostics.enter('ENCRYPT_MARKET')
                    assert_trial_operation_allowed(profile, operation='backup')
                    encrypt_split_package(result.market_record, packages, profile.backup['recipient'], personal_record=result.personal_record, age_executable=executable)
                diagnostics.enter('VERIFY_AND_PUBLISH')
                assert_trial_operation_allowed(profile, operation='backup')
                old = current
                current = publish_verified_market_current(result, packages, restores,
                    expected_previous=old['revision_sha256'] if old else None, owner=owner, age_executable=executable,
                    **({'retry_database_bytes': 448 * 1024**2} if pending and postgresql else {}))
            if current is None:
                raise TrialBackupError('TRIAL_EXISTING_PAIR_REQUIRED')
            if postgresql or resume_published:
                package = packages / UUID(current['backup_id']).hex
                manifest = strict_json(private_bytes(package / 'manifest.json', max_bytes=4*1024*1024))
                if manifest.get('source_backend') != ('postgresql' if postgresql else None):
                    raise TrialBackupError('TRIAL_EXISTING_PAIR_REQUIRED')
            if old:
                diagnostics.enter('RETIRE_PREVIOUS_MARKET')
                assert_trial_operation_allowed(profile, operation='backup')
                retire_market_package(BackupRecord.objects.get(pk=old['backup_id']), packages,
                    expected_current=current['revision_sha256'], owner=owner)
                _reclaim_retired_target(old, restores, packages, current, owner)
                if carried_check and carried_check['market_backup_id'] == old['backup_id']:
                    # The earlier immutable report is the exact successful
                    # weekly target journal. Preserve it and native DB proof.
                    _reclaim_retired_target(dict(backup_id=old['backup_id'],
                        target=carried_check['combined_target'], target_files=carried_check['target_files']),
                        restores, packages, current, owner)
            if identity is not None:
                diagnostics.enter('CHECK_ENCRYPTED_RESTORE')
                if restore_bound is None:
                    check = _check_existing(profile, current, packages, restores, owner, identity, executable)
                else:
                    with bounded_restore_databases(restore_bound):
                        check = _check_existing(profile, current, packages, restores, owner, identity, executable)
            diagnostics.enter('CHECK_FINAL_CAPACITY')
            restore_status = ('VERIFIED' if check and timezone.now() < datetime.fromisoformat(check['checked_at']) + timedelta(seconds=profile.backup['encrypted_restore_interval_seconds'])
                else 'OVERDUE_IDENTITY_REQUIRED' if check else 'DUE_IDENTITY_REQUIRED')
            report = dict(schema_version=2, kind='PAMTrialBackupCheckV2', operation_id=str(uuid4()),
                started_at=started.isoformat(), completed_at=timezone.now().isoformat(), exit_code=0,
                scope_sha256=profile.scope_sha256, contract_sha256=profile.contract_sha256,
                rc_manifest_sha256=profile.rc_manifest_sha256, profile_sha256=profile.profile_sha256,
                synthetic_owner_id=owner.pk, local_day=previous['local_day'] if verify_existing else report_day,
                status=status, copy_scope='LOCAL_ONLY', formal_gate5='BLOCKED_INDEPENDENT_COPY',
                current=current, restore_status=restore_status, last_encrypted_check=check,
                personal_points=_personal_count(packages), storage_bytes=_capacity(profile, packages, restores, reserve=0),
                error_category=None)
            if verify_existing:
                from pam.config.trial_backup_status import daily_receipt_completion

                report['daily_completed_at'] = daily_receipt_completion(previous)
            if postgresql:
                report['database_backend'] = 'postgresql'
            diagnostics.enter('WRITE_RECEIPTS')
            assert_trial_operation_allowed(profile, operation='backup')
            atomic_private_json(reports / ('trial-backup-v2-' + report['operation_id'] + '.json'), report)
            atomic_private_json(reports / 'trial-backup-v2.json', report)
            return report
        finally:
            _capacity_check.reset(capacity_token)


def run_trial_backup_v2(profile, *, identity_path=None, store=None, verify_existing=False):
    diagnostics = _BackupDiagnostics()
    try:
        report = _run_trial_backup_v2(profile, diagnostics, identity_path=identity_path, store=store,
            verify_existing=verify_existing)
    except Exception as exc:
        diagnostics.emit(verify_existing=verify_existing, outcome='FAILED', error=exc)
        try:
            # Preserve the immutable good receipts and the original shared failure record.
            reports = _safe_root(profile.monitor['report_root'])
            mode = 'weekly' if verify_existing else 'daily'
            failure = dict(schema_version=2,
                kind='PAMTrialBackupFailureV2', scope_sha256=profile.scope_sha256,
                rc_manifest_sha256=profile.rc_manifest_sha256, failed_at=timezone.now().isoformat(),
                category=exc.category if isinstance(exc, TrialBackupError) else 'TRIAL_SPLIT_BACKUP_FAILED',
                phase=diagnostics.phase, mode=mode)
            if connection.vendor == 'postgresql':
                failure['database_backend'] = 'postgresql'
            atomic_private_json(reports / ('trial-backup-v2-' + mode + '-failure.json'), failure)
        except (OSError, ValueError):
            pass  # systemd/stderr remains a real failure when storage is full
        if isinstance(exc, TrialBackupError):
            raise
        raise TrialBackupError('TRIAL_SPLIT_BACKUP_FAILED') from None
    diagnostics.emit(verify_existing=verify_existing, outcome='SUCCEEDED')
    return report
