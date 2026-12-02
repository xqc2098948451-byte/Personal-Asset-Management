"""Fresh-target PERSONAL restore. No package SQL, dynamic imports or guard bypass.

Only the fixed INITIAL strategy is bootstrapped before its normal seed migration;
that migration validates it, then all remaining trusted migrations install their
normal guards. Every other personal row is inserted with the full schema active.
"""
from contextlib import closing, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
from uuid import uuid4, uuid5

from django.apps import apps as live_apps
from django.db import connection, connections, router
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.backends.sqlite3.base import DatabaseWrapper
from django.db.backends.sqlite3.schema import DatabaseSchemaEditor
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone

from pam.market.evidence import BodyStore

from . import split_contract as contract
from .models import BackupRecord, RestoreTestRecord
from .package import BackupInvalid, _safe_root, _write
from .restore import (RestoreInvalid, _TARGET, _regular, _verify_history_links,
    _verify_strategy_configurations)


_restore_database_bytes = ContextVar('restore_database_bytes', default=None)


@contextmanager
def bounded_restore_databases(maximum_bytes):
    """A trial-only bound for fresh targets, never the application database."""
    if type(maximum_bytes) is not int or maximum_bytes <= 0:
        raise RestoreInvalid('Invalid isolated restore database bound.')
    token = _restore_database_bytes.set(maximum_bytes)
    try:
        yield
    finally:
        _restore_database_bytes.reset(token)


def limit_restore_database(database):
    maximum = _restore_database_bytes.get()
    if maximum is None:
        return
    page_size = database.execute('PRAGMA page_size').fetchone()[0]
    if maximum % page_size or maximum < page_size:
        raise RestoreInvalid('Restore database page bound is not aligned.')
    pages = maximum // page_size
    if database.execute('PRAGMA journal_mode').fetchone() != ('delete',):
        raise RestoreInvalid('Bounded restore requires the normal DELETE journal.')
    try:
        modes = tuple(database.execute('SELECT sqlite_compileoption_used(?)',
            (f'TEMP_STORE={n}',)).fetchone()[0] for n in range(4))
    except sqlite3.DatabaseError as exc:
        raise RestoreInvalid('Cannot verify restore temporary-storage compilation.') from exc
    if modes not in ((0,1,0,0),(0,0,1,0),(0,0,0,1)):
        raise RestoreInvalid('Restore build does not guarantee memory-only TEMP storage.')
    # Reapply on EVERY writing connection, including trusted bootstrap. The
    # limit is connection-local; SQLite returns current pages if already larger.
    database.execute('PRAGMA temp_store=MEMORY')
    actual = database.execute(f'PRAGMA max_page_count={pages}').fetchone()[0]
    if (actual != pages or database.execute('PRAGMA page_count').fetchone()[0] > pages
            or database.execute('PRAGMA temp_store').fetchone() != (2,)):
        raise RestoreInvalid('Restore database exceeds its verified target bound.')


def _read_json(path, bound):
    _regular(path)
    if path.stat().st_size > bound:
        raise RestoreInvalid('PERSONAL file byte bound exceeded.')
    raw = path.read_bytes()
    try:
        value = json.loads(raw)
        if contract.canonical(value) != raw:
            raise RestoreInvalid('PERSONAL JSON is not canonical.')
    except (ValueError, RecursionError) as exc:
        raise RestoreInvalid('PERSONAL JSON is invalid or exceeds nesting bounds.') from exc
    return raw, value


def _load(record, package):
    from .schema_compat import trusted_migrations
    if {p.name for p in package.iterdir()} != {'manifest.json', 'personal.json'}:
        raise RestoreInvalid('PERSONAL package file allowlist differs.')
    raw, manifest = _read_json(package / 'manifest.json', contract.MAX_MANIFEST_BYTES)
    fields = {'format', 'component', 'copy_scope', 'independent_copy', 'backup_id', 'snapshot_id',
        'snapshot_at', 'schema_version', 'migrations', 'schema_hash', 'source_snapshot_sha256',
        'personal_hash', 'row_counts', 'table_hashes', 'files'}
    if type(manifest) is dict and manifest.get('source_backend') == 'postgresql':
        fields.add('source_backend')
    if (hashlib.sha256(raw).hexdigest() != record.manifest_sha256 or type(manifest) is not dict or
            set(manifest) != fields or manifest['format'] != contract.FORMAT or
            manifest['component'] != 'PERSONAL' or manifest['copy_scope'] != 'LOCAL_ONLY' or
            manifest['independent_copy'] != 'NOT_DELIVERED' or manifest['backup_id'] != str(record.pk) or
            manifest['snapshot_id'] != str(record.pk) or type(manifest['schema_version']) is not int or
            manifest['schema_version'] != 1 or
            not trusted_migrations(manifest['migrations'])):
        raise RestoreInvalid('Unsupported PERSONAL manifest or durable binding.')
    if record.snapshot_at is None or manifest['snapshot_at'] != record.snapshot_at.isoformat():
        raise RestoreInvalid('PERSONAL snapshot cutoff differs.')
    if any(type(manifest[k]) is not str or not contract.SHA256.fullmatch(manifest[k])
            for k in ('schema_hash', 'source_snapshot_sha256', 'personal_hash')):
        raise RestoreInvalid('PERSONAL source binding is invalid.')
    if type(manifest['files']) is not dict or set(manifest['files']) != {'personal.json'}:
        raise RestoreInvalid('PERSONAL path allowlist differs.')
    raw, payload = _read_json(package / 'personal.json', contract.personal_byte_limit(manifest.get('source_backend')))
    file_info = manifest['files']['personal.json']
    if (type(file_info) is not dict or set(file_info) != {'sha256', 'size'} or
            type(file_info['size']) is not int or file_info['size'] != len(raw) or
            file_info['sha256'] != manifest['personal_hash'] or
            hashlib.sha256(raw).hexdigest() != manifest['personal_hash']):
        raise RestoreInvalid('PERSONAL hash/size binding differs.')
    if (type(payload) is not dict or set(payload) != {'format', 'component', 'snapshot_id', 'tables'} or
            payload['format'] != contract.FORMAT or payload['component'] != 'PERSONAL' or
            payload['snapshot_id'] != str(record.pk)):
        raise RestoreInvalid('Unsupported PERSONAL payload.')
    tables = payload['tables']
    from .schema_compat import CASHFLOW_MIGRATION, FUND_CHECK_MIGRATION, PURCHASE_TERMS_MIGRATION, BOND_LOTS_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION
    from .schema_compat import FINANCIAL_STATE_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION
    from .schema_compat import ASSET_REMOVAL_MIGRATION, CASH_ACCOUNT_SETTLEMENT_MIGRATION, DATED_FUND_CHECK_MIGRATION
    if ('accounts_datedfundcheck' in tables) != (list(DATED_FUND_CHECK_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL dated fund check table/schema differs.')
    if ('accounts_investmentresolution' in tables) != (list(INVESTMENT_RESOLUTION_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL investment resolution table/schema differs.')
    if ('accounts_financialstaterevision' in tables) != (list(FINANCIAL_STATE_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL financial state table/schema differs.')
    if ('accounts_investmentsettlement' in tables) != (list(INVESTMENT_SETTLEMENT_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL investment settlement table/schema differs.')
    if ('cash_position_revision_id' in tables.get('accounts_investmentsettlement', {}).get('columns', [])) != (list(ASSET_REMOVAL_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL settlement destination column/schema differs.')
    if ('purchase_lots' in tables.get('accounts_bondholdingrevision',{}).get('columns',[])) != (list(BOND_LOTS_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL Bond purchase lots column/schema differs.')
    if ('purchase_terms' in tables.get('accounts_dcaplanrevision',{}).get('columns',[])) != (list(PURCHASE_TERMS_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL DCA fee column/schema differs.')
    if ('removed' in tables.get('accounts_dcaplanrevision', {}).get('columns', [])) != (list(ASSET_REMOVAL_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL DCA removal column/schema differs.')
    if ('accounts_cashflowevent' in tables) != (list(CASHFLOW_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL cashflow table/schema differs.')
    cashflow_columns = tables.get('accounts_cashflowevent', {}).get('columns', [])
    has_payment_columns = list(CASH_ACCOUNT_SETTLEMENT_MIGRATION) in manifest['migrations']
    if any((column in cashflow_columns) != has_payment_columns for column in contract.CASH_ACCOUNT_PAYMENT_COLUMNS):
        raise RestoreInvalid('PERSONAL cash account settlement columns/schema differ.')
    if ('accounts_fundcalculationcheck' in tables) != (list(FUND_CHECK_MIGRATION) in manifest['migrations']):
        raise RestoreInvalid('PERSONAL fund check table/schema differs.')
    contract.validate_tables(tables)
    if (manifest['row_counts'] != {t: len(v['rows']) for t, v in tables.items()} or
            any(type(v) is not int for v in manifest['row_counts'].values()) or
            manifest['table_hashes'] != contract.table_hashes(tables)):
        raise RestoreInvalid('PERSONAL table hash/count binding differs.')
    return manifest, tables


def _records(tables, table):
    if table in ('accounts_datedfundcheck', 'accounts_cashflowevent', 'accounts_fundcalculationcheck', 'accounts_investmentsettlement', 'accounts_financialstaterevision', 'accounts_investmentresolution') and table not in tables:
        return []
    return [dict(zip(contract.table_columns(tables, table), row, strict=True)) for row in tables[table]['rows']]


def _insert(database, table, row):
    # Rows have already passed the closed table/column validation in _load().
    columns = tuple(row)
    quoted = ','.join('"'+c+'"' for c in columns)
    database.execute(f'INSERT INTO "{table}" ({quoted}) VALUES ({",".join("?" for _ in columns)})',
        [row[c] for c in columns])


def _initial_seed(tables):
    # This import is fixed trusted application code, never supplied by a package.
    seed = importlib.import_module('pam.strategy.migrations.0002_product_baseline_seed')
    version_id, activation_id = seed.INITIAL_ID.hex, seed.INITIAL_ACTIVATION_ID.hex
    initial = [v for v in _records(tables, 'strategy_strategyversion') if v['source'] == 'INITIAL']
    if len(initial) != 1 or initial[0]['id'] != version_id:
        raise RestoreInvalid('PERSONAL INITIAL seed identity is incompatible.')
    version = initial[0]
    expected = dict(id=version_id, schema_version=1, parent_version_id=None, content_hash=seed.CONTENT_HASH,
        created_at=version['created_at'], effective_at=version['created_at'],
        change_summary=json.dumps({'kind': 'INITIAL PRODUCT_BASELINE_V1', 'changes': []}),
        source='INITIAL', authority='PRODUCT_BASELINE_V1', created_by_id=None, preview_id=None,
        idempotency_key=None, request_hash=None, published_generation=0)
    # JSONField serialization whitespace is preserved, but semantics must be exact.
    expected['change_summary'] = version['change_summary']
    if (version != expected or json.loads(version['change_summary']) !=
            {'kind': 'INITIAL PRODUCT_BASELINE_V1', 'changes': []}):
        raise RestoreInvalid('PERSONAL INITIAL seed version is incompatible.')
    datetime.fromisoformat(version['created_at'])
    parameters = [r for r in _records(tables, 'strategy_strategyparameter') if r['strategy_version_id'] == version_id]
    expected_parameters = [dict(id=uuid5(seed.INITIAL_ID, key).hex, strategy_version_id=version_id,
        key=key, value_type=v['type'], unit=v['unit'],
        canonical_value=contract.canonical(v['value']).decode(), scaled_value=seed.SCALED_VALUES.get(key))
        for key, v in seed.CONFIGURATION['parameters'].items()]
    if sorted(parameters, key=lambda r: r['key']) != sorted(expected_parameters, key=lambda r: r['key']):
        raise RestoreInvalid('PERSONAL INITIAL seed parameters are incompatible.')
    goals = [r for r in _records(tables, 'strategy_goaldefinition') if r['strategy_version_id'] == version_id]
    expected_goal = dict.fromkeys(contract.TABLES['strategy_goaldefinition'])
    expected_goal.update(id=uuid5(seed.INITIAL_ID, 'goal').hex, strategy_version_id=version_id,
        enabled=0, currency='CNY')
    if goals != [expected_goal]:
        raise RestoreInvalid('PERSONAL INITIAL seed goal is incompatible.')
    activations = [r for r in _records(tables, 'strategy_strategyactivation') if r['previous_activation_id'] is None]
    expected_activation = dict(id=activation_id, strategy_version_id=version_id,
        created_at=version['created_at'], effective_at=version['created_at'], previous_activation_id=None)
    if activations != [expected_activation]:
        raise RestoreInvalid('PERSONAL INITIAL seed activation is incompatible.')
    return {'strategy_strategyversion': [version], 'strategy_strategyparameter': parameters,
        'strategy_goaldefinition': goals, 'strategy_strategyactivation': activations}


class _ForeignKeysOnSchemaEditor(DatabaseSchemaEditor):
    def __enter__(self):
        # Trusted migrations create/remake only a fresh schema. SQLite's usual
        # schema editor disables FK enforcement globally; this path never does.
        if not self.connection.connection.execute('PRAGMA foreign_keys').fetchone()[0]:
            raise RestoreInvalid('PERSONAL migrations require foreign keys enabled.')
        return BaseDatabaseSchemaEditor.__enter__(self)

    def _remake_table(self, model, *args, **kwargs):
        # Strategy0004/0006 rebuild their parent table after dropping frozen
        # guards. SQLite remembers a deferred FK violation on DROP even when
        # that parent is recreated. Only this fresh bootstrap may move the
        # already-validated fixed INITIAL children around that trusted remake.
        seed = getattr(self.connection, '_personal_initial_seed', None)
        current_constraints = {c.name for c in model._meta.constraints}
        remake = ('0004_strategy_group_switches' if 'strategy_version_schema_v1_v2' in current_constraints
            else '0006_strategy_benchmark_weights' if 'strategy_version_schema_v1_v2_v3' in current_constraints else None)
        if (seed is None or model._meta.db_table != 'strategy_strategyversion' or remake is None):
            return super()._remake_table(model, *args, **kwargs)
        raw = self.connection.connection
        if (args or kwargs or not self.connection.in_atomic_block
                or raw.execute('PRAGMA foreign_keys').fetchone() != (1,)
                or raw.execute("SELECT 1 FROM django_migrations WHERE app='strategy' AND name='0003_immutable_guards'").fetchone() != (1,)
                or raw.execute("SELECT 1 FROM django_migrations WHERE app='strategy' AND name=?", (remake,)).fetchone()
                or (remake == '0004_strategy_group_switches' and raw.execute("SELECT 1 FROM django_migrations WHERE app='strategy' AND name='0005_weighted_benchmark_mode'").fetchone())
                or (remake == '0006_strategy_benchmark_weights' and any(raw.execute("SELECT 1 FROM django_migrations WHERE app='strategy' AND name=?", (required,)).fetchone() != (1,)
                    for required in ('0004_strategy_group_switches', '0005_weighted_benchmark_mode')))):
            raise RestoreInvalid('PERSONAL fixed INITIAL remake context differs.')
        children = ('strategy_strategyparameter', 'strategy_goaldefinition', 'strategy_strategyactivation')
        for table, expected in seed.items():
            columns = contract.TABLES[table]
            # Read the stored scalar text, without the migration wrapper's
            # declared DATETIME converters changing its byte representation.
            selected = [f'CAST({self.quote_name(c)} AS TEXT)' if any(type(r[c]) is str for r in expected)
                else self.quote_name(c) for c in columns]
            rows = [dict(zip(columns, row, strict=True)) for row in raw.execute(
                f'SELECT {",".join(selected)} FROM {self.quote_name(table)}')]
            if sorted(rows, key=contract.canonical) != sorted(expected, key=contract.canonical):
                raise RestoreInvalid('PERSONAL remake requires only exact fixed INITIAL rows.')
        for (table,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            for fk in raw.execute(f'PRAGMA foreign_key_list({self.quote_name(table)})').fetchall():
                if fk[2] in seed and table not in seed and raw.execute(
                        f'SELECT 1 FROM {self.quote_name(table)} WHERE {self.quote_name(fk[3])} IS NOT NULL LIMIT 1').fetchone():
                    raise RestoreInvalid('PERSONAL INITIAL remake has other referenced data.')
        if raw.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name IN (?,?,?,?)",
                (*children, 'strategy_strategyversion')).fetchone():
            raise RestoreInvalid('PERSONAL remake requires the trusted migration guard phase.')
        for table in reversed(children): raw.execute(f'DELETE FROM {self.quote_name(table)}')
        result = super()._remake_table(model)
        for table in children:
            for row in seed[table]: _insert(raw, table, row)
        if raw.execute('PRAGMA foreign_key_check').fetchall():
            raise RestoreInvalid('PERSONAL fixed INITIAL remake foreign keys differ.')
        return result


class _FreshDatabase(DatabaseWrapper):
    SchemaEditorClass = _ForeignKeysOnSchemaEditor


_migration_target = ContextVar('personal_migration_target', default=None)


class _HistoricalMigrationRouter:
    """Legacy RunPython managers omit using(alias); route only historical models.

    ContextVar isolates simultaneous callers/threads. Runtime models from the
    live app registry always retain their ordinary routing, even in this scope.
    """
    def db_for_read(self, model, **hints):
        return _migration_target.get() if model._meta.apps is not live_apps else None

    db_for_write = db_for_read


def _bootstrap(database, tables, manifest, *, derive_schema_hash=False):
    """Minimal seed insertion capability: a new file, fixed INITIAL rows only."""
    if database.exists() or database.is_symlink():
        raise RestoreInvalid('PERSONAL bootstrap requires a fresh target file.')
    seed_rows = _initial_seed(tables)
    alias = 'personal_restore_' + uuid4().hex
    config = deepcopy(connection.settings_dict)
    config.update(ENGINE='django.db.backends.sqlite3', NAME=str(database), ATOMIC_REQUESTS=False,
        CONN_MAX_AGE=0, USER='', PASSWORD='', HOST='', PORT='')
    # Inherit no live connection initialization SQL from deployment settings.
    config['OPTIONS'] = {'timeout': 5, 'init_command': 'PRAGMA recursive_triggers=ON;'}
    wrapper = _FreshDatabase(config, alias=alias)
    wrapper._personal_initial_seed = seed_rows
    _write(database, b'')
    connections.databases[alias] = config
    connections[alias] = wrapper
    migration_router = _HistoricalMigrationRouter()
    router.routers.insert(0, migration_router)
    token = _migration_target.set(alias)
    try:
        wrapper.ensure_connection()
        limit_restore_database(wrapper.connection)
        executor = MigrationExecutor(wrapper)
        executor.migrate([('strategy', '0001_initial'), ('core', '0001_initial')])
        raw = wrapper.connection
        with raw:
            for table, rows in seed_rows.items():
                for row in rows:
                    _insert(raw, table, row)
        executor = MigrationExecutor(wrapper)
        from .schema_compat import targets
        executor.migrate(targets(manifest['migrations'],executor.loader))
        actual_schema = contract.schema_hash(raw)
        if (contract.migrations(raw) != manifest['migrations'] or
                not derive_schema_hash and actual_schema != manifest['schema_hash']):
            raise RestoreInvalid('PERSONAL trusted schema/triggers are incompatible.')
        if (raw.execute('PRAGMA foreign_keys').fetchone() != (1,) or
                raw.execute('PRAGMA recursive_triggers').fetchone() != (1,)):
            raise RestoreInvalid('PERSONAL import guards are not enabled.')
    finally:
        _migration_target.reset(token)
        router.routers.remove(migration_router)
        wrapper.close()
        del connections[alias]
        connections.databases.pop(alias, None)
    return actual_schema if derive_schema_hash else seed_rows


def _ready(database, table, row):
    # Native FK order plus the correction run's deliberately non-FK artifact IDs.
    for fk in database.execute(f'PRAGMA foreign_key_list("{table}")'):
        parent, column, target = fk[2:5]
        value = row[column]
        if value is not None and database.execute(f'SELECT 1 FROM "{parent}" WHERE "{target}"=?',
                (value,)).fetchone() is None:
            return False
    if table == 'history_historycorrectionrun':
        kind = row['artifact_kind']
        if kind not in ('SNAPSHOT', 'REPORT'):
            raise RestoreInvalid('PERSONAL correction artifact kind is invalid.')
        artifact, amendment = (('history_monthlysnapshot', 'history_snapshotamendment')
            if kind == 'SNAPSHOT' else ('history_historicalreport', 'history_reportamendment'))
        if database.execute(f'SELECT 1 FROM "{artifact}" WHERE id=?', (row['artifact_id'],)).fetchone() is None:
            return False
        if row['base_amendment_id'] and database.execute(f'SELECT 1 FROM "{amendment}" WHERE id=?',
                (row['base_amendment_id'],)).fetchone() is None:
            return False
    return True


def _import_rows(database, tables, seed_rows):
    state = _records(tables, 'core_systemstate')
    if len(state) != 1 or state[0]['schema_version'] != 1 or state[0]['data_generation'] < 0:
        raise RestoreInvalid('PERSONAL system state is incompatible.')
    state = state[0]
    database.execute('UPDATE core_systemstate SET created_at=?, data_generation=0 WHERE id=?',
        (state['created_at'], state['id']))
    if database.execute('SELECT id FROM core_systemstate').fetchone()[0] != state['id']:
        raise RestoreInvalid('PERSONAL system state identity differs.')
    pending = []
    archives = []
    for table in contract.TABLES:
        if table in ('core_systemstate', 'accounts_accountconfirmation'):
            continue
        for row in _records(tables, table):
            if row in seed_rows.get(table, ()):
                continue
            if table in ('accounts_holding', 'accounts_bondholding') and row['archived_at'] is not None:
                archives.append((table, row['id'], row['archived_at']))
                row['archived_at'] = None
            pending.append((table, row))
    # Confirmation generation is an insertion event, not a final-state import.
    # Users must exist before these events, all other rows use the FK scheduler.
    for table in ('auth_user',):
        for entry in [p for p in pending if p[0] == table]:
            _insert(database, *entry)
            pending.remove(entry)
    confirmations = sorted(_records(tables, 'accounts_accountconfirmation'), key=lambda r: r['published_generation'])
    last_generation = 0
    for row in confirmations:
        generation = row['published_generation']
        if generation <= last_generation or generation > state['data_generation']:
            raise RestoreInvalid('PERSONAL confirmation event generations differ.')
        database.execute('UPDATE core_systemstate SET data_generation=?', (generation,))
        _insert(database, 'accounts_accountconfirmation', row)
        last_generation = generation
    while pending:
        progress = False
        for entry in pending[:]:
            if _ready(database, *entry):
                _insert(database, *entry)
                pending.remove(entry)
                progress = True
        if not progress:
            raise RestoreInvalid('PERSONAL event dependencies cannot be resolved.')
    for table, identity, archived_at in archives:
        database.execute(f'UPDATE "{table}" SET archived_at=? WHERE id=?', (archived_at, identity))
    database.execute('UPDATE core_systemstate SET data_generation=?', (state['data_generation'],))


def _verify_history(database):
    for table, text, hash_column in (
            ('calculation_inputcapture', 'context_manifest', 'context_hash'),
            ('calculation_inputcapture', 'manifest', 'input_hash'),
            ('calculation_valuationrun', 'context_manifest', 'context_hash'),
            ('calculation_valuationrun', 'input_manifest', 'input_hash'),
            ('calculation_valuationrun', 'compact_manifest', 'compact_hash'),
            ('calculation_calculatedmetric', 'input_manifest', 'input_hash'),
            ('calculation_riskassessment', 'aggregate_manifest', 'aggregate_hash'),
            ('history_monthlysnapshot', 'payload', 'payload_hash'),
            ('history_monthlysnapshot', 'input_manifest', 'manifest_hash'),
            ('history_historicalreport', 'payload', 'payload_hash'),
            ('history_historicalreport', 'input_manifest', 'manifest_hash'),
            ('history_historycorrectionrun', 'input_manifest', 'input_hash'),
            ('history_historycorrectionrun', 'output_manifest', 'output_hash'),
            ('history_snapshotamendment', 'corrected_payload', 'corrected_payload_hash'),
            ('history_snapshotamendment', 'correction_manifest', 'manifest_hash'),
            ('history_reportamendment', 'corrected_payload', 'corrected_payload_hash'),
            ('history_reportamendment', 'correction_manifest', 'manifest_hash')):
        for value, expected in database.execute(f'SELECT "{text}","{hash_column}" FROM "{table}"'):
            if (contract.canonical(json.loads(value)).decode() != value or
                    hashlib.sha256(value.encode()).hexdigest() != expected):
                raise RestoreInvalid('PERSONAL immutable artifact hash differs.')
    _verify_strategy_configurations(database)
    _verify_history_links(database)
    # Archive-local logical references are checked in addition to native FKs.
    contract.projection(database)
    database.row_factory = None


def _sanitize(database, tables):
    """Exact allowed deltas, checked against an independently transformed projection."""
    expected = deepcopy(tables)
    expected['django_session']['rows'] = []
    expected['jobs_schedulerheartbeat']['rows'] = []
    for table in ('jobs_jobdefinition', 'jobs_schedulerlease', 'backup_backuplease'):
        transformed = []
        for row in _records(tables, table):
            if table == 'jobs_jobdefinition' and row['enabled']:
                if row['config_version'] >= 2**63-1:
                    raise RestoreInvalid('PERSONAL restored job version is exhausted.')
                row.update(enabled=0, config_version=row['config_version'] + 1)
            elif table == 'jobs_schedulerlease':
                if row['generation'] >= 2**63-1:
                    raise RestoreInvalid('PERSONAL restored lease generation is exhausted.')
                row.update(owner='', generation=row['generation'] + 1,
                    expires_at='1970-01-01 00:00:00', heartbeat_at=None)
            elif table == 'backup_backuplease':
                row['active'] = 0
            transformed.append([row[c] for c in contract.TABLES[table]])
        expected[table]['rows'] = sorted(transformed, key=contract.canonical)
    database.execute('DELETE FROM django_session')
    database.execute('DELETE FROM jobs_schedulerheartbeat')
    database.execute('UPDATE jobs_jobdefinition SET enabled=0,config_version=config_version+1 WHERE enabled!=0')
    database.execute("UPDATE jobs_schedulerlease SET owner='',generation=generation+1,expires_at='1970-01-01 00:00:00',heartbeat_at=NULL")
    database.execute('UPDATE backup_backuplease SET active=0')
    actual = contract.projection(database)
    if actual != expected:
        raise RestoreInvalid('PERSONAL sanitize changed an unapproved field.')
    changed = {t: dict(before=contract.digest(tables[t]), after=contract.digest(actual[t]))
        for t in tables if tables[t] != actual[t]}
    return actual, changed


def _import_authorizer(action, first, second, database, origin):
    """The post-bootstrap connection cannot change schema or weaken guards."""
    if action in {sqlite3.SQLITE_ALTER_TABLE, sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH,
            sqlite3.SQLITE_CREATE_INDEX, sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_CREATE_TRIGGER,
            sqlite3.SQLITE_CREATE_VIEW, sqlite3.SQLITE_CREATE_VTABLE, sqlite3.SQLITE_DROP_INDEX,
            sqlite3.SQLITE_DROP_TABLE, sqlite3.SQLITE_DROP_TRIGGER, sqlite3.SQLITE_DROP_VIEW,
            sqlite3.SQLITE_DROP_VTABLE}:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA and first.lower() in {'foreign_keys', 'recursive_triggers',
            'writable_schema', 'ignore_check_constraints'} and second is not None:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def restore_personal(personal, package_root, restore_root, target_name, *, owner=None):
    """Return a durable RestoreTestRecord; materialize only a new private child.

    integrity binds exact pre-sanitize personal hashes plus exact allowed deltas.
    PERSONAL-only always reports market_state=MISSING, never exact market replay.
    """
    if connection.in_atomic_block:
        raise RestoreInvalid('PERSONAL restore requires no live write transaction.')
    record = BackupRecord.objects.get(pk=personal.pk)
    if (record.status != 'READY' or record.package_name != record.pk.hex or
            record.owner_id != (owner.pk if owner else None)):
        raise RestoreInvalid('A durable owner-bound READY PERSONAL record is required.')
    attempt = RestoreTestRecord.objects.create(backup=record, owner=owner, status='RUNNING')
    staging = None
    try:
        if type(target_name) is not str or not _TARGET.fullmatch(target_name):
            raise RestoreInvalid('PERSONAL target name is invalid.')
        packages, root = _safe_root(package_root), _safe_root(restore_root)
        if root == packages or root.is_relative_to(packages) or packages.is_relative_to(root):
            raise RestoreInvalid('PERSONAL restore root must be isolated.')
        target = root / target_name
        BodyStore._check_components(target)
        if target.exists():
            raise RestoreInvalid('PERSONAL restore target must be new and empty.')
        package = packages / record.package_name
        BodyStore._check_components(package)
        if not package.is_dir() or package.is_symlink():
            raise RestoreInvalid('PERSONAL package directory is unsafe.')
        manifest, tables = _load(record, package)
        if shutil.disk_usage(root).free < manifest['files']['personal.json']['size'] * 4 + 16*1024*1024:
            raise RestoreInvalid('Insufficient PERSONAL restore capacity.')
        staging = root / f'.restore-staging-{target_name}-{attempt.pk.hex}'
        staging.mkdir(mode=0o700)
        _write(staging / 'RESTORE_DISABLED.json', contract.canonical(dict(scheduler=False,
            collectors=False, external_requests=False, backup_publication=False, market_state='MISSING')))
        database = staging / '.database.sqlite3.unverified'
        seed_rows = _bootstrap(database, tables, manifest)
        with closing(sqlite3.connect(database)) as restored:
            limit_restore_database(restored)
            restored.execute('PRAGMA foreign_keys=ON')
            restored.execute('PRAGMA recursive_triggers=ON')
            restored.set_authorizer(_import_authorizer)
            with restored:
                _import_rows(restored, tables, seed_rows)
                if contract.projection(restored) != tables:
                    raise RestoreInvalid('PERSONAL imported table hashes/counts differ.')
                _verify_history(restored)
                actual, changed = _sanitize(restored, tables)
            if (restored.execute('PRAGMA integrity_check').fetchone() != ('ok',) or
                    restored.execute('PRAGMA foreign_key_check').fetchone() is not None or
                    contract.schema_hash(restored) != manifest['schema_hash']):
                raise RestoreInvalid('PERSONAL final integrity/FK/schema differs.')
        os.replace(database, staging / 'database.sqlite3')
        if target.exists():
            raise RestoreInvalid('PERSONAL restore target appeared during verification.')
        os.rename(staging, target)
        attempt.status = 'PASS'
        attempt.integrity = dict(personal_hash=manifest['personal_hash'], snapshot_id=manifest['snapshot_id'],
            source_snapshot_sha256=manifest['source_snapshot_sha256'], schema_hash=manifest['schema_hash'],
            source_table_hashes=manifest['table_hashes'], restored_table_hashes=contract.table_hashes(actual),
            sanitized_tables=sorted(changed), sanitize_changes=changed, market_state='MISSING',
            history_verified=True, foreign_keys=True, immutable_guards=True,
            scheduler_disabled=True, collectors_disabled=True, backup_publication_disabled=True,
            initial_seed_bootstrap='FIXED_INITIAL_BEFORE_TRUSTED_SEED_MIGRATION')
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=['status', 'integrity', 'finished_at'])
        return attempt
    except Exception as exc:
        attempt.status = 'FAILED'
        attempt.error_category = 'PERSONAL_RESTORE_FAILED' + ('_STAGING_RETAINED' if staging and staging.exists() else '')
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=['status', 'error_category', 'finished_at'])
        if isinstance(exc, (sqlite3.DatabaseError, OSError, BackupInvalid, ValueError, TypeError, KeyError, IndexError)):
            raise RestoreInvalid('PERSONAL isolated restore could not verify package data.') from exc
        raise
