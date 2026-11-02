"""Only the exact pre-reference schema and current trusted schema are readable."""
from django.db.migrations.loader import MigrationLoader
from .restore import RestoreInvalid

REFERENCE_MIGRATION=('market','0021_bond_reference_snapshot')
DCA_MIGRATION=('accounts','0008_independent_dca_plan')
CASH_DETAILS_MIGRATION=('accounts','0009_cash_details')
METRIC_MIGRATION=('market','0022_bond_metric_snapshot')
FUND_DISCLOSURE_MIGRATION=('market','0023_fund_live_disclosure')
STRATEGY_V2_MIGRATION=('strategy','0004_strategy_group_switches')

def trusted_migrations(value):
    current=set(MigrationLoader(None).disk_migrations)
    if type(value)is not list or any(type(x)is not list or len(x)!=2 or any(type(y)is not str for y in x)for x in value):
        return False
    recorded={tuple(x)for x in value}
    if value!=[list(x)for x in sorted(recorded)]:return False
    prefixes=[current];removed_market=set()
    for migration in (FUND_DISCLOSURE_MIGRATION,METRIC_MIGRATION,REFERENCE_MIGRATION):
        if migration in current:
            removed_market.add(migration);prefixes.append(current-removed_market)
    legacy_prefixes = (set(), {CASH_DETAILS_MIGRATION} & current,
        {DCA_MIGRATION, CASH_DETAILS_MIGRATION} & current)
    strategy_prefixes = (set(), {STRATEGY_V2_MIGRATION} & current)
    return any(recorded == prefix - removed - strategy_removed for prefix in prefixes
        for removed in legacy_prefixes for strategy_removed in strategy_prefixes)

def targets(value,loader):
    if not trusted_migrations(value):raise RestoreInvalid('Untrusted historical schema.')
    allowed={tuple(x)for x in value}
    return sorted(key for key in allowed if not any(child.key in allowed for child in loader.graph.node_map[key].children))
