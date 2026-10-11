"""Upgrade a WU-003-shaped file without rewriting any existing rows."""

from datetime import timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor

from tests.strategy_fixtures import changed_candidate


def test_upgrade_preserves_auth_sessions_login_attempts_core_and_generation_then_restarts(tmp_path, django_db_blocker):
    from pam.authentication.models import LoginAttempt
    from pam.core.audit import AuditChange
    from pam.core.models import CoreAudit, SystemState
    from pam.core.references import EntityRef, RevisionRef
    from pam.core.transactions import read_generation
    from pam.core.values import utc_now
    from pam.strategy.models import StrategyVersion
    from pam.strategy.service import current_activation, configuration, preview, create_version

    database = tmp_path / "existing-wu003.scratch.sqlite3"
    original_name = connection.settings_dict["NAME"]
    connections.close_all()
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            MigrationExecutor(connection).migrate([("auth", "0012_alter_user_first_name_max_length"),
                ("sessions", "0001_initial"), ("authentication", "0001_initial"), ("core", "0001_initial")])
            owner = get_user_model().objects.create(username="owner", password="!")
            timestamp = utc_now()
            Session.objects.create(session_key="existing-session-record", session_data="existing-data",
                                   expire_date=timestamp + timedelta(days=1))
            LoginAttempt.objects.create(dimension="account", identifier="a" * 64, failures=3, last_attempt_at=timestamp)
            SystemState.objects.update(data_generation=7)
            audit = AuditChange(EntityRef("synthetic_entity", uuid4()), None,
                                RevisionRef("synthetic_revision", uuid4()), timestamp, "CREATE")
            CoreAudit.objects.create(actor=owner, created_at=timestamp, payload=audit.canonical_json(), content_hash=audit.content_hash)
            tables = ("auth_user", "django_session", "authentication_loginattempt", "core_systemstate", "core_coreaudit")
            def old_rows():
                with connection.cursor() as cursor:
                    result = {}
                    for table in tables:
                        cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
                        result[table] = cursor.fetchall()
                    return result
            before = old_rows()
            assert "strategy_strategyversion" not in connection.introspection.table_names()
            call_command("migrate", interactive=False, verbosity=0)
            assert old_rows() == before
            assert read_generation() == 7
            assert StrategyVersion.objects.count() == 1
            assert current_activation().strategy_version.authority == "PRODUCT_BASELINE_V1"
            call_command("migrate", interactive=False, verbosity=0)
            assert old_rows() == before and StrategyVersion.objects.count() == 1
            old = current_activation().strategy_version
            candidate = changed_candidate()
            candidate["goal"].update(enabled=True, target_age=52, age_reference_age=32,
                age_reference_date="2026-10-01", target_assets="1234567.89", planning_return="-0.01",
                annual_contribution="12000.25", monthly_living_expense="5200.50")
            candidate["parameters"]["bond.ytm.mode"]["value"] = "FIXED_RANGE"
            candidate["parameters"]["bond.ytm.lower"]["value"] = "-0.025"
            candidate["parameters"]["bond.ytm.upper"]["value"] = "0.01"
            binding = preview(candidate=candidate, base_version=str(old.pk), base_generation=7,
                              actor=owner, session_key="synthetic-session")
            created = create_version(**{key: binding[key] for key in ("candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge")},
                actor=owner, session_key="synthetic-session", idempotency_key="upgrade-write").version
            assert read_generation() == 8
            assert created.goal.target_assets_minor == 123456789
            assert created.goal.annual_contribution_minor == 1200025
            assert created.goal.monthly_living_expense_minor == 520050
            assert created.goal.planning_return_scaled == -10000
            assert configuration(created)["parameters"]["bond.ytm.lower"]["value"] == "-0.025"
            script = '''
import json, os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
import django
django.setup()
from pam.strategy.models import StrategyVersion
from pam.strategy.service import current_activation, configuration
from pam.core.transactions import read_generation
old = StrategyVersion.objects.get(parent_version__isnull=True)
current = current_activation().strategy_version
print(json.dumps({"old": str(old.pk), "old_hash": old.content_hash,
    "old_upper": configuration(old)["parameters"]["allocation.equity.upper"]["value"],
    "current": str(current.pk), "current_hash": current.content_hash,
    "target_assets": configuration(current)["goal"]["target_assets"], "generation": read_generation()}, sort_keys=True))
'''
            env = dict(os.environ, PAM_DB_PATH=str(database), PAM_ENVIRONMENT="test",
                       PAM_SECRET_KEY="wu004-synthetic-process-restart-key")
            env.pop("PAM_AUTH_DB_PATH", None)
            connections.close_all()
            process = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[2],
                                     env=env, capture_output=True, text=True, timeout=20)
            assert process.returncode == 0, process.stderr
            assert json.loads(process.stdout) == {"old": str(old.pk), "old_hash": old.content_hash, "old_upper": "0.65",
                "current": str(created.pk), "current_hash": created.content_hash, "target_assets": "1234567.89", "generation": 8}
            assert current_activation().strategy_version_id == created.pk
            assert configuration(old)["goal"]["enabled"] is False
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original_name
