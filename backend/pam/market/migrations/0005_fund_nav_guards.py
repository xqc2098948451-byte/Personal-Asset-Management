"""Forward-only immutable admission/identity guards; existing market guards unchanged."""
from django.db import migrations
from pam.core.immutability import immutable_sql

def install(apps, editor):
    for table in ('market_sourceadmission','market_fundmetadatarevision'):
        for sql in immutable_sql(table):
            editor.execute(sql)
        editor.execute(f'''CREATE TRIGGER {table}_generation AFTER INSERT ON {table}
            BEGIN UPDATE market_marketstate SET data_generation=data_generation+1 WHERE id=1; END;''')
    editor.execute('''CREATE TRIGGER market_admission_hashes BEFORE INSERT ON market_sourceadmission
        WHEN length(NEW.contract_hash)!=64 OR NEW.contract_hash GLOB '*[^0-9a-f]*'
          OR length(NEW.review_sha256)!=64 OR NEW.review_sha256 GLOB '*[^0-9a-f]*'
          OR length(NEW.reviewed_candidate)!=40 OR NEW.reviewed_candidate GLOB '*[^0-9a-f]*'
        BEGIN SELECT RAISE(ABORT, 'INVALID_ADMISSION_BINDING'); END;''')
    editor.execute('''CREATE TRIGGER market_fund_metadata_provenance BEFORE INSERT ON market_fundmetadatarevision
        WHEN NOT json_valid(NEW.payload) OR length(NEW.payload_hash)!=64 OR NEW.payload_hash GLOB '*[^0-9a-f]*'
          OR json_extract(NEW.payload,'$.code') IS NOT NEW.code
          OR json_extract(NEW.payload,'$.share_class') IS NOT NEW.share_class
          OR json_extract(NEW.payload,'$.currency') IS NOT NEW.currency
          OR json_extract(NEW.payload,'$.unit') IS NOT 'CNY_PER_SHARE'
          OR NOT EXISTS(SELECT 1 FROM market_sourceadmission a
             JOIN market_rawmarketevidence e ON e.source_id=a.source_id
             JOIN market_marketsource s ON s.id=a.source_id
             WHERE a.id=NEW.admission_id AND a.source_id=NEW.source_id AND e.id=NEW.evidence_id
               AND s.identifier='official-nav-'||NEW.code)
        BEGIN SELECT RAISE(ABORT, 'INVALID_FUND_METADATA_PROVENANCE'); END;''')

class Migration(migrations.Migration):
    dependencies = [('market','0004_sourceadmission_fundmetadatarevision_and_more')]
    operations = [migrations.RunPython(install)]
