"""Forward-only guards; an old application cannot safely mutate this history."""
from django.db import migrations

TABLES = ('inputcapture', 'captureclosure', 'valuationrun', 'calculatedmetric',
          'riskassessment', 'finding', 'resolvedriskevent', 'exactreplayevidence')
SQL = []
for model in TABLES:
    table = 'calculation_' + model
    for operation in ('UPDATE', 'DELETE'):
        SQL.append(f"CREATE TRIGGER {table}_no_{operation.lower()} BEFORE {operation} ON {table} "
            "BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;")
    SQL.append(f"CREATE TRIGGER {table}_no_replace BEFORE INSERT ON {table} "
        f"WHEN EXISTS(SELECT 1 FROM {table} WHERE id=NEW.id) "
        "BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;")
    SQL.append(f"CREATE TRIGGER {table}_safe_insert BEFORE INSERT ON {table} "
        "WHEN (SELECT recursive_triggers FROM pragma_recursive_triggers)!=1 "
        "BEGIN SELECT RAISE(ABORT,'UNSAFE_IMMUTABILITY_CONFIGURATION'); END;")
SQL += [
    "CREATE TRIGGER calculation_metric_context BEFORE INSERT ON calculation_calculatedmetric "
    "WHEN NOT EXISTS(SELECT 1 FROM calculation_valuationrun r WHERE r.id=NEW.run_id "
    "AND r.context_hash=NEW.context_hash AND r.calculator_version=NEW.calculator_version) "
    "BEGIN SELECT RAISE(ABORT,'METRIC_CONTEXT_MISMATCH'); END;",
    "CREATE TRIGGER calculation_assessment_strategy BEFORE INSERT ON calculation_riskassessment "
    "WHEN NOT EXISTS(SELECT 1 FROM calculation_valuationrun r WHERE r.id=NEW.run_id "
    "AND r.strategy_version_id=NEW.strategy_version_id) "
    "BEGIN SELECT RAISE(ABORT,'ASSESSMENT_STRATEGY_MISMATCH'); END;",
]
for operation in ('INSERT', 'UPDATE'):
    SQL.append(f"CREATE TRIGGER calculation_current_owner_{operation.lower()} BEFORE {operation} ON calculation_currentassessment "
        "WHEN NOT EXISTS(SELECT 1 FROM calculation_riskassessment a JOIN calculation_valuationrun r ON r.id=a.run_id "
        "WHERE a.id=NEW.assessment_id AND r.owner_id=NEW.owner_id) "
        "BEGIN SELECT RAISE(ABORT,'CURRENT_OWNER_MISMATCH'); END;")


class Migration(migrations.Migration):
    dependencies = [('calculation', '0001_initial')]
    operations = [migrations.RunSQL(SQL)]
