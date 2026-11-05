"""Admit a fund-calendar-bound workday DCA cadence without changing accepted history."""

from django.db import migrations, models


CADENCES = ('DAILY', 'WORKDAY', 'WEEKLY', 'MONTHLY')


def widen_frequency_check(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'sqlite' or not connection.in_atomic_block:
        raise RuntimeError('DCA cadence upgrade requires a transactional SQLite migration.')

    revision = apps.get_model('accounts', 'DCAPlanRevision')
    table = revision._meta.db_table
    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT * FROM {quote(table)} ORDER BY revision_id')
        before_rows = cursor.fetchall()
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        triggers = dict(cursor.fetchall())
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name=%s AND sql IS NOT NULL ORDER BY name", [table])
        indexes = dict(cursor.fetchall())
    required = {'accounts_dca_revision_guard', 'accounts_cashflow_exact'}
    required.update(table + suffix for suffix in ('_no_update', '_no_delete', '_no_replace', '_safe_insert'))
    if not required <= triggers.keys():
        raise RuntimeError('MISSING_DCA_HISTORY_GUARDS: reviewed repair required.')

    # SQLite validates cross-table triggers while renaming the replacement table.
    # Preserve every existing trigger, including any installed by the operator.
    for name in triggers:
        schema_editor.execute(f'DROP TRIGGER {quote(name)}')
    old_constraints = revision._meta.constraints
    revision._meta.constraints = [models.CheckConstraint(
        condition=models.Q(frequency_kind__in=CADENCES, frequency_schema_version=1),
        name='accounts_dca_frequency') if item.name == 'accounts_dca_frequency' else item
        for item in old_constraints]
    try:
        schema_editor._remake_table(revision)
    finally:
        revision._meta.constraints = old_constraints

    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        existing_indexes = {row[0] for row in cursor.fetchall()}
    for name, sql in indexes.items():
        if name not in existing_indexes:
            schema_editor.execute(sql)
    for sql in triggers.values():
        schema_editor.execute(sql)

    with connection.cursor() as cursor:
        cursor.execute(f'SELECT * FROM {quote(table)} ORDER BY revision_id')
        if cursor.fetchall() != before_rows:
            raise RuntimeError('DCA_HISTORY_CHANGED_DURING_MIGRATION')
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        if dict(cursor.fetchall()) != triggers:
            raise RuntimeError('SQLITE_TRIGGER_RESTORE_MISMATCH')
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name=%s AND sql IS NOT NULL ORDER BY name", [table])
        if dict(cursor.fetchall()) != indexes:
            raise RuntimeError('SQLITE_INDEX_RESTORE_MISMATCH')
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchall():
            raise RuntimeError('SQLITE_FOREIGN_KEY_CHECK_FAILED')
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise RuntimeError('SQLITE_INTEGRITY_CHECK_FAILED')


class Migration(migrations.Migration):
    dependencies = [('accounts', '0011_cashflow_events')]

    operations = [migrations.SeparateDatabaseAndState(
        database_operations=[migrations.RunPython(widen_frequency_check)],
        state_operations=[
            migrations.RemoveConstraint('dcaplanrevision', 'accounts_dca_frequency'),
            migrations.AlterField('dcaplanrevision', 'frequency_kind',
                models.CharField(max_length=7, choices=[(kind, kind) for kind in CADENCES])),
            migrations.AddConstraint('dcaplanrevision', models.CheckConstraint(
                condition=models.Q(frequency_kind__in=CADENCES, frequency_schema_version=1),
                name='accounts_dca_frequency')),
        ],
    )]
