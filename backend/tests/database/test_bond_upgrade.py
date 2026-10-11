"""Published WU-005 database upgrade, trigger preservation and fresh-process replay."""
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import pytest
from django.conf import settings
from django.core.management import call_command
from django.db import connection, connections, IntegrityError
from django.db.migrations.executor import MigrationExecutor
from tests.account_fixtures import candidate as fund_candidate, commit_body
from tests.bond_fixtures import candidate, converted
from tests.database.test_account_atomicity import service_commit, service_preview
from tests.database.test_account_invariants import raw_clone


def test_wu005_upgrade_retains_rows_triggers_and_restart_replay(tmp_path, django_db_blocker, monkeypatch):
    from django.contrib.auth import get_user_model
    from pam.accounts.confirmation import context, serialize_confirmation
    from pam.accounts.models import AccountConfirmation, BondHoldingRevision
    from pam.core.transactions import read_generation
    original = connection.settings_dict["NAME"]
    database = tmp_path / "wu005-shaped.scratch.sqlite3"
    backend = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PAM_DB_PATH=str(database), PAM_ENVIRONMENT="test", PAM_SECRET_KEY=settings.SECRET_KEY)
    env.pop("PAM_AUTH_DB_PATH", None)
    connections.close_all()
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            executor = MigrationExecutor(connection)
            targets = [n for n in executor.loader.graph.leaf_nodes() if n[0] != "accounts"] + [("accounts", "0003_confirmation_carry_guard")]
            executor.migrate(targets)
            from django.core.management.sql import emit_post_migrate_signal
            emit_post_migrate_signal(verbosity=0, interactive=False, db="default", apps=executor.loader.project_state(targets).apps)
            monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
            call_command("bootstrap_owner", verbosity=0)
            owner = get_user_model().objects.get(username="owner")
            from pam.strategy.service import current_activation, preview as strategy_preview, create_version
            from tests.strategy_fixtures import changed_candidate
            strategy_binding = strategy_preview(candidate=changed_candidate(), base_version=str(current_activation().strategy_version_id),
                base_generation=read_generation(), actor=owner, session_key="synthetic-strategy")
            create_version(**{k: strategy_binding[k] for k in ("candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge")},
                actor=owner, session_key="synthetic-strategy", idempotency_key="strategy-before-upgrade")
            fund_records = []
            for module in ("equity", "gold"):
                fund_records.append(serialize_confirmation(service_commit(owner, service_preview(owner, fund_candidate(module, code="SYNTH-"+module.upper())), module).confirmation))
            current = context(module="equity", period="2026-10", actor=owner)
            carry = {"schema_version": 1, "module": "equity", "period": "2026-10", "as_of": "2026-10-01", "changes": [],
                "carry_forward": [{"holding_id": r["holding_id"], "confirmation_id": r["confirmation_id"], "include_dca": True}
                    for r in current["carry_forward_candidates"]], "dca_changes": []}
            service_commit(owner, service_preview(owner, carry, current["base_revisions"]), "carry")
            tables = [t for t in connection.introspection.table_names() if t != "django_migrations"]
            def snapshot():
                with connection.cursor() as cursor:
                    rows = {}
                    for table in tables:
                        cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
                        rows[table] = cursor.fetchall()
                    cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
                    return rows, dict(cursor.fetchall())
            with connection.cursor() as cursor:
                cursor.execute("CREATE TRIGGER synthetic_custom_confirmation_guard BEFORE INSERT ON accounts_accountconfirmation WHEN NEW.period='2099-12' BEGIN SELECT RAISE(ABORT,'SYNTHETIC_CUSTOM'); END")
                cursor.execute("CREATE TRIGGER synthetic_cross_confirmation_guard BEFORE INSERT ON accounts_holding WHEN NEW.id='' AND EXISTS(SELECT 1 FROM accounts_accountconfirmation) BEGIN SELECT RAISE(ABORT,'SYNTHETIC_CROSS'); END")
                cursor.execute("CREATE INDEX synthetic_confirmation_index ON accounts_accountconfirmation(as_of_date,content_hash)")
            before_rows, before_triggers = snapshot()
            generation = read_generation()
            connections.close_all()
            result = subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=backend, env=env, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, result.stderr
            after_rows, after_triggers = snapshot()
            for table, rows in before_rows.items():
                if table in ("django_content_type", "auth_permission"):
                    # Django adds permissions for the three new model types; old rows stay identical.
                    assert rows and all(row in after_rows[table] for row in rows)
                else:
                    assert after_rows[table] == rows, table
            assert read_generation() == generation
            assert all(after_triggers.get(name) == sql for name, sql in before_triggers.items())
            with connection.cursor() as cursor:
                cursor.execute("SELECT sql FROM sqlite_master WHERE name='synthetic_confirmation_index'")
                assert cursor.fetchone()[0] == 'CREATE INDEX synthetic_confirmation_index ON accounts_accountconfirmation(as_of_date,content_hash)'
            old = AccountConfirmation.objects.filter(module="equity", source_kind="USER_MANUAL").first()
            for changes in ({"module": "crypto"}, {"source_kind": "USER_CARRY_FORWARD_CONFIRMATION", "carry_from_id": None}):
                with pytest.raises(IntegrityError):
                    raw_clone("accounts_accountconfirmation", "id", old.pk, id=uuid4().hex, preview_id=uuid4().hex,
                        idempotency_key="invalid-"+uuid4().hex, published_generation=generation, **changes)
            with pytest.raises(IntegrityError, match="SYNTHETIC_CUSTOM"):
                raw_clone("accounts_accountconfirmation", "id", old.pk, id=uuid4().hex, preview_id=uuid4().hex,
                    idempotency_key="custom-trigger", published_generation=generation, period="2099-12")
            for sql in ("UPDATE accounts_accountconfirmation SET content_hash=content_hash", "DELETE FROM accounts_accountconfirmation"):
                with pytest.raises(IntegrityError):
                    with connection.cursor() as cursor:
                        cursor.execute(sql)
            binding = service_preview(owner, candidate(quantity=converted()))
            accepted = service_commit(owner, binding, "restart-bond")
            expected = serialize_confirmation(accepted.confirmation)
            expected_context = context(module="bond", period="2026-10", actor=owner)
            assert BondHoldingRevision.objects.get().face_amount_minor == 125000
            restart_tables = ("accounts_bondinstrument", "accounts_bondholding", "accounts_bondholdingrevision", "core_coreaudit")
            with connection.cursor() as cursor:
                restart_rows = {}
                for table in restart_tables:
                    cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
                    restart_rows[table] = cursor.fetchall()
            restart_rows = json.loads(json.dumps(restart_rows, default=str))
            script = '''
import json, os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import connection
from pam.accounts.confirmation import commit, context, serialize_confirmation
from pam.accounts.models import AccountConfirmation
from pam.core.transactions import read_generation
from pam.core.models import CoreAudit
owner = get_user_model().objects.get(username="owner")
result = commit(**json.loads(sys.stdin.read()), actor=owner, session_key="synthetic-account-session", idempotency_key="restart-bond")
with connection.cursor() as cursor:
    rows = {}
    for table in ("accounts_bondinstrument", "accounts_bondholding", "accounts_bondholdingrevision", "core_coreaudit"):
        cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
        rows[table] = cursor.fetchall()
    cursor.execute("PRAGMA integrity_check")
    integrity = cursor.fetchall()
    cursor.execute("PRAGMA foreign_key_check")
    fk = cursor.fetchall()
print(json.dumps({"fact": serialize_confirmation(result.confirmation), "context": context(module="bond", period="2026-10", actor=owner),
    "replayed": result.replayed, "generation": read_generation(), "confirmations": AccountConfirmation.objects.count(),
    "audits": CoreAudit.objects.count(), "rows": rows, "integrity": integrity, "fk": fk}, default=str))
'''
            from pam.core.models import CoreAudit
            expected_counts = (AccountConfirmation.objects.count(), CoreAudit.objects.count())
            connections.close_all()
            result = subprocess.run([sys.executable, "-c", script], cwd=backend, env=env, input=json.dumps(commit_body(binding)), capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, result.stderr
            actual = json.loads(result.stdout)
            assert actual == {"fact": expected, "context": expected_context, "replayed": True, "generation": generation+1,
                "confirmations": expected_counts[0], "audits": expected_counts[1], "rows": restart_rows, "integrity": [["ok"]], "fk": []}
            print(json.dumps({"triggers_before": sorted(before_triggers), "triggers_after": sorted(after_triggers),
                "preserved_tables": tables, "generation_unchanged_at_upgrade": generation, "integrity": actual["integrity"], "fk": actual["fk"]}))
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original


@pytest.mark.parametrize("failure", ["missing_guard", "restore_failure"])
def test_module_rebuild_failure_preserves_schema_rows_and_migration_state(tmp_path, django_db_blocker, monkeypatch, failure):
    from django.contrib.auth import get_user_model
    from django.db.backends.sqlite3.schema import DatabaseSchemaEditor
    original_name = connection.settings_dict["NAME"]
    connections.close_all()
    connection.settings_dict["NAME"] = str(tmp_path / (failure+".scratch.sqlite3"))
    with django_db_blocker.unblock():
        try:
            executor = MigrationExecutor(connection)
            targets = [n for n in executor.loader.graph.leaf_nodes() if n[0] != "accounts"] + [("accounts", "0003_confirmation_carry_guard")]
            executor.migrate(targets)
            monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
            call_command("bootstrap_owner", verbosity=0)
            owner = get_user_model().objects.get(username="owner")
            service_commit(owner, service_preview(owner, fund_candidate()), "existing")
            if failure == "missing_guard":
                with connection.cursor() as cursor:
                    cursor.execute("DROP TRIGGER accounts_confirmation_carry_guard")
            def snapshot():
                with connection.cursor() as cursor:
                    cursor.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")
                    schema = cursor.fetchall()
                    tables = [r[1] for r in schema if r[0] == "table" and not r[1].startswith("sqlite_")]
                    rows = {}
                    for table in tables:
                        cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
                        rows[table] = cursor.fetchall()
                    return schema, rows
            before = snapshot()
            with monkeypatch.context() as patch:
                if failure == "restore_failure":
                    execute = DatabaseSchemaEditor.execute
                    def fail(self, sql, params=()):
                        if str(sql).startswith('CREATE TRIGGER "accounts_accountconfirmation_no_update"'):
                            raise RuntimeError("synthetic restoration failure")
                        return execute(self, sql, params)
                    patch.setattr(DatabaseSchemaEditor, "execute", fail)
                with pytest.raises(RuntimeError, match="MISSING_PUBLISHED_ACCOUNT_GUARDS|synthetic restoration failure"):
                    MigrationExecutor(connection).migrate([("accounts", "0004_bond_manual_facts")])
            assert snapshot() == before
            assert ("accounts", "0004_bond_manual_facts") not in MigrationExecutor(connection).recorder.applied_migrations()
            if failure == "restore_failure":
                MigrationExecutor(connection).migrate([("accounts", "0005_bond_guards")])
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original_name
