"""Require an eligible cash position before accepting an archive header."""
from django.db import migrations

from pam.core.postgresql_guards import (
    CASH_ARCHIVE_GUARD, _normal_source, asset_removal_source, cash_archive_source,
    switch_cash_archive_guard,
)


def switch(schema_editor, *, forward):
    connection = schema_editor.connection
    if connection.vendor == 'postgresql':
        switch_cash_archive_guard(connection, forward=forward)
        return
    if connection.vendor != 'sqlite':
        raise ValueError('Unsupported cash archive storage backend')
    old, new = asset_removal_source()[CASH_ARCHIVE_GUARD], cash_archive_source()
    if not forward:
        old, new = new, old
    # Recreate peers in rowid order to preserve SQLite trigger precedence.
    with connection.cursor() as cursor:
        cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' "
                       "AND tbl_name='accounts_accountconfirmation' ORDER BY rowid")
        peers = cursor.fetchall()
    if _normal_source(dict(peers).get(CASH_ARCHIVE_GUARD, '')) != old:
        raise ValueError('Unexpected cash confirmation guard')
    for name, _ in peers:
        schema_editor.execute('DROP TRIGGER ' + connection.ops.quote_name(name))
    for name, sql in peers:
        schema_editor.execute(new if name == CASH_ARCHIVE_GUARD else sql)


def forwards(apps, schema_editor):
    switch(schema_editor, forward=True)


def backwards(apps, schema_editor):
    switch(schema_editor, forward=False)


class Migration(migrations.Migration):
    dependencies = [('accounts', '0024_bond_holding_bank')]
    operations = [migrations.RunPython(forwards, backwards)]
