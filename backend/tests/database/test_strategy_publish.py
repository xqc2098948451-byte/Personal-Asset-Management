"""Preview binding, generation fencing, idempotency and atomic publication on disk."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import connection, connections

from tests.strategy_fixtures import changed_candidate


def preview_request(actor):
    from pam.core.transactions import read_generation
    from pam.strategy.service import current_activation, preview
    return preview(candidate=changed_candidate(), base_version=str(current_activation().strategy_version_id),
                   base_generation=read_generation(), actor=actor, session_key="synthetic-session")


def commit_preview(actor, preview, key="test-request-1"):
    from pam.strategy.service import create_version
    return create_version(candidate=preview["candidate"], base_version=preview["base_version"],
        base_generation=preview["base_generation"], preview_id=preview["preview_id"],
        content_hash=preview["content_hash"], challenge=preview["challenge"],
        idempotency_key=key, actor=actor, session_key="synthetic-session")


def counts():
    from pam.core.transactions import read_generation
    from pam.strategy.models import StrategyVersion, StrategyParameter, GoalDefinition, StrategyActivation
    return tuple(model.objects.count() for model in (StrategyVersion, StrategyParameter, GoalDefinition, StrategyActivation)) + (read_generation(),)


def test_preview_no_mutation_and_deterministic_hash(strategy_owner):
    before = counts()
    first, second = preview_request(strategy_owner), preview_request(strategy_owner)
    assert counts() == before == (1, 65, 1, 1, 0)
    assert first["preview_id"] != second["preview_id"]
    assert first["content_hash"] == second["content_hash"]
    assert first["change_summary"] == {"kind": "USER_CHANGE", "changes": [{
        "path": "allocation.equity.upper", "old": "0.65", "new": "0.6", "type": "decimal", "unit": "fraction"}]}


def test_create_v2_parent_history_and_idempotency(strategy_owner):
    from pam.strategy.service import current_activation, configuration
    old = current_activation().strategy_version
    old_configuration = configuration(old)
    request = preview_request(strategy_owner)
    result = commit_preview(strategy_owner, request)
    version = result.version
    assert result.replayed is False
    assert version.parent_version_id == old.pk
    assert version.published_generation == 1
    assert current_activation().strategy_version_id == version.pk
    assert configuration(old) == old_configuration
    assert configuration(version)["parameters"]["allocation.equity.upper"]["value"] == "0.6"
    again = commit_preview(strategy_owner, request)
    assert again.replayed is True and again.version.pk == version.pk
    assert counts() == (2, 130, 2, 2, 1)


def test_v2_group_switch_publishes_without_rewriting_v1_history(strategy_owner):
    from pam.core.transactions import read_generation
    from pam.strategy.schema import GROUP_SWITCHES
    from pam.strategy.service import current_activation, configuration, preview
    original = current_activation().strategy_version
    before = configuration(original)
    candidate = deepcopy(before)
    candidate['schema_version'] = 2
    candidate['parameters'].update({key: {'type': 'boolean', 'unit': 'boolean', 'value': True}
                                    for key in GROUP_SWITCHES})
    candidate['parameters']['settings.equity.enabled']['value'] = False
    request = preview(candidate=candidate, base_version=str(original.pk), base_generation=read_generation(),
                      actor=strategy_owner, session_key='synthetic-session')
    created = commit_preview(strategy_owner, request, 'v2-switch').version
    assert created.schema_version == 2
    assert configuration(created)['parameters']['settings.equity.enabled']['value'] is False
    assert configuration(original) == before
    assert request['change_summary']['changes'] == [{
        'path': 'settings.equity.enabled', 'old': True, 'new': False,
        'type': 'boolean', 'unit': 'boolean'}]


@pytest.mark.parametrize("field", ["candidate", "content_hash", "challenge", "base_version", "base_generation", "preview_id"])
def test_tampered_preview_binding_rejected_and_no_state_change(strategy_owner, field):
    from pam.strategy.errors import StrategyError
    request = preview_request(strategy_owner)
    if field == "candidate":
        request["candidate"]["parameters"]["allocation.equity.upper"]["value"] = "0.61"
    elif field == "base_generation":
        request[field] += 1
    elif field in {"preview_id", "base_version"}:
        request[field] = str(uuid4())
    else:
        request[field] = "0" * 64
    before = counts()
    with pytest.raises(StrategyError):
        commit_preview(strategy_owner, request)
    assert counts() == before


def test_preview_is_session_bound(strategy_owner):
    from pam.strategy.errors import StrategyError
    from pam.strategy.service import create_version
    request = preview_request(strategy_owner)
    with pytest.raises(StrategyError, match="INVALID_PREVIEW"):
        create_version(candidate=request["candidate"], base_version=request["base_version"],
            base_generation=request["base_generation"], preview_id=request["preview_id"],
            content_hash=request["content_hash"], challenge=request["challenge"],
            idempotency_key="test-request", actor=strategy_owner, session_key="other-session")


def test_expired_preview_rejects_new_write_but_idempotent_result_survives_expiry(strategy_owner, monkeypatch):
    from pam.core.values import utc_now
    from pam.strategy.errors import StrategyError
    request = preview_request(strategy_owner)
    original_now = utc_now()
    monkeypatch.setattr("pam.strategy.service.utc_now", lambda: original_now + timedelta(hours=1))
    with pytest.raises(StrategyError, match="PREVIEW_EXPIRED"):
        commit_preview(strategy_owner, request)
    monkeypatch.setattr("pam.strategy.service.utc_now", lambda: original_now)
    created = commit_preview(strategy_owner, request).version
    monkeypatch.setattr("pam.strategy.service.utc_now", lambda: original_now + timedelta(hours=1))
    assert commit_preview(strategy_owner, request).version.pk == created.pk
    assert counts() == (2, 130, 2, 2, 1)


def test_consumed_preview_different_key_and_key_different_request_conflict(strategy_owner):
    from pam.strategy.errors import StrategyError
    request = preview_request(strategy_owner)
    other = preview_request(strategy_owner)
    commit_preview(strategy_owner, request)
    with pytest.raises(StrategyError, match="PREVIEW_CONSUMED"):
        commit_preview(strategy_owner, request, "test-request-2")
    with pytest.raises(StrategyError, match="IDEMPOTENCY_CONFLICT"):
        commit_preview(strategy_owner, other)
    assert counts() == (2, 130, 2, 2, 1)


def test_two_tabs_stale_version_and_generation(strategy_owner):
    from pam.core.errors import StaleGeneration
    from pam.core.transactions import bump_generation
    from pam.strategy.errors import StrategyError
    request = preview_request(strategy_owner)
    other = preview_request(strategy_owner)
    commit_preview(strategy_owner, other, "other-tab")
    with pytest.raises(StrategyError, match="STALE_VERSION"):
        commit_preview(strategy_owner, request)
    current_request = preview_request(strategy_owner)
    bump_generation(1)
    with pytest.raises(StaleGeneration):
        commit_preview(strategy_owner, current_request)
    assert counts() == (2, 130, 2, 2, 2)


def test_same_key_different_valid_candidate_is_idempotency_conflict(strategy_owner):
    from pam.strategy.errors import StrategyError
    from pam.strategy.service import preview
    request = preview_request(strategy_owner)
    different = changed_candidate()
    different["parameters"]["allocation.equity.upper"]["value"] = "0.61"
    other = preview(candidate=different, base_version=request["base_version"], base_generation=0,
                    actor=strategy_owner, session_key="synthetic-session")
    commit_preview(strategy_owner, request)
    with pytest.raises(StrategyError, match="IDEMPOTENCY_CONFLICT"):
        commit_preview(strategy_owner, other)
    assert counts() == (2, 130, 2, 2, 1)


@pytest.mark.parametrize("model_name", ["StrategyVersion", "StrategyParameter", "GoalDefinition", "StrategyActivation"])
def test_failure_injection_rolls_all_rows_generation_and_preview_binding_back(strategy_owner, monkeypatch, model_name):
    from pam.strategy import models
    request = preview_request(strategy_owner)
    before = counts()
    model = getattr(models, model_name)
    original_save = model.save
    def fail_after_save(self, *args, **kwargs):
        original_save(self, *args, **kwargs)
        raise RuntimeError("synthetic post-insert failure")
    with monkeypatch.context() as context:
        context.setattr(model, "save", fail_after_save)
        with pytest.raises(RuntimeError, match="synthetic post-insert failure"):
            commit_preview(strategy_owner, request)
    assert counts() == before
    assert commit_preview(strategy_owner, request).replayed is False
    assert counts() == (2, 130, 2, 2, 1)


@pytest.mark.parametrize("scenario", ["same_key", "same_preview", "different_previews"])
def test_two_real_connections_publish_only_one_version(strategy_owner, scenario):
    request = preview_request(strategy_owner)
    other = preview_request(strategy_owner) if scenario == "different_previews" else request
    gate = Barrier(2)
    database = connection.settings_dict["NAME"]
    def worker(item, key):
        from pam.strategy.errors import StrategyError
        from pam.core.errors import PersistenceError
        conn = connections["default"]
        conn.close()
        conn.settings_dict["NAME"] = database
        try:
            gate.wait(timeout=10)
            try:
                result = commit_preview(strategy_owner, deepcopy(item), key)
                return str(result.version.pk), result.replayed
            except (StrategyError, PersistenceError) as error:
                return error.code, None
        finally:
            conn.close()
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(worker, request, "race-key")
        second = executor.submit(worker, other, "race-key" if scenario == "same_key" else "race-key-2")
        results = [first.result(timeout=15), second.result(timeout=15)]
    assert counts() == (2, 130, 2, 2, 1)
    if scenario == "same_key":
        assert results[0][0] == results[1][0]
        assert sorted(result[1] for result in results) == [False, True]
    else:
        assert [result[1] for result in results].count(False) == 1
        assert any(result[0] in {"PREVIEW_CONSUMED", "STALE_VERSION", "STALE_GENERATION"} for result in results)


def test_append_reactivation_restores_old_version_without_rewriting_history(strategy_owner):
    from pam.strategy.service import current_activation, reactivate, configuration
    initial = current_activation()
    old = initial.strategy_version
    old_effective = old.effective_at
    request = preview_request(strategy_owner)
    new = commit_preview(strategy_owner, request).version
    activation = reactivate(version_id=str(old.pk), base_version=str(new.pk), expected_generation=1)
    assert activation.previous_activation_id != initial.pk
    assert activation.strategy_version_id == old.pk
    assert activation.effective_at > old_effective
    old.refresh_from_db()
    assert old.effective_at == old_effective
    assert current_activation().strategy_version_id == old.pk
    assert counts() == (2, 130, 2, 3, 2)
    assert configuration(new)["parameters"]["allocation.equity.upper"]["value"] == "0.6"
