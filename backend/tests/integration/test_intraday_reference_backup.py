import json
import sqlite3
from datetime import datetime, timedelta, timezone
from django.db.migrations.loader import MigrationLoader
from pam.market.intraday_reference_models import IntradayReferenceSnapshot
from pam.market.intraday_reference_contracts import request_url
from pam.market.intraday_reference_store import build_payload,digest
from pam.backup import split_all_sources_contract as contract
from pam.backup.schema_compat import trusted_migrations
from tests.unit.test_intraday_references import FIXTURES


def test_current_display_quote_backup_and_all_trusted_prior_prefixes(strategy_disk):
    from pam.backup.split_contract import TABLES,projection as personal_projection
    from pam.market.models import MarketState
    MarketState.objects.filter(pk=1).update(protection_complete=True,integrity_ok=True,migration_complete=True)
    now=datetime(2026,11,6,3,tzinfo=timezone.utc)
    for at in (now,now+timedelta(minutes=30)):
        payload=build_payload('XAU_CFD',request_url('XAU_CFD'),(FIXTURES/'xau-quote.txt').read_bytes(),captured_at=at)
        IntradayReferenceSnapshot.objects.create(feed_key='XAU_CFD',payload=payload,payload_hash=digest(payload),captured_at=at)
    with sqlite3.connect(strategy_disk) as db:
        personal=personal_projection(db)
        projected=contract.select_projection(db,(now+timedelta(hours=1)).isoformat(),personal)
    tables=projected[0] if isinstance(projected,tuple) else projected['tables']
    rows=contract.records(tables,'market_intradayreferencesnapshot')
    assert len(rows)==1 and rows[0]['captured_at'].startswith('2026-11-06 03:30:00')
    assert json.loads(rows[0]['payload'])['parsed']['source_at']=='2026-11-06T02:47:00+00:00'
    assert 'market_intradayreferencesnapshot' not in TABLES
    assert 'market_intradayreferenceattempt' not in contract.TABLES
    contract.validate_semantics(tables,(now+timedelta(hours=1)).isoformat(),personal)
    current=set(MigrationLoader(None).disk_migrations)
    # Build a complete market migration prefix, including migrations added after 0035.
    assert ('market', '0029_intraday_references') in current
    removed = {key for key in current if key[0] == 'market' and key[1] > '0030_fund_product_summaries'}
    assert trusted_migrations([list(x)for x in sorted(current-removed)])
    removed.add(('market','0030_fund_product_summaries'))
    assert trusted_migrations([list(x)for x in sorted(current-removed)])
    for name in ('0029_intraday_references','0028_mainland_daily_references','0027_fund_fee_references','0026_daily_market_references'):
        removed.add(('market',name))
        assert trusted_migrations([list(x)for x in sorted(current-removed)])
    assert not trusted_migrations([list(x)for x in sorted(current-{('market','0028_mainland_daily_references')})])
