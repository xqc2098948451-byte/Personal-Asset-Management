from contextlib import closing
import sqlite3

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader

from pam.backup import split_contract
from pam.backup.split_restore import _BOND_BANK_MIGRATION, _import_rows, _trusted_personal_migrations
from tests.collector.test_retention_foundation import env, market_template


def test_pre_bank_personal_manifest_with_exact_migration_prefix_is_trusted():
    from pam.backup.schema_compat import CASH_ACCOUNT_SETTLEMENT_MIGRATION, CASH_ARCHIVE_MIGRATION

    current = set(MigrationLoader(None).disk_migrations)
    legacy = [list(key) for key in sorted(current - {_BOND_BANK_MIGRATION, CASH_ARCHIVE_MIGRATION})]
    invalid = [list(key) for key in sorted(current - {CASH_ACCOUNT_SETTLEMENT_MIGRATION})]
    assert _trusted_personal_migrations(legacy)
    assert not _trusted_personal_migrations(list(reversed(legacy)))
    assert not _trusted_personal_migrations(invalid)


@pytest.mark.parametrize('bank', ['BOCOM', None])
def test_personal_import_preserves_bank_or_uses_legacy_abc(bank):
    table = 'accounts_bondholding'
    columns = split_contract.TABLES[table] if bank else split_contract.LEGACY_BOND_HOLDING_COLUMNS
    holding = dict(id='bond', owner_id=1, instrument_id='instrument', created_at='2026-11-06', archived_at=None)
    if bank:
        holding['bank_code'] = bank
    tables = {name: dict(columns=list(cols), rows=[]) for name, cols in split_contract.TABLES.items()}
    tables[table] = dict(columns=list(columns), rows=[[holding[key] for key in columns]])
    state = dict(id=1, schema_version=1, data_generation=0, created_at='2026-11-06')
    tables['core_systemstate']['rows'].append([state[key] for key in tables['core_systemstate']['columns']])

    with closing(sqlite3.connect(':memory:')) as database:
        database.executescript('''
            CREATE TABLE core_systemstate (id INTEGER PRIMARY KEY, schema_version INTEGER, data_generation INTEGER, created_at TEXT);
            INSERT INTO core_systemstate VALUES (1, 1, 0, '2026-11-06');
            CREATE TABLE accounts_bondholding (id TEXT PRIMARY KEY, owner_id INTEGER, instrument_id TEXT,
                created_at TEXT, archived_at TEXT, bank_code TEXT NOT NULL);
        ''')
        _import_rows(database, tables, {})
        assert database.execute('SELECT bank_code FROM accounts_bondholding').fetchone() == (bank or 'ABC',)


@pytest.mark.parametrize('legacy', [False, True], ids=['current', 'pre-bank'])
def test_personal_projection_round_trip_preserves_holdings_by_bank(env, tmp_path, legacy):
    from django.contrib.auth import get_user_model
    from pam.accounts.models import BondHolding, BondInstrument
    from pam.backup.schema_compat import CASH_ACCOUNT_SETTLEMENT_MIGRATION
    from pam.backup.split_restore import _bootstrap

    owner = get_user_model().objects.create(username='bank-backup-owner')
    instrument = BondInstrument.objects.create(bond_code='BANKBACKUP')
    BondHolding.objects.create(owner=owner, instrument=instrument)
    if legacy:
        MigrationExecutor(connection).migrate([CASH_ACCOUNT_SETTLEMENT_MIGRATION])
    else:
        BondHolding.objects.create(owner=owner, instrument=instrument, bank_code='BOCOM')
    with closing(sqlite3.connect(env['db'])) as source:
        tables = split_contract.projection(source)
        manifest = dict(migrations=split_contract.migrations(source), schema_hash=split_contract.schema_hash(source))
    target = tmp_path / 'restored.sqlite3'
    seed_rows = _bootstrap(target, tables, manifest)
    with closing(sqlite3.connect(target)) as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('PRAGMA recursive_triggers=ON')
        with database:
            _import_rows(database, tables, seed_rows)
        assert split_contract.projection(database) == tables
    if legacy:
        original = connection.settings_dict['NAME']
        connection.close()
        connection.settings_dict['NAME'] = str(target)
        try:
            MigrationExecutor(connection).migrate([_BOND_BANK_MIGRATION])
        finally:
            connection.close()
            connection.settings_dict['NAME'] = original
    with closing(sqlite3.connect(target)) as database:
        expected = [('ABC',)] if legacy else [('ABC',), ('BOCOM',)]
        assert database.execute('SELECT bank_code FROM accounts_bondholding ORDER BY bank_code').fetchall() == expected
