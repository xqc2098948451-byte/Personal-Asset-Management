"""Native MARKET_LATEST publication and resumable, exact-member retirement.

All public entry points take the original non-reentrant storage lock once.
Publication executes a real fresh-target restore itself; no caller proof or
caller package path is accepted. Immutable hash-addressed publication records
retain previous current identities. Retirement first durably records intent,
then commits RETIRING before removing any allowed file, finally RETIRED.

Only plaintext is required on ordinary days. An explicitly supplied disposable
identity enables independent encrypted PERSONAL and combined checks and is
never read or removed by this module. The operator owns its import/withdrawal.
Scheduling/admission of the seven-day requirement belongs to trial policy.
"""
from contextlib import closing, nullcontext
from functools import wraps
import hashlib
import os
from pathlib import Path
import re
import shutil
import sqlite3
from uuid import uuid4

from django.db import connection
from django.utils import timezone

from pam.config.trial_resource_policy import postgresql_backup_uses_disk
from pam.market.body_intents import storage_lock, _durable_write
from pam.market.evidence import BodyStore
from . import split_contract as personal, split_market_contract as market
from .models import BackupLease, BackupRecord, RestoreTestRecord
from .package import BackupInvalid, _hash, _safe_root, _write, _require_backup_publication_allowed, publication_database_path
from .restore import RestoreInvalid, _regular, _TARGET
from .split_restore import _load as load_personal, _read_json
from .split_market import (_load_market, _root_size, _PrivateCapacity, _contract_for_version, check_private_write_peak,
    _restore_split_backup_locked)
from .split_encryption import (EncryptionError, _cipher_receipt, _PG_PERSONAL_RECEIPT, encryption_write_peak,
    _restore_encrypted_split_locked, _restore_encrypted_personal_locked)
from .split_restore import bounded_restore_databases

_POSTGRESQL_RESTORE_DATABASE_MAX = 512 * 1024**2
_MAX_JOURNAL_BYTES = 4 * 1024**2

class MarketLifecycleError(BackupInvalid):
    pass


_REV_FIELDS = frozenset(('format backup_id personal_backup_id owner_id snapshot_id snapshot_at '
    'source_snapshot_sha256 schema_hash personal_hash personal_manifest_sha256 market_hash '
    'market_manifest_sha256 date_vector selected bodies projection exceptions files cipher personal_cipher '
    'previous_revision_sha256 published_at verification_kind encrypted_check restore restore_receipt_id '
    'target target_files personal_check').split())
_INTENT_FIELDS = frozenset(('format old_revision_sha256 new_revision_sha256 backup_id owner_id files').split())
_JOURNAL_NAME = re.compile(r'(?:current|[0-9a-f]{64}|retire-[0-9a-f]{32}|retired-[0-9a-f]{32}|\.next-[0-9a-f]{64})\.json\Z')
_MAX_JOURNAL_FILES = 1024
_DAILY_TARGET = re.compile(r'daily-[0-9a-f]{32}\Z')


def _entrypoint(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            with storage_lock():
                return fn(*args, **kwargs)
        except (RestoreInvalid, EncryptionError, BackupInvalid, ValueError, TypeError,
                KeyError, sqlite3.DatabaseError, BackupRecord.DoesNotExist,
                RestoreTestRecord.DoesNotExist) as exc:
            if isinstance(exc, MarketLifecycleError):
                raise
            raise MarketLifecycleError('Market lifecycle validation failed closed.') from exc
    return run


def _checkpoint(name):
    """Crash injection seam; never supplies authority or skips a check."""


def _sync_dir(path):
    # Windows publication uses MoveFileExW WRITE_THROUGH below. Native Linux
    # qualification additionally tests real directory fsync on the host mount.
    if os.name == 'nt':
        return
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _replace(source, target):
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        if not move(str(source), str(target), 0x1 | 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(source, target)
    _sync_dir(target.parent)


def _busy():
    if (connection.in_atomic_block or BackupLease.objects.filter(active=True).exists() or
            RestoreTestRecord.objects.filter(status='RUNNING').exists()):
        raise MarketLifecycleError('Active backup/restore consumer prevents lifecycle publication.')


def _require_mutation_allowed():
    try:
        _require_backup_publication_allowed(publication_database_path())
    except BackupInvalid as exc:
        raise MarketLifecycleError('Market lifecycle mutation is disabled in a restore environment.') from exc


def _mutation(fn):
    locked = _entrypoint(fn)
    @wraps(fn)
    def run(*args, **kwargs):
        # On Windows even acquiring storage_lock creates a DB-adjacent sidecar.
        # Refuse restored runtimes before that write, then recheck under lock.
        _require_mutation_allowed()
        return locked(*args, **kwargs)
    return run


def _digest(value):
    return hashlib.sha256(personal.canonical(value)).hexdigest()


def _fingerprint(path):
    _regular(path)
    return dict(size=path.stat().st_size, sha256=_hash(path))


def _flush_files(root, files):
    """Order every validated artifact's bytes and directory entries before current."""
    directories = {root}
    for name in files:
        path = root / name
        _regular(path)
        # Windows CRT _commit rejects read-only descriptors; r+b never truncates
        # or writes bytes, and preserves the validated immutable contents.
        with path.open('r+b' if os.name == 'nt' else 'rb') as stream:
            os.fsync(stream.fileno())
        parent = path.parent
        while parent != root:
            directories.add(parent)
            parent = parent.parent
    for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
        _sync_dir(directory)


def _journal(root, *, create=False):
    journal = root / '.market-current'
    BodyStore._check_components(journal)
    if not journal.exists():
        if not create:
            return journal
        journal.mkdir(mode=0o700)
        _sync_dir(root)
    if not journal.is_dir():
        raise MarketLifecycleError('Current journal is not a regular directory.')
    count = 0
    for child in journal.iterdir():
        count += 1
        if not _JOURNAL_NAME.fullmatch(child.name) or count > _MAX_JOURNAL_FILES:
            raise MarketLifecycleError('Unknown or excessive current journal entries.')
        _regular(child)
        if child.stat().st_size > _MAX_JOURNAL_BYTES:
            raise MarketLifecycleError('Current journal member exceeded its byte bound.')
    return journal


def _put(root, path, value):
    """Immutable canonical write, accounting for all failed staging before I/O."""
    raw = personal.canonical(value)
    if len(raw) > _MAX_JOURNAL_BYTES:
        raise MarketLifecycleError('Lifecycle record exceeds its closed byte bound.')
    if path.exists():
        if _read_json(path, _MAX_JOURNAL_BYTES)[0] != raw:
            raise MarketLifecycleError('Immutable lifecycle preimage differs.')
        return
    capacity = _PrivateCapacity(root)
    capacity.reserve(len(raw))
    if len(list(path.parent.iterdir())) >= _MAX_JOURNAL_FILES:
        raise MarketLifecycleError('Lifecycle journal capacity exhausted.')
    _write(path, raw)
    _sync_dir(path.parent)


def _revision(journal, digest):
    if type(digest) is not str or not personal.SHA256.fullmatch(digest):
        raise MarketLifecycleError('Current revision identity is invalid.')
    raw, value = _read_json(journal / (digest + '.json'), _MAX_JOURNAL_BYTES)
    if (hashlib.sha256(raw).hexdigest() != digest or type(value) is not dict or
            set(value) != _REV_FIELDS or value['format'] != 'pam-market-current-v2'):
        raise MarketLifecycleError('Current publication seal differs.')
    return value


def _head(journal):
    pointer = journal / 'current.json'
    BodyStore._check_components(pointer)
    if not pointer.exists():
        return None, None
    _, value = _read_json(pointer, personal.MAX_MANIFEST_BYTES)
    if type(value) is not dict or set(value) != {'revision_sha256'}:
        raise MarketLifecycleError('Current pointer fields differ.')
    digest = value['revision_sha256']
    return digest, _revision(journal, digest)


def _pair(record_id, root, owner_id, *, statuses=('READY',), plan_capacity=False):
    record = BackupRecord.objects.get(pk=record_id)
    if record.status not in statuses or record.owner_id != owner_id or record.package_name != record.pk.hex:
        raise MarketLifecycleError('Market record is not owner-bound and in the required lifecycle state.')
    package = root / record.pk.hex
    BodyStore._check_components(package)
    _, header = _read_json(package / 'manifest.json', personal.MAX_MARKET_MANIFEST_BYTES)
    if type(header) is not dict or header.get('component') != 'MARKET_LATEST':
        raise MarketLifecycleError('Only split MARKET_LATEST is eligible.')
    primary = BackupRecord.objects.get(pk=header['personal_backup_id'])
    if primary.status != 'READY' or primary.owner_id != owner_id or primary.package_name != primary.pk.hex:
        raise MarketLifecycleError('Bound PERSONAL record is not durable READY.')
    BodyStore._check_components(root / primary.pk.hex)
    pm, tables = load_personal(primary, root / primary.pk.hex)
    mm, market_tables = _load_market(record, package, primary, pm, tables)
    _, cipher = _cipher_receipt(record, root)
    _, primary_cipher = _cipher_receipt(primary, root)
    if cipher['component'] != 'MARKET_LATEST' or primary_cipher['component'] != 'PERSONAL':
        raise MarketLifecycleError('Ciphertext descriptor components differ.')
    files = {record.pk.hex + '/' + name: _fingerprint(package / name)
        for name in ('manifest.json', *sorted(mm['files']))}
    for suffix in ('.age', '.age.json'):
        files[record.pk.hex + suffix] = _fingerprint(root / (record.pk.hex + suffix))
    observations = {r['id']: r for r in market.records(market_tables, 'market_observation')}
    evidence = {r['id']: r for r in market.records(market_tables, 'market_rawmarketevidence')}
    selected = [dict(item, observations=[dict(id=identity,
        payload_sha256=observations[identity]['payload_hash'], evidence_id=observations[identity]['evidence_id'],
        body_sha256=evidence[observations[identity]['evidence_id']]['body_id'])
        for identity in item['identities']]) for item in mm['date_vector']]
    result = primary, record, mm, files, cipher, primary_cipher, selected
    if plan_capacity:
        return (*result, _restore_capacity_plan_for_backend(tables, market_tables, mm, root))
    return result


def _restore_capacity_plan_for_backend(personal_tables, market_tables, manifest, root):
    if connection.vendor == 'sqlite':
        return _restore_capacity_plan(connection.connection, personal_tables, market_tables, manifest)
    from tempfile import TemporaryDirectory

    from .postgresql_split import SCHEMA_SCRATCH_BYTES, create_restore_schema

    _PrivateCapacity(root).check(SCHEMA_SCRATCH_BYTES)
    with TemporaryDirectory(prefix='.restore-plan-', dir=root) as scratch:
        schema = Path(scratch) / 'schema.sqlite3'
        create_restore_schema(schema, personal_tables, manifest['migrations'])
        with closing(sqlite3.connect(schema.as_uri() + '?mode=ro', uri=True)) as database:
            return _restore_capacity_plan(database, personal_tables, market_tables, manifest, projected=True)


def _restore_capacity_plan(database, personal_tables, market_tables, manifest, *, projected=False):
    """Read-only upper bound for the *specific* already validated projection.

    Only trusted SQLite schema metadata is read, and it must match the
    validated snapshot schema. PostgreSQL sources supply a freshly bootstrapped
    schema containing only the fixed seed.
    SQLite table/index records count actual scalar lengths and serial headers.
    Eight times record bytes covers <=25% B-tree fill, internal separators,
    overflow-page headers and import/update fragmentation; four root pages per
    B-tree cover small/empty trees. Rollback/header peak is reserved separately.

    Bootstrap allowance uses bounded installed DDL, every table/index root,
    a page per trusted migration row and 64 pages for fixed native seeds,
    multiplied by four for trusted migration table remakes and fragmentation.
    Its 4 MiB floor/32 MiB ceiling qualify this fixed schema, not payload size;
    a larger schema needs a reviewed planner update, not unbounded allocation.
    Planning adds only <=2 MiB DDL and small index metadata to Task2's existing
    loaded rows; no payload copy/JSON serialization or in-memory DB import.
    This stays below the 256 MiB borrowed budget rather than consuming a second
    full PERSONAL/MARKET image. Large strings are measured without encoding.
    """
    objects, ddl_bytes, roots = database.execute("SELECT COUNT(*), COALESCE(SUM(length(CAST(sql AS BLOB))),0), "
        "COALESCE(SUM(type IN ('table','index')),0) FROM sqlite_master").fetchone()
    if objects > 4096 or ddl_bytes > 2 * 1024 * 1024:
        raise MarketLifecycleError('Trusted restore capacity schema exceeds its planning bound.')
    if personal.schema_hash(database) != manifest['schema_hash']:
        raise MarketLifecycleError('Trusted restore capacity schema differs from the snapshot.')
    # The native fresh restore uses SQLite's default page size. A source with a
    # larger page size is conservatively accounted too. This empty memory handle
    # only reads one PRAGMA; it never builds schema or imports rows.
    with closing(sqlite3.connect(':memory:')) as empty:
        page = max(empty.execute('PRAGMA page_size').fetchone()[0],
            database.execute('PRAGMA page_size').fetchone()[0])
    if not 512 <= page <= 65536 or page & (page - 1):
        raise MarketLifecycleError('Unsupported restore capacity page size.')
    schema = max(4 * 1024 * 1024,
        4 * (ddl_bytes + page * (roots + len(manifest['migrations']) + 64)))
    if schema > 32 * 1024 * 1024:
        raise MarketLifecycleError('Trusted bootstrap exceeds the bounded schema allowance.')

    def scalar_bytes(value):
        if value is None:
            return 0
        if isinstance(value, str):
            return len(value) if value.isascii() else 4 * len(value)
        # Both integer/REAL payloads are <=8 bytes; each serial-type header is
        # separately budgeted at its maximum nine-byte varint width.
        return 8

    def growth(tables, contract):
        total = 0
        for table, columns in contract.items():
            indexes = database.execute('SELECT name FROM pragma_index_list(?)', (table,)).fetchall()
            if len(indexes) > 32:
                raise MarketLifecycleError('Restore capacity index count exceeds its bound.')
            index_columns = []
            for (name,) in indexes:
                keys = database.execute('SELECT cid,name FROM pragma_index_xinfo(?) WHERE key=1', (name,)).fetchall()
                if len(keys) > len(columns) or any(cid < -1 or (cid >= 0 and key not in columns) for cid, key in keys):
                    raise MarketLifecycleError('Restore capacity requires ordinary closed-column indexes.')
                index_columns.append([columns.index(key) for cid, key in keys if cid >= 0])
            total += 4 * page * (1 + len(indexes))
            for row in tables[table]['rows']:
                sizes = [scalar_bytes(value) for value in row]
                # Table record header + cells + rowid/pointer/slack. Indexes use
                # their actual key columns, not a second copy of a large JSON
                # audit field that is not indexed. An extra rowid is included.
                payload = sum(sizes) + 9 * len(row) + 64
                for keys in index_columns:
                    payload += sum(sizes[index] for index in keys) + 9 * len(keys) + 80
                total += 8 * payload
        return total

    personal_bytes = schema + growth(personal_tables, personal.TABLES)
    from .split_market import _contract_for_version
    combined_bytes = personal_bytes + growth(market_tables, _contract_for_version(manifest['schema_version']).TABLES)
    # The source database has the same trusted physical schema and contains the
    # rows captured for this projection. Its full page count (including indexes
    # and free pages) provides a second, independent bound. Eight source images
    # still allow substantial B-tree fragmentation in the fresh restore, while
    # avoiding a second eightfold inflation of already allocated source pages.
    source_pages = database.execute('PRAGMA page_count').fetchone()[0]
    if type(source_pages) is not int or source_pages < 1:
        raise MarketLifecycleError('Trusted restore source page count is invalid.')
    if not projected:
        combined_bytes = min(combined_bytes, max(personal_bytes, 8 * source_pages * page))
    if projected:
        # The native writer enforces this page cap on every target connection.
        # The conservative row estimate may be larger than the actual image.
        personal_bytes = min(personal_bytes, _POSTGRESQL_RESTORE_DATABASE_MAX)
        combined_bytes = min(combined_bytes, _POSTGRESQL_RESTORE_DATABASE_MAX)
    return dict(personal_database=((personal_bytes + page - 1) // page) * page,
        combined_database=((combined_bytes + page - 1) // page) * page,
        bootstrap_allowance=schema, page_size=page)


def _plaintext_restore_peak(plan, manifest):
    # One main file + a complete rollback image + per-page/sector headers and
    # spill allowance. This also dominates the transient bootstrap table remake.
    peak = 3 * plan['combined_database'] + sum(info['size'] for info in manifest['bodies'].values())
    return peak + _MAX_JOURNAL_BYTES + 3 * personal.MAX_MANIFEST_BYTES  # attachment, markers and seal


def reserve_daily_publication_peak(schema, personal_tables, market_tables, primary, manifest, *, package_bytes, check):
    """Use the same trusted schema and write bounds before creating either package."""
    with closing(sqlite3.connect(schema.as_uri() + '?mode=ro', uri=True)) as database:
        plan = _restore_capacity_plan(database, personal_tables, market_tables, manifest, projected=True)
    # The two streamed ciphertexts remain present during the plaintext restore.
    check(package_bytes + encryption_write_peak(primary) + encryption_write_peak(manifest)
          + _plaintext_restore_peak(plan, manifest))


def _reserve_restore_peak(root, restores, plan, manifest, cipher, primary_cipher, *, encrypted):
    peak = _plaintext_restore_peak(plan, manifest)
    if encrypted:
        # The first independent PERSONAL target remains while combined restore
        # runs. age tar plus extracted plaintext coexist under the package root;
        # both exact cipher sizes are already checked against native descriptors.
        scratch_copies = 1 if primary_cipher.get('format') == _PG_PERSONAL_RECEIPT else 2
        peak += plan['personal_database'] + scratch_copies * (cipher['cipher_size'] + primary_cipher['cipher_size'])
    check_private_write_peak(peak)
    # Existing restores already occupy disk. The legacy package-local budget
    # also accounts for them explicitly.
    capacity = _PrivateCapacity(root)
    restore_bytes = _root_size(restores)
    capacity.check(peak if postgresql_backup_uses_disk(root, restores) else restore_bytes + peak, check_host=False)
    if shutil.disk_usage(restores).free < 10 * 1024**3 + peak:
        raise MarketLifecycleError('Insufficient restore-volume free capacity before write.')
    return peak


def _require_completed_retirements(journal):
    """READY intent is already a durable generation fence, before RETIRING."""
    if not journal.exists():
        return
    for path in journal.iterdir():
        if not re.fullmatch(r'retire-[0-9a-f]{32}\.json', path.name):
            continue
        _, intent = _read_json(path, _MAX_JOURNAL_BYTES)
        if type(intent) is not dict or set(intent) != _INTENT_FIELDS or intent['format'] != 'pam-market-retirement-v2':
            raise MarketLifecycleError('Native retirement intent fields differ.')
        record = BackupRecord.objects.get(pk=intent['backup_id'])
        old = _revision(journal, intent['old_revision_sha256'])
        new = _revision(journal, intent['new_revision_sha256'])
        if (path.name != 'retire-' + record.pk.hex + '.json' or old['backup_id'] != str(record.pk) or
                old['owner_id'] != record.owner_id or intent['owner_id'] != record.owner_id or
                personal.canonical(intent['files']) != personal.canonical(old['files']) or
                _ancestor(journal, new, record.pk)[0] != intent['old_revision_sha256']):
            raise MarketLifecycleError('Native retirement intent identity differs.')
        completion = journal / ('retired-' + record.pk.hex + '.json')
        if record.status != 'RETIRED' or not completion.exists():
            raise MarketLifecycleError('Finish the pending retirement intent before another publication.')
        _, done = _read_json(completion, _MAX_JOURNAL_BYTES)
        expected = dict(format='pam-market-retired-v2', intent_sha256=_digest(intent),
            backup_id=str(record.pk), current_revision_sha256=intent['new_revision_sha256'])
        if personal.canonical(done) != personal.canonical(expected):
            raise MarketLifecycleError('Native retirement completion differs.')


def _native_receipt(identity, backup_id, owner_id):
    receipt = RestoreTestRecord.objects.get(pk=identity)
    if (receipt.status != 'PASS' or receipt.backup_id != backup_id or receipt.owner_id != owner_id or
            receipt.finished_at is None or receipt.finished_at < receipt.started_at):
        raise MarketLifecycleError('Native restore receipt is not an exact completed proof.')
    return receipt


def _target_files(target, mm, *, personal_only=False):
    target = Path(target)
    BodyStore._check_components(target)
    if not target.is_absolute() or '..' in target.parts or not target.is_dir():
        raise MarketLifecycleError('Restore proof target identity differs.')
    expected = {'database.sqlite3', 'RESTORE_DISABLED.json'}
    directories = set()
    if not personal_only:
        expected.add('MARKET_ATTACHMENT.json')
        directories.add('bodies')
        for identity in mm['bodies']:
            expected.add('bodies/' + identity[:2] + '/' + identity)
            directories.add('bodies/' + identity[:2])
    actual, actual_dirs, pending = set(), set(), [target]
    while pending:
        for child in pending.pop().iterdir():
            BodyStore._check_components(child)
            relative = child.relative_to(target).as_posix()
            if child.is_dir():
                actual_dirs.add(relative)
                pending.append(child)
            else:
                _regular(child)
                actual.add(relative)
            if len(actual) + len(actual_dirs) > personal.MAX_TOTAL_ROWS + 1024:
                raise MarketLifecycleError('Restore target entry bound exceeded.')
    if actual != expected or actual_dirs != directories:
        raise MarketLifecycleError('Restore target file/directory closure differs.')
    return {name: _fingerprint(target / name) for name in sorted(expected)}


def _encrypted_chain(proof, primary, record, target, *, personal_only=False):
    link = proof.integrity.get('encrypted_restore')
    fields = {'format', 'kind', 'target', 'decryption_receipt_ids', 'personal_cipher_sha256'}
    if not personal_only:
        fields |= {'personal_restore_receipt_id', 'market_cipher_sha256'}
    if (type(link) is not dict or set(link) != fields or link['format'] != 'pam-encrypted-restore-v2' or
            link['kind'] != ('PERSONAL' if personal_only else 'COMBINED') or link['target'] != str(target) or
            link['personal_cipher_sha256'] != primary.encrypted_sha256 or
            type(link['decryption_receipt_ids']) is not list or
            len(link['decryption_receipt_ids']) != (1 if personal_only else 2)):
        raise MarketLifecycleError('Encrypted restore final-target chain differs.')
    if not personal_only:
        if link['market_cipher_sha256'] != record.encrypted_sha256:
            raise MarketLifecycleError('Encrypted market cipher binding differs.')
        personal_proof = _native_receipt(link['personal_restore_receipt_id'], primary.pk, primary.owner_id)
        if (personal_proof.integrity.get('market_state') != 'MISSING' or
                personal_proof.integrity.get('restored_table_hashes') != proof.integrity['personal_restored_table_hashes']):
            raise MarketLifecycleError('Encrypted combined PERSONAL proof differs.')
    for identity, component in zip(link['decryption_receipt_ids'], [primary] if personal_only else [primary, record], strict=True):
        decrypt = _native_receipt(identity, component.pk, component.owner_id)
        expected = dict(component_decryption_verified=True, cipher_sha256=component.encrypted_sha256,
            manifest_sha256=component.manifest_sha256, recipient_fingerprint=component.recipient_fingerprint)
        if (decrypt.integrity != expected or decrypt.started_at > proof.started_at or
                decrypt.finished_at < proof.finished_at):
            raise MarketLifecycleError('Decrypt receipt does not enclose the exact high-level restore.')


def _proof(identity, target, primary, record, mm):
    receipt = _native_receipt(identity, record.pk, record.owner_id)
    integrity = receipt.integrity
    for key in ('snapshot_id', 'source_snapshot_sha256', 'personal_hash', 'market_hash',
                'date_vector', 'projection', 'exceptions', 'retention_state'):
        if integrity.get(key) != mm[key]:
            raise MarketLifecycleError('Combined restore source/snapshot closure differs.')
    if (integrity.get('market_manifest_sha256') != record.manifest_sha256 or
            integrity.get('market_table_hashes') != mm['table_hashes'] or
            integrity.get('market_state') != 'ATTACHED' or
            any(integrity.get(key) is not True for key in ('execution_disabled', 'foreign_keys', 'immutable_guards')) or
            integrity.get('full_source_exact_replay') is not False):
        raise MarketLifecycleError('Combined restore is not a guarded native attachment.')
    files = _target_files(target, mm)
    _, marker = _read_json(target / 'RESTORE_DISABLED.json', personal.MAX_MANIFEST_BYTES)
    if marker != dict(scheduler=False, collectors=False, external_requests=False,
            backup_publication=False, market_state='ATTACHED'):
        raise MarketLifecycleError('Restore target execution fence differs.')
    _, attachment = _read_json(target / 'MARKET_ATTACHMENT.json', _MAX_JOURNAL_BYTES)
    if attachment != {k: v for k, v in integrity.items() if k != 'encrypted_restore'}:
        raise MarketLifecycleError('Exact target attachment does not match native restore proof.')
    database = target / 'database.sqlite3'
    with closing(sqlite3.connect(f'file:{database.as_posix()}?mode=ro&immutable=1', uri=True)) as restored:
        if (restored.execute('PRAGMA integrity_check').fetchone() != ('ok',) or
                restored.execute('PRAGMA foreign_key_check').fetchone() is not None or
                personal.schema_hash(restored) != mm['schema_hash'] or
                personal.table_hashes(personal.projection(restored)) != integrity['personal_restored_table_hashes'] or
                personal.table_hashes(_contract_for_version(mm['schema_version']).read_tables(restored)) != mm['table_hashes']):
            raise MarketLifecycleError('Fresh restore database table/schema evidence differs.')
    for identity, info in mm['bodies'].items():
        if files['bodies/' + identity[:2] + '/' + identity] != dict(sha256=identity, size=info['size']):
            raise MarketLifecycleError('Restored required body closure differs.')
    return receipt, files


def _check_personal(proof_value, primary, mm):
    if type(proof_value) is not dict or set(proof_value) != {'receipt_id', 'target', 'files'}:
        raise MarketLifecycleError('Independent encrypted PERSONAL proof fields differ.')
    proof = _native_receipt(proof_value['receipt_id'], primary.pk, primary.owner_id)
    target = Path(proof_value['target'])
    _encrypted_chain(proof, primary, None, target, personal_only=True)
    if (proof.integrity.get('market_state') != 'MISSING' or
            any(proof.integrity.get(k) != mm[k] for k in ('snapshot_id', 'source_snapshot_sha256', 'personal_hash', 'schema_hash')) or
            _target_files(target, mm, personal_only=True) != proof_value['files']):
        raise MarketLifecycleError('Independent encrypted PERSONAL restore differs.')


def _verify_revision(value, root, owner_id):
    primary, record, mm, files, cipher, primary_cipher, selected = _pair(value['backup_id'], root, owner_id)
    bindings = dict(backup_id=str(record.pk), personal_backup_id=str(primary.pk), owner_id=owner_id,
        personal_manifest_sha256=primary.manifest_sha256, market_manifest_sha256=record.manifest_sha256,
        files=files, cipher=cipher, personal_cipher=primary_cipher, selected=selected)
    for key in ('snapshot_id', 'snapshot_at', 'source_snapshot_sha256', 'schema_hash',
                'personal_hash', 'market_hash', 'date_vector', 'bodies', 'projection', 'exceptions'):
        bindings[key] = mm[key]
    if personal.canonical({k: value.get(k) for k in bindings}) != personal.canonical(bindings):
        raise MarketLifecycleError('Published current differs from re-read package closure.')
    receipt, target_files = _proof(value['restore_receipt_id'], Path(value['target']), primary, record, mm)
    if value['restore'] != receipt.integrity or value['target_files'] != target_files:
        raise MarketLifecycleError('Published current restore proof preimage differs.')
    if value['verification_kind'] == 'ENCRYPTED_COMBINED':
        _encrypted_chain(receipt, primary, record, Path(value['target']))
        _check_personal(value['personal_check'], primary, mm)
        if value['encrypted_check'] != dict(checked_at=receipt.finished_at.isoformat(),
                personal_cipher_sha256=primary.encrypted_sha256, market_cipher_sha256=record.encrypted_sha256):
            raise MarketLifecycleError('Encrypted check date/cipher identity differs.')
    elif (value['verification_kind'] != 'PLAINTEXT_COMBINED' or value['encrypted_check'] is not None or
            value['personal_check'] is not None or 'encrypted_restore' in receipt.integrity):
        raise MarketLifecycleError('Publication verification kind is dishonest.')
    return dict(value, revision_sha256=_digest(value))


def _verify_market_current_locked(package_root, *, owner=None):
    """Read native current while the trusted caller holds the original storage lock.

    Filesystem verification runs outside a writer transaction. The returned
    data is read-only evidence, never a deletion authorization or live stage.
    """
    root = _safe_root(package_root)
    _root_size(root)
    _, value = _head(_journal(root))
    if value is None:
        raise MarketLifecycleError('No published market current exists.')
    return _verify_revision(value, root, owner.pk if owner else None)


@_entrypoint
def verify_market_current(package_root, *, owner=None):
    """Re-read all selected key/date/id/body hashes, native proof and publication."""
    return _verify_market_current_locked(package_root, owner=owner)


def _sealed_daily_target(restores, value):
    target = Path(value['target'])
    if not _DAILY_TARGET.fullmatch(target.name) or str(restores / target.name) != value['target']:
        raise MarketLifecycleError('Publication is outside the exact daily restore root.')
    return target.name


@_entrypoint
def read_daily_publication_predecessor(package_root, restore_root, *, expected_current, owner):
    """Resolve the exact predecessor of a daily head already verified by the caller."""
    journal = _journal(_safe_root(package_root))
    digest, current = _head(journal)
    if (current is None or digest != expected_current or current['owner_id'] != owner.pk
            or current['verification_kind'] != 'PLAINTEXT_COMBINED'):
        raise MarketLifecycleError('Daily current publication binding differs.')
    _sealed_daily_target(_safe_root(restore_root), current)
    previous_digest = current['previous_revision_sha256']
    if previous_digest is None:
        return None
    previous = _revision(journal, previous_digest)
    if previous['owner_id'] != owner.pk:
        raise MarketLifecycleError('Daily publication predecessor owner differs.')
    return dict(previous, revision_sha256=previous_digest)


@_mutation
def publish_verified_market_current(result, package_root, restore_root, target_name=None, *,
        expected_previous=None, owner=None, identity_path=None, age_executable='age', retry_database_bytes=None):
    """Produce actual restore evidence and CAS-publish. No proof argument exists.

    expected_previous is None only for first publication, otherwise the digest
    returned by verify_market_current. Retry uses the same result and previous
    digest; sealed interrupted publication is revalidated, never replayed blindly.
    The daily caller omits target_name to reuse the exact target of a sealed pair.
    A PostgreSQL retry can lower the planned and enforced isolated database sizes.
    The caller retains ownership of identity_path and must withdraw its
    approved temporary import; this library neither copies nor removes it.
    """
    _require_mutation_allowed()
    _busy()
    if retry_database_bytes is not None and (connection.vendor != 'postgresql'
            or type(retry_database_bytes) is not int or not 0 < retry_database_bytes <= _POSTGRESQL_RESTORE_DATABASE_MAX):
        raise MarketLifecycleError('Invalid PostgreSQL publication retry database limit.')
    root, restores = _safe_root(package_root), _safe_root(restore_root)
    if root == restores or root.is_relative_to(restores) or restores.is_relative_to(root):
        raise MarketLifecycleError('Publication restore roots must be isolated.')
    owner_id = owner.pk if owner else None
    if target_name is not None and (type(target_name) is not str or not _TARGET.fullmatch(target_name)):
        raise MarketLifecycleError('Restore target name is invalid.')
    requested_kind = 'ENCRYPTED_COMBINED' if identity_path is not None else 'PLAINTEXT_COMBINED'
    journal = _journal(root)
    before, existing = _head(journal)
    if existing and existing['backup_id'] == str(result.market_record.pk):
        if target_name is None:
            target_name = _sealed_daily_target(restores, existing)
        if (existing['previous_revision_sha256'] != expected_previous or
                existing['target'] != str(restores / target_name) or existing['verification_kind'] != requested_kind or
                existing['personal_backup_id'] != str(result.personal_record.pk) or
                any(getattr(result, key) != existing[key] for key in
                    ('snapshot_id', 'source_snapshot_sha256', 'personal_hash', 'market_hash'))):
            raise MarketLifecycleError('Idempotent publication previous revision differs.')
        return _verify_revision(existing, root, owner_id)
    if before != expected_previous:
        raise MarketLifecycleError('Stale current compare-and-swap revision.')
    if existing:
        _verify_revision(existing, root, owner_id)
    if BackupRecord.objects.filter(status='RETIRING').exists():
        raise MarketLifecycleError('Finish the pending retirement before another publication.')
    _require_completed_retirements(journal)
    primary, record, mm, files, cipher, primary_cipher, selected, capacity_plan = _pair(
        result.market_record.pk, root, owner_id, plan_capacity=True)
    if (result.personal_record.pk != primary.pk or result.snapshot_id != mm['snapshot_id'] or
            result.source_snapshot_sha256 != mm['source_snapshot_sha256'] or
            result.personal_hash != mm['personal_hash'] or result.market_hash != mm['market_hash']):
        raise MarketLifecycleError('Split result differs from exact durable manifest bindings.')
    candidate = None
    for path in journal.iterdir() if journal.exists() else ():
        if re.fullmatch(r'[0-9a-f]{64}\.json', path.name):
            value = _revision(journal, path.stem)
            if value['backup_id'] == str(record.pk):
                if (candidate is not None or value['previous_revision_sha256'] != before or
                        value['verification_kind'] != requested_kind):
                    raise MarketLifecycleError('Ambiguous or stale interrupted publication.')
                if target_name is None:
                    target_name = _sealed_daily_target(restores, value)
                elif value['target'] != str(restores / target_name):
                    raise MarketLifecycleError('Ambiguous or stale interrupted publication.')
                candidate = value
    # New restore: reserve its complete peak before any target/scratch/journal
    # write. A complete immutable seal instead reuses the already-counted target
    # and only needs a new pointer; reserving a second DB would strand a safe
    # crash retry when only metadata headroom remains.
    if candidate is None:
        if retry_database_bytes is not None:
            if retry_database_bytes % capacity_plan['page_size']:
                raise MarketLifecycleError('PostgreSQL publication retry database limit is not page-aligned.')
            capacity_plan = dict(capacity_plan,
                personal_database=min(capacity_plan['personal_database'], retry_database_bytes),
                combined_database=min(capacity_plan['combined_database'], retry_database_bytes))
        _reserve_restore_peak(root, restores, capacity_plan, mm, cipher, primary_cipher,
            encrypted=identity_path is not None)
    else:
        pointer_bytes = len(personal.canonical(dict(revision_sha256=_digest(candidate))))
        check_private_write_peak(pointer_bytes)
        restore_bytes = _root_size(restores)
        _PrivateCapacity(root).check(pointer_bytes if postgresql_backup_uses_disk(root, restores)
                                     else restore_bytes + pointer_bytes, check_host=False)
    journal = _journal(root, create=True)
    if candidate is None:
        if target_name is None:
            target_name = 'daily-' + uuid4().hex
        personal_check = None
        def restore_limit(component):
            return (bounded_restore_databases(capacity_plan[component])
                if connection.vendor == 'postgresql' else nullcontext())

        with restore_limit('combined_database'):
            if identity_path is None:
                receipt = _restore_split_backup_locked(result, root, restores, target_name, owner=owner)
            else:
                identity = Path(identity_path).absolute()
                BodyStore._check_components(identity)
                _regular(identity)
                if identity.is_relative_to(root) or identity.is_relative_to(restores):
                    raise MarketLifecycleError('Disposable identity must be separate from backup and restore roots.')
                personal_name = target_name + '-personal'
                with restore_limit('personal_database'):
                    personal_receipt = _restore_encrypted_personal_locked(primary, root, restores, personal_name,
                        identity, owner=owner, age_executable=age_executable)
                personal_target = restores / personal_name
                personal_check = dict(receipt_id=str(personal_receipt.pk), target=str(personal_target),
                    files=_target_files(personal_target, mm, personal_only=True))
                receipt = _restore_encrypted_split_locked(result, root, restores, target_name, identity,
                    owner=owner, age_executable=age_executable)
        if receipt.target != restores / target_name:
            raise MarketLifecycleError('Producer received a different restore target.')
        native, target_files = _proof(receipt.record.pk, receipt.target, primary, record, mm)
        candidate = dict(format='pam-market-current-v2', backup_id=str(record.pk), personal_backup_id=str(primary.pk),
            owner_id=owner_id, personal_manifest_sha256=primary.manifest_sha256,
            market_manifest_sha256=record.manifest_sha256, files=files, cipher=cipher, selected=selected,
            personal_cipher=primary_cipher, previous_revision_sha256=before, published_at=timezone.now().isoformat(),
            verification_kind='ENCRYPTED_COMBINED' if personal_check else 'PLAINTEXT_COMBINED',
            encrypted_check=dict(checked_at=native.finished_at.isoformat(), personal_cipher_sha256=primary.encrypted_sha256,
                market_cipher_sha256=record.encrypted_sha256) if personal_check else None,
            restore=native.integrity, restore_receipt_id=str(native.pk), target=str(receipt.target),
            target_files=target_files, personal_check=personal_check)
        for key in ('snapshot_id', 'snapshot_at', 'source_snapshot_sha256', 'schema_hash',
                    'personal_hash', 'market_hash', 'date_vector', 'bodies', 'projection', 'exceptions'):
            candidate[key] = mm[key]
    _busy()
    verified = _verify_revision(candidate, root, owner_id)
    if _head(journal)[0] != before:
        raise MarketLifecycleError('Current changed during verified publication.')
    digest = verified['revision_sha256']
    _flush_files(root, candidate['files'])
    _flush_files(root, (primary.pk.hex + '/manifest.json', primary.pk.hex + '/personal.json',
        primary.pk.hex + '.age', primary.pk.hex + '.age.json'))
    _flush_files(Path(candidate['target']), candidate['target_files'])
    if candidate['personal_check'] is not None:
        _flush_files(Path(candidate['personal_check']['target']), candidate['personal_check']['files'])
    _put(root, journal / (digest + '.json'), candidate)
    _checkpoint('publication_sealed')
    pending = journal / ('.next-' + digest + '.json')
    _put(root, pending, dict(revision_sha256=digest))
    _checkpoint('current_prepared')
    _replace(pending, journal / 'current.json')
    _checkpoint('current_published')
    return _verify_revision(_head(journal)[1], root, owner_id)


def _ancestor(journal, current, record_id):
    digest, seen = current['previous_revision_sha256'], set()
    while digest is not None:
        if digest in seen or len(seen) >= _MAX_JOURNAL_FILES:
            raise MarketLifecycleError('Publication ancestry is cyclic or exceeds bounds.')
        seen.add(digest)
        value = _revision(journal, digest)
        if value['backup_id'] == str(record_id):
            return digest, value
        digest = value['previous_revision_sha256']
    raise MarketLifecycleError('Old market package was never a prior verified current.')


def _remaining(root, record, sealed):
    """Every remaining member must equal the durable preimage; missing is resumable."""
    prefix = record.pk.hex
    package = root / prefix
    allowed = set(sealed)
    for name in allowed:
        # Never interpret even a journal-supplied path until checking the fixed
        # component allowlist and UUID-root relationship.
        from .split_encryption import allowed_entry
        if name not in {prefix + '.age', prefix + '.age.json'} and not (
                name.startswith(prefix + '/') and allowed_entry('MARKET_LATEST', name[len(prefix) + 1:])):
            raise MarketLifecycleError('Retirement sealed path is outside its exact package.')
    directories = {prefix}
    for name in allowed:
        parts = Path(name).parts
        for size in range(1, len(parts)):
            directories.add(Path(*parts[:size]).as_posix())
    found, pending = set(), []
    BodyStore._check_components(package)
    if package.exists():
        if not package.is_dir():
            raise MarketLifecycleError('Retiring package directory identity differs.')
        pending.append(package)
    while pending:
        for child in pending.pop().iterdir():
            BodyStore._check_components(child)
            relative = child.relative_to(root).as_posix()
            if child.is_dir():
                if relative not in directories:
                    raise MarketLifecycleError('Unknown directory in retiring package.')
                pending.append(child)
            else:
                if relative not in allowed:
                    raise MarketLifecycleError('Unknown member in retiring package.')
                found.add(relative)
    for name in (prefix + '.age', prefix + '.age.json'):
        path = root / name
        BodyStore._check_components(path)
        if path.exists():
            found.add(name)
    for name in found:
        if _fingerprint(root / name) != sealed[name]:
            raise MarketLifecycleError('Retiring member changed; evidence retained.')
    return found, directories


@_mutation
def retire_market_package(old_record, package_root, *, expected_current, owner=None):
    """Retire only a prior published MARKET_LATEST, with resumable native intent."""
    _require_mutation_allowed()
    _busy()
    root = _safe_root(package_root)
    _root_size(root)
    journal = _journal(root)
    digest, current = _head(journal)
    owner_id = owner.pk if owner else None
    if current is None or digest != expected_current:
        raise MarketLifecycleError('No exact new current is durably published.')
    _verify_revision(current, root, owner_id)
    record = BackupRecord.objects.get(pk=old_record.pk)
    if (record.owner_id != owner_id or record.package_name != record.pk.hex or
            record.status not in {'READY', 'RETIRING', 'RETIRED'} or current['backup_id'] == str(record.pk)):
        raise MarketLifecycleError('Cannot retire this owner/state/current identity.')
    old_digest, old = _ancestor(journal, current, record.pk)
    if (old['owner_id'] != owner_id or old['market_manifest_sha256'] != record.manifest_sha256 or
            record.snapshot_at is None or old['snapshot_at'] != record.snapshot_at.isoformat() or
            old['cipher']['cipher_sha256'] != record.encrypted_sha256 or
            old['cipher']['recipient_fingerprint'] != record.recipient_fingerprint):
        raise MarketLifecycleError('Old record identity differs from its publication.')
    intent = dict(format='pam-market-retirement-v2', old_revision_sha256=old_digest,
        new_revision_sha256=digest, backup_id=str(record.pk), owner_id=owner_id, files=old['files'])
    path = journal / ('retire-' + record.pk.hex + '.json')
    done_path = journal / ('retired-' + record.pk.hex + '.json')
    if path.exists():
        _, saved = _read_json(path, _MAX_JOURNAL_BYTES)
        if type(saved) is not dict or set(saved) != _INTENT_FIELDS or personal.canonical(saved) != personal.canonical(intent):
            raise MarketLifecycleError('Retirement generation/preimage differs from native intent.')
    elif record.status != 'READY':
        raise MarketLifecycleError('Non-READY retirement has no native intent.')
    if record.status == 'READY':
        _verify_revision(old, root, owner_id)
        _put(root, path, intent)
        _checkpoint('retirement_intent')
        _durable_write(lambda: BackupRecord.objects.filter(pk=record.pk, status='READY').update(status='RETIRING'))
        record.refresh_from_db()
        if record.status != 'RETIRING':
            raise MarketLifecycleError('Retirement state transition failed.')
        _checkpoint('retiring')
    found, directories = _remaining(root, record, intent['files'])
    if record.status == 'RETIRED' and found:
        raise MarketLifecycleError('Retired package unexpectedly regained files.')
    for name in sorted(found):
        # One more exact preimage read immediately before each allowed unlink.
        path = root / name
        if _fingerprint(path) != intent['files'][name]:
            raise MarketLifecycleError('Retirement preimage changed before unlink.')
        path.unlink()
        _sync_dir(path.parent)
        _checkpoint('member_removed')
    for name in sorted(directories, key=lambda item: len(Path(item).parts), reverse=True):
        path = root / name
        BodyStore._check_components(path)
        if path.exists():
            path.rmdir()  # Empty, explicitly enumerated dirs only; never recursive.
            _sync_dir(path.parent)
    completion = dict(format='pam-market-retired-v2', intent_sha256=_digest(intent),
        backup_id=str(record.pk), current_revision_sha256=digest)
    # Completion is immutable, then RETIRED is committed. A crash between them
    # remains RETIRING with no members and resumes the final DB transition.
    _put(root, done_path, completion)
    _checkpoint('retirement_complete_sealed')
    if record.status == 'RETIRING':
        _durable_write(lambda: BackupRecord.objects.filter(pk=record.pk, status='RETIRING').update(status='RETIRED'))
    _checkpoint('retired')
    return completion
