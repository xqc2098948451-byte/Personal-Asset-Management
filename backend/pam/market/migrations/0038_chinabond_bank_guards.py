"""Bind ChinaBond quote writes to each of the six registered v2 banks."""
from django.db import migrations

from pam.core.postgresql_guards import (
    BOND_BANK_GUARDS, _BOND_MASTER_DELETE_GUARD, _normal_source, _source_guards,
    bond_bank_source, switch_bond_bank_guards,
)


def forwards(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor == 'postgresql':
        switch_bond_bank_guards(connection)
        return
    if connection.vendor != 'sqlite':
        raise ValueError('Unsupported ChinaBond guard backend')

    original = _source_guards()
    tables = sorted({table for table, name, _ in original if name in BOND_BANK_GUARDS})
    expected = {name: sql for table, name, sql in original if table in tables}
    placeholders = ','.join('%s' for _ in tables)
    with connection.cursor() as cursor:
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' "
                       f"AND tbl_name IN ({placeholders}) ORDER BY rowid", tables)
        installed = cursor.fetchall()
    if {name: _normal_source(sql) for name, sql in installed} != expected:
        raise ValueError('Unexpected existing ChinaBond guard inventory')

    # Recreate peers in their existing order so SQLite firing order is kept.
    revised = bond_bank_source()
    for name, _ in installed:
        schema_editor.execute('DROP TRIGGER ' + connection.ops.quote_name(name))
    schema_editor.execute(_BOND_MASTER_DELETE_GUARD[2])
    for name, sql in installed:
        schema_editor.execute(revised.get(name, sql))


class Migration(migrations.Migration):
    dependencies = [('market', '0037_purchase_notice_override')]
    operations = [migrations.RunPython(forwards)]
