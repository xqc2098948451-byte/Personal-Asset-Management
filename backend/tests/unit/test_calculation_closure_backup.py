"""UDR-015 archive contracts, without encryption, live restore, or source HTTP."""
from copy import deepcopy
from datetime import date, datetime, timezone
import json
import sqlite3
from uuid import UUID, uuid4
from types import SimpleNamespace

import pytest
from django.db import connection

from tests.market.test_yield_store import actual_bundle, CAPTURED


def _empty(contract):
    return {table: {'columns': list(columns), 'rows': []} for table, columns in contract.TABLES.items()}


def test_new_public_table_is_optional_only_as_a_complete_historical_market_prefix():
    from pam.backup import split_all_sources_contract as market
    assert 'market_yieldbenchmarksnapshot' in market.TABLES, 'Public yield bundle is not archived'
    tables = _empty(market)
    market.validate_tables(tables)
    legacy = deepcopy(tables)
    for table in (*market.GOLD_DATA_TABLES, *market.CALENDAR_TABLES, *market.DIVIDEND_DATA_TABLES,
                  *market.DIVIDEND_RETURN_TABLES, *market.FUND_RETURN_TABLES, *market.PRODUCT_SUMMARY_TABLES,
                  'market_intradayreferencesnapshot'):
        legacy.pop(table)
    del legacy['market_fundfeesnapshot']
    del legacy['market_dailyreferencesnapshot']
    del legacy['market_yieldbenchmarksnapshot']
    market.validate_tables(legacy)
    del tables['market_funddisclosure']
    from pam.backup.restore import RestoreInvalid
    with pytest.raises(RestoreInvalid):
        market.validate_tables(tables)


def test_yield_runtime_attempts_are_audit_only_and_do_not_become_restored_opportunities():
    from pam.backup import split_all_sources_contract as market, split_contract as personal
    expected = {'market_yieldcollectionattempt', 'market_yieldwirereceipt', 'market_yieldcollectionresult'}
    assert expected <= set(market.AUDIT_ONLY)
    assert expected.isdisjoint(market.TABLES)
    assert expected.isdisjoint(personal.TABLES)


def test_personal_events_have_closed_columns_and_old_archives_remain_absent():
    from pam.backup import split_contract as personal
    assert 'accounts_cashflowevent' in personal.TABLES, 'Personal cashflow events are not archived'
    tables = _empty(personal)
    personal.validate_tables(tables)
    del tables['accounts_investmentresolution']
    del tables['accounts_financialstaterevision']
    del tables['accounts_investmentsettlement']
    del tables['accounts_cashflowevent']
    del tables['accounts_fundcalculationcheck']
    personal.validate_tables(tables)
    assert 'accounts_cashflowevent' not in tables  # No synthetic baseline or empty replacement table.


def test_archive_yield_clean_revalidates_raw_five_curve_bundle_without_live_db(django_db_blocker):
    from pam.backup import split_all_sources_contract as market
    from pam.backup.restore import RestoreInvalid
    from pam.market.yield_store import build_bundle_payload, digest
    assert 'market_yieldbenchmarksnapshot' in market.TABLES, 'Public yield bundle is not archived'
    tables = _empty(market)
    payload = build_bundle_payload(*actual_bundle())
    row = [uuid4().hex, '2026-11-02', json.dumps(payload), digest(payload), CAPTURED.isoformat()]
    tables['market_yieldbenchmarksnapshot']['rows'] = [row]
    with django_db_blocker.block():
        market.validate_semantics(tables, datetime(2026, 11, 3, 12, tzinfo=timezone.utc).isoformat())
        tampered = deepcopy(tables)
        data = json.loads(tampered['market_yieldbenchmarksnapshot']['rows'][0][2])
        data['captures'][0]['raw_body'] = data['captures'][0]['raw_body'].replace('1.1644', '1.2644', 1)
        tampered['market_yieldbenchmarksnapshot']['rows'][0][2] = json.dumps(data)
        with pytest.raises(RestoreInvalid):
            market.validate_semantics(tampered, datetime(2026, 11, 3, 12, tzinfo=timezone.utc).isoformat())


def test_archive_yield_after_snapshot_cutoff_is_rejected(django_db_blocker):
    from pam.backup import split_all_sources_contract as market
    from pam.backup.restore import RestoreInvalid
    from pam.market.yield_store import build_bundle_payload, digest
    assert 'market_yieldbenchmarksnapshot' in market.TABLES, 'Public yield bundle is not archived'
    payload = build_bundle_payload(*actual_bundle())
    tables = _empty(market)
    tables['market_yieldbenchmarksnapshot']['rows'] = [[uuid4().hex, '2026-11-02', json.dumps(payload),
        digest(payload), CAPTURED.isoformat()]]
    with django_db_blocker.block(), pytest.raises(RestoreInvalid):
        market.validate_semantics(tables, datetime(2026, 11, 3, 9, tzinfo=timezone.utc).isoformat())


@pytest.fixture
def closure_archive(strategy_owner):
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import bump_generation, run_short_write
    from pam.market.models import MarketState
    from pam.market.yield_store import publish_bundle
    from pam.market.retention import OwnerRegistry
    from pam.calculation.inputs import capture_inputs
    from pam.strategy.models import StrategyVersion
    from pam.backup import split_contract as personal
    def event():
        generation = bump_generation()
        return CashflowEvent.objects.create(owner=strategy_owner, kind='BASELINE', as_of_date=date(2026, 11, 2),
            amount_minor=120000, idempotency_key='archive-baseline', request_hash='a' * 64,
            published_generation=generation, created_at=CAPTURED)
    baseline = run_short_write(event)
    def income():
        generation = bump_generation()
        return CashflowEvent.objects.create(owner=strategy_owner, kind='INCOME', as_of_date=date(2026, 11, 3),
            amount_minor=10000, idempotency_key='archive-income', request_hash='b' * 64,
            published_generation=generation, created_at=CAPTURED)
    run_short_write(income)
    from pam.market.yield_models import YieldCollectionAttempt, YieldWireReceipt, YieldCollectionResult
    from pam.market.yield_store import METADATA_URL
    claimed = CAPTURED.replace(hour=9, minute=15)
    attempt = YieldCollectionAttempt.objects.create(local_date=date(2026, 11, 3), claimed_at=claimed)
    YieldWireReceipt.objects.create(attempt=attempt, sequence=1, request_url=METADATA_URL,
        claimed_at=claimed.replace(second=5))
    YieldCollectionResult.objects.create(attempt=attempt, status='FAILED', reason='YIELD_COLLECTION_FAILED',
        request_count=1, completed_at=claimed.replace(second=6))
    first = publish_bundle(*actual_bundle(), captured_at=CAPTURED)
    metadata, captures = actual_bundle()
    url, raw = captures[0]
    captures[0] = (url, raw.replace(b'>1.1644<', b'>1.2644<', 1))
    omitted = publish_bundle(metadata, captures, captured_at=CAPTURED.replace(hour=11))
    captures[0] = (url, raw.replace(b'>1.1644<', b'>1.3644<', 1))
    latest = publish_bundle(metadata, captures, captured_at=CAPTURED.replace(hour=12))
    capture = capture_inputs(owner_id=strategy_owner.pk, strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        valuation_date=date(2026, 11, 3), valuation_at=CAPTURED.replace(hour=13), owners=OwnerRegistry(),
        data_status='FRESH', calculation_closure_enabled=True, yield_benchmark_id=first.pk)
    MarketState.objects.filter(pk=1).update(integrity_ok=True, migration_complete=True, protection_complete=True)
    with sqlite3.connect(connection.settings_dict['NAME']) as database:
        tables = personal.projection(database)
    return dict(tables=tables, baseline=baseline, first=first, omitted=omitted, latest=latest,
                capture=capture, path=connection.settings_dict['NAME'])


def test_personal_projection_keeps_all_events_and_market_keeps_latest_plus_captured_bundle(closure_archive):
    from pam.backup import split_all_sources_contract as market, split_contract as personal
    e = closure_archive
    assert len(e['tables'].get('accounts_cashflowevent', {}).get('rows', [])) == 2
    with sqlite3.connect(e['path']) as database:
        tables, vector, exceptions, audit = market.select_projection(database, CAPTURED.replace(hour=14).isoformat(), e['tables'])
        from pam.backup.split_market import _snapshot_contract, _validate_projection
        assert _snapshot_contract(database).SCHEMA_VERSION == 2
        _validate_projection(dict(schema_version=2, migrations=personal.migrations(database), projection=audit, exceptions=exceptions,
            retention_state='PARTIAL_PROTECTED', date_vector=vector), tables, e['tables'])
        # Import just the selected public bundles into an in-memory schema with
        # the exact installed native table/guards. This is not a restore run.
        schema = database.execute("SELECT sql FROM sqlite_master WHERE tbl_name='market_yieldbenchmarksnapshot' "
            "AND sql IS NOT NULL ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'index' THEN 1 ELSE 2 END").fetchall()
    with sqlite3.connect(':memory:') as target:
        target.execute('CREATE TABLE market_marketstate(id integer primary key, data_generation integer)')
        target.execute('INSERT INTO market_marketstate VALUES(1,0)')
        target.execute('CREATE TABLE jobs_systemsetting(key text primary key, version integer, value text)')
        target.execute('PRAGMA recursive_triggers=ON')
        for (statement,) in schema:
            target.execute(statement)
        public_only = _empty(market)
        public_only['market_yieldbenchmarksnapshot'] = tables['market_yieldbenchmarksnapshot']
        market.import_projection(target, public_only)
        assert target.execute('SELECT count(*) FROM market_yieldbenchmarksnapshot').fetchone() == (2,)
        with pytest.raises(sqlite3.IntegrityError):
            target.execute("UPDATE market_yieldbenchmarksnapshot SET payload_hash='tampered'")
    identities = {row['id'] for row in market.records(tables, 'market_yieldbenchmarksnapshot')}
    assert identities == {e['first'].pk.hex, e['latest'].pk.hex}
    assert e['omitted'].pk.hex not in identities
    assert audit['omitted_counts']['market_yieldbenchmarksnapshot'] == 1
    for table in market.YIELD_RUNTIME_AUDIT:
        assert table not in tables
        assert audit['audit_only'][table]['count'] == 1
        assert len(audit['audit_only'][table]['sha256']) == 64
    assert {'identity': e['first'].pk.hex, 'reason': 'PERSONAL_CAPTURE_CLOSURE'} in exceptions
    assert 'accounts_cashflowevent' not in tables


def test_uncaptured_event_cannot_publish_a_generation_ahead_of_archived_state(closure_archive):
    from pam.backup import split_contract as personal
    from pam.backup.restore import RestoreInvalid
    tables = deepcopy(closure_archive['tables'])
    tables['calculation_inputcapture']['rows'] = []
    events = tables['accounts_cashflowevent']['rows']
    events[-1][personal.TABLES['accounts_cashflowevent'].index('published_generation')] = 999999
    events.sort(key=personal.canonical)
    with pytest.raises(RestoreInvalid, match='cashflow|closure'):
        personal.validate_tables(tables)


def test_capture_cashflow_must_match_personal_events_and_context_refs(closure_archive):
    from pam.backup import split_contract as personal
    from pam.backup.restore import RestoreInvalid
    tables = deepcopy(closure_archive['tables'])
    columns = personal.TABLES['calculation_inputcapture']
    row = tables['calculation_inputcapture']['rows'][0]
    payload = json.loads(row[columns.index('manifest')])
    payload['cashflow']['events'][0]['amount_minor'] += 1
    text = personal.canonical(payload).decode()
    row[columns.index('manifest')] = text
    row[columns.index('input_hash')] = personal.digest(payload)
    with pytest.raises(RestoreInvalid, match='cashflow|closure'):
        personal.validate_tables(tables)


def test_missing_captured_yield_bundle_does_not_pass_market_archive_validation(closure_archive):
    from pam.backup import split_all_sources_contract as market
    from pam.backup.restore import RestoreInvalid
    e = closure_archive
    with sqlite3.connect(e['path']) as database:
        tables, _, _, _ = market.select_projection(database, CAPTURED.replace(hour=14).isoformat(), e['tables'])
    tables['market_yieldbenchmarksnapshot']['rows'] = [row for row in tables['market_yieldbenchmarksnapshot']['rows']
        if row[0] != e['first'].pk.hex]
    with pytest.raises(RestoreInvalid, match='semantics|closure'):
        market.validate_semantics(tables, CAPTURED.replace(hour=14).isoformat(), e['tables'])


def test_personal_event_owner_plan_and_generation_cannot_escape_archive_closure(closure_archive):
    from pam.backup import split_contract as personal
    from pam.backup.restore import RestoreInvalid
    for field, value in (('owner_id', 999999), ('plan_revision_id', uuid4().hex), ('published_generation', 999999)):
        tables = deepcopy(closure_archive['tables'])
        rows = tables['accounts_cashflowevent']['rows']
        rows[0][personal.TABLES['accounts_cashflowevent'].index(field)] = value
        rows.sort(key=personal.canonical)
        with pytest.raises(RestoreInvalid, match='cashflow|closure'):
            personal.validate_tables(tables)


def test_compact_cashflow_and_new_policy_run_must_bind_the_exact_capture(closure_archive):
    from pam.backup import split_contract as personal
    from pam.backup.restore import RestoreInvalid
    from pam.calculation.assessment import calculate
    from pam.calculation.publication import _prepare
    e = closure_archive
    identity, _, compact, compact_hash, *_ = _prepare(calculate(e['capture']), e['capture'])
    capture = e['capture']
    run = dict(id=identity.hex, owner_id=capture.owner_id, strategy_version_id=capture.strategy_version_id.hex,
        capture_id=capture.pk.hex, valuation_date=capture.valuation_date.isoformat(), valuation_at=capture.valuation_at.isoformat(),
        data_generation=capture.generation, calculator_name='wu021', calculator_version='test',
        context_manifest=capture.context_manifest, context_hash=capture.context_hash,
        input_manifest=capture.manifest, input_hash=capture.input_hash, compact_manifest=compact,
        compact_hash=compact_hash, created_at=CAPTURED.isoformat())
    tables = deepcopy(e['tables'])
    columns = personal.TABLES['calculation_valuationrun']
    tables['calculation_valuationrun']['rows'] = [[run[column] for column in columns]]
    personal.validate_tables(tables)
    for text_field, hash_field in (('input_manifest', 'input_hash'), ('compact_manifest', 'compact_hash')):
        altered = deepcopy(tables)
        row = altered['calculation_valuationrun']['rows'][0]
        payload = json.loads(row[columns.index(text_field)])
        if text_field == 'input_manifest':
            payload['cashflow']['events'][0]['amount_minor'] += 1
        else:
            payload['cashflow']['balance'] = {'$decimal': '999999'}
        row[columns.index(text_field)] = personal.canonical(payload).decode()
        row[columns.index(hash_field)] = personal.digest(payload)
        with pytest.raises(RestoreInvalid, match='cashflow|closure'):
            personal.validate_tables(altered)


def test_old_personal_archive_table_presence_is_bound_to_trusted_migration(tmp_path):
    from pam.backup import split_contract as personal
    from pam.backup.split_restore import _load
    from pam.backup.schema_compat import (CASHFLOW_MIGRATION, WORKDAY_MIGRATION, FUND_CHECK_MIGRATION,
        INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, BOND_LOTS_MIGRATION, PURCHASE_TERMS_MIGRATION)
    from pam.backup.restore import RestoreInvalid
    from django.db.migrations.loader import MigrationLoader
    from hashlib import sha256
    tables = _empty(personal)
    tables.pop('accounts_investmentresolution')
    tables.pop('accounts_financialstaterevision')
    tables.pop('accounts_investmentsettlement')
    tables.pop('accounts_cashflowevent')
    tables.pop('accounts_fundcalculationcheck')
    # A pre-cashflow archive also predates dependent columns.
    tables['accounts_bondholdingrevision']['columns'].remove('purchase_lots')
    tables['accounts_dcaplanrevision']['columns'].remove('purchase_terms')
    identity = uuid4()
    raw = personal.canonical(dict(format=personal.FORMAT, component='PERSONAL', snapshot_id=str(identity), tables=tables))
    manifest = dict(format=personal.FORMAT, component='PERSONAL', copy_scope='LOCAL_ONLY', independent_copy='NOT_DELIVERED',
        backup_id=str(identity), snapshot_id=str(identity), snapshot_at=CAPTURED.isoformat(), schema_version=1,
        migrations=[list(m) for m in sorted(set(MigrationLoader(None).disk_migrations) - {INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, BOND_LOTS_MIGRATION, PURCHASE_TERMS_MIGRATION, FUND_CHECK_MIGRATION, WORKDAY_MIGRATION, CASHFLOW_MIGRATION})],
        schema_hash='a' * 64, source_snapshot_sha256='b' * 64, personal_hash=sha256(raw).hexdigest(),
        row_counts={table: 0 for table in tables}, table_hashes=personal.table_hashes(tables),
        files={'personal.json': dict(size=len(raw), sha256=sha256(raw).hexdigest())})
    (tmp_path / 'personal.json').write_bytes(raw)
    def load():
        manifest_raw = personal.canonical(manifest)
        (tmp_path / 'manifest.json').write_bytes(manifest_raw)
        record = SimpleNamespace(pk=identity, snapshot_at=CAPTURED, manifest_sha256=sha256(manifest_raw).hexdigest())
        return _load(record, tmp_path)
    _, restored_tables = load()
    assert 'accounts_cashflowevent' not in restored_tables
    manifest['migrations'].append(list(CASHFLOW_MIGRATION))
    manifest['migrations'].sort()
    with pytest.raises(RestoreInvalid, match='table/schema'):
        load()
