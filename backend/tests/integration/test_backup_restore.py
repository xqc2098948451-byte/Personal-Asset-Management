"""WU039 Phase 1 synthetic, disk-backed backup and restore tests."""

import pytest
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from tests.collector.test_retention_foundation import env, market_template, add, NOW


def rebind_manifest(record, package):
    """Synthetic fault injection: acknowledge changed bytes to reach semantic checks."""
    path = package / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["files"]["database.sqlite3"] = hashlib.sha256((package / "database.sqlite3").read_bytes()).hexdigest()
    return manifest


def write_rebound_manifest(record, package, manifest):
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    (package / "manifest.json").write_bytes(raw)
    record.manifest_sha256 = hashlib.sha256(raw).hexdigest()
    record.save(update_fields=["manifest_sha256"])


def test_active_backup_lease_rejects_duplicate_acquisition(env):
    from pam.backup.models import BackupLease, BackupRecord
    from pam.backup.package import acquire_lease, BackupBusy

    record = BackupRecord.objects.create(status="RUNNING", copy_scope="LOCAL_ONLY")
    acquire_lease(record)
    assert BackupLease.objects.get(pk=1).record_id == record.pk
    other = BackupRecord.objects.create(status="RUNNING", copy_scope="LOCAL_ONLY")
    with pytest.raises(BackupBusy):
        acquire_lease(other)


def test_active_backup_lease_blocks_retention_eligibility(env):
    from pam.backup.models import BackupRecord
    from pam.backup.package import acquire_lease

    row = add(env)
    assert env["service"].candidate(row.pk, NOW).eligible
    acquire_lease(BackupRecord.objects.create(status="RUNNING"))
    decision = env["service"].candidate(row.pk, NOW)
    assert not decision.eligible
    assert decision.reason == "BACKUP_LEASE_ACTIVE"


def test_body_coordination_lock_rejects_second_holder(env):
    from pam.market.body_intents import storage_lock

    with storage_lock():
        with pytest.raises(ValueError, match="BODY_COORDINATION_BUSY"):
            with storage_lock():
                pytest.fail("The second holder entered while backup owns the lock")


def test_local_package_contains_online_snapshot_and_present_body(env, tmp_path):
    from pam.backup.models import BackupLease
    from pam.backup.package import create_local_backup

    row = add(env, body=b"exact-present-evidence")
    root = tmp_path / "private-packages"
    root.mkdir()
    record = create_local_backup(env["store"], root)
    assert record.status == "READY"
    assert record.copy_scope == "LOCAL_ONLY"
    assert not BackupLease.objects.get(pk=1).active
    package = root / record.package_name
    manifest_bytes = (package / "manifest.json").read_bytes()
    assert hashlib.sha256(manifest_bytes).hexdigest() == record.manifest_sha256
    manifest = json.loads(manifest_bytes)
    body_hash = row.evidence.body_id
    assert (package / "bodies" / body_hash[:2] / body_hash).read_bytes() == b"exact-present-evidence"
    assert manifest["bodies"][body_hash]["availability"] == "PRESENT"
    with sqlite3.connect(package / "database.sqlite3") as snapshot:
        assert snapshot.execute("SELECT COUNT(*) FROM market_observation").fetchone()[0] == 1
        assert snapshot.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_failed_retry_keeps_previous_ready_and_releases_lease(env, tmp_path, monkeypatch):
    import pam.backup.package as packages
    from pam.backup.models import BackupLease, BackupRecord

    root = tmp_path / "private-packages"
    root.mkdir()
    previous = packages.create_local_backup(env["store"], root)
    old_manifest = (root / previous.package_name / "manifest.json").read_bytes()
    original = packages._snapshot
    monkeypatch.setattr(packages, "_snapshot", lambda *_: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        packages.create_local_backup(env["store"], root)
    assert BackupRecord.objects.filter(status="FAILED").count() == 1
    assert (root / previous.package_name / "manifest.json").read_bytes() == old_manifest
    assert not BackupLease.objects.get(pk=1).active
    monkeypatch.setattr(packages, "_snapshot", original)
    assert packages.create_local_backup(env["store"], root).status == "READY"


def test_failed_snapshot_retains_private_staging_with_durable_record(env, tmp_path, monkeypatch):
    import pam.backup.package as packages
    from pam.backup.models import BackupRecord

    root = tmp_path / "private-packages"
    root.mkdir()
    original = packages._snapshot

    def fail_after_snapshot(source, destination):
        original(source, destination)
        raise OSError("synthetic post-snapshot failure")

    monkeypatch.setattr(packages, "_snapshot", fail_after_snapshot)
    with pytest.raises(OSError, match="synthetic post-snapshot failure"):
        packages.create_local_backup(env["store"], root)
    failed = BackupRecord.objects.get(status="FAILED")
    assert failed.error_category == "PACKAGE_FAILURE_STAGING_RETAINED"
    partials = list(root.glob(f".partial-{failed.pk.hex}-*"))
    assert len(partials) == 1
    assert (partials[0] / "database.sqlite3").is_file()
    assert not (root / failed.pk.hex).exists()
    if os.name == "posix":
        assert partials[0].stat().st_mode & 0o077 == 0


def test_backup_root_rejects_dotdot_alias_into_application_tree(env, tmp_path, settings):
    from pam.backup.package import BackupInvalid, _safe_root

    project = tmp_path / "application"
    backend = project / "backend"
    backend.mkdir(parents=True)
    (project / "private").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    settings.BASE_DIR = backend
    alias = outside / ".." / "application" / "private"
    assert alias.is_dir()
    with pytest.raises(BackupInvalid):
        _safe_root(alias)


def test_restore_rejects_present_body_with_rebound_wrong_size(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup

    row = add(env, body=b"exact-present-size")
    packages = tmp_path / "private-packages"
    packages.mkdir()
    backup = create_local_backup(env["store"], packages)
    package = packages / backup.package_name
    with sqlite3.connect(package / "database.sqlite3") as copied:
        guards = list(copied.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
                "AND tbl_name='market_rawbody'"))
        for guard, _ in guards:
            copied.execute(f'DROP TRIGGER "{guard}"')
        copied.execute("UPDATE market_rawbody SET size=size+1 WHERE content_hash=?",
            (row.evidence.body_id,))
        for _, sql in guards:
            copied.execute(sql)
    manifest = rebind_manifest(backup, package)
    manifest["bodies"][row.evidence.body_id]["size"] += 1
    write_rebound_manifest(backup, package, manifest)
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, "wrong-body-size")


def test_restore_rejects_rebound_unreferenced_body_file(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup

    packages = tmp_path / "private-packages"
    packages.mkdir()
    backup = create_local_backup(env["store"], packages)
    package = packages / backup.package_name
    body = b"unreferenced-synthetic-body"
    identity = hashlib.sha256(body).hexdigest()
    relative = f"bodies/{identity[:2]}/{identity}"
    destination = package / relative
    destination.parent.mkdir(parents=True)
    destination.write_bytes(body)
    manifest = rebind_manifest(backup, package)
    manifest["files"][relative] = identity
    write_rebound_manifest(backup, package, manifest)
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, "extra-body-file")


def test_restore_rejects_rebound_physical_schema_drift(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup

    packages = tmp_path / "private-packages"
    packages.mkdir()
    backup = create_local_backup(env["store"], packages)
    package = packages / backup.package_name
    with sqlite3.connect(package / "database.sqlite3") as copied:
        guard = copied.execute("SELECT name FROM sqlite_master WHERE type='trigger' "
            "AND tbl_name='history_monthlysnapshot' AND name LIKE '%update%' LIMIT 1").fetchone()
        assert guard is not None
        copied.execute(f'DROP TRIGGER "{guard[0]}"')
    manifest = rebind_manifest(backup, package)
    write_rebound_manifest(backup, package, manifest)
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(backup, packages, root, "missing-history-guard")


def test_backup_reclaims_abandoned_lease_only_after_storage_lock(env, tmp_path):
    from pam.backup.models import BackupRecord
    from pam.backup.package import acquire_lease, create_local_backup

    old = BackupRecord.objects.create(status="RUNNING")
    acquire_lease(old)
    root = tmp_path / "private-packages"
    root.mkdir()
    assert create_local_backup(env["store"], root).status == "READY"
    old.refresh_from_db()
    assert old.status == "FAILED"


def test_abandoned_lease_identifies_retained_private_staging(env, tmp_path):
    from pam.backup.models import BackupRecord
    from pam.backup.package import acquire_lease, create_local_backup

    old = BackupRecord.objects.create(status="RUNNING")
    acquire_lease(old)
    root = tmp_path / "private-packages"
    root.mkdir()
    partial = root / f".partial-{old.pk.hex}-synthetic"
    partial.mkdir(mode=0o700)
    assert create_local_backup(env["store"], root).status == "READY"
    old.refresh_from_db()
    assert old.status == "FAILED"
    assert old.error_category == "INTERRUPTED_STAGING_RETAINED"
    assert partial.is_dir()


def test_isolated_restore_verifies_data_and_disables_jobs(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup

    row = add(env, body=b"recover-this-evidence")
    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    restore_root = tmp_path / "allowed-restore-root"
    restore_root.mkdir()
    result = restore_local_backup(record, packages, restore_root, "fresh-restore")
    assert result.status == "PASS"
    target = restore_root / "fresh-restore"
    with sqlite3.connect(target / "database.sqlite3") as restored:
        assert restored.execute("SELECT COUNT(*) FROM market_observation WHERE id=?", (row.pk.hex,)).fetchone()[0] == 1
        assert restored.execute("SELECT COUNT(*) FROM django_session").fetchone()[0] == 0
    body_hash = row.evidence.body_id
    assert (target / "bodies" / body_hash[:2] / body_hash).read_bytes() == b"recover-this-evidence"
    assert json.loads((target / "RESTORE_DISABLED.json").read_text())["scheduler"] is False


def test_interrupted_restore_never_exposes_unsanitized_target(env, tmp_path, monkeypatch):
    from pam.backup.models import RestoreTestRecord
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup
    import pam.backup.restore as restore_module

    add(env)
    packages = tmp_path / 'private-packages'
    packages.mkdir()
    record = create_local_backup(env['store'], packages)
    root = tmp_path / 'allowed-restore-root'
    root.mkdir()
    real_copy = shutil.copyfile

    def fail_after_copy(source, destination):
        real_copy(source, destination)
        if Path(source).name == 'database.sqlite3':
            raise OSError('synthetic interruption after database copy')

    monkeypatch.setattr(restore_module.shutil, 'copyfile', fail_after_copy)
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, packages, root, 'interrupted')
    attempt = RestoreTestRecord.objects.get(backup=record)
    assert attempt.status == 'FAILED'
    assert not (root / 'interrupted').exists()
    staging = list(root.glob(f'.restore-staging-interrupted-{attempt.pk.hex}'))
    assert len(staging) == 1
    assert json.loads((staging[0] / 'RESTORE_DISABLED.json').read_text())['scheduler'] is False
    assert not (staging[0] / 'database.sqlite3').exists()


def test_restore_rejects_tampered_file_and_preserves_failed_target(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid
    from pam.backup.models import RestoreTestRecord

    add(env)
    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    (packages / record.package_name / "database.sqlite3").write_bytes(b"tampered")
    restore_root = tmp_path / "allowed-restore-root"
    restore_root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, packages, restore_root, "failed-restore")
    assert RestoreTestRecord.objects.get(backup=record).status == "FAILED"
    assert not (restore_root / "failed-restore" / "RESTORE_DISABLED.json").exists()


def test_age_ciphertext_roundtrip_wrong_key_and_corruption(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.encryption import encrypt_local_package, restore_encrypted_package, EncryptionError

    age = Path(os.environ["PAM_TEST_AGE_BIN"])
    keygen = age.with_name("age-keygen.exe" if os.name == "nt" else "age-keygen")
    identity = tmp_path / "test-identity.txt"
    output = subprocess.run([str(keygen), "-o", str(identity)], capture_output=True, text=True, check=True)
    recipient = next(line.split(": ", 1)[1] for line in (output.stdout + output.stderr).splitlines()
        if line.startswith("Public key: ") or line.startswith("# public key: "))
    packages = tmp_path / "private-packages"
    packages.mkdir()
    add(env)
    record = create_local_backup(env["store"], packages)
    cipher = encrypt_local_package(record, packages, recipient, age_executable=age)
    assert cipher.read_bytes().startswith(b"age-encryption.org/v1\n")
    assert record.encrypted_sha256 == hashlib.sha256(cipher.read_bytes()).hexdigest()
    restore_root = tmp_path / "allowed-restore-root"
    restore_root.mkdir()
    assert restore_encrypted_package(record, packages, restore_root, "from-cipher", identity,
        age_executable=age).status == "PASS"
    wrong = tmp_path / "wrong-identity.txt"
    subprocess.run([str(keygen), "-o", str(wrong)], capture_output=True, check=True)
    with pytest.raises(EncryptionError):
        restore_encrypted_package(record, packages, restore_root, "wrong-key", wrong,
            age_executable=age)
    cipher.write_bytes(cipher.read_bytes()[:-12] + b"damaged-tail")
    with pytest.raises(EncryptionError):
        restore_encrypted_package(record, packages, restore_root, "damaged-cipher", identity,
            age_executable=age)


def test_restored_database_refuses_scheduler_start(env, tmp_path, monkeypatch):
    from django.db import connection
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup
    from pam.jobs.lease import LeaseUnavailable
    from pam.jobs.scheduler import SchedulerRuntime, ProcessLock

    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    restore_local_backup(record, packages, root, "fresh-restore")
    original = connection.settings_dict["NAME"]
    connection.close()
    connection.settings_dict["NAME"] = str(root / "fresh-restore" / "database.sqlite3")
    monkeypatch.setattr(ProcessLock, "for_database", lambda *_: pytest.fail("scheduler acquired a lock"))
    runtime = SchedulerRuntime()
    try:
        with pytest.raises(LeaseUnavailable):
            runtime.prepare()
    finally:
        runtime.close()
        connection.close()
        connection.settings_dict["NAME"] = original


def test_legal_pruned_body_is_restored_as_absent_metadata(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup

    row = add(env)
    identity = row.evidence.body_id
    assert env["service"].prune_body(env["service"].body_candidate(identity, NOW))
    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    package = packages / record.package_name
    manifest = json.loads((package / "manifest.json").read_bytes())
    assert manifest["bodies"][identity]["availability"] == "PRUNED"
    assert not (package / "bodies" / identity[:2] / identity).exists()
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    assert restore_local_backup(record, packages, root, "post-gc").status == "PASS"


@pytest.mark.parametrize("protection", ["required", "pinned", "present"])
def test_missing_present_evidence_fails_backup_without_relabel(env, tmp_path, protection):
    from pam.backup.models import BackupRecord
    from pam.backup.package import create_local_backup

    row = add(env, body_required=protection == "required")
    if protection == "pinned":
        env["r"].pin_inputs("test-owner", "backup-proof", [row.pk], pin_class="SOURCE_VALIDATION",
            reason="Synthetic protection", durable=True, require_body=True)
    identity = row.evidence.body_id
    env["store"].path(identity).unlink()
    packages = tmp_path / "private-packages"
    packages.mkdir()
    with pytest.raises(ValueError):
        create_local_backup(env["store"], packages)
    assert BackupRecord.objects.latest("started_at").status == "FAILED"
    assert env["m"].RawBody.objects.get(pk=identity).availability == "PRESENT"


def test_insufficient_disk_records_failed_attempt_and_keeps_previous_ready(env, tmp_path, monkeypatch):
    import pam.backup.package as packages_module
    from pam.backup.models import BackupRecord

    packages = tmp_path / "private-packages"
    packages.mkdir()
    previous = packages_module.create_local_backup(env["store"], packages)
    monkeypatch.setattr(packages_module.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(packages_module.BackupInvalid, match="capacity"):
        packages_module.create_local_backup(env["store"], packages)
    assert BackupRecord.objects.filter(status="FAILED").count() == 1
    assert (packages / previous.package_name / "manifest.json").is_file()


def test_live_observation_after_online_snapshot_does_not_enter_package(env, tmp_path, monkeypatch):
    import pam.backup.package as packages_module
    from pam.jobs.models import SystemSetting

    add(env, when=date(2020, 1, 2), body=b"same-immutable-body")
    original = packages_module._snapshot_manifest
    def after_snapshot(database, store, staging):
        SystemSetting.objects.create(key="backup-live-change", value={"kind": "synthetic"})
        return original(database, store, staging)
    monkeypatch.setattr(packages_module, "_snapshot_manifest", after_snapshot)
    root = tmp_path / "private-packages"
    root.mkdir()
    record = packages_module.create_local_backup(env["store"], root)
    assert SystemSetting.objects.filter(pk="backup-live-change").exists()
    with sqlite3.connect(root / record.package_name / "database.sqlite3") as snapshot:
        assert snapshot.execute("SELECT COUNT(*) FROM market_observation").fetchone()[0] == 1
        assert snapshot.execute("SELECT COUNT(*) FROM jobs_systemsetting WHERE key='backup-live-change'").fetchone()[0] == 0


@pytest.mark.parametrize("target", ["../outside", "nested/child", ".."]) 
def test_restore_rejects_target_escape_or_nonempty_target(env, tmp_path, target):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid

    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, packages, root, target)
    existing = root / "existing"
    existing.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, packages, root, "existing")
    assert not (tmp_path / "outside").exists()


def test_restore_records_missing_package_file(env, tmp_path):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid
    from pam.backup.models import RestoreTestRecord

    add(env)
    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    (packages / record.package_name / "database.sqlite3").unlink()
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, packages, root, "missing-file")
    assert RestoreTestRecord.objects.get(backup=record).status == "FAILED"


@pytest.mark.parametrize("fault", ["schema", "foreign_key", "sqlite_corrupt"])
def test_restore_rejects_semantically_invalid_database_after_hash_rebinding(env, tmp_path, fault):
    from pam.backup.package import create_local_backup
    from pam.backup.restore import restore_local_backup, RestoreInvalid
    from pam.backup.models import RestoreTestRecord

    packages = tmp_path / "private-packages"
    packages.mkdir()
    record = create_local_backup(env["store"], packages)
    package = packages / record.package_name
    database = package / "database.sqlite3"
    if fault == "foreign_key":
        with sqlite3.connect(database) as copied:
            copied.execute("PRAGMA foreign_keys=OFF")
            copied.execute("UPDATE backup_backuplease SET record_id=?", ("0" * 32,))
    elif fault == "sqlite_corrupt":
        database.write_bytes(b"not-a-sqlite-database")
    manifest = rebind_manifest(record, package)
    if fault == "schema":
        manifest["migrations"] = manifest["migrations"][:-1]
    write_rebound_manifest(record, package, manifest)
    root = tmp_path / "allowed-restore-root"
    root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, packages, root, "invalid-database")
    assert RestoreTestRecord.objects.get(backup=record).status == "FAILED"


def test_pruning_state_cannot_become_ready_and_gc_sees_active_lease(env, tmp_path, monkeypatch):
    import pam.backup.package as backup_module
    from pam.backup.models import BackupRecord

    row = add(env, body=b"held-against-gc")
    identity = row.evidence.body_id
    root = tmp_path / "private-packages"
    root.mkdir()
    original = backup_module._snapshot_manifest

    def during_backup(database, store, staging):
        decision = env["service"].body_candidate(identity, NOW)
        assert not decision.eligible
        assert decision.reason == "BACKUP_LEASE_ACTIVE"
        return original(database, store, staging)

    monkeypatch.setattr(backup_module, "_snapshot_manifest", during_backup)
    assert backup_module.create_local_backup(env["store"], root).status == "READY"
    original_snapshot = backup_module._snapshot

    def interrupted_prune_snapshot(source, destination):
        original_snapshot(source, destination)
        with sqlite3.connect(destination) as copied:
            for (guard,) in copied.execute("SELECT name FROM sqlite_master WHERE type='trigger' "
                    "AND tbl_name='market_rawbody'"):
                copied.execute(f'DROP TRIGGER "{guard}"')
            copied.execute("UPDATE market_rawbody SET availability='PRUNING' WHERE content_hash=?",
                (identity,))

    monkeypatch.setattr(backup_module, "_snapshot", interrupted_prune_snapshot)
    with pytest.raises(backup_module.BackupInvalid, match="pruning"):
        backup_module.create_local_backup(env["store"], root)
    assert BackupRecord.objects.filter(status="READY").count() == 1
    assert BackupRecord.objects.filter(status="FAILED").count() == 1


def test_permission_failure_is_recorded_without_publishing(env, tmp_path, monkeypatch):
    import pam.backup.package as backup_module
    from pam.backup.models import BackupRecord

    root = tmp_path / "private-packages"
    root.mkdir()
    monkeypatch.setattr(backup_module, "_write", lambda *_: (_ for _ in ()).throw(PermissionError("denied")))
    with pytest.raises(PermissionError):
        backup_module.create_local_backup(env["store"], root)
    assert BackupRecord.objects.get().status == "FAILED"
    assert not any(path.name == BackupRecord.objects.get().pk.hex for path in root.iterdir())


def test_restore_rejects_unlisted_link_and_records_bad_target(env, tmp_path):
    from pam.backup.models import RestoreTestRecord
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup

    root = tmp_path / "private-packages"
    root.mkdir()
    record = create_local_backup(env["store"], root)
    restore_root = tmp_path / "allowed-restore-root"
    restore_root.mkdir()
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, root, restore_root, "../escape")
    assert RestoreTestRecord.objects.get().error_category == "RESTORE_BOUNDARY"
    package = root / record.package_name
    (package / "unlisted.bin").write_bytes(b"unexpected")
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, root, restore_root, "extra-file")
    (package / "unlisted.bin").unlink()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    try:
        (root / record.package_name / "unlisted-link").symlink_to(outside)
    except (OSError, NotImplementedError):
        assert RestoreTestRecord.objects.filter(status="FAILED").count() == 2
        return
    with pytest.raises(RestoreInvalid):
        restore_local_backup(record, root, restore_root, "link-failure")
    assert RestoreTestRecord.objects.filter(status="FAILED").count() == 3
    assert not (restore_root / "link-failure").exists()


def test_restore_owner_boundary_does_not_create_cross_owner_record(env, tmp_path):
    from django.contrib.auth import get_user_model
    from pam.backup.models import RestoreTestRecord
    from pam.backup.package import create_local_backup
    from pam.backup.restore import RestoreInvalid, restore_local_backup

    owner = get_user_model().objects.create_user(username="backup-owner", password="synthetic")
    stranger = get_user_model().objects.create_user(username="backup-stranger", password="synthetic")
    root = tmp_path / "private-packages"
    root.mkdir()
    record = create_local_backup(env["store"], root, owner=owner)
    restore_root = tmp_path / "allowed-restore-root"
    restore_root.mkdir()
    with pytest.raises(RestoreInvalid, match="owner"):
        restore_local_backup(record, root, restore_root, "foreign", owner=stranger)
    assert not RestoreTestRecord.objects.exists()
    assert not (restore_root / "foreign").exists()
