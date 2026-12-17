"""Read the sanitized backup journal published by the formal host operator."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re

from .formal_evidence import read_formal_evidence


_FILENAME = 'formal-backup-evidence.json'
_KINDS = ('initial', 'daily', 'restore', 'independent')
_SHA256 = re.compile('[0-9a-f]{64}')
_INSTANT = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)')
_INITIAL = ('captured_at ciphertext_bytes ciphertext_sha256 retrieval_source '
            'ciphertext_verified_at_each_transfer native_pg_restore_verified_at restored_tables_exact '
            'database_guards restricted_runtime_preflight_passed cutover_at')
_DAILY = 'status scheduled_for started_at finished_at ciphertext_sha256 ciphertext_bytes'
_ROUTINE = 'status finished_at ciphertext_sha256'
_EXTRA = {
    'restore': 'restored_tables_exact database_guards restricted_runtime_preflight_passed',
    'independent': 'retrieval_source ciphertext_verified_at_each_transfer',
}
_INDEPENDENT_SOURCES = {'independent-operator-disk', 'independent-off-host-storage'}


def _fields(row, names):
    if type(row) is not dict or set(row) != set(names.split()):
        raise ValueError('Unexpected backup evidence fields.')


def _instant(value):
    if not isinstance(value, str) or _INSTANT.fullmatch(value) is None:
        raise ValueError('An aware ISO timestamp is required.')
    return datetime.fromisoformat(value)


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def _digest(value):
    if type(value) is not str or _SHA256.fullmatch(value) is None or value == '0' * 64:
        raise ValueError('A nonzero ciphertext digest is required.')
    return value


def _restore_proof(row):
    if (not _positive(row['restored_tables_exact']) or not _positive(row['database_guards'])
            or row['restricted_runtime_preflight_passed'] is not True):
        raise ValueError('Native recovery and restricted runtime preflight are required.')


def _independent_proof(row):
    if (row['retrieval_source'] not in _INDEPENDENT_SOURCES
            or row['ciphertext_verified_at_each_transfer'] is not True):
        raise ValueError('Verified retrieval from independent storage is required.')


def _initial(row, now):
    _fields(row, _INITIAL)
    _digest(row['ciphertext_sha256'])
    _restore_proof(row)
    _independent_proof(row)
    captured = _instant(row['captured_at'])
    restored = _instant(row['native_pg_restore_verified_at'])
    cutover = _instant(row['cutover_at'])
    if not _positive(row['ciphertext_bytes']) or not captured <= restored <= cutover <= now:
        raise ValueError('The initial recovery must precede the formal cutover.')
    return dict(status='VERIFIED', captured_at=captured.isoformat(), restored_at=restored.isoformat(),
                restored_tables=row['restored_tables_exact'], database_guards=row['database_guards'])


def _daily(row, initial, now):
    _fields(row, _DAILY)
    scheduled = _instant(row['scheduled_for'])
    started = _instant(row['started_at'])
    finished = _instant(row['finished_at'])
    status = row['status']
    next_slot = scheduled + timedelta(days=1)
    if not scheduled <= started <= finished <= now or started >= next_slot:
        raise ValueError('Backup time differs from the recorded schedule slot.')
    if initial is None or scheduled < _instant(initial['cutover_at']) or row['ciphertext_sha256'] == initial['ciphertext_sha256']:
        raise ValueError('An initial cutover point cannot establish a scheduled backup.')
    if status == 'VERIFIED':
        _digest(row['ciphertext_sha256'])
        if not _positive(row['ciphertext_bytes']):
            raise ValueError('Sealed ciphertext size is required.')
        if now >= next_slot:
            status = 'OVERDUE'
    elif status != 'FAILED' or row['ciphertext_sha256'] is not None or row['ciphertext_bytes'] is not None:
        raise ValueError('Invalid scheduled backup result.')
    return dict(status=status, checked_at=finished.isoformat())


def _bound_result(kind, row, daily, now):
    status = row.get('status') if type(row) is dict else None
    if status == 'VERIFIED':
        _fields(row, _ROUTINE + ' ' + _EXTRA[kind])
        (_restore_proof if kind == 'restore' else _independent_proof)(row)
    elif status == 'FAILED':
        _fields(row, _ROUTINE)
    else:
        raise ValueError('Invalid backup verification result.')
    finished = _instant(row['finished_at'])
    if (daily is None or daily['status'] != 'VERIFIED' or _digest(row['ciphertext_sha256']) != daily['ciphertext_sha256']
            or not _instant(daily['finished_at']) <= finished <= now):
        raise ValueError('Verification does not match a completed scheduled backup.')
    return dict(status=status, checked_at=finished.isoformat())


def read_formal_backup(root: Path | None, *, origin, database, now=None):
    """Project historical cutover proof and separate routine results from the journal and optional failure receipt."""
    now = datetime.now(timezone.utc) if now is None else now
    result = {kind: dict(status='PENDING', checked_at=None) for kind in _KINDS[1:]}
    result['initial'] = dict(status='PENDING', captured_at=None, restored_at=None, restored_tables=None,
                             database_guards=None)
    if root is None:
        return result
    try:
        journal = read_formal_evidence(Path(root), _FILENAME)
        if (type(journal) is not dict or type(journal.get('schema_version')) is not int
                or journal['schema_version'] != 1 or journal.get('kind') != 'PAMFormalBackupEvidenceV1'
                or journal.keys() - {*_KINDS, 'schema_version', 'kind', 'binding'}
                or not origin or not database
                or journal.get('binding') != {'origin': origin, 'database': database}):
            raise ValueError('Unknown formal backup journal schema.')
    except FileNotFoundError:
        return result
    except (OSError, ValueError, TypeError, RecursionError):
        for item in result.values():
            item['status'] = 'UNKNOWN'
        return result

    initial = daily = None
    if 'initial' in journal:
        try:
            result['initial'] = _initial(journal['initial'], now)
            initial = journal['initial']
        except (ValueError, TypeError, OverflowError):
            result['initial']['status'] = 'UNKNOWN'
    if 'daily' in journal:
        try:
            result['daily'] = _daily(journal['daily'], initial, now)
            daily = journal['daily']
        except (ValueError, TypeError, OverflowError):
            result['daily']['status'] = 'UNKNOWN'
    for kind in ('restore', 'independent'):
        if kind in journal:
            try:
                result[kind] = _bound_result(kind, journal[kind], daily, now)
                if result['daily']['status'] == 'OVERDUE' and result[kind]['status'] == 'VERIFIED':
                    result[kind]['status'] = 'PREVIOUS_VERIFIED'
            except (ValueError, TypeError, OverflowError):
                result[kind]['status'] = 'UNKNOWN'
    if daily is not None and 'FAILED' in (result['daily']['status'], result['restore']['status']):
        try:
            failure = read_formal_evidence(Path(root), 'formal-backup-failure.json')
            stage = failure['stage']
            if failure['started_at'] == daily['started_at']:
                if result['daily']['status'] == 'FAILED' and stage in ('export', 'encrypt', 'publish'):
                    result['daily']['failure_stage'] = stage
                elif result['restore']['status'] == 'FAILED' and stage in ('restore', 'verify'):
                    result['restore']['failure_stage'] = stage
        except (OSError, KeyError, ValueError, TypeError, RecursionError):
            # Optional diagnostic loss cannot invalidate a verified journal.
            return result
    return result


def read_backup_history(root, start, end, kind=None):
    if not root:
        return []
    try:
        rows = read_formal_evidence(Path(root), 'formal-backup-history.json')
        if not isinstance(rows, list):
            return []
        events = {}
        for row in rows:
            _fields(row, 'kind status scheduled_for started_at finished_at')
            name, status = row['kind'], row['status']
            if name not in _KINDS[1:] or status not in ('VERIFIED', 'FAILED') or (kind and kind != name):
                continue
            finished = _instant(row['finished_at']).astimezone(timezone.utc)
            if not start <= finished < end:
                continue
            scheduled = _instant(row['scheduled_for']).astimezone(timezone.utc)
            begun = _instant(row['started_at']).astimezone(timezone.utc) if row['started_at'] is not None else None
            if scheduled <= (begun or finished) <= finished:
                events[finished, name] = dict(kind=name, status=status, scheduled_for=scheduled,
                                              started_at=begun, finished_at=finished)
        return [events[key] for key in sorted(events)]
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return []
