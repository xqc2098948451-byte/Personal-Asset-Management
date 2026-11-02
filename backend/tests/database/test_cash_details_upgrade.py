"""Upgrade an existing cash revision without changing its facts or protections."""

from datetime import date, datetime, timezone
from uuid import uuid4
import subprocess
import sys

from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor

from tests.database.test_cash_upgrade import BACKEND, process_environment


def test_cash_detail_migration_backfills_existing_history_and_restores_guards(tmp_path, django_db_blocker):
    original_database = connection.settings_dict["NAME"]
    database = tmp_path / "cash-details-upgrade.sqlite3"
    connections.close_all()
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            executor = MigrationExecutor(connection)
            targets = [node for node in executor.loader.graph.leaf_nodes() if node[0] != "accounts"]
            targets.append(("accounts", "0008_independent_dca_plan"))
            executor.migrate(targets)
            old_apps = executor.loader.project_state(targets).apps
            User = old_apps.get_model("auth", "User")
            Confirmation = old_apps.get_model("accounts", "AccountConfirmation")
            Position = old_apps.get_model("accounts", "CashPosition")
            Revision = old_apps.get_model("accounts", "CashPositionRevision")
            from pam.core.transactions import bump_generation
            owner = User.objects.create(username="cash-upgrade-owner")
            generation = bump_generation()
            confirmed_at = datetime(2026, 10, 31, tzinfo=timezone.utc)
            confirmation = Confirmation.objects.create(owner=owner, module="cash", period="2026-10",
                as_of_date=date(2026, 10, 31), confirmed_at=confirmed_at, source_kind="USER_MANUAL",
                content_hash="a" * 64, request_hash="b" * 64, preview_id=uuid4(),
                idempotency_key="cash-details-upgrade", published_generation=generation,
                purpose="MANUAL_CONFIRMATION_V1")
            position = Position.objects.create(owner=owner, cash_kind="PENDING_ALLOCATION")
            revision = Revision.objects.create(position=position, confirmation=confirmation,
                logical_entity_type="cash_position", logical_entity_id=position.pk,
                created_at=confirmed_at, as_of_date=date(2026, 10, 31), source_timezone="Asia/Shanghai",
                amount_minor=12345, currency="CNY", intended_asset_class="bond", operation="CREATE")
            with connection.cursor() as cursor:
                cursor.execute("CREATE INDEX cash_upgrade_custom_index ON accounts_cashposition(created_at)")
                cursor.execute("CREATE TRIGGER cash_upgrade_custom_guard BEFORE INSERT ON accounts_cashposition WHEN NEW.cash_kind='INVALID' BEGIN SELECT RAISE(ABORT,'CUSTOM_CASH_GUARD'); END")
            connections.close_all()
            result = subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=BACKEND,
                env=process_environment(database), capture_output=True, text=True, timeout=90)
            assert result.returncode == 0, result.stdout + result.stderr
            from pam.accounts.models import CashPosition, CashPositionRevision
            restored = CashPositionRevision.objects.get(pk=revision.pk)
            assert (restored.cash_kind, restored.storage_label, restored.amount_minor,
                restored.intended_asset_class) == ("PENDING_ALLOCATION", None, 12345, "bond")
            CashPosition.objects.create(owner_id=owner.pk, cash_kind="PENDING_ALLOCATION")
            with connection.cursor() as cursor:
                cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name IN ('accounts_cashposition','accounts_cashpositionrevision') ORDER BY name")
                triggers = {row[0] for row in cursor.fetchall()}
                assert {"accounts_cashposition_no_update", "accounts_cashposition_no_delete",
                    "accounts_cashpositionrevision_no_update", "accounts_cashpositionrevision_no_delete",
                    "cash_upgrade_custom_guard"} <= triggers
                cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='cash_upgrade_custom_index'")
                assert cursor.fetchone() == ("cash_upgrade_custom_index",)
                cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name='accounts_cash_revision_guard'")
                assert cursor.fetchone() == ("accounts_cash_revision_guard",)
                cursor.execute("PRAGMA integrity_check")
                assert cursor.fetchall() == [("ok",)]
                cursor.execute("PRAGMA foreign_key_check")
                assert cursor.fetchall() == []
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original_database
