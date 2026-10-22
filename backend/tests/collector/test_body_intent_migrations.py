"""Fresh disk migration and 0016 upgrade preserve legacy provenance without backfill."""
import pytest
from django.core.management import call_command
from django.db import connection, connections
from django.db.migrations.loader import MigrationLoader
from tests.collector.test_retention_foundation import env, market_template


@pytest.mark.parametrize('upgrade',[False,True])
def test_fresh_and_0016_upgrade_graph_constraints_and_no_backfill(env,tmp_path,upgrade):
    from pam.market import models,registry
    saved=connection.settings_dict['NAME']
    connections.close_all();connection.settings_dict['NAME']=str(tmp_path/'migration.scratch.sqlite3')
    try:
        if upgrade:
            call_command('migrate','market','0016',interactive=False,verbosity=0)
            source=registry.register_source(registry.SourceSpec('old','1','example.com',('/old',),
                ('text/xml',),4096,'SYNTHETIC_ONLY',1,'old-calendar','UTC'))
            identity=source.pk;payload=source.spec
        call_command('migrate',interactive=False,verbosity=0)
        assert models.RawBodyWriteIntent.objects.count()==0
        if upgrade:assert models.MarketSource.objects.get(pk=identity).spec==payload
        loader=MigrationLoader(connection)
        leaves=loader.graph.leaf_nodes('market')
        assert len(leaves)==1
        assert ('market','0018_source05_strict_v2_binding') in loader.graph.forwards_plan(leaves[0])
        call_command('makemigrations','market',check=True,dry_run=True,verbosity=0)
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_key_check');assert cursor.fetchall()==[]
            cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'market_rawbodywriteintent_%'")
            assert len(cursor.fetchall())==5
    finally:
        connections.close_all();connection.settings_dict['NAME']=saved
