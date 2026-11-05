"""Preserve accepted DCA history and SQLite guards while widening the cadence check."""

from datetime import date, datetime, timezone
from uuid import uuid4

from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor


def test_workday_upgrade_preserves_existing_dca_history_and_guards(tmp_path, django_db_blocker):
    original_database = connection.settings_dict['NAME']
    connections.close_all()
    connection.settings_dict['NAME'] = str(tmp_path / 'dca-workday-upgrade.sqlite3')
    with django_db_blocker.unblock():
        try:
            executor = MigrationExecutor(connection)
            targets = [node for node in executor.loader.graph.leaf_nodes() if node[0] != 'accounts']
            targets.append(('accounts', '0011_cashflow_events'))
            executor.migrate(targets)
            old_apps = executor.loader.project_state(targets).apps
            User = old_apps.get_model('auth', 'User')
            Fund = old_apps.get_model('accounts', 'FundInstrument')
            Confirmation = old_apps.get_model('accounts', 'AccountConfirmation')
            Plan = old_apps.get_model('accounts', 'DCAPlan')
            Revision = old_apps.get_model('accounts', 'DCAPlanRevision')
            from pam.core.transactions import bump_generation
            owner = User.objects.create(username='dca-upgrade-owner')
            generation = bump_generation()
            fund = Fund.objects.create(fund_code='017641')
            confirmed_at = datetime(2026, 10, 31, tzinfo=timezone.utc)
            confirmation = Confirmation.objects.create(
                owner=owner, module='equity', period='2026-10', as_of_date=date(2026, 10, 31),
                confirmed_at=confirmed_at, source_kind='USER_MANUAL', content_hash='a' * 64,
                request_hash='b' * 64, preview_id=uuid4(), idempotency_key='dca-before-upgrade',
                published_generation=generation, purpose='MANUAL_CONFIRMATION_V1')
            plan = Plan.objects.create(owner=owner, module='equity', fund=fund)
            accepted = Revision.objects.create(
                plan=plan, confirmation=confirmation, logical_entity_type='dca_plan',
                logical_entity_id=plan.pk, created_at=confirmed_at, as_of_date=date(2026, 10, 31),
                source_timezone='Asia/Shanghai', amount_minor=50000, frequency_kind='MONTHLY',
                frequency_schema_version=1, active=True, effective_date=date(2026, 10, 31))
            with connection.cursor() as cursor:
                cursor.execute('CREATE INDEX dca_upgrade_custom_index ON accounts_dcaplanrevision(created_at)')
                cursor.execute('CREATE TRIGGER dca_upgrade_custom_guard BEFORE UPDATE ON accounts_dcaplanrevision '
                               "BEGIN SELECT RAISE(ABORT, 'CUSTOM_DCA_GUARD'); END")
                cursor.execute('SELECT * FROM accounts_dcaplanrevision ORDER BY revision_id')
                before = cursor.fetchall()
            MigrationExecutor(connection).migrate([('accounts', '0012_dca_workday_frequency')])
            with connection.cursor() as cursor:
                cursor.execute('SELECT * FROM accounts_dcaplanrevision ORDER BY revision_id')
                assert cursor.fetchall() == before
                cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='accounts_dcaplanrevision'")
                assert 'WORKDAY' in cursor.fetchone()[0]
                cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='dca_upgrade_custom_index'")
                assert cursor.fetchone() == ('dca_upgrade_custom_index',)
                cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
                names = {row[0] for row in cursor.fetchall()}
                assert {'dca_upgrade_custom_guard', 'accounts_dca_revision_guard', 'accounts_cashflow_exact'} <= names
                cursor.execute('PRAGMA foreign_key_check')
                assert cursor.fetchall() == []
            assert str(accepted.pk) == str(Revision.objects.get().pk)
        finally:
            connections.close_all()
            connection.settings_dict['NAME'] = original_database
