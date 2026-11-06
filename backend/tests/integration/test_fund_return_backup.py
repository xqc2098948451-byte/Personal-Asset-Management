import sqlite3
from datetime import datetime,timezone,timedelta
from shutil import copyfile
from django.db.migrations.loader import MigrationLoader
from pam.backup import split_all_sources_contract as contract
from pam.backup.schema_compat import trusted_migrations
from pam.market.fund_return_store import archive_evidence,publish_comparison
from tests.collector.test_retention_foundation import env,market_template


def test_report_schema_projection_and_native_restore(env,market_template,tmp_path):
    from pam.backup.split_contract import projection as personal_projection
    from pam.market.models import MarketState
    from pam.market.fund_return_models import FundReturnComparison
    at=datetime.now(timezone.utc)
    archive_evidence(body=b'catalog',url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=13137',
        captured_at=at,store=env['store'],write_guard=lambda:None)
    publish_comparison('SP500','2026Q3',at=at)
    MarketState.objects.filter(pk=1).update(protection_complete=True,integrity_ok=True,migration_complete=True)
    cutoff=(at+timedelta(minutes=1)).isoformat()
    with sqlite3.connect(env['db']) as db:
        personal=personal_projection(db);tables=contract.select_projection(db,cutoff,personal)[0]
    assert len(contract.records(tables,'market_fundreturncomparison'))==1
    assert len(contract.records(tables,'market_fundreturnevidence'))==1
    contract.validate_semantics(tables,cutoff,personal)
    contract.validate_body_provenance(tables,env['store'].read,cutoff)
    restored=tmp_path/'reports-restored.sqlite3';copyfile(market_template,restored)
    with sqlite3.connect(restored) as db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA recursive_triggers=ON')
        contract.import_projection(db,tables)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert contract.read_tables(db)==tables
    current=set(MigrationLoader(None).disk_migrations)
    assert trusted_migrations([list(v) for v in sorted(current-{('market','0032_fund_return_comparisons')})])
