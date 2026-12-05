"""Read-only V2 backup observation from a closed report and its native receipts."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from hashlib import file_digest
from pathlib import Path
import sqlite3
from urllib.parse import quote
from uuid import UUID

from .trial_profile import closed, digest, private_bytes, strict_json
from .trial_v2 import backup_paths, hash_json


def _file_hash(path):
    path = Path(path)
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise ValueError('V2 backup file unavailable.')
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def encrypted_proof_error(check, kind, proof, *, valid_time=True):
    if (hash_json(proof) != check[kind + '_integrity_sha256'] or not valid_time
            or proof.get('encrypted_restore', {}).get('kind') != kind.upper()):
        return 'PROOF'
    if any(proof.get(key) != check[key] for key in ('snapshot_id', 'source_snapshot_sha256', 'personal_hash')):
        return 'BINDING'
    transport = proof['encrypted_restore']
    if transport.get('personal_cipher_sha256') != check['personal_cipher_sha256'] or (
            kind == 'combined' and transport.get('market_cipher_sha256') != check['market_cipher_sha256']):
        return 'CIPHER'
    return None


@contextmanager
def _restore_reader(profile, *, postgresql):
    sql = 'SELECT status,finished_at,integrity FROM backup_restoretestrecord WHERE id=? AND backup_id=? AND owner_id=?'
    if postgresql:
        from psycopg import Error
        from .postgresql_production import local_socket_selected, read_production_postgresql

        try:
            with read_production_postgresql(profile.config_root, local_socket=local_socket_selected()) as db:
                def read(identity, backup):
                    row = db.execute(sql.replace('?', '%s'), (UUID(identity), UUID(backup), profile.synthetic_owner_id)).fetchone()
                    return row if row is None else (row[0], row[1].isoformat() if row[1] else None, row[2])
                yield read
        except Error:
            raise ValueError('PostgreSQL backup evidence unavailable.') from None
        return

    uri = 'file:' + quote(profile.db_path.as_posix(), safe='/:') + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.execute('PRAGMA query_only=ON')
        def read(identity, backup):
            row = db.execute(sql, (UUID(identity).hex, UUID(backup).hex, profile.synthetic_owner_id)).fetchone()
            return row if row is None else (row[0], row[1], strict_json(row[2].encode()))
        yield read


_FAILURE_PHASES = frozenset((
    'AUTHORIZE', 'BIND_INPUTS', 'EXECUTION_LOCKS', 'CHECK_EXECUTION_OWNERSHIP', 'CHECK_EXISTING_BACKUP',
    'CAPACITY_PREFLIGHT', 'CHECK_CURRENT_DAY_BACKUP', 'CREATE_SPLIT_BACKUP', 'ENCRYPT_PERSONAL',
    'ENCRYPT_MARKET', 'VERIFY_AND_PUBLISH', 'RETIRE_PREVIOUS_MARKET', 'CHECK_ENCRYPTED_RESTORE',
    'CHECK_FINAL_CAPACITY', 'WRITE_RECEIPTS',
))
_DAILY_ONLY_PHASES = frozenset((
    'CHECK_CURRENT_DAY_BACKUP', 'CREATE_SPLIT_BACKUP', 'ENCRYPT_PERSONAL', 'ENCRYPT_MARKET',
    'VERIFY_AND_PUBLISH', 'RETIRE_PREVIOUS_MARKET',
))


def _read_failure(path, profile, *, backend, now, mode=None):
    from .trial_backup_outcome import SAFE_REFUSALS

    try:
        failed = strict_json(private_bytes(path))
        if (type(failed) is not dict or failed.get('kind') != 'PAMTrialBackupFailureV2'
            or failed.get('database_backend') != backend or failed.get('scope_sha256') != profile.scope_sha256
            or failed.get('rc_manifest_sha256') != profile.rc_manifest_sha256 or failed.get('mode') != mode):
            return None
        instant = datetime.fromisoformat(failed['failed_at'])
        phase = failed.get('phase')
        if instant.utcoffset() is None or instant > now or (mode is None and phase not in _DAILY_ONLY_PHASES):
            return None
        category = failed.get('category')
        category = category if type(category) is str and category in SAFE_REFUSALS else 'TRIAL_SPLIT_BACKUP_FAILED'
        return instant, category, phase if type(phase) is str and phase in _FAILURE_PHASES else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def daily_receipt_completion(report):
    """A weekly report relays the last daily completion for the same revision."""
    if report['status'] == 'EXISTING_PAIR_CHECK_ONLY':
        return report.get('daily_completed_at')
    return report['completed_at']


def read_backup_status(profile, *, now):
    result = dict(copy_scope='LOCAL_ONLY', daily_status='UNKNOWN', restore_status='DUE_IDENTITY_REQUIRED',
        last_encrypted_restore_at=None, personal_points=None, error_category=None)
    daily_failure = weekly_failure = None
    daily_success = restore_success = None
    try:
        from .postgresql_production import production_postgresql_selected

        postgresql = production_postgresql_selected(profile.config_root)
        backend = 'postgresql' if postgresql else None
        root = Path(profile.monitor['report_root'])
        legacy = _read_failure(root / 'trial-backup-v2-failure.json', profile, backend=backend, now=now)
        daily_failure = _read_failure(root / 'trial-backup-v2-daily-failure.json', profile,
            backend=backend, now=now, mode='daily')
        if legacy and (daily_failure is None or legacy[0] > daily_failure[0]):
            daily_failure = legacy
        weekly_failure = _read_failure(root / 'trial-backup-v2-weekly-failure.json', profile,
            backend=backend, now=now, mode='weekly')
        report_raw=private_bytes(root / 'trial-backup-v2.json', max_bytes=4*1024*1024)
        report = strict_json(report_raw)
        from .trial_sources import carried_backup_report,is_all_confirmed
        if report.get('database_backend') != backend or (not postgresql and 'database_backend' in report):
            raise ValueError('V2 backup database binding rejected.')
        carried = not postgresql and carried_backup_report(profile, report_raw, report)
        keys = 'schema_version kind operation_id started_at completed_at exit_code scope_sha256 contract_sha256 rc_manifest_sha256 profile_sha256 synthetic_owner_id local_day status copy_scope formal_gate5 current restore_status last_encrypted_check personal_points storage_bytes error_category'
        if 'daily_completed_at' in report:
            keys += ' daily_completed_at'
        closed(report, keys + (' database_backend' if postgresql else ''))
        completed = datetime.fromisoformat(report['completed_at'])
        if (type(report['schema_version']) is not int or report['schema_version'] != 2 or report['kind'] != 'PAMTrialBackupCheckV2'
            or report['copy_scope'] != 'LOCAL_ONLY' or type(report['exit_code']) is not int or report['exit_code'] != 0
            or report['synthetic_owner_id'] != profile.synthetic_owner_id
            or (not carried and any(report[k] != getattr(profile, k) for k in ('scope_sha256', 'contract_sha256', 'rc_manifest_sha256')))
            or (is_all_confirmed(profile) and not carried and report['profile_sha256']!=profile.profile_sha256)
            or completed.utcoffset() is None or not datetime.fromisoformat(report['started_at']) <= completed <= now
            or type(report['personal_points']) is not int or report['personal_points'] < 1
            or (not postgresql and report['personal_points'] > 32)):
            raise ValueError('V2 backup report binding rejected.')
        current = report['current']
        daily = datetime.fromisoformat(current['published_at'])
        if daily.utcoffset() is None or daily > completed:
            raise ValueError('V2 daily publication time differs.')
        daily_completion = daily_receipt_completion(report)
        if daily_completion is not None:
            daily_completion = datetime.fromisoformat(daily_completion)
            if daily_completion.utcoffset() is None or not daily <= daily_completion <= completed:
                raise ValueError('V2 daily receipt completion differs.')
        revision = current['revision_sha256']
        digest(revision)
        packages, _ = backup_paths(profile, postgresql=postgresql)
        pointer = strict_json(private_bytes(packages / '.market-current/current.json'))
        value = strict_json(private_bytes(packages / '.market-current' / (revision + '.json'), max_bytes=4*1024*1024))
        if pointer != {'revision_sha256': revision} or hash_json(value) != revision or dict(value, revision_sha256=revision) != current:
            raise ValueError('V2 current journal/report differs.')
        for key, cipher_key in (('backup_id', 'cipher'), ('personal_backup_id', 'personal_cipher')):
            identity = UUID(current[key]).hex
            if _file_hash(packages / (identity + '.age')) != current[cipher_key]['cipher_sha256']:
                raise ValueError('V2 current cipher differs.')
        with _restore_reader(profile, postgresql=postgresql) as read:
            def native(identity, backup):
                row = read(identity, backup)
                if not row or row[0] != 'PASS' or not row[1]:
                    raise ValueError('V2 actual native restore receipt unavailable.')
                return row[1], row[2]
            _, integrity = native(current['restore_receipt_id'], current['backup_id'])
            if integrity != current['restore']:
                raise ValueError('V2 daily proof differs from native DB receipt.')
            check = report['last_encrypted_check']
            if check and check['rc_manifest_sha256'] == profile.rc_manifest_sha256:
                closed(check, 'checked_at rc_manifest_sha256 personal_restore_id combined_restore_id personal_cipher_sha256 market_cipher_sha256 personal_backup_id market_backup_id snapshot_id source_snapshot_sha256 personal_hash market_hash personal_integrity_sha256 combined_integrity_sha256 combined_target target_files')
                for kind, backup_key in (('personal', 'personal_backup_id'), ('combined', 'market_backup_id')):
                    finished, proof = native(check[kind + '_restore_id'], check[backup_key])
                    failure = encrypted_proof_error(check, kind, proof)
                    if failure:
                        raise ValueError({'PROOF': 'V2 encrypted native proof differs.',
                            'BINDING': 'V2 encrypted snapshot identity differs.',
                            'CIPHER': 'V2 encrypted cipher identities differ.'}[failure])
                    if kind == 'combined':
                        parsed = datetime.fromisoformat(finished)
                        expected = datetime.fromisoformat(check['checked_at'])
                        if parsed.utcoffset() is None:
                            parsed = parsed.replace(tzinfo=expected.tzinfo)
                        if parsed != expected or not expected <= now:
                            raise ValueError('V2 encrypted date differs from native receipt.')
                result['last_encrypted_restore_at'] = check['checked_at']
                result['restore_status'] = 'VERIFIED' if now < expected + timedelta(seconds=profile.backup['encrypted_restore_interval_seconds']) else 'OVERDUE_IDENTITY_REQUIRED'
                restore_success = expected
        result['daily_status'] = 'CURRENT' if daily <= now < daily + timedelta(seconds=profile.backup['daily_interval_seconds'] + 3600) else 'OVERDUE'
        result['personal_points'] = report['personal_points']
        daily_success = daily_completion
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        result.update(daily_status='UNKNOWN', restore_status='UNKNOWN')
    active = []
    if daily_failure and (daily_success is None or daily_success <= daily_failure[0]):
        result['daily_status'] = 'FAILED'
        active.append(daily_failure)
    if weekly_failure and (restore_success is None or restore_success <= weekly_failure[0]):
        result['restore_status'] = 'FAILED'
        active.append(weekly_failure)
    if active:
        _, category, phase = max(active, key=lambda failure: failure[0])
        result['error_category'] = category
        if phase:
            result['phase'] = phase
    return result
