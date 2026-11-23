"""Real disk writes, two real connections, failure after actual side effects."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
import pytest
from django.db import connection, connections
from tests.account_fixtures import accept, candidate, commit_body, post, preview, revise


def counts():
    from pam.accounts.models import AccountConfirmation, DCAPlan, DCAPlanRevision, FundInstrument, Holding, HoldingRevision
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    return tuple(model.objects.count() for model in (FundInstrument, Holding, HoldingRevision, DCAPlan, DCAPlanRevision,
        AccountConfirmation, CoreAudit)) + (read_generation(),)


def service_preview(owner, value, bases=None, purpose=None):
    from pam.accounts.confirmation import preview
    from pam.core.transactions import read_generation
    return preview(candidate=value, base_revisions=bases or {}, base_generation=read_generation(), actor=owner,
        session_key="synthetic-account-session", **({"purpose": purpose} if purpose else {}))


def service_commit(owner, binding, key="synthetic-key", purpose=None):
    from pam.accounts.confirmation import commit
    return commit(**commit_body(binding), actor=owner, session_key="synthetic-account-session", idempotency_key=key,
        **({"purpose": purpose} if purpose else {}))


def test_persistent_replay_consumption_and_semantic_conflicts(strategy_browser):
    binding = preview(strategy_browser, candidate()).json()["data"]
    other = preview(strategy_browser, candidate(code="SYNTH-B")).json()["data"]
    body = commit_body(binding)
    first = post(strategy_browser, "/api/v1/manual-confirmations/commit/", body, "replay")
    assert first.status_code == 201
    before = counts()
    replay = post(strategy_browser, "/api/v1/manual-confirmations/commit/", body, "replay")
    assert replay.status_code == 200 and replay.json()["data"] == first.json()["data"]
    assert counts() == before
    conflict = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(other), "replay")
    assert conflict.status_code == 409 and conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    consumed = post(strategy_browser, "/api/v1/manual-confirmations/commit/", body, "other-key")
    assert consumed.status_code == 409 and consumed.json()["code"] == "PREVIEW_CONSUMED"
    body["candidate"]["changes"][0]["units"]["value"] = "25"
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", body, "replay").status_code == 409
    assert counts() == before


def test_two_tabs_stale_revision_and_generation_fencing(strategy_browser):
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, cost="1500")
    a = preview(strategy_browser, value, bases).json()["data"]
    b = preview(strategy_browser, value, bases).json()["data"]
    assert post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(b), "tab-b").status_code == 201
    stale = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(a), "tab-a")
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_REVISION"
    assert counts()[-1] == 2
    from pam.core.transactions import bump_generation
    binding = preview(strategy_browser, candidate(code="SYNTH-B")).json()["data"]
    bump_generation(2)
    stale = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "generation")
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_GENERATION"
    assert counts()[-1] == 3


@pytest.mark.parametrize("scenario", ["same_key", "same_preview", "two_tabs"])
def test_two_real_connections_one_logical_result(strategy_owner, scenario):
    from pam.accounts.confirmation import serialize_confirmation
    from pam.accounts.errors import ConfirmationError
    from pam.core.errors import PersistenceError
    if scenario == "two_tabs":
        first = service_commit(strategy_owner, service_preview(strategy_owner, candidate())).confirmation
        value, bases = revise(serialize_confirmation(first), cost="2000")
        a = service_preview(strategy_owner, value, bases)
        b = service_preview(strategy_owner, value, bases)
    else:
        a = b = service_preview(strategy_owner, candidate())
    before = counts()
    gate, database = Barrier(2), connection.settings_dict["NAME"]
    def worker(binding, key):
        conn = connections["default"]
        conn.close()
        conn.settings_dict["NAME"] = database
        try:
            gate.wait(timeout=10)
            try:
                result = service_commit(strategy_owner, deepcopy(binding), key)
                return str(result.confirmation.pk), result.replayed
            except (ConfirmationError, PersistenceError) as exc:
                return exc.code, None
        finally:
            conn.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(worker, a, "race")
        two = pool.submit(worker, b, "race" if scenario == "same_key" else "race-2")
        results = [one.result(timeout=20), two.result(timeout=20)]
    assert counts()[5] == before[5] + 1 and counts()[-1] == before[-1] + 1
    if scenario == "same_key":
        assert results[0][0] == results[1][0] and sorted(r[1] for r in results) == [False, True]
    else:
        assert [r[1] for r in results].count(False) == 1
        assert any(r[0] in ("PREVIEW_CONSUMED", "STALE_REVISION") for r in results)


@pytest.mark.parametrize("stage", ["confirmation", "holding_revision", "dca_revision", "audit", "generation", "before_commit"])
def test_failure_after_each_write_rolls_back_all_facts_and_allows_retry(strategy_owner, monkeypatch, stage):
    from pam.accounts import confirmation, models
    from pam.core.models import CoreAudit
    binding = service_preview(strategy_owner, candidate())
    before = counts()
    with monkeypatch.context() as patch:
        model = {"confirmation": models.AccountConfirmation, "holding_revision": models.HoldingRevision,
            "dca_revision": models.DCAPlanRevision, "audit": CoreAudit}.get(stage)
        if model:
            save = model.save
            def fail_after_insert(self, *args, **kwargs):
                save(self, *args, **kwargs)
                raise RuntimeError("synthetic write failure")
            patch.setattr(model, "save", fail_after_insert)
        elif stage == "generation":
            bump = confirmation.bump_generation
            def fail_after_generation(*args, **kwargs):
                bump(*args, **kwargs)
                raise RuntimeError("synthetic write failure")
            patch.setattr(confirmation, "bump_generation", fail_after_generation)
        else:
            run = confirmation.run_short_write
            def fail_before_commit(callback, **kwargs):
                def fail():
                    callback()
                    raise RuntimeError("synthetic write failure")
                return run(fail, **kwargs)
            patch.setattr(confirmation, "run_short_write", fail_before_commit)
        with pytest.raises(RuntimeError, match="synthetic write failure"):
            service_commit(strategy_owner, binding)
    assert counts() == before
    assert service_commit(strategy_owner, binding).replayed is False
    assert counts() == (1, 1, 1, 1, 1, 1, 2, 1)


def cleared_candidate():
    from tests.account_fixtures import money, quantity
    value = candidate()
    value["changes"][0].update(units=quantity("0"), total_cost=money("0"))
    return value


def archive_input(accepted):
    value, bases = revise(accepted)
    identity = accepted["holdings"][0]["holding_id"]
    value["changes"] = [{"operation": "ARCHIVE", "holding_id": identity}]
    return identity, value, bases


def test_archive_requires_preview_preserves_history_and_disables_plan(strategy_browser):
    from pam.accounts.models import Holding, HoldingRevision, DCAPlanRevision
    from pam.core.models import CoreAudit
    first, _ = accept(strategy_browser, cleared_candidate())
    identity, value, bases = archive_input(first)
    route = f"/api/v1/holdings/{identity}/archive/"
    assert preview(strategy_browser, value, bases).status_code == 400
    binding = preview(strategy_browser, value, bases, route=route + "preview/").json()["data"]
    assert binding["high_impact"] == [{"holding_id": identity, "reason": "ARCHIVE"}]
    missing = commit_body(binding)
    missing["challenge"] = None
    assert post(strategy_browser, route + "commit/", missing, "archive").status_code == 409
    response = post(strategy_browser, route + "commit/", commit_body(binding), "archive")
    assert response.status_code == 201, response.content
    assert Holding.objects.get(pk=identity).archived_at is not None
    assert HoldingRevision.objects.count() == DCAPlanRevision.objects.count() == 2
    assert CoreAudit.objects.count() == 4 and counts()[-1] == 2
    archived = response.json()["data"]["holdings"][0]
    assert archived["operation"] == "ARCHIVE" and archived["units"]["value"] == "0"
    assert response.json()["data"]["dca_plans"][0]["active"] is False
    old_request, _ = revise(first)
    assert preview(strategy_browser, old_request, bases).status_code == 409
    context = strategy_browser.get("/api/v1/manual-confirmations/context/?module=equity&period=2026-11").json()["data"]
    assert context["holdings"][0]["archived"] is True and context["carry_forward_candidates"] == []
    assert post(strategy_browser, route + "commit/", commit_body(binding), "archive").status_code == 200


def test_failure_after_archive_state_rolls_back_identity_history_audit_and_generation(strategy_owner, monkeypatch):
    from pam.accounts.confirmation import ARCHIVE, serialize_confirmation
    from pam.accounts.models import Holding
    from django.db.models.query import QuerySet
    first = service_commit(strategy_owner, service_preview(strategy_owner, cleared_candidate())).confirmation
    identity, value, bases = archive_input(serialize_confirmation(first))
    binding = service_preview(strategy_owner, value, bases, ARCHIVE)
    before = counts()
    original = QuerySet.update
    def fail_after_archive(self, **kwargs):
        result = original(self, **kwargs)
        if self.model is Holding and "archived_at" in kwargs:
            raise RuntimeError("synthetic archive failure")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(QuerySet, "update", fail_after_archive)
        with pytest.raises(RuntimeError, match="synthetic archive failure"):
            service_commit(strategy_owner, binding, "archive", ARCHIVE)
    assert counts() == before and Holding.objects.get(pk=identity).archived_at is None
    assert service_commit(strategy_owner, binding, "archive", ARCHIVE).replayed is False


def test_retry_original_confirmation_is_identical_after_later_archive(strategy_browser):
    first, binding = accept(strategy_browser, cleared_candidate())
    identity, value, bases = archive_input(first)
    route = f"/api/v1/holdings/{identity}/archive/"
    archive = preview(strategy_browser, value, bases, route=route + "preview/").json()["data"]
    assert post(strategy_browser, route + "commit/", commit_body(archive), "archive").status_code == 201
    replay = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "synthetic-create")
    assert replay.status_code == 200 and replay.json()["data"] == first
