"""Freeze in-flight configuration at the DB boundary; no TTL/recovery bypass."""
from django.db import migrations


FORWARD = '''
CREATE TRIGGER source_refresh_config_inflight_guard
BEFORE UPDATE ON market_sourcerefreshpolicy
WHEN EXISTS (SELECT 1 FROM market_sourcerefreshattempt
             WHERE policy_id=OLD.policy_id AND phase IN ('RESERVED','CLAIMED'))
BEGIN SELECT RAISE(ABORT,'Source policy has an in-flight attempt'); END;
CREATE TRIGGER source_refresh_config_version_guard
BEFORE UPDATE ON market_sourcerefreshpolicy
WHEN NEW.policy_id!=OLD.policy_id OR NEW.version!=OLD.version+1
 OR NEW.timezone!='Asia/Shanghai' OR NEW.active_start!='08:00:00' OR NEW.active_end!='19:00:00'
 OR NEW.min_interval_seconds<3600 OR NEW.max_opportunities_per_day<1
 OR NEW.max_opportunities_per_day>12 OR NEW.enabled NOT IN (0,1)
BEGIN SELECT RAISE(ABORT,'Invalid source policy revision'); END;
'''


class Migration(migrations.Migration):
    dependencies = [('market', '0015_source_refresh_policy')]
    operations = [migrations.RunSQL(FORWARD,
        'DROP TRIGGER source_refresh_config_inflight_guard; DROP TRIGGER source_refresh_config_version_guard;')]
