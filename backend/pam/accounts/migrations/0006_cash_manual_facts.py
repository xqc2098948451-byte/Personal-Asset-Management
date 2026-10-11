"""Forward cash facts and a strictly transactional, history-preserving module expansion."""

import django.db.models.deletion
import pam.core.models
import pam.core.values
import uuid
from django.conf import settings
from django.db import migrations, models


def published_guards():
    required = {
        'accounts_confirmation_guard', 'accounts_confirmation_carry_guard',
        'accounts_fund_code_guard', 'accounts_holding_revision_guard', 'accounts_dca_revision_guard',
        'accounts_bond_code_guard', 'accounts_bond_revision_guard', 'accounts_bond_conversion_guard',
        'core_generation_insert_type', 'core_generation_update_type', 'core_coreaudit_payload_guard',
        'strategy_parameter_json_guard', 'strategy_parameter_schema_guard', 'strategy_goal_integer_guard',
        'strategy_version_insert_guard', 'strategy_activation_chain_guard',
    }
    for table in ('accounts_fundinstrument', 'accounts_accountconfirmation', 'accounts_holdingrevision',
                  'accounts_dcaplan', 'accounts_dcaplanrevision', 'accounts_bondinstrument',
                  'accounts_bondholdingrevision', 'core_coreaudit', 'strategy_strategyversion',
                  'strategy_strategyparameter', 'strategy_goaldefinition', 'strategy_strategyactivation'):
        required.update(table + suffix for suffix in ('_no_update', '_no_delete', '_no_replace', '_safe_insert'))
    for prefix in ('accounts_holding', 'accounts_bond_holding'):
        required.update(prefix + suffix for suffix in ('_no_delete', '_no_replace', '_safe_insert', '_archive_only'))
    return required


def snapshot(connection, quote):
    """Read all old columns/values, explicit indexes and triggers, including operator additions."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        tables = [row[0] for row in cursor.fetchall()]
        rows = {}
        for table in tables:
            cursor.execute(f'SELECT * FROM {quote(table)} ORDER BY 1')
            columns = tuple(column[0] for column in cursor.description)
            rows[table] = (columns, cursor.fetchall())
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        triggers = dict(cursor.fetchall())
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name")
        indexes = dict(cursor.fetchall())
    return rows, triggers, indexes


def expand_confirmation_module(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'sqlite' or not connection.in_atomic_block:
        raise RuntimeError('WU-007 requires reviewed transactional SQLite migration.')
    confirmation = apps.get_model('accounts', 'AccountConfirmation')
    quote = schema_editor.quote_name
    rows, triggers, indexes = snapshot(connection, quote)
    missing = published_guards() - triggers.keys()
    if missing:
        raise RuntimeError('MISSING_PUBLISHED_CASH_UPGRADE_GUARDS: reviewed repair required: ' + ','.join(sorted(missing)))
    # SQLite rename parses cross-table triggers. Drop every captured trigger inside
    # the migration transaction, then restore its exact SQL after the one rebuild.
    for name in triggers:
        schema_editor.execute(f'DROP TRIGGER {quote(name)}')
    constraints = confirmation._meta.constraints
    confirmation._meta.constraints = [models.CheckConstraint(
        condition=models.Q(module__in=('equity', 'gold', 'bond', 'cash')),
        name='accounts_confirmation_module') if c.name == 'accounts_confirmation_module' else c for c in constraints]
    try:
        # Existing pinned Django 5.2.18 implementation copies all old columns verbatim.
        schema_editor._remake_table(confirmation)
    finally:
        confirmation._meta.constraints = constraints
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        existing_indexes = {row[0] for row in cursor.fetchall()}
    for name, sql in indexes.items():
        if name not in existing_indexes:
            schema_editor.execute(sql)
    for sql in triggers.values():
        schema_editor.execute(sql)
    restored_rows, restored_triggers, restored_indexes = snapshot(connection, quote)
    if restored_rows != rows:
        raise RuntimeError('CASH_UPGRADE_EXISTING_HISTORY_CHANGED')
    if restored_triggers != triggers:
        raise RuntimeError('SQLITE_TRIGGER_RESTORE_MISMATCH')
    if restored_indexes != indexes:
        raise RuntimeError('SQLITE_INDEX_RESTORE_MISMATCH')
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchall():
            raise RuntimeError('SQLITE_FOREIGN_KEY_CHECK_FAILED')
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise RuntimeError('SQLITE_INTEGRITY_CHECK_FAILED')


class Migration(migrations.Migration):
    atomic = True

    dependencies = [
        ('accounts', '0005_bond_guards'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(expand_confirmation_module)],
            state_operations=[
                migrations.RemoveConstraint(model_name='accountconfirmation', name='accounts_confirmation_module'),
                migrations.AlterField(model_name='accountconfirmation', name='module',
                    field=models.CharField(choices=[('equity', 'equity'), ('gold', 'gold'), ('bond', 'bond'), ('cash', 'cash')], max_length=6)),
                migrations.AddConstraint(model_name='accountconfirmation', constraint=models.CheckConstraint(
                    condition=models.Q(module__in=('equity', 'gold', 'bond', 'cash')), name='accounts_confirmation_module')),
            ],
        ),
        migrations.CreateModel(
            name='CashPosition',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('cash_kind', models.CharField(choices=[('EMERGENCY', 'EMERGENCY'), ('INVESTMENT', 'INVESTMENT'), ('PENDING_ALLOCATION', 'PENDING_ALLOCATION')], max_length=18)),
                ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='CashPositionRevision',
            fields=[
                ('revision_id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('logical_entity_type', models.CharField(max_length=64)),
                ('logical_entity_id', models.UUIDField()),
                ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
                ('as_of_date', pam.core.models.BusinessDateField(blank=True, null=True)),
                ('calendar_id', models.CharField(blank=True, max_length=64, null=True)),
                ('source_timezone', models.CharField(blank=True, max_length=64, null=True)),
                ('source_reference', models.TextField(blank=True, max_length=512, null=True)),
                ('evidence_reference', models.TextField(blank=True, max_length=512, null=True)),
                ('amount_minor', models.BigIntegerField()),
                ('currency', models.CharField(choices=[('CNY', 'CNY')], max_length=3)),
                ('intended_asset_class', models.CharField(blank=True, choices=[('equity', 'equity'), ('bond', 'bond'), ('gold', 'gold')], max_length=6, null=True)),
                ('intended_equity_bucket', models.CharField(blank=True, choices=[('sp500', 'sp500'), ('nasdaq100', 'nasdaq100'), ('china_low_vol_dividend', 'china_low_vol_dividend')], max_length=32, null=True)),
                ('operation', models.CharField(choices=[('CREATE', 'CREATE'), ('REVISE', 'REVISE')], max_length=6)),
                ('confirmation', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='cash_position_revisions', to='accounts.accountconfirmation')),
                ('position', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='revisions', to='accounts.cashposition')),
                ('previous_revision', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='accounts.cashpositionrevision')),
            ],
        ),
        migrations.AddConstraint(
            model_name='cashposition',
            constraint=models.UniqueConstraint(fields=('owner', 'cash_kind'), name='accounts_unique_cash_kind'),
        ),
        migrations.AddConstraint(
            model_name='cashposition',
            constraint=models.CheckConstraint(condition=models.Q(('cash_kind__in', ('EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION'))), name='accounts_cash_kind'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.UniqueConstraint(condition=models.Q(('previous_revision__isnull', True)), fields=('position',), name='accounts_cash_root'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.UniqueConstraint(condition=models.Q(('previous_revision__isnull', False)), fields=('previous_revision',), name='accounts_cash_linear'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.CheckConstraint(condition=models.Q(('amount_minor__gte', 0), ('amount_minor__lte', 9223372036854775807)), name='accounts_cash_amount'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.CheckConstraint(condition=models.Q(('currency', 'CNY')), name='accounts_cash_currency'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.CheckConstraint(condition=models.Q(('logical_entity_type', 'cash_position')), name='accounts_cash_ref_type'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('operation', 'CREATE'), ('previous_revision__isnull', True)), models.Q(('operation', 'REVISE'), ('previous_revision__isnull', False)), _connector='OR'), name='accounts_cash_operation'),
        ),
        migrations.AddConstraint(
            model_name='cashpositionrevision',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('intended_asset_class__isnull', True), ('intended_equity_bucket__isnull', True)), models.Q(('intended_asset_class', 'equity'), ('intended_asset_class__isnull', False), ('intended_equity_bucket__in', ('sp500', 'nasdaq100', 'china_low_vol_dividend')), ('intended_equity_bucket__isnull', False)), models.Q(('intended_asset_class__in', ('bond', 'gold')), ('intended_asset_class__isnull', False), ('intended_equity_bucket__isnull', True)), _connector='OR'), name='accounts_cash_intended_shape'),
        ),
    ]
