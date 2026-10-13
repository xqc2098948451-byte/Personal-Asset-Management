from django.db import migrations
from pam.core.immutability import immutable_sql

def install(apps,editor):
    for sql in immutable_sql('market_bondcollectionfailure'):editor.execute(sql)
    editor.execute('''CREATE TRIGGER market_bondcollectionfailure_generation AFTER INSERT ON market_bondcollectionfailure
      BEGIN UPDATE market_marketstate SET data_generation=data_generation+1 WHERE id=1; END;''')
    editor.execute('''CREATE TRIGGER market_bond_failure_provenance BEFORE INSERT ON market_bondcollectionfailure
      WHEN NEW.evidence_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM market_rawmarketevidence e
        WHERE e.id=NEW.evidence_id AND e.source_id=NEW.source_id)
      BEGIN SELECT RAISE(ABORT,'INVALID_BOND_FAILURE'); END;''')

class Migration(migrations.Migration):
    dependencies=[('market','0009_bondcollectionfailure')]
    operations=[migrations.RunPython(install)]
