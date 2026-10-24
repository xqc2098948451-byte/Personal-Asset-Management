"""History-only migrations on isolated fresh and existing-main schemas."""
import pytest
from django.core.management import call_command
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.parametrize('upgrade', [False, True])
def test_history_fresh_and_upgrade_keep_main_schema_unchanged(tmp_path, django_db_blocker, upgrade):
    scratch = tmp_path / 'history-migrate.scratch.sqlite3'
    old = connection.settings_dict['NAME']
    connection.close()
    connection.settings_dict['NAME'] = str(scratch)
    with django_db_blocker.unblock():
        try:
            executor = MigrationExecutor(connection)
            leaves = executor.loader.graph.leaf_nodes()
            if upgrade:
                executor.migrate([n for n in leaves if n[0] != 'history'])
                with connection.cursor() as c:
                    c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name")
                    before = c.fetchall()
                executor = MigrationExecutor(connection)
            executor.migrate(leaves)
            with connection.cursor() as c:
                c.execute("SELECT name FROM sqlite_master WHERE name LIKE 'history_%'")
                names = {row[0] for row in c.fetchall()}
                assert 'history_monthlysnapshot' in names and 'history_monthlysnapshotitem' in names
                assert 'history_monthlysnapshot_no_update' in names and 'history_monthlysnapshotitem_no_delete' in names
                c.execute('PRAGMA foreign_key_check')
                assert c.fetchall() == []
                c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND name NOT LIKE 'history_%' AND tbl_name NOT LIKE 'history_%' ORDER BY name")
                if upgrade:
                    assert c.fetchall() == before
            call_command('check', verbosity=0)
        finally:
            connections.close_all()
            connection.settings_dict['NAME'] = old
