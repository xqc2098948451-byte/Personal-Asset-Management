"""Local-only, consistent, immutable backup packages."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing
from typing import TypedDict

from django.conf import settings
from django.db import connection
from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.market.body_intents import storage_lock
from pam.market.evidence import BodyStore

from .models import BackupLease, BackupRecord


class BackupBusy(RuntimeError):
    pass


class BackupInvalid(RuntimeError):
    pass


def publication_database_path():
    path = settings.PAM_DB_PATH if connection.vendor == 'postgresql' else connection.settings_dict['NAME']
    return Path(str(path)).absolute()


def _require_backup_publication_allowed(source):
    """Only proven marker absence permits publication, regardless of format.

    lstat observes dangling symlinks/reparse points too. A marker's contents can
    never grant publication, and access/inspection errors fail closed.
    """
    if getattr(settings, 'PAM_MANAGED_ACCOUNTS', False):
        raise BackupInvalid('Legacy backup publication is unavailable for formal accounts.')
    marker = source.parent / "RESTORE_DISABLED.json"
    try:
        marker.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise BackupInvalid("Backup publication is disabled: restore marker cannot be checked.") from exc
    raise BackupInvalid("Backup publication is disabled in a restore environment.")


class BackupPackageManifest(TypedDict):
    format: str
    copy_scope: str
    independent_copy: str
    schema_version: str | None
    migrations: list[tuple[str, str]]
    row_counts: dict[str, int]
    bodies: dict[str, dict]
    files: dict[str, str]
    snapshot_at: str
    backup_id: str


def acquire_lease(record):
    """Claim the singleton protection lease before reading or copying evidence."""
    def claim():
        lease = BackupLease.objects.filter(pk=1).first()
        if lease is not None and lease.active:
            raise BackupBusy("A backup lease is already active.")
        return BackupLease.objects.update_or_create(pk=1, defaults={"record": record,
            "active": True, "acquired_at": timezone.now()})[0]
    return run_short_write(claim)


def _reconcile_abandoned_lease(root):
    """Caller holds the cross-process storage lock, so no former owner is alive."""
    def reconcile():
        lease = BackupLease.objects.select_related("record").filter(pk=1, active=True).first()
        if lease is None:
            return
        if lease.record.status != "RUNNING":
            raise BackupInvalid("Active backup lease has an invalid task state.")
        retained = any(root.glob(f".partial-{lease.record_id.hex}-*"))
        BackupRecord.objects.filter(pk=lease.record_id, status="RUNNING").update(
            status="FAILED", error_category=("INTERRUPTED_STAGING_RETAINED" if retained
                else "INTERRUPTED"), finished_at=timezone.now())
        BackupLease.objects.filter(pk=1, record_id=lease.record_id, active=True).update(active=False)
    return run_short_write(reconcile)


def _hash(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _package_root(store, path, message):
    root = _safe_root(path)
    body_root = store.root.resolve()
    if root.is_relative_to(body_root) or body_root.is_relative_to(root):
        raise BackupInvalid(message)
    return root


def _finish_package(record, *, error=None):
    record.finished_at = timezone.now()
    if error is None:
        record.status = 'READY'
        fields = ('package_name', 'manifest_sha256', 'snapshot_at')
    else:
        record.status = 'FAILED'
        record.error_category = error
        fields = ('error_category',)
    record.save(update_fields=[*fields, 'status', 'finished_at'])


def _write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _safe_root(root):
    root = Path(root).absolute()
    if ".." in root.parts:
        raise BackupInvalid("Backup and restore roots must use canonical paths.")
    BodyStore._check_components(root)
    if not root.is_dir() or root.is_symlink():
        raise BackupInvalid("A pre-provisioned private backup root is required.")
    root = root.resolve(strict=True)
    project = settings.BASE_DIR.parent.resolve()
    if root == project or root.is_relative_to(project):
        raise BackupInvalid("Backup and restore roots must be outside the application tree.")
    database = Path(str(connection.settings_dict["NAME"])).resolve(strict=False)
    if root == database.parent or database.is_relative_to(root):
        raise BackupInvalid("Backup and restore roots must be separate from the live database.")
    if os.name == "posix" and root.stat().st_mode & 0o077:
        raise BackupInvalid("Backup root permissions are too broad.")
    return root


def _snapshot(source, destination):
    if not source.is_file() or source.is_symlink():
        raise BackupInvalid("Configured database is not a regular disk file.")
    with closing(sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)) as live:
        with closing(sqlite3.connect(destination)) as copied:
            live.backup(copied, pages=128, sleep=0.05)
            if copied.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise BackupInvalid("SQLite snapshot integrity failed.")
            if copied.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise BackupInvalid("SQLite snapshot foreign keys failed.")


def _snapshot_manifest(database, store, staging) -> BackupPackageManifest:
    bodies = {}
    files = {"database.sqlite3": _hash(database)}
    with closing(sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)) as snapshot:
        snapshot.row_factory = sqlite3.Row
        migrations = [tuple(row) for row in snapshot.execute(
            "SELECT app,name FROM django_migrations ORDER BY app,name")]
        tables = [row[0] for row in snapshot.execute("SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = {table: snapshot.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in tables if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", table)}
        required = {row[0] for row in snapshot.execute("SELECT DISTINCT body_id FROM market_bodyreference")}
        pinned = {row[0] for row in snapshot.execute("SELECT DISTINCT target_identity FROM market_retentionpin "
            "WHERE target_kind='body' AND \"group\" NOT IN (SELECT \"group\" FROM market_pinrelease)")}
        for row in snapshot.execute("SELECT content_hash,size,availability FROM market_rawbody ORDER BY content_hash"):
            identity, size, availability = row
            if re.fullmatch(r"[0-9a-f]{64}", identity) is None:
                raise BackupInvalid("Invalid body identity in snapshot.")
            if availability == "PRUNING":
                raise BackupInvalid("Unreconciled body pruning blocks backup.")
            if availability not in {"PRESENT", "PRUNED"}:
                raise BackupInvalid("Unknown body lifecycle state.")
            if availability == "PRUNED" and identity in required | pinned:
                raise BackupInvalid("Required body was previously pruned.")
            bodies[identity] = dict(availability=availability, size=size,
                required=identity in required, pinned=identity in pinned)
            if availability == "PRESENT":
                data = store.read(identity)
                if len(data) != size or hashlib.sha256(data).hexdigest() != identity:
                    raise BackupInvalid("Evidence content differs from snapshot metadata.")
                relative = f"bodies/{identity[:2]}/{identity}"
                target = staging / relative
                _write(target, data)
                if _hash(target) != identity:
                    raise BackupInvalid("Copied evidence failed readback.")
                files[relative] = identity
        if not (required | pinned).issubset(bodies):
            raise BackupInvalid("Snapshot protection references missing body metadata.")
        schema = snapshot.execute("SELECT schema_version FROM core_systemstate LIMIT 1").fetchone()
        return dict(format="pam-local-backup-v1", copy_scope="LOCAL_ONLY",
            independent_copy="NOT_DELIVERED", schema_version=schema[0] if schema else None,
            migrations=migrations, row_counts=counts, bodies=bodies, files=files)


def create_local_backup(store, package_root, *, owner=None):
    """Create one private local package; caller supplies a controlled BodyStore/root."""
    if not isinstance(store, BodyStore) or connection.in_atomic_block:
        raise BackupInvalid("Backup requires a disk database outside a write transaction.")
    root = _package_root(store, package_root, "Backup root must be separate from the evidence store.")
    source = Path(str(connection.settings_dict["NAME"])).absolute()
    BodyStore._check_components(source)
    if not source.is_file() or source.is_symlink():
        raise BackupInvalid("Configured database is unavailable.")
    _require_backup_publication_allowed(source)
    needed = source.stat().st_size * 2 + sum(
        size for size in __import__("pam.market.models", fromlist=["RawBody"]).RawBody.objects.filter(
            availability="PRESENT").values_list("size", flat=True)) + 4 * 1024 * 1024
    with storage_lock():
        _reconcile_abandoned_lease(root)
        record = BackupRecord.objects.create(owner=owner, status="RUNNING", copy_scope="LOCAL_ONLY")
        staging = None
        try:
            if shutil.disk_usage(root).free < needed:
                raise BackupInvalid("Insufficient backup capacity.")
            acquire_lease(record)
            staging = Path(tempfile.mkdtemp(prefix=f".partial-{record.pk.hex}-", dir=root))
            os.chmod(staging, 0o700)
            database = staging / "database.sqlite3"
            _snapshot(source, database)
            os.chmod(database, 0o600)
            record.snapshot_at = timezone.now()
            manifest = _snapshot_manifest(database, store, staging)
            manifest["snapshot_at"] = record.snapshot_at.isoformat()
            manifest["backup_id"] = str(record.pk)
            data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
            _write(staging / "manifest.json", data)
            digest = hashlib.sha256(data).hexdigest()
            if _hash(staging / "manifest.json") != digest or any(
                    _hash(staging / name) != expected for name, expected in manifest["files"].items()):
                raise BackupInvalid("Package readback failed.")
            final = root / record.pk.hex
            if final.exists():
                raise BackupInvalid("Package identity already exists.")
            os.replace(staging, final)
            record.package_name = record.pk.hex
            record.manifest_sha256 = digest
            _finish_package(record)
            return record
        except Exception:
            _finish_package(record, error="PACKAGE_FAILURE_STAGING_RETAINED" if staging is not None
                and staging.exists() else "PACKAGE_FAILURE")
            raise
        finally:
            BackupLease.objects.filter(pk=1, record=record).update(active=False)
