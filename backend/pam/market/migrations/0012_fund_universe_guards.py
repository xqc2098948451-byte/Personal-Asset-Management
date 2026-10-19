"""Forward-only WU014 staging/publication/immutability; HTTP and GC powers unchanged."""
from django.db import migrations
from pam.core.immutability import immutable_sql


def install(apps, editor):
    immutable = ('funduniversesnapshot', 'funduniversemember', 'funduniverseartifact',
                 'funduniversepublication', 'funduniversevalidationwindow', 'funduniversevalidationclosure')
    for name in immutable:
        table = 'market_'+name
        for sql in immutable_sql(table):
            editor.execute(sql)
    for name in (*immutable, 'funduniversecurrent'):
        category = 'protection_generation' if 'validation' in name else 'data_generation'
        for operation in ('INSERT', 'UPDATE', 'DELETE'):
            editor.execute(f'''CREATE TRIGGER market_{name}_{operation.lower()}_generation AFTER {operation} ON market_{name}
                BEGIN UPDATE market_marketstate SET {category}={category}+1 WHERE id=1; END;''')
    editor.execute('''CREATE TRIGGER market_universe_staged BEFORE INSERT ON market_funduniversesnapshot
        WHEN pam_market_allowed('universe-stage', NEW.manifest_hash)!=1
          OR NOT json_valid(NEW.manifest) OR NOT json_valid(NEW.official_dates)
          OR length(NEW.manifest_hash)!=64 OR NEW.manifest_hash GLOB '*[^0-9a-f]*'
          OR json_extract(NEW.manifest,'$.snapshot_version') IS NOT NEW.snapshot_version
          OR json_extract(NEW.manifest,'$.assessment_cutoff') IS NOT NEW.assessment_cutoff
          OR json_extract(NEW.manifest,'$.publication_version_date') IS NOT NEW.publication_version_date
          OR NEW.publication_version_date_semantics!='ACCEPTED_SOURCE_ARTIFACT_VERSION_DATE'
          OR json_extract(NEW.manifest,'$.publication_version_date_semantics') IS NOT NEW.publication_version_date_semantics
          OR NEW.coverage_state!='COMPLETE' OR json_extract(NEW.manifest,'$.coverage_state') IS NOT NEW.coverage_state
          OR json_array_length(NEW.manifest,'$.members')!=79
        BEGIN SELECT RAISE(ABORT,'INVALID_UNIVERSE_STAGE'); END;''')
    editor.execute('''CREATE TRIGGER market_universe_member_staged BEFORE INSERT ON market_funduniversemember
        WHEN pam_market_allowed('universe-members', NEW.snapshot_id)!=1
          OR EXISTS(SELECT 1 FROM market_funduniversepublication WHERE snapshot_id=NEW.snapshot_id)
          OR NOT json_valid(NEW.payload) OR json_array_length(NEW.payload,'$.fields')!=9
          OR json_extract(NEW.payload,'$.share_code') IS NOT NEW.share_code
          OR json_extract(NEW.payload,'$.parent_code') IS NOT NEW.parent_code
          OR json_extract(NEW.payload,'$.share_class') IS NOT NEW.share_class
          OR json_extract(NEW.payload,'$.currency') IS NOT NEW.currency
          OR json_extract(NEW.payload,'$.target_index') IS NOT NEW.target_index
          OR json_extract(NEW.payload,'$.business_state') IS NOT NEW.business_state
          OR json_extract(NEW.payload,'$.availability_evidence_basis') IS NOT NEW.availability_evidence_basis
          OR NOT EXISTS(SELECT 1 FROM market_funduniversesnapshot s, json_each(s.manifest,'$.members') m
              WHERE s.id=NEW.snapshot_id AND json_extract(m.value,'$.share_code')=NEW.share_code
                AND json_extract(m.value,'$.payload_hash')=NEW.payload_hash)
        BEGIN SELECT RAISE(ABORT,'INVALID_UNIVERSE_MEMBER'); END;''')
    editor.execute('''CREATE TRIGGER market_universe_artifact_staged BEFORE INSERT ON market_funduniverseartifact
        WHEN pam_market_allowed('universe-members', NEW.snapshot_id)!=1
          OR EXISTS(SELECT 1 FROM market_funduniversepublication WHERE snapshot_id=NEW.snapshot_id)
          OR NOT EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.body_id AND availability='PRESENT')
          OR NEW.provenance_kind NOT IN ('OFFICIAL_ARCHIVED_RESPONSE','ACCEPTED_LOCAL_ARTIFACT',
              'NORMALIZED_LOCAL_MANIFEST','OWNER_POLICY_AUTHORITY')
          OR NOT json_valid(NEW.provenance_json)
        BEGIN SELECT RAISE(ABORT,'INVALID_UNIVERSE_ARTIFACT'); END;''')
    editor.execute('''CREATE TRIGGER market_universe_publish_complete BEFORE INSERT ON market_funduniversepublication
        WHEN pam_market_allowed('universe-publish', NEW.snapshot_id)!=1
          OR NEW.previous_snapshot_id IS NOT (SELECT p.snapshot_id FROM market_funduniversecurrent c
              JOIN market_funduniversepublication p ON p.id=c.publication_id WHERE c.id=1)
          OR (SELECT count(*) FROM market_funduniversemember WHERE snapshot_id=NEW.snapshot_id)!=79
          OR (SELECT count(DISTINCT parent_code) FROM market_funduniversemember WHERE snapshot_id=NEW.snapshot_id)!=23
          OR (SELECT count(*) FROM market_funduniversemember WHERE snapshot_id=NEW.snapshot_id AND business_state='CURRENTLY_AVAILABLE')!=29
          OR (SELECT count(*) FROM market_funduniversemember WHERE snapshot_id=NEW.snapshot_id AND business_state='TEMPORARY_CURRENT_EXCLUSION')!=48
          OR (SELECT count(*) FROM market_funduniversemember WHERE snapshot_id=NEW.snapshot_id AND business_state='INELIGIBLE')!=2
          OR (SELECT count(*) FROM market_funduniverseartifact WHERE snapshot_id=NEW.snapshot_id)!=145
          OR EXISTS(SELECT 1 FROM market_funduniverseartifact a JOIN market_rawbody b ON b.content_hash=a.body_id
              WHERE a.snapshot_id=NEW.snapshot_id AND (b.availability!='PRESENT' OR NOT EXISTS(
                  SELECT 1 FROM market_retentionpin pin WHERE pin.owner_id='wu014-fund-universe'
                  AND pin.reference='WU014_CURRENT:'||NEW.snapshot_id AND pin.target_kind='body'
                  AND pin.target_identity=a.body_id AND pin.pin_class='LATEST_ACCEPTED_FALLBACK'
                  AND NOT EXISTS(SELECT 1 FROM market_pinrelease r WHERE r."group"=pin."group"))))
          OR EXISTS(SELECT 1 FROM market_funduniversevalidationwindow w
              WHERE NOT EXISTS(SELECT 1 FROM market_funduniversevalidationclosure close WHERE close.window_id=w.id)
                AND EXISTS(SELECT 1 FROM market_funduniverseartifact a WHERE a.snapshot_id=NEW.snapshot_id
                  AND NOT EXISTS(SELECT 1 FROM market_retentionpin pin WHERE pin.owner_id='wu014-fund-universe'
                    AND pin.reference='WU014_VALIDATION:'||w.id AND pin.target_kind='body'
                    AND pin.target_identity=a.body_id AND pin.pin_class='SOURCE_VALIDATION'
                    AND NOT EXISTS(SELECT 1 FROM market_pinrelease r WHERE r."group"=pin."group"))))
        BEGIN SELECT RAISE(ABORT,'INCOMPLETE_UNIVERSE_PUBLICATION'); END;''')
    for operation in ('INSERT', 'UPDATE'):
        editor.execute(f'''CREATE TRIGGER market_universe_current_{operation.lower()} BEFORE {operation} ON market_funduniversecurrent
            WHEN NEW.id!=1 OR NOT EXISTS(SELECT 1 FROM market_funduniversepublication p
                WHERE p.id=NEW.publication_id AND pam_market_allowed('universe-publish',p.snapshot_id)=1
                  AND p.previous_snapshot_id IS NEW.previous_snapshot_id)
            BEGIN SELECT RAISE(ABORT,'GUARDED_UNIVERSE_CURRENT'); END;''')
    editor.execute('''CREATE TRIGGER market_universe_current_no_delete BEFORE DELETE ON market_funduniversecurrent
        BEGIN SELECT RAISE(ABORT,'GUARDED_UNIVERSE_CURRENT'); END;''')
    editor.execute('''CREATE TRIGGER market_universe_current_no_replace BEFORE INSERT ON market_funduniversecurrent
        WHEN EXISTS(SELECT 1 FROM market_funduniversecurrent WHERE id=NEW.id)
        BEGIN SELECT RAISE(ABORT,'GUARDED_UNIVERSE_CURRENT'); END;''')
    editor.execute('''CREATE TRIGGER market_universe_validation_close BEFORE INSERT ON market_funduniversevalidationclosure
        WHEN pam_market_allowed('universe-validation-close',NEW.window_id)!=1
          OR length(trim(NEW.reason))=0 OR length(trim(NEW.authorization_reference))=0
        BEGIN SELECT RAISE(ABORT,'EXPLICIT_VALIDATION_CLOSURE_REQUIRED'); END;''')


class Migration(migrations.Migration):
    dependencies = [('market', '0011_fund_universe')]
    operations = [migrations.RunPython(install)]
