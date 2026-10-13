"""C facts/admission/origins are immutable; no collector delete authority."""
from django.db import migrations
from pam.core.immutability import immutable_sql

def install(apps,editor):
    for table in ('market_bondsourceadmission','market_bondinstrumentrevision','market_bondrevisionevidence','market_bondenrichmentrequest'):
        for sql in immutable_sql(table):editor.execute(sql)
        editor.execute(f'''CREATE TRIGGER {table}_generation AFTER INSERT ON {table}
          BEGIN UPDATE market_marketstate SET data_generation=data_generation+1 WHERE id=1; END;''')
    editor.execute('''CREATE TRIGGER market_bond_admission_hashes BEFORE INSERT ON market_bondsourceadmission
      WHEN length(NEW.contract_hash)!=64 OR NEW.contract_hash GLOB '*[^0-9a-f]*'
        OR NEW.review_sha256!='29196aafaef688dfb7d95dedc97bb832497ec080658c8201a438906e66c6b7ed'
        OR NEW.reviewed_candidate!='ac5cea57cf603e4a5acf08d9c9ea039398796ab7'
      BEGIN SELECT RAISE(ABORT,'INVALID_BOND_ADMISSION'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_revision_provenance BEFORE INSERT ON market_bondinstrumentrevision
      WHEN NOT json_valid(NEW.payload) OR length(NEW.payload_hash)!=64 OR NEW.payload_hash GLOB '*[^0-9a-f]*'
        OR json_extract(NEW.payload,'$.code') IS NOT NEW.code
        OR json_extract(NEW.payload,'$.document_date') IS NOT NEW.document_date
        OR json_extract(NEW.payload,'$.retention_class') IS NOT 'C'
        OR json_extract(NEW.payload,'$.effectivity') IS NOT 'DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN'
        OR NOT EXISTS(SELECT 1 FROM market_bondsourceadmission a JOIN market_rawmarketevidence e ON e.source_id=a.source_id
          WHERE a.id=NEW.admission_id AND a.source_id=NEW.source_id AND e.id=NEW.evidence_id
          AND e.body_id=json_extract(NEW.payload,'$.revision_id'))
      BEGIN SELECT RAISE(ABORT,'INVALID_BOND_PROVENANCE'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_parse_provenance BEFORE INSERT ON market_bondrevisionevidence
      WHEN NOT EXISTS(SELECT 1 FROM market_bondinstrumentrevision r JOIN market_rawmarketevidence e ON e.source_id=r.source_id
        WHERE r.id=NEW.revision_id AND e.id=NEW.evidence_id AND e.body_id=json_extract(r.payload,'$.revision_id'))
      BEGIN SELECT RAISE(ABORT,'INVALID_BOND_PARSE'); END;''')

class Migration(migrations.Migration):
    dependencies=[('market','0007_bondenrichmentrequest_bondinstrumentrevision_and_more')]
    operations=[migrations.RunPython(install)]
