import json,sqlite3
from datetime import timedelta
from pam.market.fund_fee_models import FundFeeSnapshot
from pam.market.fund_fee_store import build_payload,digest
from pam.backup import split_all_sources_contract as contract
from tests.unit.test_fund_fee_parsers import AT,page


def test_latest_fee_raw_only_market_and_old_schema_prefix_trusted(strategy_disk):
    from pam.backup.split_contract import TABLES,projection as personal_projection
    from pam.market.models import MarketState
    from pam.backup.schema_compat import trusted_migrations
    from django.db.migrations.loader import MigrationLoader
    MarketState.objects.filter(pk=1).update(protection_complete=True,integrity_ok=True,migration_complete=True)
    for at in (AT,AT+timedelta(hours=1)):
        payload=build_payload('017641',page(),captured_at=at)
        FundFeeSnapshot.objects.create(code='017641',payload=payload,payload_hash=digest(payload),captured_at=at)
    with sqlite3.connect(strategy_disk) as db:
        personal=personal_projection(db); projection=contract.select_projection(db,(AT+timedelta(hours=2)).isoformat(),personal)
    tables=projection[0] if isinstance(projection,tuple) else projection['tables']
    rows=contract.records(tables,'market_fundfeesnapshot')
    assert len(rows)==1 and json.loads(rows[0]['payload'])['raw_body'].encode()==page()
    assert 'market_fundfeesnapshot' not in TABLES and 'market_fundfeeattempt' not in contract.TABLES
    contract.validate_semantics(tables,(AT+timedelta(hours=2)).isoformat(),personal)
    current=set(MigrationLoader(None).disk_migrations)
    # A historical prefix cannot retain descendants of the removed migration.
    pre_fee = current - set(MigrationLoader(None).graph.backwards_plan(('market', '0027_fund_fee_references')))
    assert trusted_migrations([list(x) for x in sorted(pre_fee)])
    assert not trusted_migrations([list(x) for x in sorted(pre_fee | {('market', '0033_dividend_return_observations')})])
    assert not trusted_migrations([list(x) for x in sorted(current-{('market','0026_daily_market_references')})])
