"""Explicitly allowed historical backup migration prefixes."""
import json
from pathlib import Path
from django.db.migrations.loader import MigrationLoader

from pam.backup.schema_compat import (ASSET_REMOVAL_MIGRATION, CASH_ACCOUNT_SETTLEMENT_MIGRATION,
    DCA_DEDUCTIONS_MIGRATION, CASH_DETAILS_MIGRATION, DCA_MIGRATION, METRIC_MIGRATION,
    DAILY_ASSET_MIGRATION, DISPLAY_SNAPSHOT_MIGRATION,
    REFERENCE_MIGRATION, STRATEGY_V2_MIGRATION, STRATEGY_WEIGHTS_MIGRATION, FUND_DISCLOSURE_MIGRATION, CASHFLOW_MIGRATION,
    YIELD_MIGRATION, WEIGHTED_MODE_MIGRATION, YIELD_RUNTIME_MIGRATION, WORKDAY_MIGRATION,
    DAILY_REFERENCE_MIGRATION, FUND_CHECK_MIGRATION, FUND_FEE_MIGRATION, MAINLAND_REFERENCE_MIGRATION,
    PURCHASE_TERMS_MIGRATION, BOND_LOTS_MIGRATION, COLLECTION_MIGRATION,
    PRODUCT_SUMMARY_MIGRATION, INTRADAY_REFERENCE_MIGRATION, FUND_RETURN_MIGRATION,
    DIVIDEND_RETURN_MIGRATION, DIVIDEND_DATA_MIGRATION, CALENDAR_MIGRATION,
    GOLD_MIGRATION, PURCHASE_OVERRIDE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, trusted_migrations)

AFTER_SETTLEMENT = {('accounts', '0024_bond_holding_bank'), ('accounts', '0025_cash_archive_guard')}
AFTER_OVERRIDE = {('market', '0038_chinabond_bank_guards')}
AFTER_WEIGHTS = {('strategy', '0007_asymmetric'), ('strategy', '0008_capital_state'), ('strategy', '0009_reserve_horizon'),
                 ('strategy', '0010_fmsa_fetched_index')}
AFTER_FINANCIAL_DATE_MIGRATION = AFTER_SETTLEMENT | {
    ASSET_REMOVAL_MIGRATION, DCA_DEDUCTIONS_MIGRATION, CASH_ACCOUNT_SETTLEMENT_MIGRATION,
}


def test_cash_archive_upgrade_preserves_pre_guard_personal_manifests():
    from pam.backup.schema_compat import CASH_ARCHIVE_MIGRATION
    from pam.backup.split_restore import _trusted_personal_migrations

    current = set(MigrationLoader(None).disk_migrations)
    bank = ('accounts', '0024_bond_holding_bank')
    assert {bank, CASH_ARCHIVE_MIGRATION} <= current
    for omitted in (set(), {CASH_ARCHIVE_MIGRATION}, {CASH_ARCHIVE_MIGRATION, bank}):
        assert _trusted_personal_migrations(sorted(map(list, current - omitted)))
    assert not _trusted_personal_migrations(sorted(map(list, current - {bank})))


def test_cash_account_settlement_migration_only_allows_complete_accounts_suffix():
    current = set(MigrationLoader(None).disk_migrations)
    assert AFTER_SETTLEMENT | AFTER_OVERRIDE | AFTER_WEIGHTS <= current
    for ancestor in (CASH_ACCOUNT_SETTLEMENT_MIGRATION, PURCHASE_OVERRIDE_MIGRATION, STRATEGY_WEIGHTS_MIGRATION):
        assert not trusted_migrations(sorted(map(list, current - {ancestor})))
    current -= AFTER_SETTLEMENT
    assert CASH_ACCOUNT_SETTLEMENT_MIGRATION in current
    assert trusted_migrations(sorted(map(list, current - {CASH_ACCOUNT_SETTLEMENT_MIGRATION})))
    assert not trusted_migrations(sorted(map(list, current - {DCA_DEDUCTIONS_MIGRATION})))


def test_financial_guard_migration_preserves_the_actual_previous_guard_schema():
    current = set(MigrationLoader(None).disk_migrations)
    assert {FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION} <= current
    assert trusted_migrations(sorted(map(list, current - AFTER_FINANCIAL_DATE_MIGRATION - {FINANCIAL_DATE_MIGRATION})))
    assert not trusted_migrations(sorted(map(list, current - {DATED_FUND_CHECK_MIGRATION})))


def test_display_snapshots_preserve_previous_backup_graphs():
    current = set(MigrationLoader(None).disk_migrations)
    assert DISPLAY_SNAPSHOT_MIGRATION in current

    def manifest(rows):
        return [list(row) for row in sorted(rows)]

    previous = current - {DISPLAY_SNAPSHOT_MIGRATION}
    assert trusted_migrations(manifest(current))
    assert trusted_migrations(manifest(previous))
    previous -= AFTER_OVERRIDE
    assert trusted_migrations(manifest(previous - {PURCHASE_OVERRIDE_MIGRATION, GOLD_MIGRATION}))
    required = ('core', '0002_api_mutation_receipt')
    assert required in previous
    assert not trusted_migrations(manifest(previous - {required}))
    assert not trusted_migrations(manifest(previous | {('core', '0003_unknown')}))


def test_daily_projection_preserves_previous_history_backup_graph():
    current = set(MigrationLoader(None).disk_migrations)
    assert DAILY_ASSET_MIGRATION in current
    assert trusted_migrations(sorted(map(list, current - {DAILY_ASSET_MIGRATION})))
    assert not trusted_migrations(sorted(map(list, current - {('history', '0006_history_guards')})))


def test_purchase_override_migration_preserves_previous_market_schema():
    current = set(MigrationLoader(None).disk_migrations)
    current -= AFTER_OVERRIDE
    assert PURCHASE_OVERRIDE_MIGRATION in current
    assert trusted_migrations(sorted(map(list, current - {PURCHASE_OVERRIDE_MIGRATION})))
    assert not trusted_migrations(sorted(map(list, current - {GOLD_MIGRATION})))


def test_trusted_backup_prefixes_preserve_dca_and_bond_history():
    current = set(MigrationLoader(None).disk_migrations)
    assert {CASH_DETAILS_MIGRATION, DCA_MIGRATION, METRIC_MIGRATION,
        REFERENCE_MIGRATION, STRATEGY_V2_MIGRATION} <= current

    def manifest(rows):
        return [list(row) for row in sorted(rows)]

    assert trusted_migrations(manifest(current))
    # New optional suffixes must be removed before their trusted ancestors.
    current -= AFTER_FINANCIAL_DATE_MIGRATION
    current -= AFTER_OVERRIDE | AFTER_WEIGHTS
    current.remove(PURCHASE_OVERRIDE_MIGRATION)
    current -= {FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, CALENDAR_MIGRATION, GOLD_MIGRATION, DIVIDEND_DATA_MIGRATION, DIVIDEND_RETURN_MIGRATION, FUND_RETURN_MIGRATION, BOND_LOTS_MIGRATION, COLLECTION_MIGRATION, PURCHASE_TERMS_MIGRATION, FUND_CHECK_MIGRATION, WORKDAY_MIGRATION, CASHFLOW_MIGRATION, ('accounts', '0010_remove_cashposition_accounts_cash_kind_and_more'),
        YIELD_MIGRATION, WEIGHTED_MODE_MIGRATION, STRATEGY_WEIGHTS_MIGRATION, YIELD_RUNTIME_MIGRATION, DAILY_REFERENCE_MIGRATION,
        FUND_FEE_MIGRATION, MAINLAND_REFERENCE_MIGRATION, PRODUCT_SUMMARY_MIGRATION, INTRADAY_REFERENCE_MIGRATION}
    for missing in (set(), {FUND_DISCLOSURE_MIGRATION}, {FUND_DISCLOSURE_MIGRATION,METRIC_MIGRATION}, {FUND_DISCLOSURE_MIGRATION,METRIC_MIGRATION, REFERENCE_MIGRATION}):
        assert trusted_migrations(manifest(current - missing))
        assert trusted_migrations(manifest(current - missing - {STRATEGY_V2_MIGRATION}))
        assert trusted_migrations(manifest(current - missing - {CASH_DETAILS_MIGRATION}))
        assert trusted_migrations(manifest(current - missing - {DCA_MIGRATION, CASH_DETAILS_MIGRATION}))
        assert not trusted_migrations(manifest(current - missing - {DCA_MIGRATION}))

    assert not trusted_migrations(manifest(current - {REFERENCE_MIGRATION}))
    assert not trusted_migrations(manifest(current - {METRIC_MIGRATION}))
    assert not trusted_migrations(manifest(current - {DCA_MIGRATION, CASH_DETAILS_MIGRATION, REFERENCE_MIGRATION}))
    assert not trusted_migrations(manifest(current - {('accounts', '0007_cash_guards')}))


def test_new_migrations_do_not_authorize_missing_guards_or_fund_schema_holes():
    current = set(MigrationLoader(None).disk_migrations)
    manifest = lambda rows: [list(row) for row in sorted(rows)]
    assert {CASHFLOW_MIGRATION, YIELD_MIGRATION, WEIGHTED_MODE_MIGRATION} <= current
    for removed in ({FUND_CHECK_MIGRATION}, {FUND_CHECK_MIGRATION, WORKDAY_MIGRATION},
                    {FUND_CHECK_MIGRATION, WORKDAY_MIGRATION, CASHFLOW_MIGRATION},
                    {DAILY_REFERENCE_MIGRATION, YIELD_RUNTIME_MIGRATION}, {WEIGHTED_MODE_MIGRATION},
                    {DAILY_REFERENCE_MIGRATION, YIELD_RUNTIME_MIGRATION, YIELD_MIGRATION},
                    {FUND_CHECK_MIGRATION, DAILY_REFERENCE_MIGRATION, WORKDAY_MIGRATION, CASHFLOW_MIGRATION,
                     YIELD_MIGRATION, YIELD_RUNTIME_MIGRATION, WEIGHTED_MODE_MIGRATION}):
        if FUND_CHECK_MIGRATION in removed:
            removed = removed | {FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, BOND_LOTS_MIGRATION, PURCHASE_TERMS_MIGRATION}
            removed |= AFTER_FINANCIAL_DATE_MIGRATION
        if DAILY_REFERENCE_MIGRATION in removed:
            removed = removed | {FUND_FEE_MIGRATION, MAINLAND_REFERENCE_MIGRATION, INTRADAY_REFERENCE_MIGRATION}
        if MAINLAND_REFERENCE_MIGRATION in removed or INTRADAY_REFERENCE_MIGRATION in removed:
            removed = removed | AFTER_OVERRIDE | {PURCHASE_OVERRIDE_MIGRATION, CALENDAR_MIGRATION, GOLD_MIGRATION, DIVIDEND_DATA_MIGRATION, DIVIDEND_RETURN_MIGRATION,
                                 FUND_RETURN_MIGRATION, COLLECTION_MIGRATION, PRODUCT_SUMMARY_MIGRATION}
        if WEIGHTED_MODE_MIGRATION in removed:
            removed = removed | AFTER_WEIGHTS | {STRATEGY_WEIGHTS_MIGRATION}
        assert trusted_migrations(manifest(current - removed))
    for required in (YIELD_MIGRATION, FUND_DISCLOSURE_MIGRATION, METRIC_MIGRATION, STRATEGY_V2_MIGRATION,
                     FUND_CHECK_MIGRATION, MAINLAND_REFERENCE_MIGRATION, WORKDAY_MIGRATION, FUND_FEE_MIGRATION, CASHFLOW_MIGRATION, CASH_DETAILS_MIGRATION, ('accounts', '0010_remove_cashposition_accounts_cash_kind_and_more')):
        assert not trusted_migrations(manifest(current - {required}))


def test_actual_pre_cash_kind_backup_schema_remains_readable_after_cashflow_upgrade():
    # Metadata only, from the last successful 2026-11-03 PERSONAL/MARKET pair.
    # No account records, keys, backup contents or database connections needed.
    old = json.loads((Path(__file__).parents[1] / 'fixtures' / 'backup-pre-cash-kind-migrations.json').read_text())
    current = set(MigrationLoader(None).disk_migrations)
    current -= AFTER_OVERRIDE | AFTER_WEIGHTS
    assert set(map(tuple, old)) == current - AFTER_FINANCIAL_DATE_MIGRATION - {
        DAILY_ASSET_MIGRATION, DISPLAY_SNAPSHOT_MIGRATION, PURCHASE_OVERRIDE_MIGRATION,
        FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, CALENDAR_MIGRATION, GOLD_MIGRATION,
        BOND_LOTS_MIGRATION, COLLECTION_MIGRATION,
        DIVIDEND_DATA_MIGRATION, DIVIDEND_RETURN_MIGRATION,
        FUND_RETURN_MIGRATION,('accounts', '0010_remove_cashposition_accounts_cash_kind_and_more'), CASHFLOW_MIGRATION, WORKDAY_MIGRATION, FUND_CHECK_MIGRATION, PURCHASE_TERMS_MIGRATION,
        YIELD_MIGRATION, YIELD_RUNTIME_MIGRATION, WEIGHTED_MODE_MIGRATION, STRATEGY_WEIGHTS_MIGRATION, DAILY_REFERENCE_MIGRATION,
        FUND_FEE_MIGRATION, MAINLAND_REFERENCE_MIGRATION, PRODUCT_SUMMARY_MIGRATION, INTRADAY_REFERENCE_MIGRATION}
    assert trusted_migrations(old)
    assert not trusted_migrations(sorted(old + [['accounts', 'unreviewed_migration']]))
    assert not trusted_migrations(sorted(old + [list(CASHFLOW_MIGRATION)]))


def test_bond_lots_suffix_accepts_pre_lots_schema_but_no_dependency_hole():
    current = set(MigrationLoader(None).disk_migrations)
    migration = ('accounts', '0015_bond_purchase_lots')
    assert migration in current
    encode = lambda rows: [list(row) for row in sorted(rows)]
    assert trusted_migrations(encode(current - AFTER_FINANCIAL_DATE_MIGRATION - {migration, FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION}))
    assert not trusted_migrations(encode(current - {PURCHASE_TERMS_MIGRATION}))


def test_investment_suffix_rejects_a_hole_in_its_cash_or_lots_dependency():
    current = set(MigrationLoader(None).disk_migrations)
    encode = lambda rows: [list(row) for row in sorted(rows)]
    assert trusted_migrations(encode(current - AFTER_FINANCIAL_DATE_MIGRATION - {FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION}))
    for missing in (BOND_LOTS_MIGRATION, CASHFLOW_MIGRATION):
        assert not trusted_migrations(encode(current - {missing}))


def test_strategy_weight_migration_only_allows_exact_strategy_suffixes():
    current = set(MigrationLoader(None).disk_migrations)
    current -= AFTER_WEIGHTS
    weights = ('strategy', '0006_strategy_benchmark_weights')
    encode = lambda rows: [list(row) for row in sorted(rows)]
    assert trusted_migrations(encode(current - {weights}))
    assert trusted_migrations(encode(current - {weights, WEIGHTED_MODE_MIGRATION}))
    assert trusted_migrations(encode(current - {weights, WEIGHTED_MODE_MIGRATION, STRATEGY_V2_MIGRATION}))
    for ancestor in (WEIGHTED_MODE_MIGRATION, STRATEGY_V2_MIGRATION, ('strategy','0003_immutable_guards')):
        assert not trusted_migrations(encode(current - {ancestor}))


def test_daily_snapshot_capability_is_strict():
    import pytest
    from pam.backup import split_contract as contract

    header = {'capabilities': contract.snapshot_capabilities()}
    for entry in (None, {}, {'columns': list(contract.TABLES[contract.DAILY_TABLE]), 'rows': [[1]]}):
        with pytest.raises(contract.RestoreInvalid, match='daily_asset_snapshots'):
            contract.validate_snapshot_capability(header, {contract.DAILY_TABLE: entry})
    for invalid in (None, {}, {'daily_asset_snapshots': 1}, {'daily_asset_snapshots': False}):
        with pytest.raises(contract.RestoreInvalid, match='capability'):
            contract.validate_snapshot_capability({'capabilities': invalid}, {})
