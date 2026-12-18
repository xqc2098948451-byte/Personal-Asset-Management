"""Only the exact pre-reference schema and current trusted schema are readable."""
from django.db.migrations.loader import MigrationLoader
from .restore import RestoreInvalid
from pam.core.postgresql_guards import (ASSET_REMOVAL_MIGRATION, BOND_BANK_GUARD_MIGRATION,
                                        CASH_ACCOUNT_SETTLEMENT_MIGRATION, CASH_ARCHIVE_MIGRATION)

REFERENCE_MIGRATION=('market','0021_bond_reference_snapshot')
BOND_BANK_MIGRATION=('accounts','0024_bond_holding_bank')
DCA_MIGRATION=('accounts','0008_independent_dca_plan')
CASH_DETAILS_MIGRATION=('accounts','0009_cash_details')
CASH_KIND_MIGRATION=('accounts','0010_remove_cashposition_accounts_cash_kind_and_more')
METRIC_MIGRATION=('market','0022_bond_metric_snapshot')
FUND_DISCLOSURE_MIGRATION=('market','0023_fund_live_disclosure')
STRATEGY_V2_MIGRATION=('strategy','0004_strategy_group_switches')
STRATEGY_WEIGHTS_MIGRATION=('strategy','0006_strategy_benchmark_weights')
CASHFLOW_MIGRATION=('accounts','0011_cashflow_events')
WORKDAY_MIGRATION=('accounts','0012_dca_workday_frequency')
FUND_CHECK_MIGRATION=('accounts','0013_fund_calculation_check')
PURCHASE_TERMS_MIGRATION=('accounts','0014_dca_purchase_terms')
BOND_LOTS_MIGRATION=('accounts','0015_bond_purchase_lots')
FINANCIAL_DATE_MIGRATION=('accounts','0020_financial_date_correction')
DCA_DEDUCTIONS_MIGRATION=('accounts','0022_dca_deductions')
DATED_FUND_CHECK_MIGRATION=('accounts','0019_dated_fund_checks')
INVESTMENT_RESOLUTION_MIGRATION=('accounts','0018_investment_resolution')
FINANCIAL_STATE_MIGRATION=('accounts','0017_financial_state')
INVESTMENT_SETTLEMENT_MIGRATION=('accounts','0016_investment_settlement')
YIELD_MIGRATION=('market','0024_yield_benchmark')
WEIGHTED_MODE_MIGRATION=('strategy','0005_weighted_benchmark_mode')
YIELD_RUNTIME_MIGRATION=('market','0025_yield_collection')
DAILY_REFERENCE_MIGRATION=('market','0026_daily_market_references')
FUND_FEE_MIGRATION=('market','0027_fund_fee_references')
MAINLAND_REFERENCE_MIGRATION=('market','0028_mainland_daily_references')
PRODUCT_SUMMARY_MIGRATION=('market','0030_fund_product_summaries')
COLLECTION_MIGRATION=('market','0031_collection_slots')
FUND_RETURN_MIGRATION=('market','0032_fund_return_comparisons')
DIVIDEND_RETURN_MIGRATION=('market','0033_dividend_return_observations')
DIVIDEND_DATA_MIGRATION=('market','0034_dividend_data_revisions')
CALENDAR_MIGRATION=('market','0035_trading_calendars')
GOLD_MIGRATION=('market','0036_gold_fund_data_revisions')
PURCHASE_OVERRIDE_MIGRATION=('market','0037_purchase_notice_override')
PORTFOLIO_DISCLOSURE_MIGRATION=('market','0039_fund_portfolio_disclosures')
INTRADAY_REFERENCE_MIGRATION=('market','0029_intraday_references')
DISPLAY_SNAPSHOT_MIGRATION=('core','0003_display_snapshots')
ACCOUNT_ADMIN_MIGRATION=('managed_accounts','0002_account_admin_enhancements')
DAILY_ASSET_MIGRATION=('history','0007_daily_asset_snapshot')

def trusted_migrations(value):
    current=set(MigrationLoader(None).disk_migrations)
    if type(value)is not list or any(type(x)is not list or len(x)!=2 or any(type(y)is not str for y in x)for x in value):
        return False
    recorded={tuple(x)for x in value}
    if value!=[list(x)for x in sorted(recorded)]:return False
    # Display snapshots are disposable and their schema is independent of the
    # business migration chains. Older archives may predate the cache tables.
    if DISPLAY_SNAPSHOT_MIGRATION not in recorded:
        current.discard(DISPLAY_SNAPSHOT_MIGRATION)
    # The managed-account additions are independent of the asset migration chains.
    if ACCOUNT_ADMIN_MIGRATION not in recorded:
        current.discard(ACCOUNT_ADMIN_MIGRATION)
    if DAILY_ASSET_MIGRATION not in recorded:
        current.discard(DAILY_ASSET_MIGRATION)
    prefixes=[current];removed_market=set()
    for migration in (PORTFOLIO_DISCLOSURE_MIGRATION,BOND_BANK_GUARD_MIGRATION,PURCHASE_OVERRIDE_MIGRATION,GOLD_MIGRATION,CALENDAR_MIGRATION,DIVIDEND_DATA_MIGRATION,DIVIDEND_RETURN_MIGRATION,FUND_RETURN_MIGRATION,COLLECTION_MIGRATION,PRODUCT_SUMMARY_MIGRATION,INTRADAY_REFERENCE_MIGRATION,MAINLAND_REFERENCE_MIGRATION,FUND_FEE_MIGRATION,DAILY_REFERENCE_MIGRATION,YIELD_RUNTIME_MIGRATION,YIELD_MIGRATION,FUND_DISCLOSURE_MIGRATION,METRIC_MIGRATION,REFERENCE_MIGRATION):
        if migration in current:
            removed_market.add(migration);prefixes.append(current-removed_market)
    # Cash migrations form one chain: only remove suffixes, never leave a
    # dependent migration behind. The last good pre-0010 backup is still trusted.
    legacy_prefixes, removed_accounts = [set()], set()
    for migration in (CASH_ARCHIVE_MIGRATION, BOND_BANK_MIGRATION, CASH_ACCOUNT_SETTLEMENT_MIGRATION, DCA_DEDUCTIONS_MIGRATION, ASSET_REMOVAL_MIGRATION, FINANCIAL_DATE_MIGRATION, DATED_FUND_CHECK_MIGRATION, INVESTMENT_RESOLUTION_MIGRATION, FINANCIAL_STATE_MIGRATION, INVESTMENT_SETTLEMENT_MIGRATION, BOND_LOTS_MIGRATION, PURCHASE_TERMS_MIGRATION, FUND_CHECK_MIGRATION, WORKDAY_MIGRATION, CASHFLOW_MIGRATION,
            CASH_KIND_MIGRATION, CASH_DETAILS_MIGRATION, DCA_MIGRATION):
        if migration in current:
            removed_accounts.add(migration)
            legacy_prefixes.append(set(removed_accounts))
    v4 = ('strategy', '0007_asymmetric')
    strategy_prefixes = (set(), {STRATEGY_WEIGHTS_MIGRATION} & current,
        {STRATEGY_WEIGHTS_MIGRATION, WEIGHTED_MODE_MIGRATION} & current,
        {STRATEGY_WEIGHTS_MIGRATION, WEIGHTED_MODE_MIGRATION, STRATEGY_V2_MIGRATION} & current)
    operational = ('strategy', '0008_capital_state')
    strategy_prefixes = (set(), {operational}, *(suffix | {v4, operational} for suffix in strategy_prefixes))
    reserve = ('strategy', '0009_reserve_horizon')
    strategy_prefixes = (set(), *(suffix | {reserve} for suffix in strategy_prefixes))
    fmsa_index = ('strategy', '0010_fmsa_fetched_index')
    strategy_prefixes = (set(), *(suffix | {fmsa_index} for suffix in strategy_prefixes))
    return any(recorded == prefix - removed - strategy_removed for prefix in prefixes
        for removed in legacy_prefixes for strategy_removed in strategy_prefixes)

def targets(value,loader):
    if not trusted_migrations(value):raise RestoreInvalid('Untrusted historical schema.')
    allowed={tuple(x)for x in value}
    return sorted(key for key in allowed if not any(child.key in allowed for child in loader.graph.node_map[key].children))
