"""Append-only removal and confirmed full close facts."""
from django.db import migrations, models
from django.db.models.deletion import PROTECT

from pam.core.postgresql_guards import (
    _normal_source, _sealed_source, asset_removal_source, switch_asset_removal_guards,
)

CASH_TABLE = "accounts_cashpositionrevision"
DCA_TABLE = "accounts_dcaplanrevision"
REBUILT_TABLES = (CASH_TABLE, DCA_TABLE, "accounts_investmentsettlement")


def detach_sqlite_guards(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT tbl_name,name,sql FROM sqlite_master WHERE type='trigger' ORDER BY rowid")
        all_guards = cursor.fetchall()
    replaced = set(asset_removal_source())
    tables = {table for table, name, sql in all_guards
        if name in replaced or any(target in sql for target in REBUILT_TABLES)}
    guards = [row for row in all_guards if row[0] in tables]
    known = {(table, name): sql for table, name, sql in _sealed_source()}
    for table, name, sql in guards:
        if known.get((table, name)) != _normal_source(sql):
            raise ValueError(f"Unexpected account guard before migration: {name}")
        schema_editor.execute("DROP TRIGGER " + connection.ops.quote_name(name))
    connection._asset_removal_peers = guards


def attach_guards(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor == "sqlite":
        replacements = asset_removal_source()
        for _, name, sql in connection._asset_removal_peers:
            schema_editor.execute(replacements.get(name, sql))
        del connection._asset_removal_peers
    elif connection.vendor == "postgresql":
        switch_asset_removal_guards(connection)
    else:
        raise ValueError("Unsupported asset fact storage backend")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0020_financial_date_correction")]
    operations = [
        migrations.RunPython(detach_sqlite_guards),
        migrations.RemoveConstraint(model_name="cashpositionrevision", name="accounts_cash_operation"),
        migrations.AlterField(
            model_name="cashpositionrevision", name="operation",
            field=models.CharField(max_length=7, choices=[(value, value) for value in ("CREATE", "REVISE", "ARCHIVE")]),
        ),
        migrations.AddConstraint(
            model_name="cashpositionrevision",
            constraint=models.CheckConstraint(name="accounts_cash_operation", condition=(
                models.Q(operation="CREATE", previous_revision__isnull=True)
                | models.Q(operation__in=("REVISE", "ARCHIVE"), previous_revision__isnull=False)
            )),
        ),
        migrations.AddField(model_name="dcaplanrevision", name="removed", field=models.BooleanField(null=True, blank=True)),
        migrations.AddConstraint(
            model_name="dcaplanrevision",
            constraint=models.CheckConstraint(name="accounts_dca_removal", condition=(
                models.Q(removed__isnull=True)
                | models.Q(removed=True, removed__isnull=False, active=False, previous_revision__isnull=False)
            )),
        ),
        migrations.AddField(
            model_name="investmentsettlement", name="cash_position_revision",
            field=models.OneToOneField(to="accounts.cashpositionrevision", on_delete=PROTECT, null=True, blank=True),
        ),
        migrations.RunPython(attach_guards),
    ]
