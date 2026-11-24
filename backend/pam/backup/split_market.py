"""One-snapshot split publication and append-only, isolated market attachment."""
from contextlib import closing
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
import time

from django.db import connection, transaction
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone

from pam.market.body_intents import storage_lock
from pam.config.trial_resource_policy import private_capacity_limit
from pam.market.evidence import BodyStore

from . import split_contract as personal, split_export
from . import split_market_contract as contract
from .models import BackupLease, BackupRecord, RestoreTestRecord
from .package import (BackupInvalid, _hash, _safe_root, _write, acquire_lease, publication_database_path,
    _reconcile_abandoned_lease, _require_backup_publication_allowed)
from .restore import RestoreInvalid, _TARGET, _regular
from .split_restore import (_load as load_personal, _read_json, _import_authorizer,
    _verify_history, limit_restore_database)


# Exact migration-0031 origins, not an origin prefix or archive-supplied list.
_COLLECTION_GENERATION_TRIGGERS = frozenset(
    f'collection_business_{table}_{event}'
    for table in ('observation', 'sourceadmission', 'fundmetadatarevision',
        'bondsourceadmission', 'bondinstrumentrevision', 'bondreferencesnapshot',
        'bondmetricsnapshot', 'funddisclosure', 'yieldbenchmarksnapshot',
        'fundproductsummarysnapshot', 'funduniversesnapshot', 'funduniversemember',
        'funduniverseartifact', 'funduniversepublication', 'funduniversecurrent',
        'purchaseconstraintobservation', 'purchaseconstraintartifact',
        'bondquotesnapshot', 'bondquoteside', 'bondquotepublication',
        'bondquotecurrent', 'activescope', 'marketsource')
    for event in ('insert', 'update', 'delete')) | frozenset((
        'collection_business_body_update', 'collection_business_body_delete'))


_capacity_check = ContextVar('split_capacity_check', default=None)


def check_private_write_peak(size):
    check = _capacity_check.get()
    if check is not None:
        check(size)


def _market_import_authorizer(action, first, second, database, origin):
    """Replay into a schema-verified disabled target without changing PERSONAL.

    The native generation trigger's WHERE key becomes NULL (no matching row).
    Ignoring its UPDATE columns instead would still invoke the version guard.
    All other DML, immutable guards and schema/PRAGMA restrictions stay native.
    This authorizer is never installed on a live application connection.
    """
    if (action == sqlite3.SQLITE_READ and database == 'main'
            and first == 'jobs_systemsetting' and second == 'key'
            and origin in _COLLECTION_GENERATION_TRIGGERS):
        return sqlite3.SQLITE_IGNORE
    return _import_authorizer(action, first, second, database, origin)


def _contract_for_version(version):
    if type(version) is not int:
        raise RestoreInvalid('MARKET_LATEST schema version is invalid.')
    if version == 1:
        return contract
    if version == 2:
        from . import split_all_sources_contract
        return split_all_sources_contract
    raise RestoreInvalid('Unsupported MARKET_LATEST schema version.')


def _snapshot_contract(database):
    # The old NAV-only writer remains byte/schema compatible. An admitted EID
    # source or any new business/intent data always chooses the explicit v2.
    from .fund_returns import TABLES as FUND_RETURN_TABLES
    from .dividend_returns import TABLES as DIVIDEND_RETURN_TABLES
    from .calendar_data import TABLES as CALENDAR_TABLES
    additive = (*FUND_RETURN_TABLES, *DIVIDEND_RETURN_TABLES, *CALENDAR_TABLES,
                'market_yieldbenchmarksnapshot', 'market_yieldcollectionattempt',
                'market_yieldwirereceipt', 'market_yieldcollectionresult', 'market_dailyreferencesnapshot',
                'market_dailyreferenceattempt', 'market_dailyreferenceresult', 'market_fundfeesnapshot','market_fundfeeattempt','market_fundfeeresult',
                'market_fundproductsummaryattempt','market_fundproductsummaryevidence','market_fundproductsummarysnapshot','market_fundproductsummaryresult',
                'market_intradayreferencesnapshot','market_intradayreferenceattempt','market_intradayreferenceresult',
                'market_dividenddatarevision','market_goldfunddatarevision')
    if any(personal.table_columns_in(database, table) and personal.table_has_rows(database, table)
            for table in additive):
        return _contract_for_version(2)
    if any(personal.table_has_rows(database, f'market_{name}') for name in contract.UNSUPPORTED):
        return _contract_for_version(2)
    new_source = (database.execute(
                "SELECT 1 FROM market_marketsource WHERE identifier LIKE 'eid-nav-%' "
                "OR identifier LIKE 'official-live-nav-%' "
                "OR identifier LIKE 'official-dividend-nav-%' OR identifier LIKE 'official-gold-nav-%' LIMIT 1").fetchone()
        if isinstance(database, sqlite3.Connection) else database.has_new_nav_source())
    if new_source:
        return _contract_for_version(2)
    return contract

@dataclass(frozen=True)
class SplitBackupResult:
    personal_record: BackupRecord
    market_record: BackupRecord
    snapshot_id: str
    source_snapshot_sha256: str
    personal_hash: str
    market_hash: str


@dataclass(frozen=True)
class MarketAttachReceipt:
    record: RestoreTestRecord
    target: Path

    @property
    def status(self):
        return self.record.status

    @property
    def integrity(self):
        return self.record.integrity


def _tree_files(root):
    """No unaccounted empty dirs, links or special entries in closed packages."""
    found = set()
    for child in root.iterdir():
        BodyStore._check_components(child)
        if child.is_dir():
            nested = _tree_files(child)
            if not nested:
                raise RestoreInvalid('MARKET_LATEST package contains an empty extra directory.')
            found.update(child.name + '/' + name for name in nested)
        else:
            _regular(child)
            found.add(child.name)
    return found


def _root_size(root):
    """Count every regular file, refusing links and incomplete enumeration."""
    total, pending = 0, [Path(root)]
    limit = private_capacity_limit(contract.MAX_PRIVATE_BYTES, backup_paths=(root,))
    try:
        BodyStore._check_components(root)
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for entry in entries:
                    # Windows DirEntry.stat caches st_nlink=0; the explicit
                    # non-following stat supplies real link identity and errors.
                    info = os.stat(entry.path, follow_symlinks=False)
                    if (stat.S_ISLNK(info.st_mode) or
                            getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                            (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
                        raise BackupInvalid('Split capacity traversal encountered a shared/link identity.')
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(Path(entry.path))
                    elif stat.S_ISREG(info.st_mode):
                        total += info.st_size
                        if total > limit:
                            raise BackupInvalid('Split backup root exceeds private capacity.')
                    else:
                        raise BackupInvalid('Split capacity traversal encountered a non-regular entry.')
        return total
    except (OSError, ValueError) as exc:
        raise BackupInvalid('Split capacity traversal could not account for every entry.') from exc


class _PrivateCapacity:
    """Caller holds storage_lock; reserve exact local peak bytes before writing."""
    def __init__(self, root):
        self.root = root
        self.limit = private_capacity_limit(contract.MAX_PRIVATE_BYTES, backup_paths=(root,))
        self.used = _root_size(root)

    def check(self, size, *, check_host=True):
        if type(size) is not int or size < 0 or self.used + size > self.limit:
            raise BackupInvalid('Split backup private peak capacity exceeded before write.')
        if shutil.disk_usage(self.root).free < 10 * 1024**3 + size:
            raise BackupInvalid('Insufficient split backup free capacity before write.')
        if check_host:
            check_private_write_peak(size)

    def reserve(self, size):
        self.check(size)
        self.used += size


def _bounded_snapshot(source, destination, reserve):
    """A single real Online Backup of a fixed read view, fully reserved first.

    Holding the source read transaction fixes both contents and page_count even
    when WAL writers commit during backup. Only the new disposable scratch uses
    MEMORY journaling, so backup creates no unreserved disk rollback journal.
    """
    started = time.monotonic()
    with closing(sqlite3.connect(f'file:{source.as_posix()}?mode=ro', uri=True, timeout=5)) as live:
        live.execute('BEGIN')
        live.execute('SELECT rootpage FROM sqlite_master LIMIT 1').fetchone()
        page_count = live.execute('PRAGMA page_count').fetchone()[0]
        page_size = live.execute('PRAGMA page_size').fetchone()[0]
        image_size = page_count * page_size
        reserve(image_size)
        _write(destination, b'')
        with closing(sqlite3.connect(destination, timeout=5)) as copied:
            if copied.execute('PRAGMA journal_mode=MEMORY').fetchone() != ('memory',):
                raise BackupInvalid('Split scratch journaling is incompatible.')
            def progress(status, remaining, total):
                if time.monotonic() - started > 30:
                    raise BackupInvalid('Split snapshot exceeded its bounded execution time.')
                if total * page_size > image_size:
                    raise BackupInvalid('Split source read view changed during backup.')
            live.backup(copied, pages=128, progress=progress, sleep=0.05)
            if copied.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                raise BackupInvalid('Split SQLite snapshot integrity failed.')
            if copied.execute('PRAGMA foreign_key_check').fetchone() is not None:
                raise BackupInvalid('Split SQLite snapshot foreign keys failed.')
        if destination.stat().st_size != image_size:
            raise BackupInvalid('Split snapshot image size differs from its reservation.')


def _publish_record(record, staging, root, manifest):
    raw = personal.canonical(manifest)
    manifest_limit = (personal.MAX_MARKET_MANIFEST_BYTES if manifest['component'] == 'MARKET_LATEST'
                      else personal.MAX_MANIFEST_BYTES)
    if len(raw) > manifest_limit:
        raise BackupInvalid('Split manifest byte bound exceeded.')
    _write(staging / 'manifest.json', raw)
    record.manifest_sha256 = hashlib.sha256(raw).hexdigest()
    if _hash(staging / 'manifest.json') != record.manifest_sha256:
        raise BackupInvalid('Split manifest readback differs.')
    for name, info in manifest['files'].items():
        if _hash(staging / name) != info['sha256'] or (staging / name).stat().st_size != info['size']:
            raise BackupInvalid('Split package readback differs.')
    final = root / record.pk.hex
    if final.exists():
        raise BackupInvalid('Split package identity exists.')
    os.rename(staging, final)
    record.package_name = record.pk.hex


def _market_projection(snapshot, cutoff, personal_tables, profile):
    market_contract = _snapshot_contract(snapshot)
    if market_contract.SCHEMA_VERSION == 2 and profile is not None:
        from pam.market.collection_reports import collection_report_dependencies
        dependencies = collection_report_dependencies(profile)
        return market_contract, market_contract.select_projection(snapshot, cutoff, personal_tables,
            report_dependencies=dependencies)
    return market_contract, market_contract.select_projection(snapshot, cutoff, personal_tables)


def _project_split(source, database, primary, market, capacity, profile):
    if connection.vendor == 'postgresql':
        from .postgresql_split import SCHEMA_SCRATCH_BYTES, create_restore_schema, postgresql_snapshot

        capacity.check(SCHEMA_SCRATCH_BYTES)
        try:
            with postgresql_snapshot(connection) as (snapshot, cutoff):
                primary.snapshot_at = market.snapshot_at = cutoff
                tables = personal.projection(snapshot, omit_sessions=True)
                market_contract, projection = _market_projection(snapshot, cutoff.isoformat(), tables, profile)
        finally:
            connection.close()
        schema_hash = create_restore_schema(database, tables, snapshot.migrations)
        raw, manifest = split_export._personal_package(tables, snapshot.migrations, schema_hash,
            snapshot.digest(schema_hash), primary, source_backend='postgresql')
        return raw, manifest, tables, market_contract, projection

    _bounded_snapshot(source, database, capacity.reserve)
    os.chmod(database, 0o600)
    primary.snapshot_at = market.snapshot_at = timezone.now()
    # The copied SQLite image never changes. Immutable read mode avoids
    # creating unreserved WAL/SHM files when reading a copied WAL header.
    with closing(sqlite3.connect(f'file:{database.as_posix()}?mode=ro&immutable=1', uri=True)) as snapshot:
        snapshot.execute('PRAGMA query_only=ON')
        raw, manifest = split_export._personal_from_snapshot(snapshot, database, primary)
        tables = json.loads(raw)['tables']
        market_contract, projection = _market_projection(snapshot, manifest['snapshot_at'], tables, profile)
    return raw, manifest, tables, market_contract, projection


def create_split_backup(store, package_root, *, owner=None, profile=None, check_daily_peak=False):
    """Both components derive from one database snapshot under one body lease.

    PERSONAL's independent format and standalone restore gate remain unchanged.
    MARKET manifest binds that exact PERSONAL manifest/file and source snapshot.
    PostgreSQL snapshots archive the closed projection only.
    """
    if not isinstance(store, BodyStore) or connection.in_atomic_block:
        raise BackupInvalid('Split backup requires a disk database outside a transaction.')
    root = _safe_root(package_root)
    body_root = store.root.resolve()
    if root == body_root or root.is_relative_to(body_root) or body_root.is_relative_to(root):
        raise BackupInvalid('Split storage must be separate from evidence.')
    source = publication_database_path()
    if connection.vendor == 'sqlite':
        BodyStore._check_components(source)
        if not source.is_file() or source.is_symlink():
            raise BackupInvalid('Split source database is unavailable.')
    elif connection.vendor != 'postgresql':
        raise BackupInvalid('Split backup database backend is unsupported.')
    _require_backup_publication_allowed(source)
    with storage_lock():
        _reconcile_abandoned_lease(root)
        primary = BackupRecord.objects.create(owner=owner, status='RUNNING', copy_scope='LOCAL_ONLY')
        market = BackupRecord.objects.create(owner=owner, status='RUNNING', copy_scope='LOCAL_ONLY')
        staging = []
        try:
            acquire_lease(primary)
            capacity = _PrivateCapacity(root)
            # Reject an already-known excessive main image before any scratch
            # creation; the fixed read view below also accounts for WAL growth.
            if connection.vendor == 'sqlite':
                capacity.check(source.stat().st_size)
            with tempfile.TemporaryDirectory(prefix=f'.snapshot-{primary.pk.hex}-', dir=root) as scratch:
                database = Path(scratch) / 'source.sqlite3'
                personal_raw, pm, personal_tables, market_contract, selection = _project_split(
                    source, database, primary, market, capacity, profile)
                tables, vector, exceptions, projection = selection
                payload = dict(format=personal.FORMAT, component='MARKET_LATEST', snapshot_id=str(primary.pk), tables=tables)
                raw = personal.canonical(payload)
                if len(raw) > contract.MAX_MARKET_BYTES:
                    raise BackupInvalid('MARKET_LATEST byte bound exceeded.')
                market_hash = hashlib.sha256(raw).hexdigest()
                files = {'market.json': dict(sha256=market_hash, size=len(raw))}
                bodies = {}
                total_body_bytes = 0
                for row in contract.records(tables, 'market_rawbody'):
                    identity, size = row['content_hash'], row['size']
                    total_body_bytes += size
                    if total_body_bytes > contract.MAX_BODIES_BYTES:
                        raise BackupInvalid('MARKET_LATEST total body bound exceeded.')
                    relative = f'bodies/{identity[:2]}/{identity}'
                    files[relative] = dict(sha256=identity, size=size)
                    bodies[identity] = dict(size=size, availability='PRESENT', required=True)
                pm_raw = personal.canonical(pm)
                primary.manifest_sha256 = hashlib.sha256(pm_raw).hexdigest()
                mm = dict(format=personal.FORMAT, component='MARKET_LATEST', schema_version=market_contract.SCHEMA_VERSION,
                    copy_scope='LOCAL_ONLY', independent_copy='NOT_DELIVERED', backup_id=str(market.pk),
                    snapshot_id=str(primary.pk), personal_backup_id=str(primary.pk),
                    personal_manifest_sha256=hashlib.sha256(pm_raw).hexdigest(), personal_hash=pm['personal_hash'],
                    snapshot_at=pm['snapshot_at'], source_snapshot_sha256=pm['source_snapshot_sha256'],
                    schema_hash=pm['schema_hash'], migrations=pm['migrations'],
                    market_hash=market_hash, row_counts={t: len(v['rows']) for t, v in tables.items()},
                    table_hashes=personal.table_hashes(tables), files=files, bodies=bodies,
                    date_vector=vector, exceptions=exceptions, projection=projection,
                    retention_state='PARTIAL_PROTECTED' if exceptions else 'LATEST_ONLY',
                    source_scope=market_contract.SOURCE_SCOPE)
                if 'source_backend' in pm:
                    mm['source_backend'] = pm['source_backend']
                mm_raw = personal.canonical(mm)
                if len(pm_raw) > personal.MAX_MANIFEST_BYTES:
                    raise BackupInvalid('PERSONAL manifest byte bound exceeded.')
                if len(mm_raw) > personal.MAX_MARKET_MANIFEST_BYTES:
                    raise BackupInvalid('MARKET_LATEST manifest byte bound exceeded.')
                # Both JSON documents and manifests now have their exact sizes;
                # every selected body already has validated snapshot metadata.
                # Reserve the complete remaining write set before its first byte.
                package_bytes = len(personal_raw) + len(raw) + total_body_bytes + len(pm_raw) + len(mm_raw)
                if connection.vendor == 'postgresql':
                    if check_daily_peak:
                        from .retirement import reserve_daily_publication_peak

                        reserve_daily_publication_peak(database, personal_tables, tables, pm, mm,
                            package_bytes=package_bytes, check=capacity.check)
                    database.unlink()  # trusted empty schema, no source rows
                capacity.reserve(package_bytes)
                for record in (primary, market):
                    directory = Path(tempfile.mkdtemp(prefix=f'.partial-{record.pk.hex}-', dir=root))
                    os.chmod(directory, 0o700)
                    staging.append(directory)
                _write(staging[0] / 'personal.json', personal_raw)
                _write(staging[1] / 'market.json', raw)
                del personal_raw, raw
                for identity, info in bodies.items():
                    data = store.read(identity)
                    if len(data) != info['size'] or hashlib.sha256(data).hexdigest() != identity:
                        raise BackupInvalid('MARKET_LATEST required body is missing or corrupt.')
                    _write(staging[1] / f'bodies/{identity[:2]}/{identity}', data)
                # Validate exact archive contract before either component is made READY.
                _write(staging[1] / 'manifest.json', mm_raw)
                market.manifest_sha256 = _hash(staging[1] / 'manifest.json')
                _load_market(market, staging[1], primary, pm, personal_tables)
                (staging[1] / 'manifest.json').unlink()
                _publish_record(primary, staging[0], root, pm)
                _publish_record(market, staging[1], root, mm)
            with transaction.atomic():
                for record in (primary, market):
                    record.status = 'READY'
                    record.finished_at = timezone.now()
                    record.save(update_fields=['package_name', 'manifest_sha256', 'snapshot_at', 'status', 'finished_at'])
            return SplitBackupResult(primary, market, str(primary.pk), pm['source_snapshot_sha256'],
                pm['personal_hash'], market_hash)
        except Exception as exc:
            for record in (primary, market):
                record.status = 'FAILED'
                record.error_category = 'SPLIT_FAILURE_STAGING_RETAINED'
                record.finished_at = timezone.now()
                record.save(update_fields=['status', 'error_category', 'finished_at'])
            if isinstance(exc, (RestoreInvalid, OSError, ValueError, KeyError, TypeError, sqlite3.DatabaseError)):
                raise BackupInvalid('Split backup source/package validation failed.') from exc
            raise
        finally:
            BackupLease.objects.filter(pk=1, record=primary).update(active=False)


_MANIFEST_FIELDS = frozenset(('format component schema_version copy_scope independent_copy backup_id snapshot_id '
    'personal_backup_id personal_manifest_sha256 personal_hash snapshot_at source_snapshot_sha256 schema_hash migrations '
    'market_hash row_counts table_hashes files bodies date_vector exceptions projection retention_state source_scope').split())


def _load_market(record, package, personal_record, pm, personal_tables):
    from .schema_compat import trusted_migrations,REFERENCE_MIGRATION
    _regular(package / 'manifest.json')
    raw, manifest = _read_json(package / 'manifest.json', personal.MAX_MARKET_MANIFEST_BYTES)
    contract = _contract_for_version(manifest.get('schema_version') if type(manifest) is dict else None)
    fields = _MANIFEST_FIELDS | {'source_backend'} if pm.get('source_backend') == 'postgresql' else _MANIFEST_FIELDS
    if (type(manifest) is not dict or set(manifest) != fields or
            hashlib.sha256(raw).hexdigest() != record.manifest_sha256 or
            manifest['format'] != personal.FORMAT or manifest['component'] != 'MARKET_LATEST' or
            type(manifest['schema_version']) is not int or manifest['schema_version'] != contract.SCHEMA_VERSION or
            manifest['copy_scope'] != 'LOCAL_ONLY' or manifest['independent_copy'] != 'NOT_DELIVERED' or
            manifest['backup_id'] != str(record.pk) or manifest['personal_backup_id'] != str(personal_record.pk) or
            manifest['snapshot_id'] != str(personal_record.pk) or
            manifest['personal_manifest_sha256'] != personal_record.manifest_sha256 or
            manifest['source_scope'] != contract.SOURCE_SCOPE):
        raise RestoreInvalid('MARKET_LATEST durable manifest binding differs.')
    if (record.snapshot_at is None or record.snapshot_at.isoformat() != manifest['snapshot_at'] or
            manifest.get('source_backend') != pm.get('source_backend') or
            any(manifest[key] != pm[key] for key in ('snapshot_id', 'snapshot_at', 'schema_hash', 'migrations',
                'source_snapshot_sha256', 'personal_hash')) or
            not trusted_migrations(manifest['migrations'])):
        raise RestoreInvalid('MARKET_LATEST and PERSONAL are not the same source snapshot/schema.')
    for key in ('personal_manifest_sha256', 'source_snapshot_sha256', 'personal_hash', 'schema_hash', 'market_hash'):
        if type(manifest[key]) is not str or not personal.SHA256.fullmatch(manifest[key]):
            raise RestoreInvalid('MARKET_LATEST hash identity invalid.')
    raw, payload = _read_json(package / 'market.json', contract.MAX_MARKET_BYTES)
    if (type(payload) is not dict or set(payload) != {'format', 'component', 'snapshot_id', 'tables'} or
            payload['format'] != personal.FORMAT or payload['component'] != 'MARKET_LATEST' or
            payload['snapshot_id'] != manifest['snapshot_id'] or hashlib.sha256(raw).hexdigest() != manifest['market_hash']):
        raise RestoreInvalid('MARKET_LATEST canonical payload differs.')
    tables = payload['tables']
    from .schema_compat import METRIC_MIGRATION,FUND_DISCLOSURE_MIGRATION,YIELD_MIGRATION,DAILY_REFERENCE_MIGRATION,FUND_FEE_MIGRATION,PRODUCT_SUMMARY_MIGRATION,INTRADAY_REFERENCE_MIGRATION,DIVIDEND_RETURN_MIGRATION,DIVIDEND_DATA_MIGRATION,CALENDAR_MIGRATION,GOLD_MIGRATION
    if contract.SCHEMA_VERSION==2 and any((table in tables)!=(list(migration)in manifest['migrations']) for table,migration in (
            ('market_bondreferencesnapshot',REFERENCE_MIGRATION),('market_bondmetricsnapshot',METRIC_MIGRATION),
            ('market_funddisclosure',FUND_DISCLOSURE_MIGRATION),('market_yieldbenchmarksnapshot',YIELD_MIGRATION),
            ('market_dailyreferencesnapshot',DAILY_REFERENCE_MIGRATION),('market_fundfeesnapshot',FUND_FEE_MIGRATION),
            ('market_intradayreferencesnapshot',INTRADAY_REFERENCE_MIGRATION),
            *((table,PRODUCT_SUMMARY_MIGRATION) for table in contract.PRODUCT_SUMMARY_TABLES),
            ('market_dividendreturnobservation',DIVIDEND_RETURN_MIGRATION),
            ('market_dividenddatarevision',DIVIDEND_DATA_MIGRATION),
            ('market_goldfunddatarevision',GOLD_MIGRATION),
            *((table,CALENDAR_MIGRATION) for table in contract.CALENDAR_TABLES))):
        raise RestoreInvalid('MARKET_LATEST reference table/schema differs.')
    contract.validate_semantics(tables, manifest['snapshot_at'], personal_tables)
    if contract.SCHEMA_VERSION == 1 and any(r['identifier'].startswith(('eid-','official-live-nav-','official-dividend-nav-','official-gold-nav-'))
            for r in contract.records(tables, 'market_marketsource')):
        raise RestoreInvalid('MARKET_LATEST v1 cannot claim confirmed EID scope.')
    if (manifest['row_counts'] != {t: len(v['rows']) for t, v in tables.items()} or
            any(type(v) is not int for v in manifest['row_counts'].values()) or
            manifest['table_hashes'] != personal.table_hashes(tables)):
        raise RestoreInvalid('MARKET_LATEST table hashes/counts differ.')
    expected_files = {'market.json': dict(sha256=manifest['market_hash'], size=len(raw))}
    expected_bodies = {}
    for row in contract.records(tables, 'market_rawbody'):
        identity, size = row['content_hash'], row['size']
        expected_files[f'bodies/{identity[:2]}/{identity}'] = dict(sha256=identity, size=size)
        expected_bodies[identity] = dict(size=size, availability='PRESENT', required=True)
    if type(manifest['files']) is not dict or type(manifest['bodies']) is not dict:
        raise RestoreInvalid('MARKET_LATEST file/body classes differ.')
    for info in manifest['files'].values():
        if (type(info) is not dict or set(info) != {'sha256', 'size'} or type(info['size']) is not int or
                type(info['sha256']) is not str):
            raise RestoreInvalid('MARKET_LATEST file scalar classes differ.')
    for info in manifest['bodies'].values():
        if (type(info) is not dict or set(info) != {'size', 'availability', 'required'} or
                type(info['size']) is not int or info['availability'] != 'PRESENT' or info['required'] is not True):
            raise RestoreInvalid('MARKET_LATEST body scalar classes differ.')
    if (manifest['files'] != expected_files or manifest['bodies'] != expected_bodies or
            _tree_files(package) != {'manifest.json', *expected_files}):
        raise RestoreInvalid('MARKET_LATEST closed body/file inventory differs.')
    total = 0
    for name, info in expected_files.items():
        path = package / name
        _regular(path)
        total += info['size']
        if path.stat().st_size != info['size'] or _hash(path) != info['sha256']:
            raise RestoreInvalid('MARKET_LATEST required file hash/size differs.')
    if total > contract.MAX_PACKAGE_BYTES or sum(b['size'] for b in expected_bodies.values()) > contract.MAX_BODIES_BYTES:
        raise RestoreInvalid('MARKET_LATEST package size bound exceeded.')
    def read_verified_body(identity):
        data = (package / f'bodies/{identity[:2]}/{identity}').read_bytes()
        if len(data) != expected_bodies[identity]['size'] or hashlib.sha256(data).hexdigest() != identity:
            raise RestoreInvalid('MARKET_LATEST body changed during source validation.')
        return data
    if contract.SCHEMA_VERSION == 2:
        from .fund_returns import archive_policy_context

        with archive_policy_context(personal_tables, datetime.fromisoformat(manifest['snapshot_at'])):
            contract.validate_body_provenance(tables, read_verified_body, manifest['snapshot_at'])
    else:
        contract.validate_body_provenance(tables, read_verified_body, manifest['snapshot_at'])
    _validate_projection(manifest, tables, personal_tables)
    if contract.SCHEMA_VERSION == 2:
        from .schema_compat import YIELD_RUNTIME_MIGRATION
        audit_tables = set(manifest['projection']['audit_only'])
        expected_runtime = list(YIELD_RUNTIME_MIGRATION) in manifest['migrations']
        if any((table in audit_tables) != expected_runtime for table in contract.YIELD_RUNTIME_AUDIT):
            raise RestoreInvalid('MARKET_LATEST yield runtime audit/schema differs.')
    return manifest, tables


def _validate_projection(manifest, tables, personal_tables=None):
    if manifest['schema_version']==2:
        from .schema_compat import COLLECTION_MIGRATION, DIVIDEND_DATA_MIGRATION, CALENDAR_MIGRATION, GOLD_MIGRATION
        from .calendar_data import TABLES as CALENDAR_TABLES
        if any((table in tables) != (list(CALENDAR_MIGRATION) in manifest['migrations']) for table in CALENDAR_TABLES):
            raise RestoreInvalid('MARKET_LATEST calendar table/schema differs.')
        if (('market_dividenddatarevision' in tables)
                != (list(DIVIDEND_DATA_MIGRATION) in manifest['migrations'])):
            raise RestoreInvalid('MARKET_LATEST dividend revision table/schema differs.')
        if (('market_goldfunddatarevision' in tables) != (list(GOLD_MIGRATION) in manifest['migrations'])):
            raise RestoreInvalid('MARKET_LATEST gold revision table/schema differs.')
        attempt=tables.get('market_fundproductsummaryattempt')
        if attempt and (('slot_at' in attempt['columns']) != (list(COLLECTION_MIGRATION) in manifest['migrations'])):
            raise RestoreInvalid('MARKET_LATEST collection slot/schema differs.')
        from .schema_compat import PRODUCT_SUMMARY_MIGRATION
        from .split_all_sources_contract import PRODUCT_SUMMARY_TABLES
        present=list(PRODUCT_SUMMARY_MIGRATION) in manifest['migrations']
        if any((table in tables)!=present for table in PRODUCT_SUMMARY_TABLES):
            raise RestoreInvalid('MARKET_LATEST product summary table/schema differs.')
    contract = _contract_for_version(manifest['schema_version'])
    projection = manifest['projection']
    fields = {'mode', 'source_counts', 'omitted_counts', 'source_table_hashes', 'audit_only',
        'source_state', 'unsupported_datasets', 'operational_state'}
    if contract.SCHEMA_VERSION == 2:
        fields.add('source05_date_audit')
    if (type(projection) is not dict or set(projection) != fields or
            projection['mode'] != contract.PROJECTION_MODE or
            projection['unsupported_datasets'] != 'REQUIRED_EMPTY' or
            projection['operational_state'] != 'NOT_IMPORTED_DISABLED_TRUSTED_DEFAULTS'):
        raise RestoreInvalid('MARKET_LATEST projection declaration differs.')
    inventory=set(contract.TABLES)
    if contract.SCHEMA_VERSION==2:
        for table in contract.OPTIONAL_TABLES:
            if table not in tables:inventory.remove(table)
    for key in ('source_counts', 'omitted_counts', 'source_table_hashes'):
        if type(projection[key]) is not dict or set(projection[key]) != inventory:
            raise RestoreInvalid('MARKET_LATEST projection table inventory differs.')
    for table in inventory:
        source, omitted = projection['source_counts'][table], projection['omitted_counts'][table]
        if (type(source) is not int or type(omitted) is not int or not 0 <= source <= personal.MAX_TABLE_ROWS or
                not 0 <= omitted <= source or source - omitted != len(tables[table]['rows']) or
                not personal.SHA256.fullmatch(projection['source_table_hashes'][table])):
            raise RestoreInvalid('MARKET_LATEST projection count/hash differs.')
    audit_inventory = set(contract.AUDIT_ONLY)
    if contract.SCHEMA_VERSION == 2:
        from .schema_compat import (YIELD_RUNTIME_MIGRATION, DAILY_REFERENCE_MIGRATION,
            FUND_FEE_MIGRATION,INTRADAY_REFERENCE_MIGRATION)
        # A good historical archive predates audit tables added by later
        # migrations. Bind each inventory to its recorded, trusted schema;
        # current archives must still include every current audit summary.
        for migration, audit_tables in (
                (YIELD_RUNTIME_MIGRATION, contract.YIELD_RUNTIME_AUDIT),
                (DAILY_REFERENCE_MIGRATION, ('market_dailyreferenceattempt', 'market_dailyreferenceresult')),
                (FUND_FEE_MIGRATION, ('market_fundfeeattempt', 'market_fundfeeresult')),
                (INTRADAY_REFERENCE_MIGRATION, ('market_intradayreferenceattempt', 'market_intradayreferenceresult'))):
            if list(migration) not in manifest['migrations']:
                audit_inventory.difference_update(audit_tables)
    if type(projection['audit_only']) is not dict or set(projection['audit_only']) != audit_inventory:
        raise RestoreInvalid('MARKET_LATEST audit inventory differs.')
    for info in projection['audit_only'].values():
        if (type(info) is not dict or set(info) != {'count', 'sha256'} or type(info['count']) is not int or
                not 0 <= info['count'] <= personal.MAX_TABLE_ROWS or not personal.SHA256.fullmatch(info['sha256'])):
            raise RestoreInvalid('MARKET_LATEST audit summary differs.')
    state = projection['source_state']
    if (type(state) is not dict or set(state) != set(contract.STATE_COLUMNS) or type(state['id']) is not int or state['id'] != 1 or
            any(type(state[k]) is not int or not 0 <= state[k] < 2**63 for k in ('data_generation', 'protection_generation')) or
            any(type(state[k]) is not int or state[k] not in (0, 1) for k in ('integrity_ok', 'migration_complete', 'protection_complete'))):
        raise RestoreInvalid('MARKET_LATEST source state differs.')
    if state['policy_id'] is not None and state['policy_id'] not in {
            r['id'] for r in contract.records(tables, 'market_retentionpolicy')}:
        raise RestoreInvalid('MARKET_LATEST source policy identity differs.')
    if type(manifest['exceptions']) is not list or len(manifest['exceptions']) > personal.MAX_TOTAL_ROWS:
        raise RestoreInvalid('MARKET_LATEST exception bound exceeded.')
    for item in manifest['exceptions']:
        if (type(item) is not dict or set(item) != {'identity', 'reason'} or type(item['identity']) is not str or
                len(item['identity']) > 128 or item['reason'] not in {*contract.PIN_CLASSES,
                    'BODY_REFERENCE', 'SHARED_BODY_OR_LOW_FREQUENCY_CLOSURE', 'PREDECLARED_WU040_LEGACY_FIXTURE',
                    'CURRENT_LOW_FREQUENCY_CLOSURE', 'UNRELEASED_OWNER_PRESERVED', 'PERSONAL_CAPTURE_CLOSURE'}):
            raise RestoreInvalid('MARKET_LATEST exception declaration differs.')
    if manifest['retention_state'] != ('PARTIAL_PROTECTED' if manifest['exceptions'] else 'LATEST_ONLY'):
        raise RestoreInvalid('MARKET_LATEST retention declaration differs.')
    if type(manifest['date_vector']) is not list or len(manifest['date_vector']) > personal.MAX_TABLE_ROWS:
        raise RestoreInvalid('MARKET_LATEST date vector differs.')
    if manifest['date_vector'] != contract.date_vector(tables):
        raise RestoreInvalid('MARKET_LATEST date vector is not the actual selected latest data.')
    for item in manifest['date_vector']:
        if (type(item) is not dict or set(item) != {'source_id', 'source_identifier', 'semantic_key', 'date', 'status', 'identities'} or
                item['status'] not in ('ACCEPTED', 'CONFLICT', 'LEGACY_PROTECTED_ONLY') or type(item['identities']) is not list):
            raise RestoreInvalid('MARKET_LATEST date vector fields differ.')
        relevant = [r for r in contract.records(tables, 'market_observation')
            if r['source_id'] == item['source_id'] and r['semantic_key'] == item['semantic_key']]
        if not relevant or (item['date'] is not None and item['date'] not in {r['as_of_date'] for r in relevant}):
            raise RestoreInvalid('MARKET_LATEST date vector binding differs.')
    declared = {(e['identity'], e['reason']) for e in manifest['exceptions']}
    for row in contract.records(tables, 'market_retentionpin'):
        identity = row['target_identity'].replace('-', '') if row['target_kind'] == 'observation' else row['target_identity']
        if (identity, row['pin_class']) not in declared:
            raise RestoreInvalid('MARKET_LATEST active protection exception omitted.')
    for row in contract.records(tables, 'market_fundmetadatarevision'):
        if (row['evidence_id'], 'CURRENT_LOW_FREQUENCY_CLOSURE') not in declared:
            raise RestoreInvalid('MARKET_LATEST current low-frequency closure omitted.')
    if contract.SCHEMA_VERSION == 2:
        from .calculation_closure import yield_capture_ids
        if any((identity,'PERSONAL_CAPTURE_CLOSURE') not in declared for identity in yield_capture_ids(personal_tables)):
            raise RestoreInvalid('MARKET_LATEST personal yield protection exception omitted.')
        contract.validate_projection_extra(projection,tables)


def _attach_latest_market_locked(market_record, package_root, restore_root, target_name, *, personal_record, owner=None):
    """Attach once to an exact PERSONAL restore; guards stay active throughout.

    Target marker remains permanently disabled; only its market state changes.
    MARKET_ATTACHMENT.json and durable receipt report the verified attachment.
    Full-source exact replay is never asserted for the declared projection.
    """
    if connection.in_atomic_block:
        raise RestoreInvalid('MARKET_LATEST attachment requires no live write transaction.')
    market = BackupRecord.objects.get(pk=market_record.pk)
    primary = BackupRecord.objects.get(pk=personal_record.pk)
    owner_id = owner.pk if owner else None
    if any(r.status != 'READY' or r.package_name != r.pk.hex or r.owner_id != owner_id for r in (market, primary)):
        raise RestoreInvalid('Owner-bound durable READY split records required.')
    attempt = RestoreTestRecord.objects.create(backup=market, owner=owner, status='RUNNING')
    try:
        if type(target_name) is not str or not _TARGET.fullmatch(target_name):
            raise RestoreInvalid('MARKET_LATEST target name invalid.')
        packages, root = _safe_root(package_root), _safe_root(restore_root)
        if packages == root or packages.is_relative_to(root) or root.is_relative_to(packages):
            raise RestoreInvalid('MARKET_LATEST restore root is not isolated.')
        target = root / target_name
        BodyStore._check_components(target)
        if not target.is_dir() or target.is_symlink() or {p.name for p in target.iterdir()} != {'database.sqlite3', 'RESTORE_DISABLED.json'}:
            raise RestoreInvalid('MARKET_LATEST requires a fresh unattached PERSONAL target.')
        _, marker = _read_json(target / 'RESTORE_DISABLED.json', personal.MAX_MANIFEST_BYTES)
        if marker != dict(scheduler=False, collectors=False, external_requests=False, backup_publication=False, market_state='MISSING'):
            raise RestoreInvalid('MARKET_LATEST target execution fence differs.')
        for record in (primary, market):
            BodyStore._check_components(packages / record.package_name)
        pm, personal_tables = load_personal(primary, packages / primary.package_name)
        mm, tables = _load_market(market, packages / market.package_name, primary, pm, personal_tables)
        contract = _contract_for_version(mm['schema_version'])
        proof = next((r for r in RestoreTestRecord.objects.filter(backup=primary, owner=owner, status='PASS').order_by('-finished_at')
            if all(r.integrity.get(key) == pm[key] for key in ('personal_hash', 'snapshot_id', 'source_snapshot_sha256', 'schema_hash'))), None)
        if proof is None:
            raise RestoreInvalid('MARKET_LATEST lacks the matching verified PERSONAL restore receipt.')
        database = target / 'database.sqlite3'
        _regular(database)
        body_bytes = sum(info['size'] for info in mm['bodies'].values())
        peak = body_bytes + database.stat().st_size * 2 + personal.MAX_MANIFEST_BYTES
        if (_root_size(packages) + _root_size(root) + peak
                > private_capacity_limit(contract.MAX_PRIVATE_BYTES, backup_paths=(packages, root)) or
                shutil.disk_usage(root).free < 10 * 1024**3 + peak):
            raise RestoreInvalid('MARKET_LATEST attachment private/free capacity exceeded.')
        with closing(sqlite3.connect(database)) as restored:
            limit_restore_database(restored)
            restored.execute('PRAGMA foreign_keys=ON')
            restored.execute('PRAGMA recursive_triggers=ON')
            restored.create_function('pam_market_allowed', 2, lambda operation, identity: 0)
            restored.set_authorizer(_import_authorizer)
            before = personal.table_hashes(personal.projection(restored))
            if before != proof.integrity['restored_table_hashes'] or personal.schema_hash(restored) != mm['schema_hash']:
                raise RestoreInvalid('MARKET_LATEST target PERSONAL tables/schema differ.')
            if any(restored.execute(f'SELECT 1 FROM "{t}" LIMIT 1').fetchone() for t in tables):
                raise RestoreInvalid('MARKET_LATEST target contains existing market data.')
            if (any(restored.execute(f'SELECT 1 FROM "market_{t}" LIMIT 1').fetchone() for t in contract.UNSUPPORTED) or
                    restored.execute('SELECT 1 FROM market_pinrelease LIMIT 1').fetchone() or
                    restored.execute('SELECT 1 FROM market_sourcerefreshattempt LIMIT 1').fetchone() or
                    restored.execute('SELECT 1 FROM market_sourcerefreshpolicy WHERE enabled!=0 LIMIT 1').fetchone() or
                    restored.execute('SELECT data_generation,protection_generation,policy_id,protection_complete FROM market_marketstate').fetchall() != [(0, 0, None, 0)]):
                raise RestoreInvalid('MARKET_LATEST target is not an unused, disabled PERSONAL restore.')
            bodies_root = target / '.market-bodies-staging'
            bodies_root.mkdir(mode=0o700)
            for identity in mm['bodies']:
                relative = f'bodies/{identity[:2]}/{identity}'
                destination = bodies_root / identity[:2] / identity
                data = (packages / market.package_name / relative).read_bytes()
                if len(data) != mm['bodies'][identity]['size'] or hashlib.sha256(data).hexdigest() != identity:
                    raise RestoreInvalid('MARKET_LATEST body changed during attachment.')
                _write(destination, data)
                if _hash(destination) != identity:
                    raise RestoreInvalid('MARKET_LATEST restored body readback differs.')
            # Only after exact schema/PERSONAL hashes and the disabled, empty
            # target were checked. Do not bump live execution-generation data
            # while reconstructing historical market rows in this target.
            restored.set_authorizer(_market_import_authorizer)
            with restored:
                pending = [(table, row) for table in contract.TABLES for row in contract.records(tables, table)]
                # Native dependency order. Parse/reference/pin logical links are
                # validated before this loop; their guards enforce them on INSERT.
                priority = {table: i for i, table in enumerate(('market_marketsource', 'market_retentionpolicy',
                    'market_protectionowner', 'market_sourceadmission', 'market_rawbody', 'market_rawmarketevidence',
                    'market_observation', 'market_evidenceparse', 'market_bodyreference', 'market_fundmetadatarevision',
                    'market_sourcevalidationrecord', 'market_activescope', 'market_retentionpin'))}
                if contract.SCHEMA_VERSION == 2:
                    contract.import_projection(restored, tables)
                else:
                    for table, row in sorted(pending, key=lambda pair: priority[pair[0]]):
                        columns = contract.TABLES[table]
                        restored.execute(f'INSERT INTO "{table}" (' + ','.join('"'+c+'"' for c in columns) +
                            ') VALUES (' + ','.join('?' for _ in columns) + ')', [row[c] for c in columns])
                # Restored projection is read-only and does not establish live
                # owner coverage. Preserve source generations as provenance.
                source_state = mm['projection']['source_state']
                restored.execute('UPDATE market_marketstate SET data_generation=?,protection_generation=?,policy_id=?,protection_complete=0 WHERE id=1',
                    (source_state['data_generation'], source_state['protection_generation'], source_state['policy_id']))
                if contract.read_tables(restored) != tables or personal.table_hashes(personal.projection(restored)) != before:
                    raise RestoreInvalid('MARKET_LATEST imported projection/PERSONAL hashes differ.')
                _verify_history(restored)
                if restored.execute('PRAGMA foreign_key_check').fetchone() is not None or restored.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                    raise RestoreInvalid('MARKET_LATEST target integrity/FK differs.')
            os.rename(bodies_root, target / 'bodies')
        integrity = dict(snapshot_id=mm['snapshot_id'], source_snapshot_sha256=mm['source_snapshot_sha256'],
            personal_hash=mm['personal_hash'], market_hash=mm['market_hash'], market_manifest_sha256=market.manifest_sha256,
            personal_restored_table_hashes=before, market_table_hashes=mm['table_hashes'],
            market_state='ATTACHED', execution_disabled=True, foreign_keys=True, immutable_guards=True,
            full_source_exact_replay=False, projection=mm['projection'], date_vector=mm['date_vector'],
            retention_state=mm['retention_state'], exceptions=mm['exceptions'])
        _write(target / 'MARKET_ATTACHMENT.json', personal.canonical(integrity))
        _write(target / '.RESTORE_DISABLED.new', personal.canonical(dict(scheduler=False,
            collectors=False, external_requests=False, backup_publication=False, market_state='ATTACHED')))
        os.replace(target / '.RESTORE_DISABLED.new', target / 'RESTORE_DISABLED.json')
        attempt.status, attempt.integrity, attempt.finished_at = 'PASS', integrity, timezone.now()
        attempt.save(update_fields=['status', 'integrity', 'finished_at'])
        return MarketAttachReceipt(attempt, target)
    except Exception as exc:
        attempt.status = 'FAILED'
        attempt.error_category = 'MARKET_ATTACH_FAILED_RETAINED'
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=['status', 'error_category', 'finished_at'])
        if isinstance(exc, (OSError, ValueError, TypeError, KeyError, sqlite3.DatabaseError, BackupInvalid)):
            raise RestoreInvalid('MARKET_LATEST isolated attachment failed.') from exc
        raise


@storage_lock()
def attach_latest_market(market_record, package_root, restore_root, target_name, *, personal_record, owner=None):
    return _attach_latest_market_locked(market_record, package_root, restore_root, target_name,
        personal_record=personal_record, owner=owner)


def _restore_split_backup_locked(result, package_root, restore_root, target_name, *, owner=None):
    from .split_restore import restore_personal
    restore_personal(result.personal_record, package_root, restore_root, target_name, owner=owner)
    return _attach_latest_market_locked(result.market_record, package_root, restore_root, target_name,
        personal_record=result.personal_record, owner=owner)


@storage_lock()
def restore_split_backup(result, package_root, restore_root, target_name, *, owner=None):
    return _restore_split_backup_locked(result, package_root, restore_root, target_name, owner=owner)
