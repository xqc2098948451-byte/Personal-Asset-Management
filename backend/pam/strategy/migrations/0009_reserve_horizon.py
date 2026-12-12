from django.db import migrations


def upgrade(apps, schema_editor):
    from pam.core import postgresql_guards as guards
    connection = schema_editor.connection
    name = 'strategy_parameter_schema_guard'
    if connection.vendor == 'postgresql':
        guards.verify_postgresql_guards(connection, reserve9=False)
        catalog = guards._compiled_guards(strategy_v4=True, reserve9=True)
        guards._replace_guard_functions(connection, catalog, {name})
        guards.verify_postgresql_guards(connection, reserve9=True)
        return
    if connection.vendor != 'sqlite' or not connection.in_atomic_block:
        raise RuntimeError('Unsupported reserve guard migration')
    # Recreate peers in the original firing order.
    with connection.cursor() as cursor:
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' "
                       "AND tbl_name='strategy_strategyparameter' ORDER BY rowid")
        peers = dict(cursor.fetchall())
    if guards._normal_source(peers[name]) != guards.strategy_v4_source()[name]:
        raise RuntimeError('Unexpected strategy guard')
    peers[name] = guards.reserve_guard()
    for key in peers:
        schema_editor.execute('DROP TRIGGER ' + schema_editor.quote_name(key))
    for sql in peers.values():
        schema_editor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [('strategy', '0008_capital_state')]
    operations = [migrations.RunPython(upgrade)]
