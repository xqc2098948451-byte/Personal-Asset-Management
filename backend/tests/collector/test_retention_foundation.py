"""A/B/E/G/H primitives on isolated databases and controlled body files."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import importlib.util
import os
import shutil
import sqlite3
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connection, connections, IntegrityError
from pam.core.errors import ImmutableRecord

NOW = datetime(2026, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def market_template(tmp_path_factory, django_db_blocker):
    assert importlib.util.find_spec("pam.market") is not None, "WU-012 market foundation is missing"
    original = connection.settings_dict["NAME"]
    template = tmp_path_factory.mktemp("market-template") / "template.scratch.sqlite3"
    connection.close()
    connection.settings_dict["NAME"] = str(template)
    with django_db_blocker.unblock():
        try:
            call_command("migrate", verbosity=0, interactive=False)
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original
    return template


@contextmanager
def isolated_market_database(tmp_path, request):
    original = connection.settings_dict["NAME"]
    connection.close()
    if connection.vendor == 'sqlite':
        template = request.getfixturevalue('market_template')
        db = tmp_path / 'market.scratch.sqlite3'
        shutil.copyfile(template, db)
        connection.settings_dict['NAME'] = str(db)
        try:
            yield db
        finally:
            connections.close_all()
            connection.settings_dict['NAME'] = original
        return

    from psycopg import sql

    if os.environ.get('DJANGO_SETTINGS_MODULE') != 'pam.config.postgresql_settings':
        raise pytest.UsageError('Select pam.config.postgresql_settings for PostgreSQL market fixtures.')
    template = connection.settings_dict['TEST'].get('TEMPLATE') or original
    db = f'pam_test_market_{uuid4().hex}'
    with connection._nodb_cursor() as cursor:
        cursor.execute(sql.SQL('CREATE DATABASE {} TEMPLATE {}').format(sql.Identifier(db), sql.Identifier(template)))
    connection.settings_dict['NAME'] = db
    try:
        yield db
    finally:
        connections.close_all()
        connection.settings_dict['NAME'] = original
        with connection._nodb_cursor() as cursor:
            cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(db)))


@pytest.fixture
def env(tmp_path, django_db_blocker, request):
    from pam.market import contracts, models, registry, evidence, observations, retention

    with django_db_blocker.unblock():
        with isolated_market_database(tmp_path, request) as db:
            spec = registry.SourceSpec("fixture", "v1", "www.ecb.europa.eu", ("/fixture",),
                ("text/xml",), 4096, "FIXTURE_ONLY", 1, "calendar-v1", "Asia/Shanghai")
            source = registry.register_source(spec)
            store = evidence.BodyStore(tmp_path / "private-bodies")
            owners = retention.OwnerRegistry()
            owners.register("test-owner", lambda reference: False)
            service = retention.RetentionService(store, owners)
            policy = retention.configure_policy(retention.Policy(version="UDR004-v1"))
            # This isolated fixture has exactly one registered synthetic owner and no
            # business dependencies. Production coverage remains undeclared.
            if getattr(request, "param", True):
                models.MarketState.objects.filter(pk=1).update(protection_complete=True)
            yield dict(c=contracts, m=models, r=retention, e=evidence, o=observations,
                       source=source, store=store, owners=owners, service=service, policy=policy, db=db)


def add(env, when=date(2020, 1, 2), value="1", body=b"official-fixture", body_required=False, parsed=True):
    ev = env["e"].archive(env["source"], env["store"], body, fetched_at=NOW-timedelta(days=200),
        mime_type="text/xml", request_path="/fixture", parser_version="fixture-v1", as_of_date=when)
    if not parsed:
        return ev
    row = env["o"].accept(env["source"], ev, env["c"].NAV("X", "A", "CNY", when, Decimal(value)),
                          observed_on=NOW.date(), body_required=body_required)
    return row


def candidate(env, row):
    return env["service"].candidate(row.pk, NOW)


def test_A_old_unreferenced_delete_is_unique_boundary_and_keeps_metadata(env):
    row = add(env)
    with pytest.raises(ImmutableRecord):
        row.delete()
    with pytest.raises(ImmutableRecord):
        env["m"].Observation.objects.filter(pk=row.pk).delete()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM market_observation WHERE id=%s", [row.pk.hex])
    ev_id = row.evidence_id
    decision = candidate(env, row)
    assert decision.eligible and decision.reason == "ELIGIBLE"
    assert env["service"].delete_observation(decision) is True
    assert not env["m"].Observation.objects.filter(pk=row.pk).exists()
    assert env["m"].RawMarketEvidence.objects.filter(pk=ev_id).exists()
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA foreign_key_check")
        assert cursor.fetchall() == []
    next_row = add(env, date(2020, 1, 3))
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM market_observation WHERE id=%s", [next_row.pk.hex])


@pytest.mark.parametrize("when,eligible", [(date(2024, 10, 11), True), (date(2024, 10, 12), False),
                                         (date(2024, 10, 13), False)])
def test_B_cutoff_uses_calendar_business_date_not_recent_fetch(env, when, eligible):
    row = add(env, when)
    assert candidate(env, row).eligible is eligible


def test_observation_revision_conflict_and_old_200_do_not_change_dates(env):
    row = add(env, date(2024, 1, 2))
    same = add(env, date(2024, 1, 2))
    assert same.pk == row.pk
    changed = add(env, date(2024, 1, 2), "2")
    assert changed.pk != row.pk
    assert env["o"].select_latest(row.source_id, row.semantic_key).status == "CONFLICT"
    assert not candidate(env, row).eligible and not candidate(env, changed).eligible
    row.refresh_from_db()
    assert row.as_of_date == date(2024, 1, 2)
    for sql in ["UPDATE market_observation SET as_of_date='2026-10-12'", "DELETE FROM market_rawmarketevidence"]:
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute(sql)


def test_latest_fallback_for_active_semantic_scope_and_ties_are_preserved(env):
    old = add(env, date(2020, 1, 2))
    newer = add(env, date(2020, 1, 3))
    env["r"].activate_scope("test-owner", newer.source_id, newer.semantic_key, "current holding")
    assert candidate(env, old).eligible
    assert candidate(env, newer).reason == "LATEST_ACCEPTED_FALLBACK"
    assert newer.as_of_date == date(2020, 1, 3)


@pytest.mark.parametrize("kind", ["CURRENT_CALCULATION", "REQUIRED_HISTORY_WINDOW", "LATEST_ACCEPTED_FALLBACK",
    "UNRESOLVED_CONFLICT", "SOURCE_VALIDATION", "EXPLICIT_HISTORICAL_EVIDENCE"])
def test_E_each_pin_class_overrides_age_even_with_expiry(env, kind):
    row = add(env)
    pin = env["r"].pin_inputs("test-owner", "artifact-v1", [row.pk], pin_class=kind,
        reason="actual normalized replay dependency", durable=True, expires_at=NOW-timedelta(days=1))
    assert not candidate(env, row).eligible
    env["r"].release_pin_group(pin, "test-owner", "owner explicitly retired artifact", env["owners"])
    assert candidate(env, row).eligible
    assert env["m"].PinRelease.objects.count() == 1


def test_active_owner_unknown_owner_and_second_owner_prevent_release_or_gc(env):
    row = add(env)
    group = env["r"].pin_inputs("test-owner", "run", [row.pk], pin_class="CURRENT_CALCULATION",
                              reason="in flight", durable=False)
    env["owners"].register("test-owner", lambda reference: True)
    with pytest.raises(ValueError):
        env["r"].release_pin_group(group, "test-owner", "expiry", env["owners"])
    env["owners"].register("test-owner", lambda reference: None)
    assert candidate(env, row).reason == "UNKNOWN_OWNER"
    env["owners"].register("test-owner", lambda reference: False)
    env["owners"].register("second-owner", lambda reference: False)
    env["r"].pin_inputs("second-owner", "history", [row.pk], pin_class="EXPLICIT_HISTORICAL_EVIDENCE",
                        reason="second dependency", durable=True)
    env["r"].release_pin_group(group, "test-owner", "retired", env["owners"])
    assert not candidate(env, row).eligible


def test_undeclared_owner_generation_integrity_and_unconfigured_policy_fail_closed(env):
    row = add(env)
    for field in ["integrity_ok", "migration_complete", "protection_complete"]:
        env["m"].MarketState.objects.filter(pk=1).update(**{field: False})
        assert not candidate(env, row).eligible
        env["m"].MarketState.objects.filter(pk=1).update(**{field: True})
    env["m"].ProtectionOwner.objects.create(name="unknown", version="v1")
    assert candidate(env, row).reason == "UNKNOWN_OWNER"
    env["owners"].register("unknown", lambda reference: False)
    decision = candidate(env, row)
    add(env, date(2020, 2, 2))
    assert env["service"].delete_observation(decision) is False
    env["m"].MarketState.objects.filter(pk=1).update(policy=None)
    assert candidate(env, row).reason == "INVALID_POLICY"


def test_invalid_policy_cannot_be_configured_and_policy_is_independent_from_strategy(env):
    from pam.strategy.models import StrategyVersion
    before = StrategyVersion.objects.count()
    for values in [dict(observation_days=0), dict(raw_body_days=-1), dict(timezone="Unknown/Nowhere"),
                   dict(date_basis="fetched_at"), dict(calendar="UNKNOWN"), dict(cadence="EVERY_SECOND")]:
        with pytest.raises(ValueError):
            env["r"].configure_policy(env["r"].Policy(version=str(uuid4()), **values))
    assert StrategyVersion.objects.count() == before


def test_window_boundary_sample_and_backup_read_lease_override_aggressive_policy(env):
    row = add(env)
    group = env["r"].declare_window("test-owner", "calculator-v1", row.source_id, row.semantic_key,
        date(2020, 1, 1), date(2020, 2, 1), "calendar-v1", [row.pk], required_complete=True)
    assert candidate(env, row).reason == "REQUIRED_HISTORY_WINDOW"
    env["r"].release_pin_group(group, "test-owner", "window retired", env["owners"])
    with env["r"].read_lease("test-owner", "backup-v1", [row.pk], env["owners"], require_body=True):
        assert not candidate(env, row).eligible
        assert not env["service"].body_candidate(row.evidence.body_id, NOW).eligible
    assert candidate(env, row).eligible


def test_G_body_prune_keeps_immutable_metadata_and_normalized_observation(env):
    row = add(env)
    body_id = row.evidence.body_id
    decision = env["service"].body_candidate(body_id, NOW)
    assert decision.eligible
    assert env["service"].prune_body(decision)
    body = env["m"].RawBody.objects.get(pk=body_id)
    assert body.availability == "PRUNED" and body.prune_intent is not None
    assert not env["store"].path(body_id).exists()
    assert env["m"].Observation.objects.get(pk=row.pk).payload["unit_nav"] == "1"
    assert env["m"].RawMarketEvidence.objects.get(pk=row.evidence_id).content_hash == body_id
    assert not env["service"].body_candidate(body_id, NOW).eligible


@pytest.mark.parametrize("protection", ["retained-reference", "body-pin", "unparsed", "recent"])
def test_H_shared_body_any_reference_pin_unparsed_or_recent_evidence_protects(env, protection):
    first = add(env)
    body = b"official-fixture"
    if protection == "retained-reference":
        second = add(env, date(2020, 2, 2), body=body, body_required=True)
        assert second.evidence.body_id == first.evidence.body_id
    elif protection == "body-pin":
        env["r"].pin_inputs("test-owner", "parser-evidence", [first.pk], pin_class="SOURCE_VALIDATION",
                            reason="raw semantic proof", durable=True, require_body=True)
    elif protection == "unparsed":
        add(env, date(2020, 2, 2), body=body, parsed=False)
    else:
        env["e"].archive(env["source"], env["store"], body, fetched_at=NOW,
            mime_type="text/xml", request_path="/fixture", parser_version="v1", as_of_date=date(2020, 2, 2))
    assert not env["service"].body_candidate(first.evidence.body_id, NOW).eligible
    assert env["store"].path(first.evidence.body_id).exists()


def test_raw_sql_and_illegal_body_transition_cannot_bypass_service(env):
    row = add(env)
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("UPDATE market_rawbody SET availability='PRUNED'")
    foreign = sqlite3.connect(env["db"])
    try:
        with pytest.raises(sqlite3.OperationalError):
            foreign.execute("DELETE FROM market_observation")
    finally:
        foreign.close()


def test_present_missing_and_hash_corruption_fail_integrity_and_never_become_pruned(env):
    row = add(env)
    path = env["store"].path(row.evidence.body_id)
    decision = env["service"].body_candidate(row.evidence.body_id, NOW)
    path.write_bytes(b"corrupted")
    with pytest.raises(ValueError):
        env["service"].prune_body(decision)
    row.evidence.body.refresh_from_db()
    assert row.evidence.body.availability == "PRESENT"
    path.unlink()
    with pytest.raises(ValueError):
        env["store"].read(row.evidence.body_id)


def test_atomic_archive_failure_cannot_create_evidence_reference(env, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("synthetic disk full")
    monkeypatch.setattr(env["store"], "write", fail)
    with pytest.raises(OSError):
        add(env)
    assert env["m"].RawMarketEvidence.objects.count() == 0


def test_hash_paths_reject_traversal_link_reparse_and_hardlink(env, tmp_path):
    for bad in ["../outside", "a" * 63, "A" * 64, "C:/outside"]:
        with pytest.raises(ValueError):
            env["store"].path(bad)
    row = add(env)
    target = env["store"].path(row.evidence.body_id)
    outside = tmp_path / "outside"
    outside.write_bytes(b"official-fixture")
    target.unlink()
    import os
    os.link(outside, target)
    with pytest.raises(ValueError):
        env["service"].prune_body(env["service"].body_candidate(row.evidence.body_id, NOW))
    assert outside.exists() and outside.read_bytes() == b"official-fixture"
    target.unlink()
    shutil.rmtree(target.parent)
    if os.name == "nt":
        # Native junctions need no elevated Windows symlink privilege.
        import subprocess
        result = subprocess.run(["powershell", "-NoProfile", "-Command",
            "New-Item -ItemType Junction -Path $env:PAM_TEST_JUNCTION -Target $env:PAM_TEST_TARGET | Out-Null"],
            env={**os.environ, "PAM_TEST_JUNCTION": str(target.parent), "PAM_TEST_TARGET": str(tmp_path)},
            capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    else:
        target.parent.symlink_to(tmp_path, target_is_directory=True)
        assert target.parent.is_symlink()
    try:
        with pytest.raises(ValueError):
            env["store"].path(row.evidence.body_id)
    finally:
        if os.name == "nt":
            os.rmdir(target.parent)
        else:
            target.parent.unlink()


def test_ordinary_caller_cannot_remove_controlled_body_or_release_pin(env):
    row = add(env)
    group = env["r"].pin_inputs("test-owner", "current", [row.pk], pin_class="CURRENT_CALCULATION",
                              reason="still required", durable=False)
    with pytest.raises(PermissionError):
        env["store"]._remove(row.evidence.body_id)
    assert env["store"].path(row.evidence.body_id).exists()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO market_pinrelease ("group",owner_id,reason,released_at) VALUES (%s,%s,%s,%s)',
                [group.hex, "test-owner", "unauthorized expiry", NOW])
    assert not candidate(env, row).eligible


def test_core_generation_and_new_pin_invalidate_preselected_candidate(env):
    from pam.core.transactions import bump_generation
    row = add(env)
    selected = candidate(env, row)
    bump_generation()
    assert not env["service"].delete_observation(selected)
    selected = candidate(env, row)
    env["r"].pin_inputs("test-owner", "history", [row.pk], pin_class="EXPLICIT_HISTORICAL_EVIDENCE",
                        reason="new history publication", durable=True)
    assert not env["service"].delete_observation(selected)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()


def test_policy_category_override_and_universe_safety_basis(env):
    row = add(env, date(2024, 10, 11))
    env["r"].configure_policy(env["r"].Policy(version="overrides-v2", observation_overrides={"nav": 800}))
    assert not candidate(env, row).eligible
    policy = env["r"].Policy(version="v1")
    assert env["r"].universe_eligible(policy, NOW, superseded_at=date(2025, 10, 11),
                                     current=False, referenced=False, pinned=False, known=True)
    for overrides in [dict(superseded_at=date(2025, 10, 12)), dict(current=True), dict(referenced=True),
                      dict(pinned=True), dict(known=False), dict(superseded_at=None)]:
        values = dict(superseded_at=date(2025, 10, 11), current=False, referenced=False, pinned=False, known=True)
        assert not env["r"].universe_eligible(policy, NOW, **(values | overrides))


def test_body_shared_source_metadata_and_dedup_do_not_merge_provenance(env):
    row = add(env)
    from pam.market.registry import SourceSpec, register_source
    second_source = register_source(SourceSpec("fixture-second", "v1", "www.ecb.europa.eu", ("/fixture",),
        ("text/xml",), 4096, "FIXTURE_ONLY", 1, "calendar-v1", "Asia/Shanghai"))
    second = env["e"].archive(second_source, env["store"], b"official-fixture", fetched_at=NOW,
        mime_type="text/xml", request_path="/fixture", parser_version="v2", as_of_date=date(2024, 1, 2))
    assert row.evidence_id != second.pk and row.evidence.source_id != second.source_id
    assert row.evidence.body_id == second.body_id
    assert env["m"].RawBody.objects.count() == 1
    assert not env["service"].body_candidate(second.body_id, NOW).eligible


def test_body_pruning_blocks_new_reference_and_same_hash_collector(env, monkeypatch):
    row = add(env)
    decision = env["service"].body_candidate(row.evidence.body_id, NOW)
    remove = env["store"]._remove
    def verify_transition(identity):
        assert env["m"].RawBody.objects.get(pk=identity).availability == "PRUNING"
        with pytest.raises(ValueError):
            env["store"].read(identity)
        with pytest.raises(ValueError):
            env["r"].pin_inputs("test-owner", "read", [row.pk], pin_class="SOURCE_VALIDATION",
                                reason="requires raw semantics", durable=False, require_body=True)
        with pytest.raises(ValueError):
            add(env, date(2020, 2, 2))
        remove(identity)
    monkeypatch.setattr(env["store"], "_remove", verify_transition)
    assert env["service"].prune_body(decision)
    restored = add(env, date(2020, 3, 3))
    restored.evidence.body.refresh_from_db()
    assert restored.evidence.body.availability == "PRESENT"
    assert env["store"].read(restored.evidence.body_id) == b"official-fixture"


def test_body_cutoff_exact_boundary_is_retained_and_observation_survives_independently(env):
    row = add(env)
    cutoff = env["r"].Policy(version="v1").cutoff(NOW, "body")
    env["e"].archive(env["source"], env["store"], b"official-fixture",
        fetched_at=datetime.combine(cutoff, datetime.min.time(), tzinfo=timezone.utc), mime_type="text/xml",
        request_path="/fixture", parser_version="v1", as_of_date=date(2020, 1, 2))
    assert not env["service"].body_candidate(row.evidence.body_id, NOW).eligible
    assert candidate(env, row).eligible


def test_malformed_scope_cannot_silently_drop_unknown_dependencies(env):
    row = add(env)
    with pytest.raises(ValueError):
        env["r"].activate_scope("test-owner", row.source_id, '["nav","X"]', "incomplete holding identity")
    with connection.cursor() as cursor:
        cursor.execute('INSERT INTO market_activescope (id,owner_id,source_id,semantic_key,reference) VALUES (%s,%s,%s,%s,%s)',
            [uuid4().hex, "test-owner", row.source_id.hex, '["nav","X"]', "legacy unknown schema"])
    assert candidate(env, row).reason == "UNKNOWN_REFERENCE"


def test_access_parse_and_new_data_success_are_recorded_separately(env):
    row = add(env, date(2024, 1, 2))
    first = env["o"].record_attempt(env["source"], access_success=True, evidence=row.evidence)
    repeat = env["o"].record_attempt(env["source"], access_success=True, evidence=row.evidence)
    failure = env["o"].record_attempt(env["source"], access_success=False)
    assert first.parse_success and first.new_data_date == date(2024, 1, 2)
    assert repeat.access_success and repeat.parse_success and repeat.new_data_date is None
    assert not failure.access_success and not failure.parse_success and failure.new_data_date is None
    assert {first.validation_status, repeat.validation_status, failure.validation_status} == {"NOT_VALIDATED"}
    assert env["o"].last_success_data_date(env["source"].pk) == date(2024, 1, 2)


def test_generation_overflow_rolls_back_new_market_insert(env):
    add(env)
    env["m"].MarketState.objects.filter(pk=1).update(data_generation=9223372036854775807)
    before = env["m"].RawMarketEvidence.objects.count()
    with pytest.raises(IntegrityError):
        add(env, date(2020, 3, 3))
    assert env["m"].RawMarketEvidence.objects.count() == before


def clone_sql(env, row, payload, **overrides):
    """An anomalous legacy/raw-SQL insert must not become a cleanup authorization."""
    import hashlib
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM market_observation WHERE id=%s", [row.pk.hex])
        columns = [column[0] for column in cursor.description]
        values = dict(zip(columns, cursor.fetchone()))
        values.update(id=uuid4().hex, payload=env["c"].canonical(payload),
            payload_hash=hashlib.sha256(env["c"].canonical(payload).encode()).hexdigest(),
            semantic_key=env["c"].from_payload(row.kind, payload).semantic_key().serialize())
        values.update(overrides)
        cursor.execute("INSERT INTO market_observation (" + ",".join('"' + name + '"' for name in columns)
                       + ") VALUES (" + ",".join(["%s"] * len(columns)) + ")", [values[name] for name in columns])
    return env["m"].Observation.objects.get(pk=values["id"])


def persisted_pin(env, row, kind, identity, scope=None, **overrides):
    values = dict(group=uuid4(), owner_id="test-owner", reference="artifact", reason="isolated regression",
        target_kind=kind, target_identity=identity, scope=scope or {}, durable=True,
        pin_class="EXPLICIT_HISTORICAL_EVIDENCE" if kind == "observation" else "REQUIRED_HISTORY_WINDOW",
        policy_version=env["policy"].version,
        protection_version=env["m"].MarketState.objects.get(pk=1).protection_generation)
    return env["m"].RetentionPin.objects.create(**(values | overrides))


@pytest.mark.parametrize("env", [False], indirect=True)
def test_review_default_coverage_is_undeclared_and_cannot_delete_or_prune(env):
    row = add(env)
    assert not env["m"].MarketState.objects.get(pk=1).protection_complete
    selected = candidate(env, row)
    body = env["service"].body_candidate(row.evidence.body_id, NOW)
    assert selected.reason == body.reason == "INCOMPLETE_PROTECTION_OR_INTEGRITY"
    assert not env["service"].delete_observation(selected)
    assert not env["service"].prune_body(body)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()
    assert env["store"].read(row.evidence.body_id) == b"official-fixture"


@pytest.mark.parametrize("value", [1.25, "1.2500"])
def test_review_noncanonical_payload_with_selfconsistent_hash_is_not_gc_eligible(env, value):
    row = add(env)
    bad = clone_sql(env, row, row.payload | {"instrument": "ANOMALOUS", "unit_nav": value})
    selected = candidate(env, bad)
    assert selected.reason == "INTEGRITY_UNKNOWN"
    assert not env["service"].delete_observation(selected)
    assert env["m"].Observation.objects.filter(pk=bad.pk).exists()


@pytest.mark.parametrize("form", ["hex", "canonical"])
def test_review_exact_pin_uuid_forms_preserve_persistent_replay_input(env, form):
    row = add(env)
    identity = row.pk.hex if form == "hex" else str(row.pk)
    pin = persisted_pin(env, row, "observation", identity)
    selected = candidate(env, row)
    assert selected.reason == "EXPLICIT_HISTORICAL_EVIDENCE"
    assert not env["service"].delete_observation(selected)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()
    assert env["m"].RetentionPin.objects.filter(pk=pin.pk).exists()


@pytest.mark.parametrize("change", [
    {"start": "2020-01-03", "end": "2020-01-01"},
    {"required_complete": "true"}, {"required_complete": 1}, {"required_complete": None},
    {"calendar_id": "unknown-calendar"},
])
def test_review_unknown_window_scope_never_authorizes_deletion(env, change):
    row = add(env)
    scope = dict(semantic_key=row.semantic_key, start="2020-01-03", end="2020-01-04",
                 calendar_id="calendar-v1", required_complete=True) | change
    persisted_pin(env, row, "window", str(row.source_id), scope)
    selected = candidate(env, row)
    assert selected.reason == "UNKNOWN_REFERENCE"
    assert not env["service"].delete_observation(selected)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()


def test_review_unknown_window_source_never_authorizes_deletion(env):
    row = add(env)
    scope = dict(semantic_key=row.semantic_key, start="2020-01-03", end="2020-01-04",
                 calendar_id="calendar-v1", required_complete=True)
    persisted_pin(env, row, "window", str(uuid4()), scope)
    selected = candidate(env, row)
    assert selected.reason == "UNKNOWN_REFERENCE"
    assert not env["service"].delete_observation(selected)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()


def test_review_window_source_uuid_hex_matches_exact_source(env):
    row = add(env)
    scope = dict(semantic_key=row.semantic_key, start="2020-01-01", end="2020-01-03",
                 calendar_id="calendar-v1", required_complete=True)
    persisted_pin(env, row, "window", row.source_id.hex, scope)
    selected = candidate(env, row)
    assert selected.reason == "REQUIRED_HISTORY_WINDOW"
    assert not env["service"].delete_observation(selected)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()


@pytest.mark.parametrize("anomaly", ["hash", "canonical"])
def test_review_integrity_unknown_normalized_row_preserves_shared_body(env, anomaly):
    row = add(env)
    payload = row.payload | {"instrument": "INTEGRITYBAD"}
    overrides = {"payload_hash": "0" * 64} if anomaly == "hash" else {}
    if anomaly == "canonical":
        payload["unit_nav"] = 1.25
    bad = clone_sql(env, row, payload, **overrides)
    assert candidate(env, bad).reason == "INTEGRITY_UNKNOWN"
    selected = env["service"].body_candidate(row.evidence.body_id, NOW)
    assert selected.reason == "INTEGRITY_UNKNOWN"
    assert not env["service"].prune_body(selected)
    assert env["store"].read(row.evidence.body_id) == b"official-fixture"
    row.evidence.body.refresh_from_db()
    assert row.evidence.body.availability == "PRESENT"


def test_review_normalized_only_replay_pin_does_not_require_raw_semantics(env):
    row = add(env)
    persisted_pin(env, row, "observation", row.pk.hex)
    assert not candidate(env, row).eligible
    selected = env["service"].body_candidate(row.evidence.body_id, NOW)
    assert selected.eligible
    assert env["service"].prune_body(selected)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()


@pytest.mark.parametrize("override", [
    {"policy_version": "UNKNOWN"}, {"protection_version": 10**12},
])
def test_review_unknown_pin_versions_never_authorize_deletion(env, override):
    row = add(env)
    scope = dict(semantic_key=row.semantic_key, start="2020-01-03", end="2020-01-04",
                 calendar_id="calendar-v1", required_complete=True)
    persisted_pin(env, row, "window", str(row.source_id), scope, **override)
    selected = candidate(env, row)
    assert selected.reason == "UNKNOWN_REFERENCE"
    assert not env["service"].delete_observation(selected)
    body = env["service"].body_candidate(row.evidence.body_id, NOW)
    assert not env["service"].prune_body(body)
    assert env["m"].Observation.objects.filter(pk=row.pk).exists()
    assert env["store"].read(row.evidence.body_id) == b"official-fixture"


def test_review_known_older_pin_versions_remain_valid_after_policy_change(env):
    row = add(env)
    persisted_pin(env, row, "observation", row.pk.hex)
    env["r"].configure_policy(env["r"].Policy(version="review-v2"))
    selected = candidate(env, row)
    assert selected.reason == "EXPLICIT_HISTORICAL_EVIDENCE"
    assert not env["service"].delete_observation(selected)
    assert env["service"].body_candidate(row.evidence.body_id, NOW).eligible


def test_review_parse_linked_integrity_unknown_protects_distinct_shared_evidence_body(env):
    row = add(env)
    bad = clone_sql(env, row, row.payload | {"instrument": "PARSEBAD"}, payload_hash="0" * 64)
    evidence = env["e"].archive(env["source"], env["store"], b"secondary-fixture",
        fetched_at=NOW-timedelta(days=200), mime_type="text/xml", request_path="/fixture",
        parser_version="fixture-v1", as_of_date=row.as_of_date)
    env["m"].EvidenceParse.objects.create(evidence=evidence, observation_identity=bad.pk)
    selected = env["service"].body_candidate(evidence.body_id, NOW)
    assert selected.reason == "INTEGRITY_UNKNOWN"
    assert not env["service"].prune_body(selected)
    assert env["store"].read(evidence.body_id) == b"secondary-fixture"
