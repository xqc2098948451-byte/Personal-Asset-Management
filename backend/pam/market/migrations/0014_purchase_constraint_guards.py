"""Forward-only offline publication guards; no new delete capability."""
from django.db import migrations
from pam.core.immutability import immutable_sql


def install(apps, editor):
    data = ('market_purchaseconstraintobservation', 'market_purchaseconstraintartifact')
    protection = ('market_purchaseconstraintvalidationwindow', 'market_purchaseconstraintvalidationclosure')
    for table in (*data, *protection):
        for sql in immutable_sql(table):
            editor.execute(sql)
        generation = 'data_generation' if table in data else 'protection_generation'
        editor.execute(f'''CREATE TRIGGER {table}_generation AFTER INSERT ON {table}
            BEGIN UPDATE market_marketstate SET {generation}={generation}+1 WHERE id=1; END;''')
    for table in (*data, 'market_purchaseconstraintvalidationwindow'):
        editor.execute(f'''CREATE TRIGGER {table}_publication BEFORE INSERT ON {table}
            WHEN pam_market_allowed('purchase-stage', NEW.manifest_hash) != 1
            BEGIN SELECT RAISE(ABORT, 'PURCHASE_PUBLICATION_ONLY'); END;''')
    editor.execute('''CREATE TRIGGER market_purchase_fact_origin BEFORE INSERT ON market_purchaseconstraintobservation
        WHEN NOT json_valid(NEW.payload)
          OR json_extract(NEW.payload,'$.share_code') IS NOT NEW.share_code
          OR json_extract(NEW.payload,'$.share_class') IS NOT NEW.share_class
          OR json_extract(NEW.payload,'$.currency') IS NOT NEW.currency
          OR json_extract(NEW.payload,'$.channel') IS NOT NEW.channel
          OR json_extract(NEW.payload,'$.scope') IS NOT NEW.constraint_scope
          OR json_extract(NEW.payload,'$.status') IS NOT NEW.status
          OR json_extract(NEW.payload,'$.source_id') IS NOT NEW.source_id
          OR NOT EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.body_id AND availability='PRESENT')
        BEGIN SELECT RAISE(ABORT, 'INVALID_PURCHASE_FACT_ORIGIN'); END;''')
    editor.execute('''CREATE TRIGGER market_purchase_artifact_present BEFORE INSERT ON market_purchaseconstraintartifact
        WHEN NOT EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.body_id AND availability='PRESENT')
        BEGIN SELECT RAISE(ABORT, 'PURCHASE_BODY_NOT_PRESENT'); END;''')
    editor.execute('''CREATE TRIGGER market_purchase_complete_window BEFORE INSERT ON market_purchaseconstraintvalidationwindow
        WHEN (SELECT count(*) FROM market_purchaseconstraintobservation
            WHERE snapshot_version=NEW.snapshot_version AND manifest_hash=NEW.manifest_hash) != 79
        BEGIN SELECT RAISE(ABORT, 'INCOMPLETE_PURCHASE_CHECKPOINT'); END;''')
    editor.execute('''CREATE TRIGGER market_purchase_explicit_closure BEFORE INSERT ON market_purchaseconstraintvalidationclosure
        WHEN pam_market_allowed('purchase-close', NEW.window_id) != 1
          OR length(trim(NEW.reason))=0 OR length(trim(NEW.authorization_reference))=0
        BEGIN SELECT RAISE(ABORT, 'PURCHASE_VALIDATION_OWNER_CLOSURE_REQUIRED'); END;''')


class Migration(migrations.Migration):
    dependencies = [('market', '0013_purchase_constraints')]
    operations = [migrations.RunPython(install)]
