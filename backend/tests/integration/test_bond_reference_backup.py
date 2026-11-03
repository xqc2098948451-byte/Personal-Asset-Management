"""Exact pre-reference and reference-inclusive native schema restore paths."""
import sqlite3
import pytest
from django.db import connection
from tests.integration.test_all_source_market_backup import all_sources,env,market_template,history_env,roots,load
from tests.collector.test_bond_reference import raw,NOW


def test_pre_reference_v2_package_restores_without_silent_schema_upgrade(all_sources,tmp_path,monkeypatch):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    from pam.backup.schema_compat import trusted_migrations
    connection.close()
    with sqlite3.connect(all_sources['db'])as db:
        # Synthetic isolated DB only, emulating the exact previous native schema.
        for table in ('market_yieldcollectionresult','market_yieldwirereceipt','market_yieldcollectionattempt',
                      'market_yieldbenchmarksnapshot'):
            db.execute('DROP TABLE '+table)
        db.execute("DELETE FROM django_migrations WHERE app='market' AND name IN ('0024_yield_benchmark','0025_yield_collection')")
        db.execute('DROP TABLE market_funddisclosure')
        db.execute("DELETE FROM django_migrations WHERE app='market' AND name='0023_fund_live_disclosure'")
        db.execute('DROP TABLE market_bondmetricsnapshot')
        db.execute('DROP TABLE market_bondreferencesnapshot')
        db.execute("DELETE FROM django_migrations WHERE app='market' AND name='0022_bond_metric_snapshot'")
        db.execute("DELETE FROM django_migrations WHERE app='market' AND name='0021_bond_reference_snapshot'")
    packages,restores=roots(tmp_path)
    from pam.backup import split_export
    from django.db.migrations.loader import MigrationLoader
    class OldLoader(MigrationLoader):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.disk_migrations.pop(('market','0021_bond_reference_snapshot'))
            self.disk_migrations.pop(('market','0022_bond_metric_snapshot'))
            self.disk_migrations.pop(('market','0023_fund_live_disclosure'))
            self.disk_migrations.pop(('market','0024_yield_benchmark'))
            self.disk_migrations.pop(('market','0025_yield_collection'))
    # The previous producer knew precisely the prior schema; the new producer
    # still requires its full schema. Only the isolated package producer is old.
    with monkeypatch.context()as patch:
        patch.setattr(split_export,'MigrationLoader',OldLoader)
        result=create_split_backup(all_sources['store'],packages,owner=all_sources['owner'])
    manifest,payload=load(packages,result.market_record)
    assert trusted_migrations(manifest['migrations'])
    # Strategy0004 is now an explicitly supported optional historical suffix;
    # removing a required guard inside the chain must still be rejected.
    assert not trusted_migrations([m for m in manifest['migrations'] if m != ['strategy','0003_immutable_guards']])
    assert 'market_bondreferencesnapshot'not in payload['tables']
    receipt=restore_split_backup(result,packages,restores,'pre-reference',owner=all_sources['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3')as db:
        assert db.execute("PRAGMA table_info('market_bondreferencesnapshot')").fetchall()==[]
        assert db.execute('SELECT count(*) FROM market_bondquoteside').fetchone()==(2,)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_current_reference_and_raw_body_restore_through_complete_package_path(all_sources,tmp_path):
    from pam.backup.split_market import create_split_backup,restore_split_backup
    from pam.core.transactions import run_short_write
    from pam.market.bond_reference import ReferenceStore,HOST,PATH
    from pam.market.http import PublicResponse
    from pam.market.models import MarketState
    e=all_sources
    ReferenceStore(e['store'],e['owners']).publish('250220',PublicResponse(raw(),{'content-type':'application/json'},'https://'+HOST+PATH,NOW),commit=run_short_write,stage_guard=lambda:None)
    MarketState.objects.filter(pk=1).update(integrity_ok=True,migration_complete=True,protection_complete=True)
    packages,restores=roots(tmp_path)
    result=create_split_backup(e['store'],packages,owner=e['owner'])
    manifest,payload=load(packages,result.market_record)
    assert len(payload['tables']['market_bondreferencesnapshot']['rows'])==1
    receipt=restore_split_backup(result,packages,restores,'with-reference',owner=e['owner'])
    assert receipt.status=='PASS'
    with sqlite3.connect(receipt.target/'database.sqlite3')as db:
        assert db.execute('SELECT code FROM market_bondreferencesnapshot').fetchall()==[('250220',)]
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
