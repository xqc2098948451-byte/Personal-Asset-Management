import os
import re
from threading import Event, Thread
from uuid import uuid4

import pytest


def test_postgresql_guard_inventory_rejects_changed_sqlite_source():
    from pam.core.postgresql_guards import _source_guards

    guards = _source_guards()
    assert len(guards) == 691
    with pytest.raises(ValueError, match="source trigger inventory differs"):
        _source_guards(guards[:-1])
    with pytest.raises(ValueError, match="source trigger inventory differs"):
        _source_guards((*guards[:-1], (*guards[-1][:2], guards[-1][2] + " SELECT 1")))


def test_postgresql_guard_inventory_rejects_different_sqlite_order(monkeypatch):
    from pam.core import postgresql_guards as guards

    ordered = tuple(sorted(guards._source_guards(),
                           key=lambda guard: (guard[1] not in guards.DATED_OUTCOME_GUARDS, guards._source_order()[guard[1]])))
    monkeypatch.setattr(guards, "_normal_source", lambda sql: sql)
    assert guards._source_guards(ordered) == guards._source_guards()
    with pytest.raises(ValueError, match="source trigger order differs"):
        guards._source_guards(tuple(reversed(ordered)))


def test_postgresql_guard_inventory_preserves_distinct_delete_authorization():
    from pam.core.postgresql_guards import _compiled_guards

    guards = {guard.name: guard for guard in _compiled_guards()}
    restricted = guards["market_bodyreference_no_delete"]
    assert (restricted.table, restricted.timing, restricted.event) == (
        "market_bodyreference", "BEFORE", "DELETE"
    )
    assert "pam_market_allowed('reference'," in restricted.body
    assert "RETENTION_ONLY_DELETE" in restricted.body
    assert "RETURN OLD" in restricted.body
    assert "RETENTION_ONLY_DELETE" not in guards["core_coreaudit_no_delete"].body


def test_bond_quote_side_guard_matches_native_jsonb_without_reparsing_rows():
    from pam.core.postgresql_guards import _compiled_guards

    guard = next(item for item in _compiled_guards() if item.name == 'market_bond_quote_side_guard')
    assert 'pg_catalog.jsonb_array_elements' in guard.body
    assert 'pam_guard_json_each' not in guard.body
    assert 'p.value)::json' not in guard.body
    assert "jsonb_typeof(p.value->'price') = 'string'" in guard.body
    assert "p.value->'provenance'" in guard.body
    assert 'INVALID_WU017_SIDE' in guard.body


def test_asset_removal_guard_revisions_keep_the_installed_trigger_function_bindings():
    from pam.core.postgresql_guards import _compiled_guards, asset_removal_source

    revised = asset_removal_source()
    old = {guard.name: guard for guard in _compiled_guards() if guard.name in revised}
    new = {guard.name: guard for guard in _compiled_guards(True) if guard.name in revised}
    assert len(old) == len(new) == 4
    for name, guard in old.items():
        replacement = new[name]
        assert replacement.body != guard.body
        assert (replacement.trigger_name, replacement.function) == (guard.trigger_name, guard.function)


def test_asset_removal_history_is_readable_via_the_monitor_catalog():
    from unittest.mock import MagicMock

    from pam.config.trial_monitor import _PostgreSQLCatalog
    from pam.core.postgresql_guards import ASSET_REMOVAL_MIGRATION, _asset_removal_migrated

    raw = MagicMock()
    cursor = raw.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [(True,), (True,)]
    assert _asset_removal_migrated(_PostgreSQLCatalog(raw))
    assert cursor.execute.call_args.args[1] == ASSET_REMOVAL_MIGRATION


def test_cash_account_settlement_guard_stage_keeps_all_installed_identities():
    from pam.core.postgresql_guards import _compiled_guards, _trigger_inventory, cash_account_settlement_source

    before, after = _compiled_guards(True), _compiled_guards(True, True)
    assert len(before) == len(after) == 691
    assert _trigger_inventory(before) == _trigger_inventory(after)
    assert {previous.name for previous, current in zip(before, after, strict=True)
            if previous.body != current.body} == set(cash_account_settlement_source())


def test_postgresql_guard_catalog_compiles_without_initializing_the_orm():
    from hashlib import sha256
    from pathlib import Path
    import subprocess
    import sys

    from pam.core.postgresql_guards import _legacy_financial_guard

    legacy = _legacy_financial_guard()
    assert legacy.function == 'pam_guard_rule_' + sha256(legacy.body.encode()).hexdigest()[:24]
    env = dict(os.environ)
    env.pop('DJANGO_SETTINGS_MODULE', None)
    subprocess.run([sys.executable, '-B', '-c',
                    'from django.apps import apps\n'
                    'from pam.core.postgresql_guards import _compiled_guards, _functions\n'
                    'assert not apps.ready\n'
                    '_functions(_compiled_guards(True))\n'
                    'assert not apps.ready'],
                   cwd=Path(__file__).resolve().parents[2], env=env, check=True)


def test_financial_date_migration_loads_its_predecessor_from_the_role_package(settings, monkeypatch):
    from importlib import import_module
    import sys
    from types import ModuleType

    from pam.core import postgresql_guards as guards

    regular = import_module('pam.accounts.migrations')
    alias = ModuleType('pam_dca_migrations')
    alias.__path__ = list(regular.__path__)
    monkeypatch.setitem(sys.modules, alias.__name__, alias)
    monkeypatch.setattr(regular, '__path__', [])
    monkeypatch.delitem(sys.modules, 'pam.accounts.migrations.0017_financial_state', raising=False)
    settings.MIGRATION_MODULES = {**settings.MIGRATION_MODULES, 'accounts': alias.__name__}

    prior = import_module('.0017_financial_state', package=alias.__name__)
    correction = import_module('.0020_financial_date_correction', package=alias.__name__)
    assert correction.OLD_SQL == prior.Migration.operations[-1].sql
    legacy = guards._legacy_financial_guard.__wrapped__()
    assert legacy.body == guards._compile(correction.TABLE, correction.NAME,
                                         guards._normal_source(correction.OLD_SQL)).body


def test_chinabond_bank_guard_revision_preserves_native_catalog_and_bank_pairs():
    from pam.core.postgresql_guards import BOND_BANK_GUARDS, _compiled_guards, _trigger_inventory
    from pam.market.official_profiles import QUOTE_SOURCE_PROFILES

    before = _compiled_guards(True, True)
    after = _compiled_guards(True, True, True)
    assert (len(before), len(after)) == (691, 696)
    prior_inventory, current_inventory = _trigger_inventory(before), _trigger_inventory(after)
    assert {key: current_inventory[key] for key in prior_inventory} == prior_inventory
    prior = {guard.name: guard.body for guard in before}
    assert {guard.name for guard in after if guard.name in prior and guard.body != prior[guard.name]} == BOND_BANK_GUARDS
    snapshot = next(guard for guard in after if guard.name == 'market_bond_quote_snapshot_guard')
    for source_id, profile in QUOTE_SOURCE_PROFILES.items():
        assert f"WHEN '{source_id}' THEN '{profile.profile_id}'" in snapshot.body
    assert "ARRAY['source_binding', '0']::text[]))=s.identifier" in snapshot.body


def test_chinabond_bank_guard_catalog_matches_migrated_sqlite(request):
    from django.db import connection
    from pam.core.postgresql_guards import _source_guards

    if connection.vendor != 'sqlite':
        pytest.skip('Inspect the migrated SQLite trigger catalog')
    request.getfixturevalue('strategy_disk')
    with connection.cursor() as cursor:
        cursor.execute("SELECT tbl_name, name, sql FROM sqlite_master WHERE type='trigger' ORDER BY rowid DESC")
        triggers = cursor.fetchall()
    assert len(_source_guards(triggers, asset_removal=True, cash_account_settlement=True, bond_bank=True)) == 696


@pytest.fixture
def postgresql_lab():
    """Connect to a dedicated, initialized PostgreSQL 16 guard rehearsal."""
    from django.conf import settings

    runtime = settings.DATABASES["default"]
    if runtime["ENGINE"] == "django.db.backends.postgresql":
        from django.db import connections

        # Use Django's PostgreSQL connection parameters when the rehearsal is selected.
        parameters = connections["default"].get_connection_params()
        # pytest-django may already have switched the ORM to its test clone.
        parameters["dbname"] = runtime["TEST"].get("TEMPLATE") or parameters["dbname"]
        name, user, port = parameters["dbname"], parameters["user"], parameters["port"]
    else:
        from pam.config.postgresql_connection import loopback_database

        name = os.environ.get("PAM_TEST_PG_DATABASE") or os.environ.get("PAM_TEST_POSTGRESQL_GUARD_DB")
        user = os.environ.get("PAM_TEST_PG_USER", "pam_lab")
        port = os.environ.get("PAM_TEST_PG_PORT") or os.environ.get("PAM_TEST_POSTGRESQL_GUARD_PORT", "55432")
        local = loopback_database(name, user, os.environ.get("PAM_TEST_PG_PASSWORD", ""), port)
        parameters = dict(dbname=name, user=user, password=local["PASSWORD"], host=local["HOST"],
                          port=port, **local["OPTIONS"])
    if not name:
        pytest.skip("Set PAM_TEST_PG_DATABASE to a prepared loopback guard rehearsal database")
    if (not re.fullmatch(r"pam_rehearsal_guard_[a-z0-9_]{1,26}", name)
            or parameters["host"] != "127.0.0.1"
            or not re.fullmatch(r"[0-9]{1,5}", str(port)) or not 1 <= int(port) <= 65535):
        pytest.fail("Use a dedicated PostgreSQL guard rehearsal database")
    import psycopg

    def open_lab():
        connection = psycopg.connect(**parameters, autocommit=True)
        identity = connection.execute("""
            SELECT host(inet_server_addr()), inet_server_port(), current_database(), current_user
        """).fetchone()
        if identity != ("127.0.0.1", int(port), name, user) or connection.info.server_version // 10000 != 16:
            connection.close()
            pytest.fail("Unexpected PostgreSQL 16 guard rehearsal database identity")
        return connection

    return open_lab


def test_postgresql_financial_date_correction_respects_beijing_day_and_effective_floor(postgresql_lab):
    from psycopg.errors import CheckViolation

    with postgresql_lab() as database, database.transaction(force_rollback=True):
        owner = database.execute("""INSERT INTO auth_user (username,password,is_superuser,first_name,last_name,
            email,is_staff,is_active,date_joined) VALUES (%s,'!',false,'','','',false,true,now()) RETURNING id""",
            ['financial-date-' + uuid4().hex]).fetchone()[0]
        def insert(previous, generation, day):
            identity = uuid4()
            with database.transaction():
                database.execute("""INSERT INTO accounts_financialstaterevision (id, owner_id, previous_revision_id,
                    published_generation, as_of_date, created_at, idempotency_key, payload, content_hash)
                    VALUES (%s,%s,%s,%s,%s,'2026-11-21T16:01:00Z',%s,'{}',%s)""",
                    [identity, owner, previous, generation, day, str(identity), '0' * 64])
            return identity
        previous = insert(None, 1, '2026-11-10')
        wrong = insert(previous, 2, '2027-01-01')
        for invalid in ('2026-11-09', '2026-11-23'):
            with pytest.raises(CheckViolation, match='financial state chain differs'):
                insert(wrong, 3, invalid)
        insert(wrong, 3, '2026-11-22')


def test_postgresql_rejects_bound_salary_without_cash_revision(postgresql_lab):
    from psycopg.errors import CheckViolation

    with postgresql_lab() as database, database.transaction(force_rollback=True):
        if not database.execute("SELECT 1 FROM django_migrations WHERE name='0023_cash_account_settlements' "
                                "AND app='accounts'").fetchone():
            pytest.skip('The prepared PostgreSQL lab predates accounts.0023')
        owner = database.execute("""INSERT INTO auth_user (username,password,is_superuser,first_name,last_name,
            email,is_staff,is_active,date_joined) VALUES (%s,'!',false,'','','',false,true,now()) RETURNING id""",
            ['cash-payment-' + uuid4().hex]).fetchone()[0]
        with pytest.raises(CheckViolation, match='INVALID_CASHFLOW_EVENT'), database.transaction():
            database.execute("""INSERT INTO accounts_cashflowevent (id, owner_id, kind, as_of_date,
                amount_minor, idempotency_key, request_hash, published_generation, created_at, deduplication_key)
                VALUES (%s,%s,'SALARY','2026-11-22',100,%s,%s,1,now(),'salary:2026-11')""",
                [uuid4(), owner, 'payment:' + 'a' * 64, '0' * 64])


def test_postgresql_immutable_evidence_rejects_truncate(postgresql_lab):
    from psycopg.errors import CheckViolation

    with postgresql_lab() as connection:
        with connection.transaction(force_rollback=True):
            with pytest.raises(CheckViolation, match="PROTECTED_TABLE_TRUNCATE"):
                connection.execute("TRUNCATE core_apimutationreceipt")


def test_postgresql_cross_feed_cooldown_rechecks_after_writer_commits(postgresql_lab):
    import psycopg

    statement = """
        INSERT INTO market_intradayreferenceattempt (id, feed_key, slot_at, claimed_at, token, host, request_url)
        VALUES (%s, %s, %s, %s, %s, %s, 'https://guard-lab.test/')
    """
    # Each explicit run uses a fresh host and slot in its dedicated disposable fixture.
    # The first valid attempt must commit for the competing transaction to observe it.
    host = f"guard-{uuid4().hex}.test"
    from datetime import datetime, timedelta, timezone

    with postgresql_lab() as first, postgresql_lab() as second:
        last = first.execute("SELECT max(slot_at) FROM market_intradayreferenceattempt").fetchone()[0]
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        slot = max(now, last + timedelta(hours=1)) if last else now
        def parameters(feed, delay):
            return uuid4(), feed, slot, slot + timedelta(seconds=delay), uuid4(), host

        started, finished = Event(), Event()
        competing_error = []
        second.execute("SET statement_timeout TO '4s'")

        def competing_attempt():
            started.set()
            try:
                second.execute(statement, parameters("NASDAQ100", 5))
            except psycopg.Error as error:
                competing_error.append((error.sqlstate, error.diag.message_primary))
            finally:
                finished.set()

        with first.transaction():
            first.execute(statement, parameters("SP500", 0))
            competitor = Thread(target=competing_attempt)
            competitor.start()
            assert started.wait(2)
            assert not finished.wait(0.15)
        competitor.join(5)
        assert not competitor.is_alive()
        assert competing_error == [("23514", "INVALID_INTRADAY_ATTEMPT")]
        first.execute(statement, parameters("XAU_CFD", 35))
