"""Upgrade real WU-004-shaped disk data and verify facts/replay in a fresh process."""

from datetime import timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from django.core.management import call_command
from django.conf import settings
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor
from tests.account_fixtures import candidate, commit_body


def test_wu004_upgrade_preserves_every_predecessor_row_then_restarts(tmp_path, django_db_blocker, monkeypatch):
    from django.contrib.auth import get_user_model
    from django.contrib.sessions.models import Session
    from pam.authentication.models import LoginAttempt
    from pam.core.audit import AuditChange
    from pam.core.models import CoreAudit, SystemState
    from pam.core.references import EntityRef, RevisionRef
    from pam.core.transactions import read_generation
    from pam.core.values import utc_now
    from pam.strategy.service import current_activation, preview as strategy_preview, create_version
    from tests.strategy_fixtures import changed_candidate
    original = connection.settings_dict["NAME"]
    database = tmp_path / "wu004-shaped.scratch.sqlite3"
    connections.close_all()
    connection.settings_dict["NAME"] = str(database)
    backend = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PAM_DB_PATH=str(database), PAM_ENVIRONMENT="test", PAM_SECRET_KEY=settings.SECRET_KEY)
    env.pop("PAM_AUTH_DB_PATH", None)
    with django_db_blocker.unblock():
        try:
            MigrationExecutor(connection).migrate([("auth", "0012_alter_user_first_name_max_length"),
                ("sessions", "0001_initial"), ("authentication", "0001_initial"), ("core", "0001_initial"),
                ("strategy", "0003_immutable_guards")])
            monkeypatch.setattr("getpass.getpass", lambda prompt: "Test-only owner passphrase 920!")
            call_command("bootstrap_owner", verbosity=0)
            owner = get_user_model().objects.get(username="owner")
            now = utc_now()
            Session.objects.create(session_key="synthetic-old-session", session_data="synthetic-session-data", expire_date=now + timedelta(days=1))
            LoginAttempt.objects.create(dimension="account", identifier="a" * 64, failures=3, last_attempt_at=now)
            SystemState.objects.update(data_generation=7)
            change = AuditChange(EntityRef("synthetic_entity", uuid4()), None, RevisionRef("synthetic_revision", uuid4()), now, "CREATE")
            CoreAudit.objects.create(actor=owner, created_at=now, payload=change.canonical_json(), content_hash=change.content_hash)
            binding = strategy_preview(candidate=changed_candidate(), base_version=str(current_activation().strategy_version_id),
                base_generation=7, actor=owner, session_key="synthetic-session")
            create_version(**{key: binding[key] for key in ("candidate", "base_version", "base_generation", "preview_id", "content_hash", "challenge")},
                actor=owner, session_key="synthetic-session", idempotency_key="synthetic-old-strategy")
            assert read_generation() == 8
            tables = ("auth_user", "authentication_loginattempt", "django_session",
                "core_systemstate", "core_coreaudit", "strategy_strategyversion", "strategy_strategyparameter",
                "strategy_strategyactivation", "strategy_goaldefinition")
            def rows():
                with connection.cursor() as cursor:
                    result = {}
                    for table in tables:
                        cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
                        result[table] = cursor.fetchall()
                    return result
            before = rows()
            assert not any(t.startswith("accounts_") for t in connection.introspection.table_names())
            connections.close_all()
            migrate = subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=backend,
                env=env, capture_output=True, text=True, timeout=20)
            assert migrate.returncode == 0, migrate.stderr
            assert "accounts.0001_initial... OK" in migrate.stdout and "accounts.0002_account_guards... OK" in migrate.stdout
            assert rows() == before and read_generation() == 8
            from pam.accounts.confirmation import commit, preview, serialize_confirmation, context
            from pam.accounts.models import AccountConfirmation
            requests = []
            expected = []
            for module, code in (("equity", "SYNTH-E"), ("gold", "SYNTH-G")):
                binding = preview(candidate=candidate(module, code=code), base_revisions={}, base_generation=read_generation(),
                    actor=owner, session_key="synthetic-restart-session")
                request = commit_body(binding)
                requests.append(request)
                accepted = commit(**request, actor=owner, session_key="synthetic-restart-session", idempotency_key="restart-" + module)
                expected.append(serialize_confirmation(accepted.confirmation))
            contexts = [context(module=m, period="2026-10", actor=owner) for m in ("equity", "gold")]
            # Child process receives only synthetic commit bindings on stdin, no private data on command line.
            script = '''
import json, os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import connection
from pam.accounts.models import AccountConfirmation
from pam.accounts.confirmation import commit, serialize_confirmation, context
from pam.core.models import CoreAudit
from pam.core.transactions import read_generation
owner = get_user_model().objects.get(username="owner")
requests = json.loads(sys.stdin.read())
replays = [commit(**request, actor=owner, session_key="synthetic-restart-session", idempotency_key="restart-" + module)
    for request, module in zip(requests, ("equity", "gold"))]
with connection.cursor() as cursor:
    cursor.execute("PRAGMA integrity_check")
    integrity = cursor.fetchall()
    cursor.execute("PRAGMA foreign_key_check")
    foreign_keys = cursor.fetchall()
print(json.dumps({"confirmations": [serialize_confirmation(result.confirmation) for result in replays],
    "contexts": [context(module=m, period="2026-10", actor=owner) for m in ("equity", "gold")],
    "replayed": [result.replayed for result in replays], "count": AccountConfirmation.objects.count(),
    "audit_count": CoreAudit.objects.count(), "generation": read_generation(), "integrity": integrity, "fk": foreign_keys}))
'''
            connections.close_all()
            process = subprocess.run([sys.executable, "-c", script], cwd=backend, env=env, input=json.dumps(requests),
                capture_output=True, text=True, timeout=20)
            assert process.returncode == 0, process.stderr
            actual = json.loads(process.stdout)
            assert actual == {"confirmations": expected, "contexts": contexts, "replayed": [True, True], "count": 2,
                "audit_count": 5, "generation": 10, "integrity": [["ok"]], "fk": []}
            assert AccountConfirmation.objects.count() == 2 and read_generation() == 10
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original
