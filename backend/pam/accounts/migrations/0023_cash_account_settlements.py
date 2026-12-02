"""Add cash revision and business identity for confirmed payments."""
from django.db import migrations, models
from django.db.models.deletion import PROTECT

from pam.core.postgresql_guards import (
    _normal_source, _source_guards, cash_account_settlement_source, switch_cash_account_settlement_guards,
)


def switch_guards(schema_editor, *, forward):
    connection = schema_editor.connection
    if connection.vendor == 'postgresql':
        switch_cash_account_settlement_guards(connection, forward=forward)
        return
    if connection.vendor != 'sqlite':
        raise ValueError('Unsupported cash settlement storage backend')
    old = {name: sql for _, name, sql in _source_guards(asset_removal=True, cash_account_settlement=not forward)}
    new = {name: sql for _, name, sql in _source_guards(asset_removal=True, cash_account_settlement=forward)}
    with connection.cursor() as cursor:
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND "
                       "tbl_name IN ('accounts_cashflowevent', 'accounts_investmentsettlement') ORDER BY rowid")
        guards = cursor.fetchall()
    if not set(cash_account_settlement_source()) <= {name for name, _ in guards}:
        raise ValueError('Cash account settlement guard is missing')
    for name, sql in guards:
        if old.get(name) != _normal_source(sql):
            raise ValueError(f'Unexpected cash account settlement guard: {name}')
        schema_editor.execute('DROP TRIGGER ' + connection.ops.quote_name(name))
    for name, sql in guards:
        schema_editor.execute(new[name] if name in cash_account_settlement_source() else sql)


def forwards(apps, schema_editor):
    switch_guards(schema_editor, forward=True)


class Migration(migrations.Migration):
    dependencies = [('accounts', '0022_dca_deductions')]
    operations = [
        migrations.AddField(model_name='cashflowevent', name='cash_position_revision',
            field=models.ForeignKey(to='accounts.cashpositionrevision', on_delete=PROTECT,
                null=True, blank=True, db_index=False, related_name='linked_cashflow_events')),
        migrations.AddField(model_name='cashflowevent', name='deduplication_key',
            field=models.CharField(max_length=128, null=True, blank=True)),
        migrations.AddConstraint(model_name='cashflowevent', constraint=models.UniqueConstraint(
            fields=('owner', 'deduplication_key'), condition=models.Q(deduplication_key__isnull=False),
            name='accounts_cashflow_deduplication')),
        migrations.AddConstraint(model_name='cashflowevent', constraint=models.UniqueConstraint(
            fields=('cash_position_revision',), condition=models.Q(cash_position_revision__isnull=False),
            name='accounts_cashflow_cash_revision')),
        migrations.RunPython(forwards),
    ]
