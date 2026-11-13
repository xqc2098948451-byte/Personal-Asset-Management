"""Real disk SQLite, synthetic tables only, independent from pytest-django's auth DB."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Barrier
import time
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection, connections, IntegrityError, models
from django.db.models.deletion import ProtectedError


@lru_cache(maxsize=1)
def synthetic_models():
    from pam.core.models import AcceptedRevision

    class SyntheticEntity(models.Model):
        id = models.UUIDField(primary_key=True, default=uuid4)
        amount = models.BigIntegerField(default=0)

        class Meta:
            app_label = "core_fixture"
            db_table = "test_synthetic_entity"

    class SyntheticRevision(AcceptedRevision):
        reference_type = "synthetic_revision"
        entity = models.ForeignKey(SyntheticEntity, on_delete=models.PROTECT)
        amount = models.BigIntegerField()
        unique_key = models.UUIDField(unique=True, null=True, blank=True)

        class Meta:
            app_label = "core_fixture"
            db_table = "test_synthetic_revision"
    return SyntheticEntity, SyntheticRevision


@pytest.fixture
def disk_database(tmp_path, django_db_blocker):
    from django.contrib.auth import get_user_model
    from pam.core.immutability import immutable_sql
    SyntheticEntity, SyntheticRevision = synthetic_models()
    original_name = connection.settings_dict["NAME"]
    connection.close()
    database = tmp_path / "core.scratch.sqlite3"
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            call_command("migrate", verbosity=0, interactive=False)
            with connection.schema_editor() as editor:
                editor.create_model(SyntheticEntity)
                editor.create_model(SyntheticRevision)
                for sql in immutable_sql("test_synthetic_revision", "revision_id"):
                    editor.execute(sql)
            actor = get_user_model().objects.create(username="owner", password="!")
            yield database, SyntheticEntity, SyntheticRevision, actor
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original_name


def mutation_fixture(disk_database):
    _, Entity, Revision, actor = disk_database
    entity = Entity.objects.create(amount=0)

    def write(*, fail_at=None, bump=True):
        from pam.core.audit import record_audit
        from pam.core.references import EntityRef
        from pam.core.transactions import bump_generation, read_generation
        Entity.objects.filter(pk=entity.pk).update(amount=12345)
        if fail_at == "entity":
            raise RuntimeError("synthetic failure")
        revision = Revision.objects.create(logical_entity_type="synthetic_entity", logical_entity_id=entity.pk,
                                          entity=entity, amount=12345, as_of_date=date(2026, 9, 30))
        if fail_at == "revision":
            raise RuntimeError("synthetic failure")
        audit = record_audit(EntityRef("synthetic_entity", entity.pk), actor, None, revision, "CREATE")
        if fail_at == "audit":
            raise RuntimeError("synthetic failure")
        generation = bump_generation() if bump else read_generation()
        if fail_at == "generation":
            raise RuntimeError("synthetic failure")
        return revision, audit, generation
    return entity, write


def test_disk_migrations_and_connection_baseline(disk_database):
    database, _, _, _ = disk_database
    assert database.is_file() and str(database) != ":memory:"
    for _ in range(2):
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA journal_mode")
            assert cursor.fetchone()[0] == "delete"
            cursor.execute("PRAGMA foreign_keys")
            assert cursor.fetchone()[0] == 1
            cursor.execute("PRAGMA busy_timeout")
            assert cursor.fetchone()[0] == 5000
            cursor.execute("PRAGMA recursive_triggers")
            assert cursor.fetchone()[0] == 1
            cursor.execute("PRAGMA foreign_key_check")
            assert cursor.fetchall() == []
        connection.close()
    tables = set(connection.introspection.table_names())
    assert {"core_systemstate", "core_coreaudit", "auth_user", "django_session", "authentication_loginattempt"} <= tables
    assert {t for t in tables if t.startswith("core_")} == {
        "core_systemstate", "core_coreaudit", "core_apimutationreceipt",
        "core_displayepoch", "core_displaysnapshot",
    }
    call_command("makemigrations", check=True, dry_run=True, verbosity=0)


def test_generation_initial_bump_and_expected_conflict(disk_database):
    from pam.core.errors import StaleGeneration
    from pam.core.transactions import read_generation, bump_generation, publish
    assert read_generation() == 0
    assert bump_generation() == 1
    called = []
    assert publish(1, lambda: called.append("published")) is None
    assert called == ["published"] and read_generation() == 2
    with pytest.raises(StaleGeneration, match="STALE_GENERATION"):
        publish(1, lambda: called.append("stale"))
    assert called == ["published"] and read_generation() == 2


def test_generation_overflow_and_database_integer_guard(disk_database):
    from pam.core.errors import GenerationOverflow
    from pam.core.models import SystemState
    from pam.core.transactions import bump_generation, read_generation
    SystemState.objects.update(data_generation=2**63-1)
    with pytest.raises(GenerationOverflow):
        bump_generation()
    assert read_generation() == 2**63-1
    for expression in ["-1", "9223372036854775808", "1.25"]:
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute(f"UPDATE core_systemstate SET data_generation = {expression}")
    assert read_generation() == 2**63-1


def test_concurrent_cas_has_exactly_one_publication(disk_database):
    from pam.core.errors import StaleGeneration
    from pam.core.models import CoreAudit
    from pam.core.transactions import publish, read_generation
    _, write = mutation_fixture(disk_database)
    barrier = Barrier(2)

    def worker():
        try:
            generation = read_generation()
            barrier.wait(timeout=10)
            publish(generation, lambda: write(bump=False))
            return "published"
        except StaleGeneration:
            return "STALE_GENERATION"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: worker(), range(2)))
    assert sorted(outcomes) == ["STALE_GENERATION", "published"]
    assert read_generation() == 1
    assert CoreAudit.objects.count() == 1
    assert disk_database[2].objects.count() == 1


def test_concurrent_unconditional_bumps_do_not_lose_updates(disk_database):
    from pam.core.transactions import bump_generation, read_generation
    barrier = Barrier(4)

    def worker():
        try:
            barrier.wait(timeout=10)
            return bump_generation()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: worker(), range(4)))
    assert sorted(results) == [1, 2, 3, 4]
    assert read_generation() == 4


def test_atomic_mutation_revision_audit_generation_commit(disk_database):
    from pam.core.audit import AuditChange
    from pam.core.transactions import run_short_write, read_generation
    entity, write = mutation_fixture(disk_database)
    revision, audit, generation = run_short_write(write)
    entity.refresh_from_db()
    assert entity.amount == 12345 and revision.amount == 12345
    assert generation == read_generation() == 1
    payload = AuditChange.from_json(audit.payload)
    assert payload.new_revision.id == revision.pk
    assert payload.entity.id == entity.pk and payload.old_revision is None
    assert audit.content_hash == payload.content_hash


@pytest.mark.parametrize("fail_at", ["entity", "revision", "audit", "generation"])
def test_failure_at_each_write_stage_rolls_back_everything(disk_database, fail_at):
    from pam.core.models import CoreAudit
    from pam.core.transactions import run_short_write, read_generation
    entity, write = mutation_fixture(disk_database)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        run_short_write(lambda: write(fail_at=fail_at))
    entity.refresh_from_db()
    assert entity.amount == 0
    assert disk_database[2].objects.count() == CoreAudit.objects.count() == read_generation() == 0
    assert not connection.in_atomic_block
    assert run_short_write(write)[2] == 1


def test_revision_previous_ref_business_date_and_service_immutability(disk_database):
    from pam.core.audit import record_audit, AuditChange
    from pam.core.errors import ImmutableRecord
    from pam.core.references import EntityRef
    from pam.core.transactions import run_short_write
    entity, write = mutation_fixture(disk_database)
    revision, _, _ = run_short_write(write)
    Revision = disk_database[2]

    def revise():
        new = Revision.objects.create(entity=entity, logical_entity_type="synthetic_entity", logical_entity_id=entity.pk,
                                      previous_revision=revision, amount=12346, as_of_date=date(2026, 9, 30))
        return new, record_audit(EntityRef("synthetic_entity", entity.pk), disk_database[3], revision, new, "REVISE")
    new, audit = run_short_write(revise)
    assert isinstance(new.pk, UUID) and new.previous_revision_id == revision.pk
    assert new.business_date.as_of_date == date(2026, 9, 30)
    assert new.created_at.date() != new.as_of_date
    change = AuditChange.from_json(audit.payload)
    assert change.old_revision.id == revision.pk and change.new_revision.id == new.pk
    revision.amount = 0
    for action in [revision.save, revision.delete,
                   lambda: Revision.objects.filter(pk=revision.pk).update(amount=0),
                   lambda: Revision.objects.filter(pk=revision.pk).delete(),
                   lambda: Revision.objects.bulk_update([revision], ["amount"])]:
        with pytest.raises(ImmutableRecord):
            action()


def test_revision_orphan_and_protected_parent(disk_database):
    _, Entity, Revision, _ = disk_database
    entity, write = mutation_fixture(disk_database)
    from pam.core.transactions import run_short_write
    revision, _, _ = run_short_write(write)
    with pytest.raises((ValidationError, IntegrityError)):
        Revision.objects.create(entity=entity, logical_entity_type="synthetic_entity", logical_entity_id=entity.pk,
                                previous_revision_id=uuid4(), amount=2)
    with pytest.raises((ProtectedError, IntegrityError)):
        entity.delete()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM test_synthetic_entity WHERE id = %s", [entity.pk.hex])
    assert Entity.objects.count() == Revision.objects.count() == 1
    with pytest.raises(ValidationError):
        Revision.objects.create(entity=entity, logical_entity_type="synthetic_entity", logical_entity_id=uuid4(), amount=2)


@pytest.mark.parametrize("table,pk_column", [("test_synthetic_revision", "revision_id"), ("core_coreaudit", "id")])
def test_database_history_blocks_update_delete_and_replace(disk_database, table, pk_column):
    from pam.core.transactions import run_short_write
    _, write = mutation_fixture(disk_database)
    revision, audit, _ = run_short_write(write)
    identity = revision.pk if table == "test_synthetic_revision" else audit.pk
    for sql in [f"UPDATE {table} SET {pk_column} = {pk_column} WHERE {pk_column} = %s",
                f"DELETE FROM {table} WHERE {pk_column} = %s",
                f"INSERT OR REPLACE INTO {table} SELECT * FROM {table} WHERE {pk_column} = %s"]:
        with pytest.raises(IntegrityError, match="IMMUTABLE_RECORD"):
            with connection.cursor() as cursor:
                cursor.execute(sql, [identity.hex])
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT count(*) FROM {table} WHERE {pk_column} = %s", [identity.hex])
        assert cursor.fetchone()[0] == 1


@pytest.mark.parametrize("recursive", [0, 1])
def test_immutable_replace_cannot_delete_via_non_primary_unique_key(disk_database, recursive):
    entity, _ = mutation_fixture(disk_database)
    revision = disk_database[2].objects.create(entity=entity, logical_entity_type="synthetic_entity",
                                              logical_entity_id=entity.pk, amount=1, unique_key=uuid4())
    with connection.cursor() as cursor:
        cursor.execute(f"PRAGMA recursive_triggers = {recursive}")
        try:
            with pytest.raises(IntegrityError):
                cursor.execute("INSERT OR REPLACE INTO test_synthetic_revision "
                               "(revision_id,logical_entity_type,logical_entity_id,created_at,entity_id,amount,unique_key) "
                               "SELECT %s,logical_entity_type,logical_entity_id,created_at,entity_id,amount,unique_key "
                               "FROM test_synthetic_revision WHERE revision_id = %s", [uuid4().hex, revision.pk.hex])
        finally:
            cursor.execute("PRAGMA recursive_triggers = ON")
    assert disk_database[2].objects.get().pk == revision.pk


def test_audit_actor_fk_and_orphan_protection(disk_database):
    from django.contrib.auth import get_user_model
    from pam.core.audit import record_audit
    from pam.core.models import CoreAudit
    from pam.core.references import EntityRef
    from pam.core.transactions import run_short_write
    entity, write = mutation_fixture(disk_database)
    revision, audit, _ = run_short_write(write)
    with pytest.raises(ProtectedError):
        disk_database[3].delete()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM auth_user WHERE id = %s", [disk_database[3].pk])
    with pytest.raises((ValidationError, IntegrityError)):
        CoreAudit.objects.create(actor_id=999999, payload=audit.payload, content_hash=audit.content_hash,
                                 created_at=audit.created_at)
    unsaved = disk_database[2](entity=entity, logical_entity_type="synthetic_entity", logical_entity_id=entity.pk, amount=3)
    with pytest.raises(Exception, match="INVALID_REFERENCE"):
        run_short_write(lambda: record_audit(EntityRef("synthetic_entity", entity.pk), disk_database[3], None, unsaved, "CREATE"))
    assert get_user_model().objects.count() == CoreAudit.objects.count() == 1


def test_audit_validates_persisted_chain_instead_of_mutable_instance(disk_database):
    from pam.core.audit import record_audit
    from pam.core.errors import InvalidReference
    from pam.core.references import EntityRef
    from pam.core.transactions import run_short_write
    entity, write = mutation_fixture(disk_database)
    old, _, _ = run_short_write(write)
    new = disk_database[2].objects.create(entity=entity, logical_entity_type="synthetic_entity",
                                         logical_entity_id=entity.pk, amount=2)
    new.previous_revision_id = old.pk  # A Python object must not forge its stored chain.
    with pytest.raises(InvalidReference):
        run_short_write(lambda: record_audit(EntityRef("synthetic_entity", entity.pk), disk_database[3], old, new, "REVISE"))


def test_audit_payload_and_timestamp_reject_invalid_inputs(disk_database, caplog):
    from pam.core.models import CoreAudit
    from pam.core.transactions import run_short_write
    _, write = mutation_fixture(disk_database)
    _, audit, _ = run_short_write(write)
    for payload in [audit.payload[:-1] + ',"password":"private"}', "x" * 4097,
                    audit.payload.replace('"schema_version":1', '"schema_version":2')]:
        with pytest.raises(ValidationError):
            CoreAudit.objects.create(actor=disk_database[3], payload=payload, content_hash=audit.content_hash)
    with pytest.raises((ValidationError, ValueError)):
        CoreAudit.objects.create(actor=disk_database[3], payload=audit.payload, content_hash=audit.content_hash,
                                 created_at=datetime(2026, 10, 1))
    assert "12345" not in caplog.text and "private" not in caplog.text


@pytest.mark.parametrize("value", [datetime(2026, 10, 1, tzinfo=timezone.utc), "2026-10-01"])
def test_revision_business_date_rejects_timestamp_coercion(disk_database, value):
    entity, _ = mutation_fixture(disk_database)
    with pytest.raises((ValidationError, ValueError, TypeError)):
        disk_database[2].objects.create(entity=entity, logical_entity_type="synthetic_entity", logical_entity_id=entity.pk,
                                       amount=1, as_of_date=value)


def test_compare_generation_only_valid_inside_saving_transaction(disk_database):
    from pam.core.transactions import compare_generation, run_short_write
    from pam.core.errors import StaleGeneration
    with pytest.raises(ValueError):
        compare_generation(0)
    assert run_short_write(lambda: compare_generation(0)) is None
    with pytest.raises(StaleGeneration):
        run_short_write(lambda: compare_generation(1))


def test_confirmation_uses_existing_auth_owner_without_uuid_mapping(disk_database):
    from pam.core.references import AuthUserRef
    from pam.core.revision import ConfirmationReference
    from pam.core.values import BusinessDate
    actor = disk_database[3]
    assert actor.username == "owner" and type(actor.pk) is int
    confirmation = ConfirmationReference(uuid4(), "synthetic", "module", BusinessDate(date(2026, 9, 30)),
                                         datetime(2026, 10, 1, tzinfo=timezone.utc), "USER_MANUAL", "a" * 64,
                                         AuthUserRef(actor.pk))
    assert confirmation.to_dict()["actor"] == {"entity_type": "auth_user", "id": actor.pk, "version": None}


def test_revision_raw_orphan_and_cross_entity_previous_are_rejected(disk_database):
    from pam.core.transactions import run_short_write
    entity, write = mutation_fixture(disk_database)
    revision, audit, _ = run_short_write(write)
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO test_synthetic_revision "
                           "(revision_id,logical_entity_type,logical_entity_id,previous_revision_id,created_at,entity_id,amount) "
                           "VALUES (%s,'synthetic_entity',%s,%s,%s,%s,1)",
                           [uuid4().hex, entity.pk.hex, uuid4().hex, revision.created_at.replace(tzinfo=None), entity.pk.hex])
    other = disk_database[1].objects.create()
    with pytest.raises(ValidationError):
        disk_database[2].objects.create(entity=other, logical_entity_type="synthetic_entity", logical_entity_id=other.pk,
                                       previous_revision=revision, amount=1)


def test_publish_callback_failure_rolls_back_generation(disk_database):
    from pam.core.transactions import publish, read_generation
    from pam.core.models import CoreAudit
    entity, write = mutation_fixture(disk_database)
    with pytest.raises(RuntimeError):
        publish(0, lambda: write(fail_at="audit", bump=False))
    entity.refresh_from_db()
    assert entity.amount == 0 and read_generation() == 0 and CoreAudit.objects.count() == 0


def test_begin_immediate_and_nested_boundary_rejection(disk_database):
    from django.db import transaction
    from pam.core.transactions import run_short_write
    trace = []
    connection.connection.set_trace_callback(trace.append)
    try:
        run_short_write(lambda: None)
    finally:
        connection.connection.set_trace_callback(None)
    assert "BEGIN IMMEDIATE" in trace
    with transaction.atomic():
        with pytest.raises(ValueError):
            run_short_write(lambda: None, idempotent=True, max_attempts=2)


def test_real_lock_timeout_rolls_back_then_recovers(disk_database):
    from pam.core.errors import PersistenceBusy
    from pam.core.models import CoreAudit
    from pam.core.transactions import run_short_write, read_generation
    entity, write = mutation_fixture(disk_database)
    lock = sqlite3.connect(disk_database[0], timeout=0.1)
    lock.execute("BEGIN IMMEDIATE")
    start = time.monotonic()
    try:
        with pytest.raises(PersistenceBusy, match="PERSISTENCE_BUSY"):
            run_short_write(write)
        elapsed = time.monotonic() - start
        assert 4.5 <= elapsed < 8
        assert not connection.in_atomic_block
        entity.refresh_from_db()
        assert entity.amount == 0 and CoreAudit.objects.count() == read_generation() == 0
    finally:
        lock.rollback()
        lock.close()
    assert run_short_write(write)[2] == 1


def test_retries_require_safe_boundary_and_remain_bounded(disk_database):
    from pam.core.errors import PersistenceBusy
    from pam.core.transactions import run_short_write, read_generation
    _, write = mutation_fixture(disk_database)
    with pytest.raises(ValueError):
        run_short_write(write, max_attempts=2)
    with pytest.raises(ValueError):
        run_short_write(write, idempotent=True, max_attempts=4)
    lock = sqlite3.connect(disk_database[0], timeout=0.1)
    lock.execute("BEGIN IMMEDIATE")
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA busy_timeout = 100")
    start = time.monotonic()
    try:
        with pytest.raises(PersistenceBusy):
            run_short_write(write, idempotent=True, max_attempts=3, retry_delay=0.01)
        assert 0.25 <= time.monotonic() - start < 1.5
        assert read_generation() == 0 and not connection.in_atomic_block
    finally:
        lock.rollback()
        lock.close()
    assert run_short_write(write)[2] == 1


def test_non_lock_errors_are_never_retried(disk_database):
    from pam.core.transactions import run_short_write
    calls = []

    def invalid_sql():
        calls.append(1)
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO nonexistent_core_table VALUES (1)")
    with pytest.raises(Exception):
        run_short_write(invalid_sql, idempotent=True, max_attempts=3)
    assert calls == [1]


def test_safe_retry_rolls_back_failed_commit_before_replaying(disk_database):
    from pam.core.models import CoreAudit
    from pam.core.transactions import run_short_write, read_generation
    _, write = mutation_fixture(disk_database)
    reader = sqlite3.connect(disk_database[0])
    reader.execute("BEGIN")
    reader.execute("SELECT data_generation FROM core_systemstate").fetchone()
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA busy_timeout = 100")
    calls = []

    def safe_mutation():
        calls.append(1)
        result = write()
        if len(calls) == 2:
            reader.rollback()  # Test-held shared lock releases only on the second attempt.
        return result
    try:
        revision, audit, generation = run_short_write(safe_mutation, idempotent=True, max_attempts=2)
    finally:
        reader.rollback()
        reader.close()
    assert len(calls) == 2
    assert generation == read_generation() == 1
    assert CoreAudit.objects.count() == disk_database[2].objects.count() == 1


def test_database_audit_payload_guard_rejects_unstructured_and_oversize(disk_database):
    from pam.core.transactions import run_short_write
    _, write = mutation_fixture(disk_database)
    _, audit, _ = run_short_write(write)
    for payload in ["x" * 4097, '{"password":"private"}',
                    audit.payload[:-1] + ',"token":"private"}',
                    audit.payload.replace('"schema_version":1', '"schema_version":2')]:
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute("INSERT INTO core_coreaudit (id, actor_id, created_at, schema_version, payload, content_hash) "
                               "VALUES (%s,%s,%s,1,%s,%s)",
                               [uuid4().hex, disk_database[3].pk, audit.created_at.replace(tzinfo=None), payload, audit.content_hash])


@pytest.mark.parametrize("change", ["nested_secret", "null_operation", "no_revision", "duplicate_key"])
def test_database_audit_guard_rejects_invalid_reference_schema(disk_database, change):
    from pam.core.transactions import run_short_write
    _, write = mutation_fixture(disk_database)
    _, audit, _ = run_short_write(write)
    payload = json.loads(audit.payload)
    if change == "nested_secret":
        payload["entity"] = {"password": "private"}
    elif change == "null_operation":
        payload["operation"] = None
    elif change == "no_revision":
        payload["new_revision"] = None
    else:
        del payload["confirmation"]
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    if change == "duplicate_key":
        text = text[:-1] + ',"challenge":null}'
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO core_coreaudit (id, actor_id, created_at, schema_version, payload, content_hash) "
                           "VALUES (%s,%s,%s,1,%s,%s)",
                           [uuid4().hex, disk_database[3].pk, audit.created_at.replace(tzinfo=None), text, audit.content_hash])


def test_retry_boundary_rejects_commit_hooks_before_any_commit(disk_database):
    from django.db import transaction
    from pam.core.transactions import run_short_write, bump_generation, read_generation
    calls = []
    hooks = []

    def mutation():
        calls.append(1)
        bump_generation()
        transaction.on_commit(lambda: hooks.append("executed"))
    with pytest.raises(ValueError, match="commit hook"):
        run_short_write(mutation, idempotent=True, max_attempts=2)
    assert calls == [1] and hooks == [] and read_generation() == 0


def test_process_close_reopen_keeps_audit_generation_and_auth_tables(disk_database):
    from pam.core.transactions import run_short_write
    _, write = mutation_fixture(disk_database)
    revision, audit, _ = run_short_write(write)
    connection.close()
    code = """
import json, django
django.setup()
from django.db import connection
from pam.core.models import CoreAudit
from pam.core.transactions import read_generation
with connection.cursor() as cursor:
    cursor.execute('PRAGMA foreign_keys')
    foreign_keys = cursor.fetchone()[0]
print(json.dumps({'generation': read_generation(), 'audit_id': str(CoreAudit.objects.get().pk),
                  'foreign_keys': foreign_keys, 'tables': connection.introspection.table_names()}))
connection.close()
"""
    import os
    environment = {**os.environ, "DJANGO_SETTINGS_MODULE": "pam.config.settings", "PAM_DB_PATH": str(disk_database[0])}
    environment.pop("PAM_AUTH_DB_PATH", None)
    writer_code = "import django; django.setup(); from pam.core.transactions import bump_generation; assert bump_generation() == 2"
    writer = subprocess.run([sys.executable, "-c", writer_code], cwd=Path(__file__).resolve().parents[2],
                            env=environment, capture_output=True, text=True, timeout=15)
    assert writer.returncode == 0, writer.stderr  # Writer exits before a new reader process starts.
    result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                            env=environment, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    state = json.loads(result.stdout)
    assert state["generation"] == 2 and state["audit_id"] == str(audit.pk)
    assert state["foreign_keys"] == 1
    assert {"auth_user", "django_session", "authentication_loginattempt"} <= set(state["tables"])


@pytest.mark.parametrize("mode", ["canonical", "legacy", "conflict"])
def test_database_path_canonical_and_compatibility(mode, tmp_path):
    import os
    path = tmp_path / "configured.scratch.sqlite3"
    environment = {**os.environ, "DJANGO_SETTINGS_MODULE": "pam.config.settings"}
    environment.pop("PAM_DB_PATH", None)
    environment.pop("PAM_AUTH_DB_PATH", None)
    environment["PAM_AUTH_DB_PATH" if mode == "legacy" else "PAM_DB_PATH"] = str(path)
    if mode == "conflict":
        environment["PAM_AUTH_DB_PATH"] = str(tmp_path / "other.scratch.sqlite3")
    code = "from pam.config.settings import DATABASES; import json; print(json.dumps(DATABASES))"
    result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                            env=environment, capture_output=True, text=True, timeout=15)
    if mode == "conflict":
        assert result.returncode != 0 and "conflict" in result.stderr.lower()
    else:
        assert result.returncode == 0, result.stderr
        databases = json.loads(result.stdout)
        assert set(databases) == {"default"} and databases["default"]["NAME"] == str(path)
        assert not path.exists()


def test_upgrade_existing_wu002_file_keeps_auth_sessions_and_rate_limits(tmp_path):
    import os
    database = tmp_path / "wu002-upgrade.scratch.sqlite3"
    environment = {**os.environ, "DJANGO_SETTINGS_MODULE": "pam.config.settings", "PAM_DB_PATH": str(database)}
    environment.pop("PAM_AUTH_DB_PATH", None)
    legacy_code = """
import django
from django.conf import settings
settings.INSTALLED_APPS = [app for app in settings.INSTALLED_APPS
                          if app not in {'pam.core.apps.CoreConfig', 'pam.strategy.apps.StrategyConfig',
                                         'pam.accounts.apps.AccountsConfig', 'pam.market.apps.MarketConfig',
                                         'pam.jobs.apps.JobsConfig', 'pam.calculation.apps.CalculationConfig',
                                         'pam.history.apps.HistoryConfig'}]
django.setup()
from django.core.management import call_command
call_command('migrate', interactive=False, verbosity=0)
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from pam.authentication.models import LoginAttempt
from datetime import datetime, timedelta, timezone
now = datetime.now(timezone.utc)
get_user_model().objects.create(username='owner', password='!')
Session.objects.create(session_key='synthetic-upgrade-only', session_data='e30=', expire_date=now+timedelta(days=1))
LoginAttempt.objects.create(dimension='account',identifier='synthetic-bucket',failures=3,last_attempt_at=now)
"""
    upgrade_code = """
import django
django.setup()
from django.core.management import call_command
call_command('migrate', interactive=False, verbosity=0)
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from pam.authentication.models import LoginAttempt
from pam.core.transactions import read_generation
assert get_user_model().objects.get().username == 'owner'
assert Session.objects.get().session_key == 'synthetic-upgrade-only'
assert LoginAttempt.objects.get().failures == 3
assert read_generation() == 0
"""
    for code in [legacy_code, upgrade_code]:
        result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                                env=environment, capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
    assert database.is_file()
