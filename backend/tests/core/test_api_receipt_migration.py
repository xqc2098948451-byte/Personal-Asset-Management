"""Fresh and core.0001 -> 0002 forward upgrade preserve accepted core state."""
from datetime import datetime, timezone
from uuid import uuid4
import pytest
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor


def old_schema():
    with connection.cursor() as cursor:
        cursor.execute("SELECT type,name,sql FROM sqlite_master WHERE tbl_name IN ('core_systemstate','core_coreaudit') ORDER BY type,name")
        return cursor.fetchall()


@pytest.mark.parametrize('upgrade', [False, True], ids=['fresh', 'core0001-upgrade'])
def test_receipt_forward_migration_preserves_old_core(tmp_path, django_db_blocker, upgrade):
    from pam.core.audit import AuditChange
    from pam.core.references import EntityRef, RevisionRef
    original = connection.settings_dict['NAME']
    connection.close()
    path = tmp_path / 'receipt-migration.scratch.sqlite3'
    connection.settings_dict['NAME'] = str(path)
    with django_db_blocker.unblock():
        try:
            if upgrade:
                executor = MigrationExecutor(connection)
                executor.migrate([('core', '0001_initial')])
                apps = executor.loader.project_state([('core', '0001_initial')]).apps
                user = apps.get_model('auth', 'User').objects.create(username='migration-owner')
                apps.get_model('core', 'SystemState').objects.update(data_generation=37)
                at = datetime(2026, 10, 25, tzinfo=timezone.utc)
                change = AuditChange(EntityRef('fixture_entity', uuid4()), None,
                    RevisionRef('fixture_revision', uuid4()), at, 'CREATE')
                audit = apps.get_model('core', 'CoreAudit').objects.create(actor_id=user.pk, created_at=at,
                    payload=change.canonical_json(), content_hash=change.content_hash)
                before = old_schema()
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
            from pam.core.models import SystemState, CoreAudit, ApiMutationReceipt
            tables = connection.introspection.table_names()
            assert {'core_systemstate', 'core_coreaudit', 'core_apimutationreceipt'} <= set(tables)
            assert ApiMutationReceipt.objects.count() == 0
            assert SystemState.objects.get().data_generation == (37 if upgrade else 0)
            if upgrade:
                assert CoreAudit.objects.get(pk=audit.pk).content_hash == change.content_hash
                assert old_schema() == before
                ApiMutationReceipt.objects.create(owner_id=user.pk, mutation_kind='HISTORY_REPORT_AMENDMENT',
                    result_kind='REPORT_AMENDMENT', idempotency_key='upgrade', request_hash='a'*64,
                    result_id=uuid4(), result_hash='b'*64)
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA foreign_key_check')
                assert cursor.fetchall() == []
                cursor.execute("SELECT name FROM django_migrations WHERE app='history' ORDER BY name")
                assert len(cursor.fetchall()) == 6
        finally:
            connections.close_all()
            connection.settings_dict['NAME'] = original
