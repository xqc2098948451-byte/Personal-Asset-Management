from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import json
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from tests.integration.test_bond_metric_snapshot import publish
from tests.integration.test_all_source_market_backup import all_sources, env, market_template, history_env, roots
from tests.calculation.test_publication import publication_env, calculate_publish
from tests.unit.test_bond_purchase_lots import lot


def seed(e, code, lots):
    from pam.accounts.models import BondInstrument, BondHolding, BondHoldingRevision, AccountConfirmation
    from pam.core.transactions import run_short_write, bump_generation
    def write():
        holding = BondHolding.objects.create(owner=e['owner'], instrument=BondInstrument.objects.get_or_create(bond_code=code)[0])
        confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='bond')
        row = BondHoldingRevision.objects.create(holding=holding, confirmation=confirmation,
            logical_entity_type='bond_holding', logical_entity_id=holding.pk, created_at=confirmation.confirmed_at,
            as_of_date=confirmation.as_of_date, source_timezone='Asia/Shanghai', face_amount_minor=100000,
            quantity_basis='DIRECT_FACE_AMOUNT', total_cost_minor=100000, operation='CREATE', purchase_lots=lots)
        bump_generation()
        return row
    return run_short_write(write)


@pytest.mark.parametrize('lots', [[lot('2026-01-25', '1000', '1000')], [lot(None, '1000', '1000')], None])
def test_capture_calculation_api_and_legacy_replay(all_sources, publication_env, monkeypatch, lots):
    rows = publish(all_sources)
    sell = next(r for r in rows if r.quote.side == 'CLIENT_SELL')
    row = seed(publication_env, sell.quote.instrument_code, lots)
    stamp = datetime(2026, 11, 1, 2, tzinfo=timezone.utc)
    captured, result, published = calculate_publish(publication_env, bond_quote_ids=(sell.quote_id,),
        bond_metric_ids=(sell.pk,), valuation_date=stamp.date(), valuation_at=stamp)
    metrics = dict(result.metrics)
    key = 'bond.' + str(row.pk)
    if lots is None:
        assert 'purchase_lots' not in next(a['data'] for a in json.loads(captured.manifest)['accounts'] if a['reference']['id'] == str(row.pk))
        assert key + '.cost_xirr' not in metrics  # Original output and replay hash remain unchanged.
    elif lots[0]['settlement_date'] is None:
        assert metrics[key + '.cost_xirr'].value is None
        assert 'SETTLEMENT_DATE_MISSING' in metrics[key + '.cost_xirr'].input_manifest
    else:
        assert abs(metrics[key + '.cost_xirr'].value - Decimal('.02')) < Decimal('1e-20')
    assert metrics[key + '.ytm'].value == Decimal(sell.payload['metrics']['ytm'])
    assert metrics[key + '.unrealized_pl'].value == Decimal('-8.75')
    from pam.calculation.assessment import calculate
    assert calculate(captured) == result
    from pam.calculation.publication import CurrentAssessmentView
    view = CurrentAssessmentView(publication_env['owner'].pk).get()
    context = SimpleNamespace(manifest=json.loads(captured.manifest),
        confirmations={c['id']: c for c in json.loads(captured.manifest)['confirmations']},
        metrics={m['metric_key']: m for m in view['metrics']})
    from pam.api.holdings import account_facts
    import pam.calculation.bonds.cost_xirr as engine
    monkeypatch.setattr(engine, 'calculate_cost_xirr', lambda *a, **kw: pytest.fail('GET recalculated XIRR'))
    with CaptureQueriesContext(connection) as sql:
        fact = next(r for r in account_facts(context) if r['module'] == 'bond')
    assert fact['cost_xirr']['unit'] == 'DECIMAL_RATE'
    assert fact['cost_xirr']['value'] is None if lots is None or lots[0]['settlement_date'] is None else abs(Decimal(fact['cost_xirr']['value']) - Decimal('.02')) < Decimal('1e-20')
    assert not sql.captured_queries


def test_changed_current_quote_does_not_change_cost_return(all_sources, publication_env):
    from tests.integration.test_all_source_market_backup import quote_metadata_fixture
    rows = publish(all_sources)
    sell = next(r for r in rows if r.quote.side == 'CLIENT_SELL')
    row = seed(publication_env, sell.quote.instrument_code, [lot('2026-01-25', '1000', '1000')])
    stamp = datetime(2026, 11, 1, 2, tzinfo=timezone.utc)
    first, result, _ = calculate_publish(publication_env, bond_quote_ids=(sell.quote_id,), bond_metric_ids=(sell.pk,),
        valuation_date=stamp.date(), valuation_at=stamp)
    original_hash = sell.payload_hash
    # This creates independently retained evidence; it never rewrites an old quote.
    changed = quote_metadata_fixture(all_sources, day=datetime(2026, 10, 29).date(), buy='110', sell='109').snapshot.sides.get(side='CLIENT_SELL')
    from pam.market.bond_metric_store import refresh_metrics
    new_rows = refresh_metrics(all_sources['store'], at=stamp)
    derived = next(r for r in new_rows if r.quote_id == changed.pk)
    _, updated, _ = calculate_publish(publication_env, bond_quote_ids=(changed.pk,), bond_metric_ids=(derived.pk,),
        valuation_date=stamp.date(), valuation_at=stamp)
    prefix = 'bond.' + str(row.pk)
    assert dict(result.metrics)[prefix + '.cost_xirr'].value == dict(updated.metrics)[prefix + '.cost_xirr'].value
    assert dict(result.metrics)[prefix + '.market_value'].value != dict(updated.metrics)[prefix + '.market_value'].value
    assert dict(result.metrics)[prefix + '.ytm'].value != dict(updated.metrics)[prefix + '.ytm'].value
    sell.refresh_from_db()
    assert sell.payload_hash == original_hash
    from pam.calculation.assessment import calculate
    assert calculate(first) == result


def test_captured_lots_and_return_survive_split_backup_restore(all_sources, publication_env, tmp_path):
    import sqlite3
    from pam.backup.split_market import create_split_backup, restore_split_backup
    sell = next(r for r in publish(all_sources) if r.quote.side == 'CLIENT_SELL')
    row = seed(publication_env, sell.quote.instrument_code, [lot('2026-01-25', '1000', '1000')])
    stamp = datetime(2026, 11, 1, 2, tzinfo=timezone.utc)
    captured, result, _ = calculate_publish(publication_env, bond_quote_ids=(sell.quote_id,), bond_metric_ids=(sell.pk,),
        valuation_date=stamp.date(), valuation_at=stamp)
    packages, restores = roots(tmp_path)
    backup = create_split_backup(all_sources['store'], packages, owner=all_sources['owner'])
    receipt = restore_split_backup(backup, packages, restores, 'lots', owner=all_sources['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(receipt.target / 'database.sqlite3') as db:
        assert json.loads(db.execute('SELECT purchase_lots FROM accounts_bondholdingrevision WHERE revision_id=?', (row.pk.hex,)).fetchone()[0]) == row.purchase_lots
        assert db.execute('SELECT input_hash FROM calculation_inputcapture WHERE id=?', (captured.pk.hex,)).fetchone()[0] == captured.input_hash
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []


def test_pre_lots_schema_restores_without_silent_upgrade(all_sources, publication_env, tmp_path, monkeypatch):
    import shutil
    import sqlite3
    from django.db.migrations.loader import MigrationLoader
    from pam.backup import split_contract, split_export, split_market
    from pam.backup.schema_compat import (BOND_LOTS_MIGRATION, FINANCIAL_STATE_MIGRATION,
        INVESTMENT_RESOLUTION_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, trusted_migrations)
    from pam.backup.split_restore import _bootstrap, _import_rows, _initial_seed

    seed(publication_env, 'SYNTH-OLD-LOTS', None)
    connection.close()
    with sqlite3.connect(all_sources['db']) as db:
        tables = split_contract.projection(db)
    retired_migrations = {BOND_LOTS_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION,
        FINANCIAL_STATE_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION}
    current = set(MigrationLoader(None).disk_migrations)
    applied = [list(key) for key in sorted(current - retired_migrations)]
    assert trusted_migrations(applied)
    assert not trusted_migrations([list(key) for key in sorted(current - {BOND_LOTS_MIGRATION})])
    for table in ('accounts_investmentsettlement', 'accounts_financialstaterevision', 'accounts_investmentresolution'):
        assert not tables.pop(table)['rows']
    positions = tables['accounts_bondholdingrevision']
    column = positions['columns'].index('purchase_lots')
    positions['columns'].pop(column)
    for row in positions['rows']:
        row.pop(column)
    historical = tmp_path / 'pre-lots-source.sqlite3'
    _bootstrap(historical, tables, {'migrations': applied}, derive_schema_hash=True)
    with sqlite3.connect(historical) as db:
        db.execute('PRAGMA foreign_keys = ON')
        db.execute('PRAGMA recursive_triggers = ON')
        _import_rows(db, tables, _initial_seed(tables))
        db.execute('UPDATE market_marketstate SET protection_complete = 1 WHERE id = 1')

    class OldLoader(MigrationLoader):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            for key in retired_migrations:
                self.disk_migrations.pop(key)

    def historical_snapshot(source, destination, reserve):
        reserve(historical.stat().st_size)
        shutil.copyfile(historical, destination)

    packages, restores = roots(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(split_export, 'MigrationLoader', OldLoader)
        patch.setattr(split_market, '_bounded_snapshot', historical_snapshot)
        backup = split_market.create_split_backup(all_sources['store'], packages, owner=all_sources['owner'])
    receipt = split_market.restore_split_backup(backup, packages, restores, 'pre-lots', owner=all_sources['owner'])
    assert receipt.status == 'PASS'
    with sqlite3.connect(receipt.target / 'database.sqlite3') as db:
        assert 'purchase_lots' not in {r[1] for r in db.execute('PRAGMA table_info(accounts_bondholdingrevision)')}
        assert db.execute('SELECT count(*) FROM accounts_bondholdingrevision').fetchone() == (1,)
        assert split_contract.migrations(db) == applied
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
