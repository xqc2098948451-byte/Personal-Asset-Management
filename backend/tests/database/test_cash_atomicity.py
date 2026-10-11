"""Cash writes on disk: real connection races and failures after real side effects."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from threading import Barrier

import pytest
from django.db import connection, connections

from tests.account_fixtures import accept, commit_body, post, preview
from tests.cash_fixtures import candidate, intended, revise
from tests.database.test_account_atomicity import service_commit, service_preview


def counts():
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation

    return tuple(model.objects.count() for model in (
        CashPosition, CashPositionRevision, AccountConfirmation, CoreAudit,
    )) + (read_generation(),)


def persisted_rows():
    """Compare full rows, including old values and timestamps, rather than counts alone."""
    tables = [table for table in connection.introspection.table_names()
        if table.startswith(("accounts_", "core_", "strategy_"))]
    with connection.cursor() as cursor:
        rows = {}
        for table in sorted(tables):
            cursor.execute(f'SELECT * FROM "{table}" ORDER BY 1')
            rows[table] = cursor.fetchall()
    return rows


def test_persistent_idempotency_conflict_consumption_and_original_replay_after_revise(strategy_browser):
    binding_response = preview(strategy_browser, candidate())
    assert binding_response.status_code == 200, binding_response.content
    binding = binding_response.json()["data"]
    other = preview(strategy_browser, candidate(kind="INVESTMENT")).json()["data"]
    body = commit_body(binding)
    route = "/api/v1/manual-confirmations/commit/"
    accepted = post(strategy_browser, route, body, "cash-original")
    assert accepted.status_code == 201, accepted.content
    original = accepted.json()["data"]
    before = persisted_rows()
    replay = post(strategy_browser, route, body, "cash-original")
    assert replay.status_code == 200 and replay.json()["data"] == original
    assert persisted_rows() == before
    equivalent = deepcopy(body)
    equivalent["candidate"]["changes"][0]["amount"]["value"] = "1000.2500"
    replay = post(strategy_browser, route, equivalent, "cash-original")
    assert replay.status_code == 200 and replay.json()["data"] == original
    assert persisted_rows() == before
    conflict = post(strategy_browser, route, commit_body(other), "cash-original")
    assert conflict.status_code == 409 and conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    consumed = post(strategy_browser, route, body, "cash-other-key")
    assert consumed.status_code == 409 and consumed.json()["code"] == "PREVIEW_CONSUMED"
    assert persisted_rows() == before

    value, bases = revise(original, amount="1500.75")
    updated, _ = accept(strategy_browser, value, bases, key="cash-revise")
    assert updated["cash_positions"][0]["revision_id"] != original["cash_positions"][0]["revision_id"]
    assert counts() == (1, 2, 2, 2, 2)
    before = persisted_rows()
    historical = post(strategy_browser, route, body, "cash-original")
    assert historical.status_code == 200 and historical.json()["data"] == original
    assert persisted_rows() == before


def test_two_tabs_stale_revision_and_generation_leave_cash_facts_unchanged(strategy_browser):
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, amount="1500")
    a = preview(strategy_browser, value, bases).json()["data"]
    b = preview(strategy_browser, value, bases).json()["data"]
    route = "/api/v1/manual-confirmations/commit/"
    assert post(strategy_browser, route, commit_body(b), "cash-tab-b").status_code == 201
    before = persisted_rows()
    stale = post(strategy_browser, route, commit_body(a), "cash-tab-a")
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_REVISION"
    assert persisted_rows() == before and counts() == (1, 2, 2, 2, 2)

    from pam.core.transactions import bump_generation
    binding = preview(strategy_browser, candidate(kind="INVESTMENT")).json()["data"]
    bump_generation(2)
    before = persisted_rows()
    stale = post(strategy_browser, route, commit_body(binding), "cash-stale-generation")
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_GENERATION"
    assert persisted_rows() == before and counts() == (1, 2, 2, 2, 3)


@pytest.mark.parametrize("scenario", ["same_key", "same_preview", "two_tabs"])
def test_two_real_connections_publish_one_cash_confirmation_revision_audit_and_generation(strategy_owner, scenario):
    from pam.accounts.confirmation import serialize_confirmation
    from pam.accounts.errors import ConfirmationError
    from pam.core.errors import PersistenceError

    if scenario == "two_tabs":
        first = service_commit(strategy_owner, service_preview(strategy_owner, candidate())).confirmation
        value, bases = revise(serialize_confirmation(first), amount="2000")
        a = service_preview(strategy_owner, value, bases)
        b = service_preview(strategy_owner, value, bases)
    else:
        a = b = service_preview(strategy_owner, candidate())
    before = counts()
    old_rows = persisted_rows()
    database = connection.settings_dict["NAME"]
    assert str(database) != ":memory:" and Path(database).is_file()
    gate = Barrier(2)

    def worker(binding, key):
        conn = connections["default"]
        conn.close()
        conn.settings_dict["NAME"] = database
        try:
            conn.ensure_connection()
            connection_id = id(conn.connection)
            gate.wait(timeout=10)
            try:
                result = service_commit(strategy_owner, deepcopy(binding), key)
                return str(result.confirmation.pk), result.replayed, connection_id
            except (ConfirmationError, PersistenceError) as exc:
                return exc.code, None, connection_id
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(worker, a, "cash-race")
        two = pool.submit(worker, b, "cash-race" if scenario == "same_key" else "cash-race-2")
        results = [one.result(timeout=20), two.result(timeout=20)]
    assert results[0][2] != results[1][2]
    delta = (0, 1, 1, 1, 1) if scenario == "two_tabs" else (1, 1, 1, 1, 1)
    assert counts() == tuple(value + increase for value, increase in zip(before, delta))
    after_rows = persisted_rows()
    for table in ("accounts_cashposition", "accounts_cashpositionrevision", "accounts_accountconfirmation", "core_coreaudit"):
        assert all(row in after_rows[table] for row in old_rows[table]), table
    if scenario == "same_key":
        assert results[0][0] == results[1][0]
        assert sorted(result[1] for result in results) == [False, True]
    else:
        assert [result[1] for result in results].count(False) == 1
        expected = "STALE_REVISION" if scenario == "two_tabs" else "PREVIEW_CONSUMED"
        assert any(result[0] == expected for result in results)


WRITE_FAILURES = [(operation, stage)
    for operation in ("CREATE", "REVISE")
    for stage in ("generation", "confirmation", "position", "revision", "audit", "before_commit")
    if operation == "CREATE" or stage != "position"]


@pytest.mark.parametrize("operation,stage", WRITE_FAILURES)
def test_failure_after_actual_write_rolls_back_every_cash_row_and_retry_succeeds(strategy_owner, monkeypatch, operation, stage):
    from pam.accounts import confirmation, models
    from pam.accounts.confirmation import serialize_confirmation
    from pam.core.models import CoreAudit

    if operation == "REVISE":
        first = service_commit(strategy_owner, service_preview(strategy_owner,
            candidate(kind="PENDING_ALLOCATION", amount="20000", intended=intended()))).confirmation
        value, bases = revise(serialize_confirmation(first), amount="17500", intended=intended("bond"))
        binding = service_preview(strategy_owner, value, bases)
    else:
        binding = service_preview(strategy_owner,
            candidate(kind="PENDING_ALLOCATION", amount="20000", intended=intended()))
    before = counts()
    old_rows = persisted_rows()
    with monkeypatch.context() as patch:
        model = {"confirmation": models.AccountConfirmation, "position": models.CashPosition,
            "revision": models.CashPositionRevision, "audit": CoreAudit}.get(stage)
        if model is not None:
            original = model.save

            def fail_after_insert(self, *args, **kwargs):
                original(self, *args, **kwargs)
                raise RuntimeError("synthetic cash failure after actual write")

            patch.setattr(model, "save", fail_after_insert)
        elif stage == "generation":
            original = confirmation.bump_generation

            def fail_after_generation(*args, **kwargs):
                original(*args, **kwargs)
                raise RuntimeError("synthetic cash failure after actual write")

            patch.setattr(confirmation, "bump_generation", fail_after_generation)
        else:
            original = confirmation.run_short_write

            def fail_before_commit(callback, **kwargs):
                def mutate():
                    callback()
                    raise RuntimeError("synthetic cash failure after actual write")
                return original(mutate, **kwargs)

            patch.setattr(confirmation, "run_short_write", fail_before_commit)
        with pytest.raises(RuntimeError, match="synthetic cash failure after actual write"):
            service_commit(strategy_owner, binding, "cash-failure-retry")
    assert counts() == before and persisted_rows() == old_rows
    accepted = service_commit(strategy_owner, binding, "cash-failure-retry")
    assert accepted.replayed is False
    delta = (1, 1, 1, 1, 1) if operation == "CREATE" else (0, 1, 1, 1, 1)
    assert counts() == tuple(value + increase for value, increase in zip(before, delta))
    after_rows = persisted_rows()
    for table, rows in old_rows.items():
        if table != "core_systemstate":
            assert all(row in after_rows[table] for row in rows), table
    revision = models.CashPositionRevision.objects.get(confirmation=accepted.confirmation)
    if operation == "REVISE":
        assert revision.previous_revision.confirmation_id == first.pk
        assert revision.previous_revision.amount_minor == 2000000
        assert revision.previous_revision.intended_equity_bucket == "nasdaq100"
        assert revision.amount_minor == 1750000 and revision.intended_asset_class == "bond"
    else:
        assert revision.previous_revision_id is None and revision.amount_minor == 2000000
    before = persisted_rows()
    assert service_commit(strategy_owner, binding, "cash-failure-retry").replayed is True
    assert persisted_rows() == before


def test_cash_audit_has_exact_old_new_references_and_no_amount_or_intended_details(strategy_owner):
    from pam.accounts.confirmation import serialize_confirmation
    from pam.core.models import CoreAudit

    first_binding = service_preview(strategy_owner,
        candidate(kind="PENDING_ALLOCATION", amount="20000", intended=intended()))
    first = service_commit(strategy_owner, first_binding, "cash-audit-create").confirmation
    original = serialize_confirmation(first)
    value, bases = revise(original, amount="17500", intended=intended("gold"))
    next_binding = service_preview(strategy_owner, value, bases)
    second = service_commit(strategy_owner, next_binding, "cash-audit-revise").confirmation
    current = serialize_confirmation(second)
    identity = original["cash_positions"][0]["position_id"]

    def reference(kind, identity, version=None):
        return {"entity_type": kind, "id": str(identity), "version": version}

    audits = {json.loads(row.payload)["operation"]: json.loads(row.payload) for row in CoreAudit.objects.all()}
    assert set(audits) == {"CREATE", "REVISE"}
    for operation, payload in audits.items():
        assert set(payload) == {"entity", "old_revision", "new_revision", "timestamp", "operation",
            "confirmation", "challenge", "schema_version"}
        assert payload["entity"] == reference("cash_position", identity)
        assert payload["schema_version"] == 1 and payload["operation"] == operation
    created, revised = audits["CREATE"], audits["REVISE"]
    old_id = original["cash_positions"][0]["revision_id"]
    new_id = current["cash_positions"][0]["revision_id"]
    assert created["old_revision"] is None and created["new_revision"] == reference("cash_position_revision", old_id)
    assert created["confirmation"] == reference("account_confirmation", first.pk, version=1) and created["challenge"] is None
    assert revised["old_revision"] == reference("cash_position_revision", old_id)
    assert revised["new_revision"] == reference("cash_position_revision", new_id)
    assert revised["confirmation"] == reference("account_confirmation", second.pk, version=1)
    assert revised["challenge"] == reference("confirmation_challenge", next_binding["preview_id"])
    for row in CoreAudit.objects.all():
        assert all(text not in row.payload for text in ("amount", "intended", "nasdaq100", "gold", "CNY"))
