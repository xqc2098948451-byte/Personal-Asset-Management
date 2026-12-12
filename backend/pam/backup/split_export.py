"""Canonical PERSONAL projection from one locked SQLite Online Backup snapshot."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone

from pam.market.body_intents import storage_lock
from pam.market.evidence import BodyStore

from . import split_contract as contract
from .bundle import file_receipt, payload, row_counts
from .models import BackupLease, BackupRecord
from .package import (BackupInvalid, _finish_package, _hash, _package_root, _snapshot, _write, acquire_lease,
    _reconcile_abandoned_lease, _require_backup_publication_allowed)


def _personal_from_snapshot(snapshot, database, record):
    """Shared pure projection; caller owns the single snapshot and protection lease."""
    applied = contract.migrations(snapshot)
    if applied != sorted([list(key) for key in MigrationLoader(None).disk_migrations]):
        raise BackupInvalid('PERSONAL source migrations are incompatible.')
    tables = contract.projection(snapshot, omit_sessions=True)
    return _personal_package(tables, applied, contract.schema_hash(snapshot), _hash(database), record)


def _personal_package(tables, applied, schema_hash, source_hash, record, *, source_backend=None):
    raw = contract.canonical(payload(tables, format=contract.FORMAT, component='PERSONAL', snapshot_id=str(record.pk)))
    if len(raw) > contract.personal_byte_limit(source_backend):
        raise BackupInvalid('PERSONAL byte bound exceeded.')
    receipt = file_receipt(raw)
    manifest = dict(format=contract.FORMAT, component='PERSONAL', capabilities=contract.snapshot_capabilities(),
        copy_scope='LOCAL_ONLY', independent_copy='NOT_DELIVERED',
        backup_id=str(record.pk), snapshot_id=str(record.pk),
        snapshot_at=record.snapshot_at.isoformat(), schema_version=1,
        migrations=applied, schema_hash=schema_hash,
        source_snapshot_sha256=source_hash, personal_hash=receipt['sha256'],
        row_counts=row_counts(tables),
        table_hashes=contract.table_hashes(tables),
        files={'personal.json': receipt})
    if source_backend is not None:
        manifest['source_backend'] = source_backend
    return raw, manifest


def create_personal_backup(store, package_root, *, owner=None):
    """Return a durable BackupRecord for a plaintext PERSONAL v2 directory.

    snapshot_id == record UUID; manifest_sha256 durably binds the exact source
    snapshot hash, PERSONAL bytes, per-table hashes/counts and physical schema.
    Encryption and MARKET_LATEST attachment are separate later interfaces.
    """
    if not isinstance(store, BodyStore) or connection.in_atomic_block:
        raise BackupInvalid('PERSONAL backup requires a disk database outside a write transaction.')
    root = _package_root(store, package_root, 'PERSONAL storage must be separate from evidence.')
    source = Path(str(connection.settings_dict['NAME'])).absolute()
    BodyStore._check_components(source)
    if not source.is_file() or source.is_symlink():
        raise BackupInvalid('Configured database is unavailable.')
    _require_backup_publication_allowed(source)
    with storage_lock():
        _reconcile_abandoned_lease(root)
        record = BackupRecord.objects.create(owner=owner, status='RUNNING', copy_scope='LOCAL_ONLY')
        staging = None
        try:
            needed = source.stat().st_size + contract.MAX_PERSONAL_BYTES + contract.MAX_MANIFEST_BYTES
            if shutil.disk_usage(root).free < needed:
                raise BackupInvalid('Insufficient PERSONAL backup capacity.')
            acquire_lease(record)
            staging = Path(tempfile.mkdtemp(prefix=f'.partial-{record.pk.hex}-', dir=root))
            os.chmod(staging, 0o700)
            # The temporary full snapshot is outside the publishable directory.
            # TemporaryDirectory removes it on success/failure; no full DB is archived.
            with tempfile.TemporaryDirectory(prefix=f'.snapshot-{record.pk.hex}-', dir=root) as scratch:
                os.chmod(scratch, 0o700)
                database = Path(scratch) / 'source.sqlite3'
                _snapshot(source, database)
                os.chmod(database, 0o600)
                record.snapshot_at = timezone.now()
                with closing(sqlite3.connect(f'file:{database.as_posix()}?mode=ro', uri=True)) as snapshot:
                    raw, manifest = _personal_from_snapshot(snapshot, database, record)
                    personal_hash = manifest['personal_hash']
                _write(staging / 'personal.json', raw)
                manifest_raw = contract.canonical(manifest)
                if len(manifest_raw) > contract.MAX_MANIFEST_BYTES:
                    raise BackupInvalid('PERSONAL manifest byte bound exceeded.')
                _write(staging / 'manifest.json', manifest_raw)
                digest = hashlib.sha256(manifest_raw).hexdigest()
                if _hash(staging / 'personal.json') != personal_hash or _hash(staging / 'manifest.json') != digest:
                    raise BackupInvalid('PERSONAL package readback failed.')
            final = root / record.pk.hex
            if final.exists():
                raise BackupInvalid('PERSONAL package identity already exists.')
            os.replace(staging, final)
            record.package_name = record.pk.hex
            record.manifest_sha256 = digest
            _finish_package(record)
            return record
        except Exception:
            _finish_package(record, error='PERSONAL_FAILURE_STAGING_RETAINED' if staging and staging.exists()
                else 'PERSONAL_FAILURE')
            raise
        finally:
            BackupLease.objects.filter(pk=1, record=record).update(active=False)
