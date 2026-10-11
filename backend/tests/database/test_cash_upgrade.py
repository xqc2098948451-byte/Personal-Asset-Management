"""Real WU-006-shaped disk upgrades and all-or-nothing SQLite failure recovery."""

import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from django.conf import settings
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from tests.account_fixtures import candidate as fund_candidate
from tests.bond_fixtures import candidate as bond_candidate, converted
from tests.database.test_account_atomicity import service_commit, service_preview
from tests.database.test_account_invariants import raw_clone


BACKEND = Path(__file__).resolve().parents[2]


def snapshot_database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")
        schema = cursor.fetchall()
        tables = [r[1] for r in schema if r[0] == "table" and not r[1].startswith("sqlite_")]
        rows, columns = {}, {}
        for table in tables:
            cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
            columns[table] = [c[0] for c in cursor.description]
            rows[table] = cursor.fetchall()
        return {"schema": schema, "rows": rows, "columns": columns,
            "triggers": {r[1]: r[3] for r in schema if r[0] == "trigger"},
            "indexes": {r[1]: r[3] for r in schema if r[0] == "index" and r[3] is not None}}


def seed_wu006(monkeypatch):
    from django.contrib.auth import get_user_model
    from django.core.management.sql import emit_post_migrate_signal
    from pam.accounts.confirmation import context
    from pam.accounts.models import BondHoldingRevision
    from pam.core.transactions import read_generation
    from pam.strategy.service import current_activation, preview as strategy_preview, create_version
    from tests.strategy_fixtures import changed_candidate
    executor = MigrationExecutor(connection)
    targets = [n for n in executor.loader.graph.leaf_nodes() if n[0] != "accounts"] + [("accounts", "0005_bond_guards")]
    executor.migrate(targets)
    emit_post_migrate_signal(verbosity=0, interactive=False, db="default", apps=executor.loader.project_state(targets).apps)
    monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
    call_command("bootstrap_owner", verbosity=0)
    owner = get_user_model().objects.get(username="owner")
    binding = strategy_preview(candidate=changed_candidate(), base_version=str(current_activation().strategy_version_id),
        base_generation=read_generation(), actor=owner, session_key="synthetic-upgrade-strategy")
    create_version(**{k: binding[k] for k in ("candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge")},
        actor=owner, session_key="synthetic-upgrade-strategy", idempotency_key="strategy-before-cash")
    for module in ("equity", "gold"):
        service_commit(owner, service_preview(owner, fund_candidate(module, code="SYNTH-" + module.upper())), module)
        current = context(module=module, period="2026-10", actor=owner)
        carry = {"schema_version": 1, "module": module, "period": "2026-10", "as_of": "2026-10-01", "changes": [],
            "carry_forward": [{"holding_id": r["holding_id"], "confirmation_id": r["confirmation_id"], "include_dca": True}
                for r in current["carry_forward_candidates"]], "dca_changes": []}
        service_commit(owner, service_preview(owner, carry, current["base_revisions"]), "carry-" + module)
    service_commit(owner, service_preview(owner, bond_candidate(code="SYNTH-DIRECT")), "bond-direct")
    service_commit(owner, service_preview(owner, bond_candidate(code="SYNTH-UNITS", quantity=converted())), "bond-units")
    assert BondHoldingRevision.objects.filter(quantity_basis="UNITS_CONVERSION", unit_source_confirmation__isnull=False).count() == 1
    with connection.cursor() as cursor:
        cursor.execute("CREATE TRIGGER synthetic_cash_upgrade_custom BEFORE INSERT ON accounts_accountconfirmation WHEN NEW.period='2099-12' BEGIN SELECT RAISE(ABORT,'SYNTHETIC_CUSTOM'); END")
        cursor.execute("CREATE TRIGGER synthetic_cash_upgrade_cross BEFORE INSERT ON accounts_holding WHEN NEW.id='' AND EXISTS(SELECT 1 FROM accounts_accountconfirmation) BEGIN SELECT RAISE(ABORT,'SYNTHETIC_CROSS'); END")
        cursor.execute("CREATE INDEX synthetic_cash_upgrade_confirmation_index ON accounts_accountconfirmation(as_of_date,content_hash)")
        cursor.execute("CREATE INDEX synthetic_cash_upgrade_bond_index ON accounts_bondholdingrevision(unit_source_confirmation_id,face_amount_minor)")
    assert read_generation() > 0
    return owner


def process_environment(database):
    env = dict(os.environ, PAM_DB_PATH=str(database), PAM_ENVIRONMENT="test", PAM_SECRET_KEY=settings.SECRET_KEY)
    env.pop("PAM_AUTH_DB_PATH", None)
    return env


def test_wu006_upgrade_preserves_every_old_column_row_index_and_trigger(tmp_path, django_db_blocker, monkeypatch):
    from pam.accounts.models import AccountConfirmation, BondHoldingRevision
    from pam.core.transactions import read_generation
    original = connection.settings_dict["NAME"]
    database = tmp_path / "wu006-shaped-cash.scratch.sqlite3"
    connections.close_all()
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            owner = seed_wu006(monkeypatch)
            before = snapshot_database()
            generation = read_generation()
            connections.close_all()
            result = subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=BACKEND,
                env=process_environment(database), capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, result.stdout + result.stderr
            assert {"accounts_cashposition", "accounts_cashpositionrevision"} <= set(connection.introspection.table_names())
            after = snapshot_database()
            for table, rows in before["rows"].items():
                assert after["columns"][table] == before["columns"][table], table
                if table in ("django_content_type", "auth_permission", "django_migrations"):
                    assert all(row in after["rows"][table] for row in rows), table
                else:
                    assert after["rows"][table] == rows, table
            assert all(after["triggers"].get(name) == sql for name, sql in before["triggers"].items())
            assert all(after["indexes"].get(name) == sql for name, sql in before["indexes"].items())
            assert read_generation() == generation
            old = AccountConfirmation.objects.filter(module="equity", source_kind="USER_MANUAL").first()
            raw_clone("accounts_accountconfirmation", "id", old.pk, id=uuid4().hex, preview_id=uuid4().hex,
                idempotency_key="legal-cash-module", module="cash", published_generation=generation)
            for changes, error in (({"module": "crypto"}, None),
                                  ({"source_kind": "USER_CARRY_FORWARD_CONFIRMATION", "carry_from_id": None}, "INVALID_ACCOUNT_CONFIRMATION_CARRY")):
                with pytest.raises(IntegrityError, match=error), transaction.atomic():
                    raw_clone("accounts_accountconfirmation", "id", old.pk, id=uuid4().hex, preview_id=uuid4().hex,
                        idempotency_key="invalid-" + uuid4().hex, published_generation=generation, **changes)
            with transaction.atomic(), pytest.raises(IntegrityError, match="SYNTHETIC_CUSTOM"):
                raw_clone("accounts_accountconfirmation", "id", old.pk, id=uuid4().hex, preview_id=uuid4().hex,
                    idempotency_key="custom-trigger", published_generation=generation, period="2099-12")
            from pam.accounts.models import Holding
            with pytest.raises(IntegrityError, match="SYNTHETIC_CROSS"), transaction.atomic():
                raw_clone("accounts_holding", "id", Holding.objects.first().pk, id="")
            converted_row = BondHoldingRevision.objects.get(quantity_basis="UNITS_CONVERSION")
            from tests.database.test_cash_invariants import confirmation
            later_bond = confirmation(owner, module="bond")
            with pytest.raises(IntegrityError, match="BOND_QUANTITY_CONVERSION_MISMATCH"), transaction.atomic():
                raw_clone("accounts_bondholdingrevision", "revision_id", converted_row.pk,
                    revision_id=uuid4().hex, previous_revision_id=converted_row.pk.hex, operation="REVISE",
                    confirmation_id=later_bond.id.hex, created_at=later_bond.confirmed_at.replace(tzinfo=None),
                    unit_source_confirmation_id=later_bond.id.hex,
                    face_amount_minor=125001)
            direct_row = BondHoldingRevision.objects.get(quantity_basis="DIRECT_FACE_AMOUNT")
            with pytest.raises(IntegrityError, match="INVALID_BOND_REVISION"), transaction.atomic():
                raw_clone("accounts_bondholdingrevision", "revision_id", direct_row.pk,
                    revision_id=uuid4().hex, previous_revision_id=direct_row.pk.hex, operation="REVISE",
                    confirmation_id=old.id.hex, created_at=old.confirmed_at.replace(tzinfo=None))
            for table in ("accounts_accountconfirmation", "accounts_holdingrevision", "accounts_bondholdingrevision",
                          "core_coreaudit", "strategy_strategyversion"):
                with transaction.atomic(), pytest.raises(IntegrityError):
                    with connection.cursor() as cursor:
                        cursor.execute(f'DELETE FROM "{table}"')
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA integrity_check")
                assert cursor.fetchall() == [("ok",)]
                cursor.execute("PRAGMA foreign_key_check")
                assert cursor.fetchall() == []
            print(json.dumps({"old_trigger_count": len(before["triggers"]), "old_triggers": sorted(before["triggers"]),
                "old_index_count": len(before["indexes"]), "old_indexes": sorted(before["indexes"]),
                "new_triggers": sorted(after["triggers"].keys() - before["triggers"].keys()),
                "old_tables": sorted(before["rows"]), "generation_preserved": generation,
                "integrity_check": "ok", "foreign_key_check": []}))
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original


@pytest.mark.parametrize("failure", [
    "missing_account_guard", "missing_bond_guard", "missing_core_guard", "missing_strategy_guard",
    "restore_failure", "rebuild_failure",
])
def test_cash_rebuild_failure_rolls_back_schema_data_recorder_and_allows_repaired_retry(tmp_path, django_db_blocker, monkeypatch, failure):
    from django.db.backends.sqlite3.schema import DatabaseSchemaEditor
    original = connection.settings_dict["NAME"]
    connections.close_all()
    connection.settings_dict["NAME"] = str(tmp_path / (failure + ".scratch.sqlite3"))
    with django_db_blocker.unblock():
        try:
            seed_wu006(monkeypatch)
            missing = {"missing_account_guard": "accounts_confirmation_carry_guard",
                "missing_bond_guard": "accounts_bond_conversion_guard", "missing_core_guard": "core_coreaudit_payload_guard",
                "missing_strategy_guard": "strategy_parameter_schema_guard"}.get(failure)
            original_sql = None
            if missing:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=%s", [missing])
                    original_sql = cursor.fetchone()[0]
                    cursor.execute(f'DROP TRIGGER "{missing}"')
            before = snapshot_database()
            with monkeypatch.context() as patch:
                if failure == "restore_failure":
                    execute = DatabaseSchemaEditor.execute
                    def fail_restore(self, sql, params=()):
                        if str(sql).startswith('CREATE TRIGGER "accounts_accountconfirmation_no_update"'):
                            raise RuntimeError("synthetic cash trigger restoration failure")
                        return execute(self, sql, params)
                    patch.setattr(DatabaseSchemaEditor, "execute", fail_restore)
                elif failure == "rebuild_failure":
                    remake = DatabaseSchemaEditor._remake_table
                    def fail_rebuild(self, model, *args, **kwargs):
                        result = remake(self, model, *args, **kwargs)
                        if model._meta.db_table == "accounts_accountconfirmation":
                            raise RuntimeError("synthetic cash table rebuild failure")
                        return result
                    patch.setattr(DatabaseSchemaEditor, "_remake_table", fail_rebuild)
                with pytest.raises(RuntimeError, match="MISSING_PUBLISHED.*GUARDS|synthetic cash"):
                    MigrationExecutor(connection).migrate([("accounts", "0007_cash_guards")])
            assert snapshot_database() == before
            applied = MigrationExecutor(connection).recorder.applied_migrations()
            assert ("accounts", "0006_cash_manual_facts") not in applied
            assert ("accounts", "0007_cash_guards") not in applied
            if original_sql:
                with connection.cursor() as cursor:
                    cursor.execute(original_sql)
            MigrationExecutor(connection).migrate([("accounts", "0007_cash_guards")])
            assert {"accounts_cashposition", "accounts_cashpositionrevision"} <= set(connection.introspection.table_names())
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA integrity_check")
                assert cursor.fetchall() == [("ok",)]
                cursor.execute("PRAGMA foreign_key_check")
                assert cursor.fetchall() == []
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original
