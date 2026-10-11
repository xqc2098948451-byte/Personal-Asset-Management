"""Forward module expansion: preserve accepted rows and every SQLite trigger."""

import django.db.models.deletion
import pam.core.models
import pam.core.values
import uuid
from django.conf import settings
from django.db import migrations, models


def expand_confirmation_module(apps, schema_editor):
    if schema_editor.connection.vendor != 'sqlite':
        raise RuntimeError('WU-006 requires reviewed disk SQLite migration.')
    confirmation = apps.get_model('accounts', 'AccountConfirmation')
    table = confirmation._meta.db_table
    quote = schema_editor.quote_name
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f'SELECT * FROM {quote(table)} ORDER BY id')
        rows = cursor.fetchall()
        cursor.execute('SELECT data_generation FROM core_systemstate')
        generation = cursor.fetchall()
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        triggers = dict(cursor.fetchall())
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name=%s AND sql IS NOT NULL", [table])
        indexes = dict(cursor.fetchall())
    required = {'accounts_confirmation_guard', 'accounts_confirmation_carry_guard',
        'accounts_holding_no_delete', 'accounts_holding_no_replace', 'accounts_holding_safe_insert',
        'accounts_holding_archive_only', 'accounts_fund_code_guard',
        'accounts_holding_revision_guard', 'accounts_dca_revision_guard'}
    for name in ('accounts_fundinstrument', 'accounts_accountconfirmation', 'accounts_holdingrevision',
                 'accounts_dcaplan', 'accounts_dcaplanrevision'):
        required.update(name + suffix for suffix in ('_no_update', '_no_delete', '_no_replace', '_safe_insert'))
    if not required <= triggers.keys():
        raise RuntimeError('MISSING_PUBLISHED_ACCOUNT_GUARDS: reviewed repair required.')
    # Cross-table triggers referencing this table otherwise make SQLite rename fail.
    # Capture every trigger, including operator-added ones, before the single rebuild.
    for name in triggers:
        schema_editor.execute(f'DROP TRIGGER {quote(name)}')
    constraints = confirmation._meta.constraints
    confirmation._meta.constraints = [models.CheckConstraint(condition=models.Q(module__in=('equity', 'gold', 'bond')),
        name='accounts_confirmation_module') if c.name == 'accounts_confirmation_module' else c for c in constraints]
    try:
        # Pinned Django 5.2.18 SQLite implementation; copy columns verbatim, once.
        schema_editor._remake_table(confirmation)
    finally:
        confirmation._meta.constraints = constraints
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        existing_indexes = {row[0] for row in cursor.fetchall()}
    for name, sql in indexes.items():
        if name not in existing_indexes:
            schema_editor.execute(sql)
    for sql in triggers.values():
        schema_editor.execute(sql)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f'SELECT * FROM {quote(table)} ORDER BY id')
        if cursor.fetchall() != rows:
            raise RuntimeError('ACCOUNT_CONFIRMATION_HISTORY_CHANGED')
        cursor.execute('SELECT data_generation FROM core_systemstate')
        if cursor.fetchall() != generation:
            raise RuntimeError('GENERATION_CHANGED_DURING_MIGRATION')
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        if dict(cursor.fetchall()) != triggers:
            raise RuntimeError('SQLITE_TRIGGER_RESTORE_MISMATCH')
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchall():
            raise RuntimeError('SQLITE_FOREIGN_KEY_CHECK_FAILED')
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise RuntimeError('SQLITE_INTEGRITY_CHECK_FAILED')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_confirmation_carry_guard'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(expand_confirmation_module)],
            state_operations=[
                migrations.RemoveConstraint(model_name='accountconfirmation', name='accounts_confirmation_module'),
                migrations.AlterField(model_name='accountconfirmation', name='module',
                    field=models.CharField(choices=[('equity', 'equity'), ('gold', 'gold'), ('bond', 'bond')], max_length=6)),
                migrations.AddConstraint(model_name='accountconfirmation', constraint=models.CheckConstraint(
                    condition=models.Q(module__in=('equity', 'gold', 'bond')), name='accounts_confirmation_module')),
            ],
        ),
        migrations.CreateModel(
            name='BondHolding',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
                ('archived_at', pam.core.models.UTCDateTimeField(blank=True, null=True)),
            ],
        ),
        migrations.CreateModel(
            name='BondHoldingRevision',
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
                ('face_amount_minor', models.BigIntegerField()),
                ('quantity_basis', models.CharField(choices=[('DIRECT_FACE_AMOUNT', 'DIRECT_FACE_AMOUNT'), ('UNITS_CONVERSION', 'UNITS_CONVERSION')], max_length=18)),
                ('original_units_scaled', models.BigIntegerField(blank=True, null=True)),
                ('face_value_per_unit_minor', models.BigIntegerField(blank=True, null=True)),
                ('unit_source_kind', models.CharField(blank=True, choices=[('USER_MANUAL', 'USER_MANUAL')], max_length=11, null=True)),
                ('total_cost_minor', models.BigIntegerField()),
                ('operation', models.CharField(choices=[('CREATE', 'CREATE'), ('REVISE', 'REVISE'), ('ARCHIVE', 'ARCHIVE')], max_length=7)),
            ],
        ),
        migrations.CreateModel(
            name='BondInstrument',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('bond_code', models.CharField(max_length=32, unique=True)),
                ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
            ],
            options={
                'abstract': False,
            },
        ),
        migrations.AddField(
            model_name='bondholding',
            name='owner',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='bondholdingrevision',
            name='confirmation',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='bond_holding_revisions', to='accounts.accountconfirmation'),
        ),
        migrations.AddField(
            model_name='bondholdingrevision',
            name='holding',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='revisions', to='accounts.bondholding'),
        ),
        migrations.AddField(
            model_name='bondholdingrevision',
            name='previous_revision',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='accounts.bondholdingrevision'),
        ),
        migrations.AddField(
            model_name='bondholdingrevision',
            name='unit_source_confirmation',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='bond_unit_sources', to='accounts.accountconfirmation'),
        ),
        migrations.AddField(
            model_name='bondholding',
            name='instrument',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='accounts.bondinstrument'),
        ),
        migrations.AddConstraint(
            model_name='bondholdingrevision',
            constraint=models.UniqueConstraint(condition=models.Q(('previous_revision__isnull', True)), fields=('holding',), name='accounts_bond_root'),
        ),
        migrations.AddConstraint(
            model_name='bondholdingrevision',
            constraint=models.UniqueConstraint(condition=models.Q(('previous_revision__isnull', False)), fields=('previous_revision',), name='accounts_bond_linear'),
        ),
        migrations.AddConstraint(
            model_name='bondholdingrevision',
            constraint=models.CheckConstraint(condition=models.Q(('face_amount_minor__gte', 0), ('face_amount_minor__lte', 9223372036854775807), ('total_cost_minor__gte', 0), ('total_cost_minor__lte', 9223372036854775807)), name='accounts_bond_values'),
        ),
        migrations.AddConstraint(
            model_name='bondholdingrevision',
            constraint=models.CheckConstraint(condition=models.Q(('logical_entity_type', 'bond_holding')), name='accounts_bond_ref_type'),
        ),
        migrations.AddConstraint(
            model_name='bondholdingrevision',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('operation', 'CREATE'), ('previous_revision__isnull', True)), models.Q(('operation__in', ('REVISE', 'ARCHIVE')), ('previous_revision__isnull', False)), _connector='OR'), name='accounts_bond_operation'),
        ),
        migrations.AddConstraint(
            model_name='bondholdingrevision',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('face_value_per_unit_minor__isnull', True), ('original_units_scaled__isnull', True), ('quantity_basis', 'DIRECT_FACE_AMOUNT'), ('unit_source_confirmation__isnull', True), ('unit_source_kind__isnull', True)), models.Q(('face_value_per_unit_minor__isnull', False), ('original_units_scaled__isnull', False), ('quantity_basis', 'UNITS_CONVERSION'), ('unit_source_confirmation__isnull', False), ('unit_source_kind', 'USER_MANUAL'), ('unit_source_kind__isnull', False), ('original_units_scaled__gte', 0), ('original_units_scaled__lte', 9223372036854775807), ('face_value_per_unit_minor__gte', 0), ('face_value_per_unit_minor__lte', 9223372036854775807)), _connector='OR'), name='accounts_bond_quantity_shape'),
        ),
        migrations.AddConstraint(
            model_name='bondholding',
            constraint=models.UniqueConstraint(fields=('owner', 'instrument'), name='accounts_unique_bond_holding'),
        ),
    ]
