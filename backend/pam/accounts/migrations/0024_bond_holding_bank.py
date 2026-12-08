"""Bind every existing holding to ABC and scope new identities by bank."""
from django.db import migrations, models


BANK_CODES = ("ICBC", "ABC", "BOC", "CCB", "BOCOM", "CMB")
TABLE = "accounts_bondholding"


def detach_sqlite_guards(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != "sqlite":
        return
    from pam.core.postgresql_guards import _normal_source, _sealed_source

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tbl_name, name, sql FROM sqlite_master WHERE type='trigger' ORDER BY rowid"
        )
        guards = [row for row in cursor.fetchall() if row[0] == TABLE or TABLE in row[2]]
    known = {(table, name): sql for table, name, sql in _sealed_source()}
    for table, name, sql in guards:
        if known.get((table, name)) != _normal_source(sql):
            raise ValueError(f"Unexpected bond holding guard before migration: {name}")
        schema_editor.execute("DROP TRIGGER " + connection.ops.quote_name(name))
    connection._bond_holding_bank_guards = guards


def restore_sqlite_guards(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor == "sqlite":
        for _, _, sql in connection._bond_holding_bank_guards:
            schema_editor.execute(sql)
        del connection._bond_holding_bank_guards


class Migration(migrations.Migration):
    dependencies = [("accounts", "0023_cash_account_settlements")]
    operations = [
        migrations.RunPython(detach_sqlite_guards, restore_sqlite_guards),
        migrations.AddField(
            model_name="bondholding",
            name="bank_code",
            field=models.CharField(max_length=5, choices=[(code, code) for code in BANK_CODES], default="ABC"),
        ),
        migrations.RemoveConstraint(model_name="bondholding", name="accounts_unique_bond_holding"),
        migrations.AddConstraint(
            model_name="bondholding",
            constraint=models.UniqueConstraint(fields=("owner", "instrument", "bank_code"),
                                               name="accounts_unique_bond_holding_bank"),
        ),
        migrations.AddConstraint(
            model_name="bondholding",
            constraint=models.CheckConstraint(condition=models.Q(bank_code__in=BANK_CODES),
                                              name="accounts_bond_holding_bank"),
        ),
        migrations.RunPython(restore_sqlite_guards, detach_sqlite_guards),
    ]
