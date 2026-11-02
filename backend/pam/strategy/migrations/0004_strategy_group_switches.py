"""Allow immutable v2 strategies and guarded boolean group switches.

The table rebuild is transactional and restores every published SQLite trigger.
"""

from django.db import migrations, models


SWITCHES = (
    'settings.allocation.enabled', 'settings.equity.enabled',
    'settings.bond.enabled', 'settings.cash.enabled', 'settings.rebalance.enabled',
)


def upgrade(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'sqlite' or not connection.in_atomic_block:
        raise RuntimeError('STRATEGY_V2_REQUIRES_TRANSACTIONAL_SQLITE')
    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        triggers = dict(cursor.fetchall())
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name")
        indexes = dict(cursor.fetchall())
        cursor.execute('SELECT * FROM strategy_strategyversion ORDER BY id')
        old_rows = cursor.fetchall()
    required = {'strategy_parameter_schema_guard', 'strategy_strategyversion_no_update',
                'strategy_strategyversion_no_delete', 'strategy_version_insert_guard'}
    if not required <= triggers.keys():
        raise RuntimeError('MISSING_STRATEGY_GUARDS')
    for name in triggers:
        schema_editor.execute(f'DROP TRIGGER {quote(name)}')
    version = apps.get_model('strategy', 'StrategyVersion')
    original = version._meta.constraints
    version._meta.constraints = [models.CheckConstraint(
        condition=models.Q(schema_version__in=(1, 2)), name='strategy_version_schema_v1_v2')
        if item.name == 'strategy_version_schema_v1' else item for item in original]
    try:
        schema_editor._remake_table(version)
    finally:
        version._meta.constraints = original
    with connection.cursor() as cursor:
        cursor.execute('SELECT * FROM strategy_strategyversion ORDER BY id')
        if cursor.fetchall() != old_rows:
            raise RuntimeError('STRATEGY_HISTORY_CHANGED')
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        existing = {row[0] for row in cursor.fetchall()}
    for name, sql in indexes.items():
        if name not in existing:
            schema_editor.execute(sql)
    switch_list = ','.join("'" + key + "'" for key in SWITCHES)
    old_guard = triggers['strategy_parameter_schema_guard']
    marker = 'BEFORE INSERT ON strategy_strategyparameter WHEN CASE WHEN '
    if old_guard.count(marker) != 1:
        raise RuntimeError('UNEXPECTED_STRATEGY_GUARD')
    triggers['strategy_parameter_schema_guard'] = old_guard.replace(
        marker, f'BEFORE INSERT ON strategy_strategyparameter WHEN NEW.key NOT IN ({switch_list}) AND CASE WHEN ')
    for sql in triggers.values():
        schema_editor.execute(sql)
    schema_editor.execute(f'''CREATE TRIGGER strategy_group_switch_guard BEFORE INSERT ON strategy_strategyparameter
        WHEN NEW.key IN ({switch_list}) AND (
            NEW.value_type!='boolean' OR NEW.unit!='boolean' OR NEW.scaled_value IS NOT NULL
            OR NEW.canonical_value NOT IN ('true','false')
            OR NOT EXISTS (SELECT 1 FROM strategy_strategyversion v
                           WHERE v.id=NEW.strategy_version_id AND v.schema_version=2))
        BEGIN SELECT RAISE(ABORT,'INVALID_STRATEGY_GROUP_SWITCH'); END''')
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchall():
            raise RuntimeError('STRATEGY_V2_FOREIGN_KEY_CHECK_FAILED')
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise RuntimeError('STRATEGY_V2_INTEGRITY_CHECK_FAILED')


class Migration(migrations.Migration):
    atomic = True
    dependencies = [('strategy', '0003_immutable_guards')]
    operations = [migrations.SeparateDatabaseAndState(
        database_operations=[migrations.RunPython(upgrade, migrations.RunPython.noop)],
        state_operations=[
            migrations.AlterField(model_name='strategyversion', name='schema_version',
                field=models.PositiveSmallIntegerField(default=2)),
            migrations.RemoveConstraint(model_name='strategyversion', name='strategy_version_schema_v1'),
            migrations.AddConstraint(model_name='strategyversion', constraint=models.CheckConstraint(
                condition=models.Q(schema_version__in=(1, 2)), name='strategy_version_schema_v1_v2')),
        ])]
