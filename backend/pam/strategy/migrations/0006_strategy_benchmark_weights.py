"""Allow immutable v3 strategy weights without modifying existing versions.

The table rebuild is transactional and restores every published SQLite trigger.
"""

from django.db import migrations, models


def upgrade(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'sqlite' or not connection.in_atomic_block:
        raise RuntimeError('STRATEGY_V3_REQUIRES_TRANSACTIONAL_SQLITE')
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
        condition=models.Q(schema_version__in=(1, 2, 3)), name='strategy_version_schema_v1_v2_v3')
        if item.name == 'strategy_version_schema_v1_v2' else item for item in original]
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
    weights = tuple(f'bond.benchmark.{group}.{key}' for group, keys in (
        ('curve', ('CYCC000','CYCC021','CYCC023','CYCC024','CYCC84A')),
        ('tenor', (3,6,12,24,36,60,84,120))) for key in keys)
    weight_list = ','.join("'" + key + "'" for key in weights)
    old_guard = triggers['strategy_parameter_schema_guard']
    marker = 'BEFORE INSERT ON strategy_strategyparameter WHEN '
    if old_guard.count(marker) != 1:
        raise RuntimeError('UNEXPECTED_STRATEGY_GUARD')
    triggers['strategy_parameter_schema_guard'] = old_guard.replace(marker,
        marker + f'NEW.key NOT IN ({weight_list}) AND ')
    switch_guard = triggers['strategy_group_switch_guard']
    if switch_guard.count('v.schema_version=2') != 1:
        raise RuntimeError('UNEXPECTED_STRATEGY_SWITCH_GUARD')
    triggers['strategy_group_switch_guard'] = switch_guard.replace('v.schema_version=2', 'v.schema_version IN (2,3)')
    for sql in triggers.values():
        schema_editor.execute(sql)
    schema_editor.execute(f'''CREATE TRIGGER strategy_benchmark_weight_guard BEFORE INSERT ON strategy_strategyparameter
        WHEN NEW.key IN ({weight_list}) AND (
            NEW.value_type!='decimal' OR NEW.unit!='fraction'
            OR json_type(NEW.canonical_value)!='text' OR typeof(NEW.scaled_value)!='integer'
            OR NEW.scaled_value NOT BETWEEN 0 AND 1000000
            OR NEW.canonical_value!=json_quote(CASE WHEN NEW.scaled_value=1000000 THEN '1' WHEN NEW.scaled_value=0 THEN '0' ELSE '0.' || rtrim(substr('000000' || CAST(NEW.scaled_value AS TEXT), -6), '0') END)
            OR NOT EXISTS (SELECT 1 FROM strategy_strategyversion v
                           WHERE v.id=NEW.strategy_version_id AND v.schema_version=3))
        BEGIN SELECT RAISE(ABORT,'INVALID_STRATEGY_BENCHMARK_WEIGHT'); END''')
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchall():
            raise RuntimeError('STRATEGY_V3_FOREIGN_KEY_CHECK_FAILED')
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise RuntimeError('STRATEGY_V3_INTEGRITY_CHECK_FAILED')


class Migration(migrations.Migration):
    atomic = True
    dependencies = [('strategy', '0005_weighted_benchmark_mode')]
    operations = [migrations.SeparateDatabaseAndState(
        database_operations=[migrations.RunPython(upgrade, migrations.RunPython.noop)],
        state_operations=[
            migrations.AlterField(model_name='strategyversion', name='schema_version',
                field=models.PositiveSmallIntegerField(default=3)),
            migrations.RemoveConstraint(model_name='strategyversion', name='strategy_version_schema_v1_v2'),
            migrations.AddConstraint(model_name='strategyversion', constraint=models.CheckConstraint(
                condition=models.Q(schema_version__in=(1, 2, 3)), name='strategy_version_schema_v1_v2_v3')),
        ])]
