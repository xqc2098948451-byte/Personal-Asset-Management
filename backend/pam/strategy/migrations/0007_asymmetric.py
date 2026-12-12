from django.db import migrations, models


def v4_guards(triggers):
    # Same transformation on the frozen PostgreSQL source and live SQLite DDL.
    switch = 'strategy_group_switch_guard'
    weights = 'strategy_benchmark_weight_guard'
    schema = 'strategy_parameter_schema_guard'
    version = "EXISTS(SELECT 1 FROM strategy_strategyversion v WHERE v.id=NEW.strategy_version_id AND v.schema_version=4)"
    fractions = ("'asymmetric.strategic_share','asymmetric.tactical_share','goal.downshift_rearm_ratio',"
                 "'bond.barbell.short_share','bond.barbell.med_share','bond.barbell.long_share'")
    removed = ("'rebalance.months','rebalance.interval_months','settings.rebalance.enabled',"
               "'allocation.investment_cash.lower','allocation.investment_cash.upper',"
               "'allocation.investment_cash.lower_tolerance','allocation.investment_cash.upper_tolerance'")
    checks = []
    for key, unit, low, high in [('tier1_cash_months', 'months', 1, 8),
                                 ('tier2_total_months', 'months', 6, 8),
                                 ('short_bond_max_days', 'days', 1, 365)]:
        checks.append(f"(NEW.key='survival.{key}' AND NEW.unit='{unit}' AND NEW.value_type='integer' "
                      f"AND NEW.canonical_value IN ({','.join(repr(str(i)) for i in range(low, high + 1))}))")
    checks.extend([
        """(NEW.key='goal.downshift_mode' AND NEW.unit='mode' AND NEW.value_type='enum'
             AND NEW.canonical_value IN ('"OFF"','"MANUAL"','"AUTO"'))""",
        "(NEW.key='asymmetric.tactical_derivatives_enabled' AND NEW.unit='boolean' "
        "AND NEW.value_type='boolean' AND NEW.canonical_value='false')"])
    marker = 'BEFORE INSERT ON strategy_strategyparameter WHEN '
    if any(triggers[name].count(text) != 1 for name, text in (
            (schema, marker), (switch, 'v.schema_version IN (2,3)'), (weights, 'v.schema_version=3'))):
        raise RuntimeError('UNEXPECTED_STRATEGY_GUARD')
    prefix = (f"({version} AND NEW.key IN ({removed})) OR "
              f"(NEW.key IN ({fractions}) AND NOT {version}) OR "
              "(NEW.key='goal.downshift_rearm_ratio' AND NEW.scaled_value NOT BETWEEN 1 AND 999999) OR "
              f"NEW.key NOT IN ({fractions}) AND NOT ({version} AND NEW.scaled_value IS NULL AND "
              f"({' OR '.join(checks)})) AND ")
    return {
        schema: triggers[schema].replace(marker, marker + prefix),
        switch: triggers[switch].replace('v.schema_version IN (2,3)', 'v.schema_version IN (2,3,4)'),
        weights: triggers[weights].replace('v.schema_version=3', 'v.schema_version IN (3,4)').replace(
            "NEW.key IN (", f"NEW.key IN ({fractions},", 1),
    }


def upgrade(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor == 'postgresql':
        from pam.core.postgresql_guards import switch_strategy_guards
        schema_editor.execute('ALTER TABLE strategy_strategyversion DROP CONSTRAINT strategy_version_schema_v1_v2_v3, '
                              'ADD CONSTRAINT strategy_version_schema_v1_v2_v3_v4 CHECK (schema_version IN (1,2,3,4))')
        switch_strategy_guards(connection)
        return
    if connection.vendor != 'sqlite' or not connection.in_atomic_block:
        raise RuntimeError('STRATEGY_V4_REQUIRES_TRANSACTIONAL_SQLITE')
    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY rowid")
        triggers = dict(cursor.fetchall())
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name")
        indexes = dict(cursor.fetchall())
        cursor.execute('SELECT * FROM strategy_strategyversion ORDER BY id')
        old_rows = cursor.fetchall()
    required = {'strategy_parameter_schema_guard', 'strategy_strategyversion_no_update',
                'strategy_strategyversion_no_delete', 'strategy_version_insert_guard'}
    if not required <= triggers.keys():
        raise RuntimeError('MISSING_STRATEGY_GUARDS')
    from pam.core.postgresql_guards import _normal_source, _sealed_source
    expected = {name: sql for table, name, sql in _sealed_source() if table.startswith('strategy_')}
    if any(_normal_source(triggers.get(name, '')) != sql for name, sql in expected.items()):
        raise RuntimeError('UNEXPECTED_STRATEGY_GUARD_INVENTORY')
    for name in triggers:
        schema_editor.execute(f'DROP TRIGGER {quote(name)}')
    version = apps.get_model('strategy', 'StrategyVersion')
    original = version._meta.constraints
    version._meta.constraints = [models.CheckConstraint(
        condition=models.Q(schema_version__in=(1, 2, 3, 4)), name='strategy_version_schema_v1_v2_v3_v4')
        if item.name == 'strategy_version_schema_v1_v2_v3' else item for item in original]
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
    triggers.update(v4_guards(triggers))
    for sql in triggers.values():
        schema_editor.execute(sql)
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_key_check')
        if cursor.fetchall():
            raise RuntimeError('STRATEGY_V4_FOREIGN_KEY_CHECK_FAILED')
        cursor.execute('PRAGMA integrity_check')
        if cursor.fetchall() != [('ok',)]:
            raise RuntimeError('STRATEGY_V4_INTEGRITY_CHECK_FAILED')


class Migration(migrations.Migration):
    atomic = True
    dependencies = [('strategy', '0006_strategy_benchmark_weights')]
    operations = [migrations.SeparateDatabaseAndState(
        database_operations=[migrations.RunPython(upgrade, migrations.RunPython.noop)],
        state_operations=[
            migrations.AlterField(model_name='strategyversion', name='schema_version',
                field=models.PositiveSmallIntegerField(default=4)),
            migrations.RemoveConstraint(model_name='strategyversion', name='strategy_version_schema_v1_v2_v3'),
            migrations.AddConstraint(model_name='strategyversion', constraint=models.CheckConstraint(
                condition=models.Q(schema_version__in=(1, 2, 3, 4)), name='strategy_version_schema_v1_v2_v3_v4')),
        ])]
