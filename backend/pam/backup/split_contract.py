"""Closed PERSONAL v2 scalar/table contract; package data cannot select SQL or imports.

Two regular files only, with backend-specific PERSONAL bounds and a 1 MiB manifest. Scalar
types come from these exact columns in trusted current models, never the package.
Existing frozen input-capture JSON is preserved verbatim; no market table/body
is part of PERSONAL. A future schema needs an explicit contract revision.
"""

import re
import warnings
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from sqlite3 import Connection as SQLiteConnection
from uuid import UUID

from django.apps import apps
from django.db import connection
from django.db.models import BooleanField, UUIDField

from .bundle import RestoreInvalid, canonical, digest, iter_records, table_hashes as table_hashes

FORMAT = 'pam-split-backup-v2'
MAX_PERSONAL_BYTES = 128 * 1024 * 1024
MAX_POSTGRESQL_PERSONAL_BYTES = 256 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_MARKET_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_TABLE_ROWS = 100000
MAX_TOTAL_ROWS = 500000
MAX_CELL_BYTES = 16 * 1024 * 1024
SHA256 = re.compile(r'[0-9a-f]{64}\Z')

TABLES = {
    'accounts_accountconfirmation': tuple('id owner_id module period as_of_date confirmed_at source_kind carry_from_id schema_version content_hash preview_id idempotency_key request_hash published_generation purpose'.split()),
    'accounts_bondholding': tuple('id owner_id instrument_id created_at archived_at bank_code'.split()),
    'accounts_bondholdingrevision': tuple('revision_id logical_entity_type logical_entity_id previous_revision_id created_at as_of_date calendar_id source_timezone source_reference evidence_reference holding_id confirmation_id face_amount_minor quantity_basis original_units_scaled face_value_per_unit_minor unit_source_kind unit_source_confirmation_id total_cost_minor operation purchase_lots'.split()),
    'accounts_bondinstrument': tuple('id bond_code created_at'.split()),
    'accounts_cashposition': tuple('id owner_id cash_kind created_at'.split()),
    'accounts_cashpositionrevision': tuple('revision_id logical_entity_type logical_entity_id previous_revision_id created_at as_of_date calendar_id source_timezone source_reference evidence_reference position_id confirmation_id amount_minor currency cash_kind storage_label planned_use intended_asset_class intended_equity_bucket operation'.split()),
    'accounts_cashflowevent': tuple('id owner_id kind as_of_date amount_minor label simulation_id actual_revision_id plan_id plan_revision_id idempotency_key request_hash published_generation created_at cash_position_revision_id deduplication_key'.split()),
    'accounts_dcaplan': tuple('id holding_id owner_id module fund_id created_at'.split()),
    'accounts_dcaplanrevision': tuple('revision_id logical_entity_type logical_entity_id previous_revision_id created_at as_of_date calendar_id source_timezone source_reference evidence_reference plan_id confirmation_id amount_minor frequency_kind frequency_schema_version active effective_date purchase_terms removed'.split()),
    'accounts_fundinstrument': tuple('id fund_code created_at'.split()),
    'accounts_datedfundcheck': tuple('id holding_id anchor_revision_id as_of_date preview_id idempotency_key content_hash request_hash published_generation payload payload_hash created_at'.split()),
    'accounts_fundcalculationcheck': tuple('id holding_revision_id payload payload_hash created_at'.split()),
    'accounts_holding': tuple('id owner_id fund_id module bucket created_at archived_at'.split()),
    'accounts_holdingrevision': tuple('revision_id logical_entity_type logical_entity_id previous_revision_id created_at as_of_date calendar_id source_timezone source_reference evidence_reference holding_id confirmation_id units_scaled total_cost_minor pending_kind pending_amount_minor pending_units_scaled included_in_total_cost included_in_cash attribution conflict_status operation'.split()),
    'accounts_financialstaterevision': tuple('id owner_id previous_revision_id as_of_date payload content_hash published_generation idempotency_key created_at'.split()),
    'accounts_investmentresolution': tuple('id owner_id preview_id content_hash base_generation published_generation created_at'.split()),
    'accounts_investmentsettlement': tuple('id owner_id confirmation_id cash_event_id fund_revision_id bond_revision_id kind amount_minor quantity_delta removed_cost_minor realized_pl_minor interest_minor created_at cash_position_revision_id'.split()),
    'auth_group': tuple('id name'.split()),
    'auth_group_permissions': tuple('id group_id permission_id'.split()),
    'auth_permission': tuple('id name content_type_id codename'.split()),
    'auth_user': tuple('id password last_login is_superuser username first_name last_name email is_staff is_active date_joined'.split()),
    'auth_user_groups': tuple('id user_id group_id'.split()),
    'auth_user_user_permissions': tuple('id user_id permission_id'.split()),
    'authentication_loginattempt': tuple('id dimension identifier failures last_attempt_at cooldown_until'.split()),
    'backup_backuplease': tuple('id record_id active acquired_at'.split()),
    'backup_backuprecord': tuple('id owner_id status copy_scope started_at finished_at snapshot_at package_name manifest_sha256 encrypted_sha256 recipient_fingerprint error_category'.split()),
    'backup_restoretestrecord': tuple('id backup_id owner_id status started_at finished_at error_category integrity'.split()),
    'calculation_calculatedmetric': tuple('id run_id metric_key value unit state not_evaluated_reason as_of_date input_dates provenance input_manifest input_hash context_hash calculator_version'.split()),
    'calculation_captureclosure': tuple('id capture_id reason created_at'.split()),
    'calculation_currentassessment': tuple('owner_id assessment_id'.split()),
    'calculation_exactreplayevidence': tuple('id run_id authorization_reference pin_groups created_at'.split()),
    'calculation_finding': tuple('id assessment_id rule_id rule_version module scope lifecycle status payload input_hash'.split()),
    'calculation_inputcapture': tuple('id owner_id strategy_version_id generation valuation_date valuation_at context_manifest context_hash manifest input_hash pin_groups created_at'.split()),
    'calculation_resolvedriskevent': tuple('id previous_finding_id new_assessment_id reason created_at'.split()),
    'calculation_riskassessment': tuple('id run_id strategy_version_id investment_risk_status data_status worst_known_risk coverage data_evaluation known_findings unknown_rules not_applicable_rules info_items rebalance aggregate_manifest aggregate_hash'.split()),
    'calculation_valuationrun': tuple('id owner_id strategy_version_id capture_id valuation_date valuation_at data_generation calculator_name calculator_version context_manifest context_hash input_manifest input_hash compact_manifest compact_hash created_at'.split()),
    'core_apimutationreceipt': tuple('id owner_id mutation_kind idempotency_key request_hash result_kind result_id result_hash created_at schema_version'.split()),
    'core_coreaudit': tuple('id actor_id created_at schema_version payload content_hash'.split()),
    'core_systemstate': tuple('id data_generation schema_version created_at'.split()),
    'django_content_type': tuple('id app_label model'.split()),
    'django_session': tuple('session_key session_data expire_date'.split()),
    'history_dailyassetsnapshot': tuple('id owner_id business_date total_assets net_worth debt_principal equity bond gold cash updated_at'.split()),
    'history_historicalevidencerelease': tuple('id evidence_id reason created_at'.split()),
    'history_historicalreplayevidence': tuple('id owner_id snapshot_id run_id authorization_reference dependency_manifest manifest_hash pin_groups created_at'.split()),
    'history_historicalreport': tuple('id owner_id report_kind report_start_period report_end_period report_version created_at coverage_status payload payload_hash input_manifest input_root manifest_hash selection_hash schema_version canonicalization_version hash_algorithm_version'.split()),
    'history_historicalreportitem': tuple('id report_id period snapshot_id summary leaf_digest'.split()),
    'history_historycorrectionrun': tuple('id owner_id artifact_kind artifact_id original_strategy_bindings original_artifact_hash base_amendment_id input_manifest input_hash calculator_versions rule_versions output_manifest output_hash replay_mode schema_version canonicalization_version hash_algorithm_version created_at'.split()),
    'history_monthlysnapshot': tuple('id owner_id period snapshot_kind period_end captured_at strategy_version_id strategy_hash valuation_run_id risk_assessment_id coverage_status payload payload_hash input_manifest input_root manifest_hash selection_hash schema_version canonicalization_version hash_algorithm_version'.split()),
    'history_monthlysnapshotitem': tuple('id snapshot_id item_key item_type status frozen_value unit reason business_dates provenance metadata leaf_digest'.split()),
    'history_reportamendment': tuple('id owner_id correction_run_id corrected_at reason original_value_hash corrected_payload corrected_payload_hash correction_manifest manifest_hash original_strategy_bindings schema_version canonicalization_version hash_algorithm_version original_report_id previous_amendment_id'.split()),
    'history_snapshotamendment': tuple('id owner_id correction_run_id corrected_at reason original_value_hash corrected_payload corrected_payload_hash correction_manifest manifest_hash original_strategy_bindings schema_version canonicalization_version hash_algorithm_version original_snapshot_id previous_amendment_id'.split()),
    'jobs_jobattempt': tuple('id run_id number owner fencing_generation status started_at finished_at error_category'.split()),
    'jobs_jobbatch': tuple('id run_id batch_key checkpoint result committed_at'.split()),
    'jobs_jobdefinition': tuple('id job_key handler_key enabled config_version config version_bindings start_at interval_seconds next_slot missed_policy misfire_grace_seconds max_attempts last_success_at last_success_data_date'.split()),
    'jobs_jobrun': tuple('id definition_id scheduled_slot status attempt config_version version_bindings owner fencing_generation started_at finished_at error_category checkpoint result coalesced_slots latest_source_as_of last_success_data_date'.split()),
    'jobs_maintenancerecord': tuple('id event release_ref occurred_at recorded_at'.split()),
    'jobs_schedulerheartbeat': tuple('lease_id owner generation observed_at status'.split()),
    'jobs_schedulerlease': tuple('id owner generation expires_at heartbeat_at'.split()),
    'jobs_systemsetting': tuple('key version value updated_at'.split()),
    'strategy_goaldefinition': tuple('id strategy_version_id enabled target_age age_reference_age age_reference_date target_date currency target_assets_minor monthly_living_expense_minor planning_return_scaled annual_contribution_minor'.split()),
    'strategy_capitalstate': tuple('owner_id phase assessment_id can_confirm queue'.split()),
    'strategy_savingsreservation': tuple('id owner_id event_key split'.split()),
    'strategy_strategyactivation': tuple('id strategy_version_id effective_at created_at previous_activation_id'.split()),
    'strategy_strategyparameter': tuple('id strategy_version_id key value_type unit canonical_value scaled_value'.split()),
    'strategy_strategyversion': tuple('id schema_version parent_version_id content_hash created_at effective_at change_summary source authority created_by_id preview_id idempotency_key request_hash published_generation'.split()),
}

LEGACY_SETTLEMENT_COLUMNS = tuple(c for c in TABLES['accounts_investmentsettlement'] if c != 'cash_position_revision_id')
CASH_ACCOUNT_PAYMENT_COLUMNS = ('cash_position_revision_id', 'deduplication_key')
LEGACY_CASHFLOW_COLUMNS = tuple(c for c in TABLES['accounts_cashflowevent'] if c not in CASH_ACCOUNT_PAYMENT_COLUMNS)
LEGACY_DCA_COLUMNS = tuple('id holding_id created_at'.split())
DCA_TERMS_REVISION_COLUMNS = tuple(c for c in TABLES['accounts_dcaplanrevision'] if c != 'removed')
LEGACY_DCA_REVISION_COLUMNS = tuple(c for c in DCA_TERMS_REVISION_COLUMNS if c != 'purchase_terms')
LEGACY_BOND_REVISION_COLUMNS = tuple(c for c in TABLES['accounts_bondholdingrevision'] if c != 'purchase_lots')
LEGACY_BOND_HOLDING_COLUMNS = tuple(c for c in TABLES['accounts_bondholding'] if c != 'bank_code')
LEGACY_CASH_REVISION_COLUMNS = tuple('revision_id logical_entity_type logical_entity_id previous_revision_id created_at as_of_date calendar_id source_timezone source_reference evidence_reference position_id confirmation_id amount_minor currency intended_asset_class intended_equity_bucket operation'.split())
CASH_DETAILS_REVISION_COLUMNS = tuple('revision_id logical_entity_type logical_entity_id previous_revision_id created_at as_of_date calendar_id source_timezone source_reference evidence_reference position_id confirmation_id amount_minor currency cash_kind storage_label intended_asset_class intended_equity_bucket operation'.split())


_LEGACY_COLUMNS = {
    'accounts_bondholding': (LEGACY_BOND_HOLDING_COLUMNS,),
    'accounts_investmentsettlement': (LEGACY_SETTLEMENT_COLUMNS,),
    'accounts_cashflowevent': (LEGACY_CASHFLOW_COLUMNS,),
    'accounts_bondholdingrevision': (LEGACY_BOND_REVISION_COLUMNS,),
    'accounts_dcaplanrevision': (LEGACY_DCA_REVISION_COLUMNS, DCA_TERMS_REVISION_COLUMNS),
    'accounts_dcaplan': (LEGACY_DCA_COLUMNS,),
    'accounts_cashpositionrevision': (LEGACY_CASH_REVISION_COLUMNS, CASH_DETAILS_REVISION_COLUMNS),
}
CAPITAL_TABLES = frozenset({'strategy_capitalstate', 'strategy_savingsreservation'})
DAILY_TABLE = 'history_dailyassetsnapshot'
OPTIONAL_TABLES = CAPITAL_TABLES | frozenset({
    DAILY_TABLE,
    'accounts_datedfundcheck', 'accounts_cashflowevent', 'accounts_fundcalculationcheck',
    'accounts_investmentsettlement', 'accounts_financialstaterevision', 'accounts_investmentresolution',
})


def table_columns(tables, table):
    """Select a trusted historical schema; archives never choose SQL names."""
    for columns in _LEGACY_COLUMNS.get(table, ()):
        if tables[table]['columns'] == list(columns):
            return columns
    return TABLES[table]


def records(tables, table):
    if table in OPTIONAL_TABLES and table not in tables:
        return []
    return list(iter_records(tables[table], table_columns(tables, table)))


def personal_byte_limit(source_backend):
    return MAX_POSTGRESQL_PERSONAL_BYTES if source_backend == 'postgresql' else MAX_PERSONAL_BYTES


def schema_hash(database):
    return digest([list(row) for row in database.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name")])


def migrations(database):
    return sorted(list(row) for row in table_rows(database, 'django_migrations', ('app', 'name'), MAX_TABLE_ROWS))


def table_columns_in(database, table):
    if isinstance(database, SQLiteConnection):
        return {row[1] for row in database.execute(f'PRAGMA table_info("{table}")')}
    return database.table_columns(table)


def table_rows(database, table, columns, limit):
    if isinstance(database, SQLiteConnection):
        quoted = ','.join(f'"{column}"' for column in columns)
        return database.execute(f'SELECT {quoted} FROM "{table}" LIMIT ?', (limit,))
    return database.table_rows(table, columns, limit)


def table_has_rows(database, table):
    if isinstance(database, SQLiteConnection):
        return database.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone() is not None
    return database.table_has_rows(table)


def project_tables(database, allowlist, component, *, max_bytes=None, omit_sessions=False):
    tables = {}
    size = 0
    for table, columns in allowlist.items():
        actual = table_columns_in(database, table)
        if not actual and table == DAILY_TABLE:
            from .schema_compat import DAILY_ASSET_MIGRATION
            if list(DAILY_ASSET_MIGRATION) not in migrations(database):
                continue
        if not actual and table in CAPITAL_TABLES and ['strategy', '0008_capital_state'] not in migrations(database):
            continue
        if component == 'PERSONAL':
            columns = next((older for older in _LEGACY_COLUMNS.get(table, ())
                            if actual == set(older)), columns)
        if actual != set(columns):
            message = ('PERSONAL schema columns are incompatible.' if component == 'PERSONAL'
                       else f'{component} source columns differ.')
            raise RestoreInvalid(message)
        rows = []
        if not (omit_sessions and table == 'django_session'):
            for row in table_rows(database, table, columns, MAX_TABLE_ROWS + 1):
                values = list(row)
                if max_bytes is not None:
                    size += len(canonical(values))
                    if size > max_bytes:
                        raise RestoreInvalid(f'{component} source projection byte bound exceeded.')
                rows.append(values)
        tables[table] = dict(columns=list(columns), rows=sorted(rows, key=canonical))
    return tables


def projection(database, *, omit_sessions=False):
    # New exports keep the shape of django_session without reading live credentials.
    tables = project_tables(database, TABLES, 'PERSONAL', omit_sessions=omit_sessions)
    validate_tables(tables)
    return tables


def table_rows_for_validation(entry, columns, total, component):
    if (type(entry) is not dict or set(entry) != {'columns', 'rows'}
            or entry['columns'] != list(columns) or type(entry['rows']) is not list):
        raise RestoreInvalid(f'{component} column allowlist differs.')
    rows = entry['rows']
    if len(rows) > MAX_TABLE_ROWS or total + len(rows) > MAX_TOTAL_ROWS:
        raise RestoreInvalid(f'{component} row bound exceeded.')
    return rows


def validate_scalars(tables, allowlist, models, component, *, strict_market=False):
    total = 0
    for table, columns in allowlist.items():
        rows = table_rows_for_validation(tables[table], columns, total, component)
        total += len(rows)
        fields = {f.column: f for f in models[table]._meta.local_fields}
        seen = set()
        for row in rows:
            if type(row) is not list or len(row) != len(columns):
                raise RestoreInvalid(f'{component} row shape differs.')
            if strict_market:
                if row[0] in seen:
                    raise RestoreInvalid(f'{component} duplicate primary identity.')
                seen.add(row[0])
            for column, cell in zip(columns, row, strict=True):
                field = fields[column]
                kind = 'bool' if isinstance(field, BooleanField) else field.db_type(connection).lower()
                if cell is None:
                    if not field.null:
                        raise RestoreInvalid(f'{component} required scalar is missing.')
                elif 'int' in kind or kind == 'bool':
                    if (type(cell) is not int or not -(2**63) <= cell < 2**63
                            or (kind == 'bool' and cell not in (0, 1))):
                        raise RestoreInvalid(f'{component} integer scalar is invalid.')
                elif type(cell) is not str or len(cell.encode('utf-8')) > MAX_CELL_BYTES:
                    raise RestoreInvalid(f'{component} text scalar is invalid.')
                elif strict_market:
                    if isinstance(field, UUIDField) and (len(cell) != 32 or UUID(cell).hex != cell):
                        raise RestoreInvalid(f'{component} UUID scalar is invalid.')
                    if field.max_length is not None and len(cell) > field.max_length:
                        raise RestoreInvalid(f'{component} text field bound exceeded.')
        if rows != sorted(rows, key=canonical):
            raise RestoreInvalid(f'{component} row order is not canonical.')


def snapshot_capabilities():
    return {'daily_asset_snapshots': True}


def validate_snapshot_capability(header, tables):
    if 'capabilities' in header:
        flags = header['capabilities']
        if type(flags) is not dict or flags.keys() != {'daily_asset_snapshots'} or flags['daily_asset_snapshots'] is not True:
            raise RestoreInvalid('Invalid daily_asset_snapshots capability.')
        if type(tables) is not dict or DAILY_TABLE not in tables:
            raise RestoreInvalid('Declared daily_asset_snapshots table is missing.')
    elif type(tables) is dict and DAILY_TABLE not in tables:
        warnings.warn('Legacy backup lacks daily_asset_snapshots; historical asset peaks are missing.',
                      RuntimeWarning, stacklevel=2)
        return
    if type(tables) is not dict:
        raise RestoreInvalid('Invalid daily_asset_snapshots payload.')
    columns = TABLES[DAILY_TABLE]
    rows = table_rows_for_validation(tables[DAILY_TABLE], columns, 0, 'daily_asset_snapshots')
    ids, days = set(), set()
    for row in rows:
        try:
            if type(row) is not list or len(row) != len(columns):
                raise ValueError
            pk, owner, day, *amounts, updated = row
            if type(pk) is not int or type(owner) is not int or pk in ids or (owner, day) in days:
                raise ValueError
            if date.fromisoformat(day).isoformat() != day or 'T' not in updated and ' ' not in updated:
                raise ValueError
            datetime.fromisoformat(updated)
            if any(value is not None and (type(value) is not str or not Decimal(value).is_finite())
                   for value in amounts):
                raise ValueError
            ids.add(pk)
            days.add((owner, day))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise RestoreInvalid('Corrupt daily_asset_snapshots row.') from exc


def validate_tables(tables):
    optional = OPTIONAL_TABLES
    if (type(tables) is not dict or not set(TABLES) - optional <= set(tables) <= set(TABLES)
            or ('accounts_cashflowevent' not in tables
                and (optional - CAPITAL_TABLES - {DAILY_TABLE, 'accounts_financialstaterevision', 'accounts_investmentresolution'}).intersection(tables))):
        raise RestoreInvalid('PERSONAL table allowlist differs.')
    models = {m._meta.db_table: m for m in apps.get_models(include_auto_created=True)}
    allowlist = {table: table_columns(tables, table) for table in TABLES if table in tables}
    validate_scalars(tables, allowlist, models, 'PERSONAL')
    from .calculation_closure import validate_personal_closure
    validate_personal_closure(tables)
    from .fund_checks import validate_fund_checks
    validate_fund_checks(tables)
    from .dca_purchase import validate_purchase_terms
    validate_purchase_terms(tables)
    from .bond_lots import validate_bond_lots
    validate_bond_lots(tables)
    from .investment_settlements import validate_investment_settlements
    validate_investment_settlements(tables)
    from .financial_state import validate_financial_state
    validate_financial_state(tables)
