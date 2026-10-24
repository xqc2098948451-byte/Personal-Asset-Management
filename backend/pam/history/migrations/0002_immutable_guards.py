"""History-only forward guards. Originals are never updated/deleted/replaced."""
from django.db import migrations

from pam.core.immutability import immutable_sql

SQL = [sql for table in ('history_monthlysnapshot', 'history_monthlysnapshotitem') for sql in immutable_sql(table)]
SQL += [
    "CREATE TRIGGER history_snapshot_publication BEFORE INSERT ON history_monthlysnapshot "
    "WHEN NEW.valuation_run_id IS NOT NULL AND NOT EXISTS ("
    "SELECT 1 FROM calculation_valuationrun r JOIN calculation_riskassessment a ON a.run_id=r.id "
    "WHERE r.id=NEW.valuation_run_id AND a.id=NEW.risk_assessment_id AND r.owner_id=NEW.owner_id "
    "AND r.strategy_version_id=NEW.strategy_version_id AND r.valuation_date=NEW.period_end) "
    "BEGIN SELECT RAISE(ABORT,'HISTORY_PUBLICATION_BINDING_MISMATCH'); END;",
    "CREATE TRIGGER history_snapshot_strategy BEFORE INSERT ON history_monthlysnapshot "
    "WHEN NEW.strategy_version_id IS NOT NULL AND NOT EXISTS ("
    "SELECT 1 FROM strategy_strategyversion s WHERE s.id=NEW.strategy_version_id "
    "AND s.content_hash=NEW.strategy_hash AND (s.created_by_id IS NULL OR s.created_by_id=NEW.owner_id)) "
    "BEGIN SELECT RAISE(ABORT,'HISTORY_STRATEGY_BINDING_MISMATCH'); END;",
]


class Migration(migrations.Migration):
    dependencies = [('history', '0001_initial')]
    operations = [migrations.RunSQL(SQL)]
