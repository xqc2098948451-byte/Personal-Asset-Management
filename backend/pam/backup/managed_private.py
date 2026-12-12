"""Closed, encrypted financial archive for a single formal investor."""

import os
import tempfile
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from importlib import import_module
from pathlib import Path
from uuid import uuid4

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.db import connection, models, transaction
from django.db.models.functions import Cast
from django.views.decorators.debug import sensitive_variables

from pam.config.trial_profile import strict_json
from pam.core.models import SystemState
from pam.core.postgresql_guards import (
    lock_postgresql_guard_writes,
    verify_postgresql_guards,
)
from pam.strategy.models import StrategyActivation, StrategyVersion
from pam.strategy.service import configuration

from . import split_contract as contract
from .bundle import iter_records as _table_rows
from .encryption import _RECIPIENT
from .package import BackupInvalid, _hash, _safe_root
from .postgresql_split import postgresql_snapshot, sqlite_scalar
from .restore import RestoreInvalid, _regular
from .split_encryption import _HEADER, _age_stream

FORMAT = 'pam-managed-private-v1'
_ACTIVATION = 'managed_accounts_managedstrategyactivation'
_STRATEGY = 'strategy_strategyversion'
_SEED = import_module('pam.strategy.migrations.0002_product_baseline_seed')
_CONFIRMATION = 'accounts_accountconfirmation'
_MAX_BYTES = contract.MAX_POSTGRESQL_PERSONAL_BYTES

# Explicit rooted selection in SQL. References are independently checked after
# selection so a bad relation can never enlarge the scope of a private package.
_OWNER_PATHS = {
    'accounts_accountconfirmation': 'owner_id',
    'accounts_bondholding': 'owner_id',
    'accounts_bondholdingrevision': 'holding__owner_id',
    'accounts_cashposition': 'owner_id',
    'accounts_cashpositionrevision': 'position__owner_id',
    'accounts_cashflowevent': 'owner_id',
    'accounts_dcaplan': 'owner_id',
    'accounts_dcaplanrevision': 'plan__owner_id',
    'accounts_datedfundcheck': 'holding__owner_id',
    'accounts_fundcalculationcheck': 'holding_revision__holding__owner_id',
    'accounts_holding': 'owner_id',
    'accounts_holdingrevision': 'holding__owner_id',
    'accounts_financialstaterevision': 'owner_id',
    'accounts_investmentresolution': 'owner_id',
    'accounts_investmentsettlement': 'owner_id',
    'calculation_calculatedmetric': 'run__owner_id',
    'calculation_captureclosure': 'capture__owner_id',
    'calculation_currentassessment': 'owner_id',
    'calculation_exactreplayevidence': 'run__owner_id',
    'calculation_finding': 'assessment__run__owner_id',
    'calculation_inputcapture': 'owner_id',
    'calculation_resolvedriskevent': 'new_assessment__run__owner_id',
    'calculation_riskassessment': 'run__owner_id',
    'calculation_valuationrun': 'owner_id',
    'core_apimutationreceipt': 'owner_id',
    'core_coreaudit': 'actor_id',
    contract.DAILY_TABLE: 'owner_id',
    'history_historicalevidencerelease': 'evidence__owner_id',
    'history_historicalreplayevidence': 'owner_id',
    'history_historicalreport': 'owner_id',
    'history_historicalreportitem': 'report__owner_id',
    'history_historycorrectionrun': 'owner_id',
    'history_monthlysnapshot': 'owner_id',
    'history_monthlysnapshotitem': 'snapshot__owner_id',
    'history_reportamendment': 'owner_id',
    'history_snapshotamendment': 'owner_id',
    'strategy_capitalstate': 'owner_id',
    'strategy_savingsreservation': 'owner_id',
    'strategy_goaldefinition': 'strategy_version__created_by_id',
    'strategy_strategyparameter': 'strategy_version__created_by_id',
    _STRATEGY: 'created_by_id',
    _ACTIVATION: 'owner_id',
}
_INSTRUMENT_PATHS = {
    'accounts_bondinstrument': (('bondholding', 'instrument_id'),),
    'accounts_fundinstrument': (('holding', 'fund_id'), ('dcaplan', 'fund_id')),
}
_COLUMNS = {table: contract.TABLES[table] for table in (*_OWNER_PATHS, *_INSTRUMENT_PATHS)
            if table != _ACTIVATION}
_COLUMNS[_ACTIVATION] = ('id', 'owner_id', 'strategy_version_id', 'effective_at', 'created_at', 'previous_activation_id')


@dataclass(frozen=True)
class PrivateBackup:
    path: Path
    user_id: int
    ciphertext_sha256: str


def _valid_user_id(user_id):
    return type(user_id) is int and 0 < user_id < 2**31


def _model_inventory():
    return {model._meta.db_table: model for model in apps.get_models(include_auto_created=True)}


def empty_tables():
    return {name: {'columns': list(columns), 'rows': []} for name, columns in _COLUMNS.items()}


def _generation(rows):
    return max((value for row in rows for column, value in row.items()
                if column in ('generation', 'published_generation', 'data_generation') and type(value) is int),
               default=0)


def _logical_dependencies(table, row):
    if table == 'history_historycorrectionrun':
        if row['artifact_kind'] == 'SNAPSHOT':
            artifact, amendment = 'history_monthlysnapshot', 'history_snapshotamendment'
        elif row['artifact_kind'] == 'REPORT':
            artifact, amendment = 'history_historicalreport', 'history_reportamendment'
        else:
            raise RestoreInvalid('Invalid managed history correction kind.')
        yield artifact, row['artifact_id']
        if row['base_amendment_id']:
            yield amendment, row['base_amendment_id']
    if table == 'accounts_cashflowevent' and row['actual_revision_id']:
        # Deliberately polymorphic; the exact archived revision is checked by the cashflow contract.
        yield 'actual_revision', row['actual_revision_id']


def _import_order(tables, user_id):
    inventory = _model_inventory()
    tree = {}
    relations = {}
    for table, entry in tables.items():
        if not entry['rows']:
            continue
        meta = inventory[table]._meta
        relations[table] = [(field.column, field.related_model._meta.db_table)
                            for field in meta.local_concrete_fields if field.is_relation]
        for row in _table_rows(entry):
            key = table, row[meta.pk.column]
            if key in tree:
                raise RestoreInvalid('Managed private archive has duplicate row identities.')
            tree[key] = row

    confirmations = sorted((key for key in tree if key[0] == _CONFIRMATION),
                           key=lambda key: tree[key]['published_generation'])
    prior_confirmations = dict(zip(confirmations[1:], confirmations))
    # An archive confirmation requires its previous zero balance to exist.
    archive_dependencies = defaultdict(set)
    for (table, _), row in tree.items():
        if table == 'accounts_cashpositionrevision' and row.get('operation') == 'ARCHIVE':
            archive_dependencies[row['confirmation_id']].add((table, row['previous_revision_id']))
    future = defaultdict(list)
    waiting = {}
    for key, row in tree.items():
        table, _ = key
        dependencies = set(_logical_dependencies(table, row))
        dependencies.update((parent, row[column]) for column, parent in relations[table] if row.get(column) is not None)
        if table == _CONFIRMATION:
            dependencies.update(archive_dependencies.get(row['id'], ()))
        if key in prior_confirmations:
            dependencies.add(prior_confirmations[key])
        if table == 'accounts_cashflowevent' and row['actual_revision_id']:
            value = row['actual_revision_id']
            dependencies.remove(('actual_revision', value))
            matching = {(kind, value) for kind in ('accounts_holdingrevision', 'accounts_bondholdingrevision')
                        if (kind, value) in tree}
            if len(matching) != 1:
                raise RestoreInvalid('Managed private archive reference closure differs.')
            dependencies.update(matching)
        for external in ((get_user_model()._meta.db_table, user_id), (_STRATEGY, _SEED.INITIAL_ID.hex)):
            dependencies.discard(external)
        if any(parent not in tree for parent in dependencies):
            raise RestoreInvalid('Managed private archive reference closure differs.')
        waiting[key] = len(dependencies)
        for parent in dependencies:
            future[parent].append(key)
    ready = deque(key for key, count in waiting.items() if count == 0)
    order = []
    while ready:
        key = ready.popleft()
        order.append((key[0], tree[key]))
        for child in future[key]:
            waiting[child] -= 1
            if waiting[child] == 0:
                ready.append(child)
    if len(order) != len(tree):
        raise RestoreInvalid('Managed private archive contains cyclic row references.')
    return order


def _upgrade_legacy_tables(tables):
    if type(tables) is dict and _COLUMNS.keys() - tables.keys() in (
            {contract.DAILY_TABLE}, contract.CAPITAL_TABLES, contract.CAPITAL_TABLES | {contract.DAILY_TABLE}):
        return {**empty_tables(), **tables}
    return tables


def _validate_tables(tables, user_id):
    tables = _upgrade_legacy_tables(tables)
    if type(tables) is not dict or tables.keys() != _COLUMNS.keys():
        raise RestoreInvalid('Managed private archive table allowlist differs.')
    total = 0
    for table, columns in _COLUMNS.items():
        entry = tables[table]
        if table == 'accounts_cashflowevent' and isinstance(entry, dict):
            columns = contract.table_columns(tables, table)
        rows = contract.table_rows_for_validation(entry, columns, total, 'Managed private archive')
        total += len(rows)
        for row in rows:
            if type(row) is not list or len(row) != len(columns):
                raise RestoreInvalid('Managed private archive row shape differs.')
            for owner_column in ('owner_id', 'actor_id', 'created_by_id'):
                if owner_column in columns:
                    owner = row[columns.index(owner_column)]
                    if type(owner) is not int or owner != user_id:
                        raise RestoreInvalid('Managed private archive account ownership differs.')
    # Reuse existing strictly typed financial closure checks with synthetic
    # context. These two entries are purely in-memory, and never leave validation.
    compatible = {table: {'columns': list(columns), 'rows': []} for table, columns in contract.TABLES.items()}
    compatible.update((table, entry) for table, entry in tables.items() if table != _ACTIVATION)
    compatible['auth_user']['rows'] = [[user_id, '!', None, 0, '', '', '', '', 0, 0, '1970-01-01 00:00:00']]
    compatible['core_systemstate']['rows'] = [[SystemState._meta.pk.get_default().hex,
        _generation(row for entry in tables.values() for row in _table_rows(entry)),
        1, '1970-01-01 00:00:00']]
    contract.validate_tables(compatible)
    activation_rows = tables[_ACTIVATION]['rows']
    if activation_rows:
        activation_fields = {field.column: field for field in _model_inventory()[_ACTIVATION]._meta.local_concrete_fields}
        try:
            for row in _table_rows(tables[_ACTIVATION]):
                for column, value in row.items():
                    if column != 'owner_id':
                        _native_scalar(activation_fields[column], value)
        except (TypeError, ValueError, KeyError) as exc:
            raise RestoreInvalid('Managed private archive strategy activation is invalid.') from exc
    return _import_order(tables, user_id)


def private_payload(user_id, tables):
    payload = {'format': FORMAT, 'user_id': user_id, 'capabilities': contract.snapshot_capabilities(), 'tables': tables}
    validate_private_payload(payload, expected_user_id=user_id)
    return payload


def validate_private_payload(payload, *, expected_user_id):
    if (type(payload) is not dict or payload.keys() - {'capabilities'} != {'format', 'user_id', 'tables'}
            or payload.get('format') != FORMAT or not _valid_user_id(expected_user_id)
            or type(payload.get('user_id')) is not int or payload['user_id'] != expected_user_id):
        raise RestoreInvalid('Managed private archive account binding differs.')
    contract.validate_snapshot_capability(payload, payload['tables'])
    return _validate_tables(payload['tables'], expected_user_id)


def _scoped_tables(database, user_id):
    inventory = _model_inventory()
    tables = empty_tables()
    total = 0
    total_bytes = 0
    for table, columns in _COLUMNS.items():
        model = inventory[table]
        query = model._base_manager.using(database.alias).order_by()
        if table in _INSTRUMENT_PATHS:
            filters = models.Q()
            for label, column in _INSTRUMENT_PATHS[table]:
                source = apps.get_model('accounts', label)._base_manager.using(database.alias)
                filters |= models.Q(pk__in=source.filter(owner_id=user_id).order_by().values(column))
            query = query.filter(filters)
        else:
            query = query.filter(**{_OWNER_PATHS[table]: user_id})
        fields = {field.column: field for field in model._meta.local_concrete_fields}
        if fields.keys() != set(columns):
            raise BackupInvalid('Managed private source column inventory differs.')
        selected = tuple(Cast(field.attname, models.TextField()) if isinstance(field, models.JSONField)
                         else field.attname for field in (fields[column] for column in columns))
        rows = tables[table]['rows']
        for record in query.values_list(*selected)[:contract.MAX_TABLE_ROWS + 1].iterator(chunk_size=128):
            row = [sqlite_scalar(value) for value in record]
            total_bytes += len(contract.canonical(row)) + 1
            if total_bytes > _MAX_BYTES:
                raise BackupInvalid('Managed private archive byte bound exceeded.')
            rows.append(row)
            total += 1
            if len(rows) > contract.MAX_TABLE_ROWS or total > contract.MAX_TOTAL_ROWS:
                raise BackupInvalid('Managed private source row bound exceeded.')
        rows.sort(key=contract.canonical)
    return tables


def require_managed_backup_source():
    if (not getattr(settings, 'PAM_MANAGED_ACCOUNTS', False) or connection.vendor != 'postgresql'
            or getattr(settings, 'PAM_MANAGED_RESTORE_DATABASE', None)
            or str(connection.settings_dict['NAME']).startswith('pam_formal_restore_')):
        raise BackupInvalid('A formal PostgreSQL backup source is required.')


def _capture(user_id):
    require_managed_backup_source()
    if not _valid_user_id(user_id):
        raise BackupInvalid('A formal investor account ID is required.')
    account = apps.get_model('managed_accounts', 'ManagedAccount')
    with postgresql_snapshot(connection, scoped_reader=True):
        if not account.objects.filter(user_id=user_id, role='INVESTOR', state__in=('ACTIVE', 'DISABLED')).exists():
            raise BackupInvalid('Managed private backups require an existing investor account.')
        return private_payload(user_id, _scoped_tables(connection, user_id))


def write_managed_ciphertext(root, recipient, age_executable, write_payload):
    if not isinstance(recipient, str) or _RECIPIENT.fullmatch(recipient) is None:
        raise BackupInvalid('A valid X25519 age recipient is required.')
    target = root / f'{uuid4().hex}.age'
    with tempfile.TemporaryDirectory(prefix='.managed-age-', dir=root) as scratch:
        staged = Path(scratch) / 'cipher.age'
        with _age_stream(age_executable, ['-r', recipient, '-o', staged], encrypt=True) as pipe:
            write_payload(pipe)
        _regular(staged)
        os.chmod(staged, 0o600)
        with staged.open('r+b') as stream:
            if stream.read(len(_HEADER)) != _HEADER:
                raise BackupInvalid('Managed ciphertext header differs.')
            os.fsync(stream.fileno())
        digest = _hash(staged)
        os.link(staged, target)
    return target, digest


def create_private_backup(user_id, package_root, recipient, *, age_executable='age'):
    """Publish one ciphertext to a pre-provisioned private directory."""
    root = _safe_root(package_root)
    payload = contract.canonical(_capture(user_id))
    if len(payload) > _MAX_BYTES:
        raise BackupInvalid('Managed private archive byte bound exceeded.')
    target, digest = write_managed_ciphertext(root, recipient, age_executable, lambda pipe: pipe.write(payload))
    return PrivateBackup(target, user_id, digest)


def _decrypt(path, identity_path, digest, age_executable):
    path = Path(path).absolute()
    root = _safe_root(path.parent)
    _regular(path)
    identity = Path(identity_path).absolute()
    _regular(identity)
    if (identity.is_relative_to(root) or (os.name == 'posix' and identity.stat().st_mode & 0o077)
            or type(digest) is not str or not contract.SHA256.fullmatch(digest)
            or path.stat().st_size > _MAX_BYTES + 4 * 1024 * 1024 or _hash(path) != digest):
        raise RestoreInvalid('Managed private ciphertext or separate age identity differs.')
    with _age_stream(age_executable, ['-d', '-i', identity, path], encrypt=False) as pipe:
        raw = pipe.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise RestoreInvalid('Managed private archive byte bound exceeded.')
    try:
        payload = strict_json(raw)
        if contract.canonical(payload) != raw:
            raise ValueError('Noncanonical archive.')
        return payload
    except (ValueError, RecursionError) as exc:
        raise RestoreInvalid('Managed private archive JSON is invalid.') from exc


def _native_scalar(field, value):
    if value is None:
        if not field.null:
            raise ValueError('Missing required field.')
        return None
    if field.is_relation:
        field = field.target_field
    if isinstance(field, models.JSONField):
        # Preserve PostgreSQL JSONB numeric precision without decoding to float.
        return value
    if isinstance(field, models.DateTimeField):
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            raise ValueError('Unexpected archive timestamp offset.')
        return parsed.replace(tzinfo=timezone.utc)
    if isinstance(field, models.DateField):
        return date.fromisoformat(value)
    if isinstance(field, models.BooleanField):
        return bool(value)
    return field.to_python(value)


def _restore_gate(database_name):
    if (not getattr(settings, 'PAM_MANAGED_ACCOUNTS', False) or connection.vendor != 'postgresql'
            or connection.in_atomic_block or not connection.get_autocommit()
            or type(database_name) is not str or not database_name.startswith('pam_formal_restore_')
            or getattr(settings, 'PAM_MANAGED_RESTORE_DATABASE', None) != database_name
            or getattr(settings, 'PAM_PG_SCHEDULER_ENABLED', False)
            or connection.settings_dict['NAME'] != database_name):
        raise RestoreInvalid('An explicitly configured isolated PostgreSQL restore target is required.')


def _assert_empty_target(database_name, inventory):
    # Prevent concurrent writes between emptiness verification and binding.
    names = set(_COLUMNS) | {'auth_user', 'auth_user_groups', 'auth_user_user_permissions',
        'django_session', 'authentication_loginattempt', 'managed_accounts_managedaccount',
        'core_systemstate', 'core_displaysnapshot', 'strategy_strategyactivation', 'jobs_jobdefinition'}
    names.update(table for table in inventory if table.startswith('managed_accounts_'))
    quote = connection.ops.quote_name
    with connection.cursor() as cursor:
        cursor.execute('SELECT current_database()')
        if cursor.fetchone() != (database_name,):
            raise RestoreInvalid('The connected PostgreSQL database name differs.')
        cursor.execute(f'LOCK TABLE {", ".join("public." + quote(name) for name in sorted(names))} IN SHARE ROW EXCLUSIVE MODE')
    for table in sorted(names - {'django_session', 'authentication_loginattempt', 'core_systemstate',
                                 'jobs_jobdefinition', 'strategy_strategyactivation'}):
        query = inventory[table]._base_manager.all()
        if table == _STRATEGY:
            query = query.exclude(pk=_SEED.INITIAL_ID)
        elif table in ('strategy_strategyparameter', 'strategy_goaldefinition'):
            query = query.exclude(strategy_version_id=_SEED.INITIAL_ID)
        if query.exists():
            raise RestoreInvalid('Managed private restore target must have no account data.')
    if (inventory['jobs_jobdefinition'].objects.filter(enabled=True).exists()
            or not SystemState.objects.filter(data_generation=0).exists()
            or StrategyActivation.objects.exclude(pk=_SEED.INITIAL_ACTIVATION_ID).exists()):
        raise RestoreInvalid('Managed private restore target requires an unused stopped runtime.')
    baseline = StrategyVersion.objects.get(pk=_SEED.INITIAL_ID, source='INITIAL', created_by_id__isnull=True)
    if baseline.content_hash != _SEED.CONTENT_HASH:
        raise RestoreInvalid('Managed private restore target strategy baseline differs.')
    configuration(baseline)


def _insert_rows(order, inventory):
    quote = connection.ops.quote_name
    archives = []
    generation = 0
    fields = {table: {field.column: field for field in inventory[table]._meta.local_concrete_fields}
              for table in _COLUMNS}
    with connection.cursor() as cursor:
        for table, row in order:
            if table == _CONFIRMATION:
                next_generation = row['published_generation']
                if next_generation <= generation:
                    raise RestoreInvalid('Managed private confirmation generations differ.')
                generation = next_generation
                SystemState.objects.update(data_generation=generation)
            if table in ('accounts_holding', 'accounts_bondholding') and row['archived_at'] is not None:
                archives.append((table, row['id'], row['archived_at']))
                row = dict(row, archived_at=None)
            values = [_native_scalar(fields[table][column], value) for column, value in row.items()]
            selected = ','.join(quote(column) for column in row)
            placeholders = ','.join('%s::jsonb' if isinstance(fields[table][column], models.JSONField) else '%s'
                                    for column in row)
            cursor.execute(f'INSERT INTO public.{quote(table)} ({selected}) VALUES ({placeholders})', values)
        for table, holding_id, archived_at in archives:
            cursor.execute(f'UPDATE public.{quote(table)} SET archived_at=%s WHERE id=%s',
                           [datetime.fromisoformat(archived_at).replace(tzinfo=timezone.utc), holding_id])
        cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
    SystemState.objects.update(data_generation=_generation(row for _, row in order))


@sensitive_variables('password', 'payload', 'order', 'user')
def restore_private_backup(path, *, identity_path, expected_user_id, username, password, database_name,
                           ciphertext_sha256, age_executable='age'):
    """Bind a private account in a disposable, explicitly configured PostgreSQL candidate."""
    _restore_gate(database_name)
    from pam.authentication.managed_accounts import AccountRejected, normalized_username

    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        raise AccountRejected('PASSWORD_POLICY')
    user = get_user_model()(id=expected_user_id, username=normalized_username(username), is_active=True)
    validate_password(password, user)
    user.set_password(password)
    with postgresql_snapshot(connection, scoped_reader=True):
        pass  # The candidate must have the exact current migration and table inventory.
    payload = _decrypt(path, identity_path, ciphertext_sha256, age_executable)
    order = validate_private_payload(payload, expected_user_id=expected_user_id)
    inventory = _model_inventory()
    account = inventory['managed_accounts_managedaccount']
    with transaction.atomic(durable=True):
        lock_postgresql_guard_writes(connection)
        verify_postgresql_guards(connection)
        _assert_empty_target(database_name, inventory)
        Session.objects.all().delete()
        inventory['authentication_loginattempt'].objects.all().delete()
        user.save(force_insert=True)
        restored = account.objects.create(user=user, role='INVESTOR', state='ACTIVE', activation_digest=None,
                                          activation_expires_at=None, activated_at=datetime.now(timezone.utc))
        inventory['managed_accounts_managedaccountevent'].objects.create(account=restored, action='RESTORE_CANDIDATE')
        _insert_rows(order, inventory)
        supplied = _upgrade_legacy_tables(payload['tables'])
        restored_tables = _scoped_tables(connection, user.pk)
        if supplied['accounts_cashflowevent']['columns'] == list(contract.LEGACY_CASHFLOW_COLUMNS):
            current = restored_tables['accounts_cashflowevent']
            if any(any(cell is not None for cell in row[-2:]) for row in current['rows']):
                raise RestoreInvalid('Legacy managed cashflow gained payment data during restore.')
            current['columns'] = list(contract.LEGACY_CASHFLOW_COLUMNS)
            current['rows'] = sorted((row[:-2] for row in current['rows']), key=contract.canonical)
        if restored_tables != supplied:
            raise RestoreInvalid('Managed private restored rows differ from the supplied archive.')
        with connection.cursor() as cursor:
            if supplied[contract.DAILY_TABLE]['rows']:
                cursor.execute("SELECT setval(pg_get_serial_sequence('public.history_dailyassetsnapshot', 'id'), "
                               "MAX(id), true) FROM public.history_dailyassetsnapshot")
            # Explicit ID insertion must not allow a later invite to reuse that ID.
            cursor.execute("SELECT setval(pg_get_serial_sequence('public.auth_user', 'id'), %s, true)", [user.pk])
    return user.pk
