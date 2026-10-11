"""Independent Python writer and reader preserve exact physical cash facts on disk."""

import json
import os
from pathlib import Path
import subprocess
import sys


PROCESS_SETUP = '''
import json, os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import connection, connections
from pam.accounts.confirmation import commit, context, preview, serialize_confirmation
from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
from pam.core.models import CoreAudit
from pam.core.transactions import read_generation
from tests.account_fixtures import commit_body
from tests.cash_fixtures import candidate, intended, revise

NONCASH_TABLES = ("accounts_fundinstrument", "accounts_holding", "accounts_holdingrevision",
    "accounts_bondinstrument", "accounts_bondholding", "accounts_bondholdingrevision",
    "accounts_dcaplan", "accounts_dcaplanrevision", "strategy_strategyversion", "strategy_strategyactivation",
    "strategy_strategyparameter", "strategy_goaldefinition")

def rows(tables):
    result = {}
    with connection.cursor() as cursor:
        for table in tables:
            cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
            result[table] = cursor.fetchall()
    return result

def state(owner):
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA integrity_check")
        integrity = cursor.fetchall()
        cursor.execute("PRAGMA foreign_key_check")
        foreign_keys = cursor.fetchall()
    return {"rows": rows(("accounts_cashposition", "accounts_cashpositionrevision",
            "accounts_accountconfirmation", "core_coreaudit", "core_systemstate")),
        "noncash_rows": rows(NONCASH_TABLES),
        "generation": read_generation(),
        "counts": [model.objects.count() for model in (CashPosition, CashPositionRevision, AccountConfirmation, CoreAudit)],
        "context": context(module="cash", period="2026-11", actor=owner),
        "integrity": integrity, "foreign_keys": foreign_keys}
'''


WRITER = PROCESS_SETUP + '''
from contextlib import redirect_stdout
from io import StringIO
from django.core.management import call_command
import getpass
getpass.getpass = lambda prompt: "Test-only owner passphrase 920!"
with redirect_stdout(StringIO()):
    call_command("migrate", verbosity=0, interactive=False)
    call_command("bootstrap_owner", verbosity=0)
owner = get_user_model().objects.get(username="owner")
unrelated_before = rows(NONCASH_TABLES)
value = candidate(amount="1000.25")
value["changes"] += candidate(kind="INVESTMENT", amount="3000.00")["changes"]
value["changes"] += candidate(kind="PENDING_ALLOCATION", amount="20000", intended=intended())["changes"]
binding = preview(candidate=value, base_revisions={}, base_generation=read_generation(),
    actor=owner, session_key="synthetic-cash-restart-session")
request = commit_body(binding)
accepted = commit(**request, actor=owner, session_key="synthetic-cash-restart-session", idempotency_key="cash-restart-original")
original = serialize_confirmation(accepted.confirmation)
emergency_index = next(index for index, fact in enumerate(original["cash_positions"]) if fact["cash_kind"] == "EMERGENCY")
value, bases = revise(original, index=emergency_index, amount="1200.50")
binding = preview(candidate=value, base_revisions=bases, base_generation=read_generation(),
    actor=owner, session_key="synthetic-cash-restart-session")
commit(**commit_body(binding), actor=owner, session_key="synthetic-cash-restart-session", idempotency_key="cash-restart-revise")
assert rows(NONCASH_TABLES) == unrelated_before
predecessors = CashPositionRevision.objects.filter(previous_revision__isnull=False).values_list("previous_revision_id", flat=True)
facts = {position.cash_kind: position.revisions.exclude(pk__in=predecessors).get() for position in CashPosition.objects.all()}
assert {kind: fact.amount_minor for kind, fact in facts.items()} == {
    "EMERGENCY": 120050, "INVESTMENT": 300000, "PENDING_ALLOCATION": 2000000}
assert facts["PENDING_ALLOCATION"].intended_asset_class == "equity"
assert facts["PENDING_ALLOCATION"].intended_equity_bucket == "nasdaq100"
result = {"request": request, "original": original, "state": state(owner), "pid": os.getpid()}
connections.close_all()
print(json.dumps(result, default=str))
'''


READER = PROCESS_SETUP + '''
owner = get_user_model().objects.get(username="owner")
request = json.loads(sys.stdin.read())
before = state(owner)
accepted = commit(**request, actor=owner, session_key="synthetic-cash-restart-session", idempotency_key="cash-restart-original")
result = {"before": before, "after": state(owner), "original": serialize_confirmation(accepted.confirmation),
    "replayed": accepted.replayed, "pid": os.getpid()}
connections.close_all()
print(json.dumps(result, default=str))
'''


def test_three_cash_categories_survive_independent_process_restart_and_original_replay(tmp_path):
    backend = Path(__file__).resolve().parents[2]
    database = tmp_path / "cash-restart.scratch.sqlite3"
    environment = dict(os.environ, PAM_DB_PATH=str(database), PAM_ENVIRONMENT="test",
        PAM_SECRET_KEY="wu007-synthetic-independent-cash-restart-key")
    environment.pop("PAM_AUTH_DB_PATH", None)
    writer = subprocess.run([sys.executable, "-c", WRITER], cwd=backend, env=environment,
        capture_output=True, text=True, timeout=45)
    assert writer.returncode == 0, writer.stdout + writer.stderr
    expected = json.loads(writer.stdout)
    assert database.is_file()
    assert expected["state"]["counts"] == [3, 4, 2, 4]
    assert expected["state"]["generation"] == 2
    assert expected["state"]["integrity"] == [["ok"]] and expected["state"]["foreign_keys"] == []
    reader = subprocess.run([sys.executable, "-c", READER], cwd=backend, env=environment,
        input=json.dumps(expected["request"]), capture_output=True, text=True, timeout=30)
    assert reader.returncode == 0, reader.stdout + reader.stderr
    actual = json.loads(reader.stdout)
    assert actual["pid"] != expected["pid"] and os.getpid() not in (actual["pid"], expected["pid"])
    assert actual["before"] == expected["state"] and actual["after"] == expected["state"]
    assert actual["replayed"] is True and actual["original"] == expected["original"]
    print(json.dumps({"cash_positions": 3, "cash_revisions": 4, "confirmations": 2, "audits": 4,
        "generation": 2, "fresh_process_replay": actual["replayed"],
        "integrity": actual["after"]["integrity"], "foreign_keys": actual["after"]["foreign_keys"]}))
