"""Forward WU017 guards only; no transport, raw lifecycle or Observation changes."""
from django.db import migrations
from pam.core.immutability import immutable_sql


def install(apps, editor):
    for name in ('bondquotesnapshot','bondquoteside','bondquotepublication'):
        for sql in immutable_sql('market_'+name):
            editor.execute(sql)
    for name in ('bondquotesnapshot','bondquoteside','bondquotepublication','bondquotecurrent','bondquoterefreshstate'):
        for operation in ('INSERT','UPDATE','DELETE'):
            editor.execute(f'''CREATE TRIGGER market_{name}_{operation.lower()}_generation AFTER {operation} ON market_{name}
                BEGIN UPDATE market_marketstate SET data_generation=data_generation+1 WHERE id=1; END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_snapshot_guard BEFORE INSERT ON market_bondquotesnapshot
        WHEN pam_market_allowed('bond-quote-stage',NEW.snapshot_hash)!=1
          OR length(NEW.snapshot_hash)!=64 OR NEW.snapshot_hash GLOB '*[^0-9a-f]*'
          OR NEW.validator_binding!='S05-REAL-OBSERVED-STRICT-v2'
          OR NEW.request_context_date!=NEW.quote_date
          OR date(NEW.quote_date) IS NOT NEW.quote_date OR NEW.quote_date>date(NEW.created_at,'+8 hours')
          OR NOT json_valid(NEW.manifest) OR NOT json_valid(NEW.date_binding)
          OR (SELECT count(*) FROM json_each(NEW.manifest))!=9
          OR json_extract(NEW.manifest,'$.producer') IS NOT 'WU017_SOURCE05_V2'
          OR json_type(NEW.manifest,'$.source_binding') IS NOT 'array'
          OR json_array_length(NEW.manifest,'$.source_binding') IS NOT 3
          OR json_extract(NEW.manifest,'$.source_binding[0]') IS NOT 'SOURCE05'
          OR json_extract(NEW.manifest,'$.source_binding[1]') IS NOT '2'
          OR json_extract(NEW.manifest,'$.source_binding[2]') IS NOT NEW.validator_binding
          OR json_extract(NEW.manifest,'$.quote_date') IS NOT NEW.quote_date
          OR json_extract(NEW.manifest,'$.raw_evidence_id') IS NOT
             substr(NEW.raw_evidence_id,1,8)||'-'||substr(NEW.raw_evidence_id,9,4)||'-'||substr(NEW.raw_evidence_id,13,4)||'-'||substr(NEW.raw_evidence_id,17,4)||'-'||substr(NEW.raw_evidence_id,21)
          OR json_extract(NEW.manifest,'$.date_binding') IS NOT json(NEW.date_binding)
          OR json_extract(NEW.date_binding,'$.request_context_date') IS NOT NEW.quote_date
          OR json_extract(NEW.date_binding,'$.ui_title_date') IS NOT NEW.quote_date
          OR json_extract(NEW.date_binding,'$.explicit_date_count') IS NOT 1
          OR json_type(NEW.date_binding,'$.validation_pass') IS NOT 'true'
          OR json_extract(NEW.date_binding,'$.date_conflict_status') IS NOT 'CONFLICT_FREE'
          OR json_extract(NEW.date_binding,'$.validator_binding') IS NOT NEW.validator_binding
          OR json_type(NEW.date_binding,'$.query_identity') IS NOT 'text'
          OR coalesce(length(json_extract(NEW.date_binding,'$.query_identity')),0) NOT BETWEEN 1 AND 128
          OR json_extract(NEW.date_binding,'$.ui_query_identity') IS NOT json_extract(NEW.date_binding,'$.query_identity')
          OR json_extract(NEW.date_binding,'$.response_query_identity') IS NOT json_extract(NEW.date_binding,'$.query_identity')
          OR json_array_length(NEW.manifest,'$.sides')<1
          OR EXISTS(SELECT 1 FROM market_bondquotesnapshot old WHERE old.raw_evidence_id!=NEW.raw_evidence_id
              AND json_extract(old.date_binding,'$.query_identity')=json_extract(NEW.date_binding,'$.query_identity'))
          OR NOT EXISTS(SELECT 1 FROM market_rawmarketevidence e JOIN market_marketsource s ON s.id=e.source_id
              JOIN market_rawbody b ON b.content_hash=e.body_id JOIN market_rawbodywriteintent i ON i.published_evidence_id=e.id
              WHERE e.id=NEW.raw_evidence_id AND s.id=NEW.source_id AND s.identifier='SOURCE05' AND s.version='2'
                AND json_extract(s.spec,'$.spec_kind')='RAW_EVIDENCE_V1'
                AND json_extract(s.spec,'$.validator_binding')=NEW.validator_binding AND e.parser_version=NEW.validator_binding
                AND e.as_of_date IS NULL AND b.availability='PRESENT' AND e.content_hash=e.body_id
                AND i.state='PUBLISHED' AND i.source_id=s.id AND i.response_sha256=e.content_hash
                AND i.validator_binding=NEW.validator_binding AND NEW.quote_date<=date(e.fetched_at,'+8 hours')
                AND json_extract(NEW.manifest,'$.raw_sha256')=e.content_hash
                AND json_extract(NEW.date_binding,'$.raw_sha256')=e.content_hash
                AND replace(json_extract(NEW.date_binding,'$.raw_evidence_id'),'-','')=e.id)
        BEGIN SELECT RAISE(ABORT,'INVALID_WU017_SNAPSHOT'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_side_guard BEFORE INSERT ON market_bondquoteside
        WHEN pam_market_allowed('bond-quote-side',NEW.snapshot_id)!=1
          OR EXISTS(SELECT 1 FROM market_bondquotepublication WHERE snapshot_id=NEW.snapshot_id)
          OR NEW.price='' OR NEW.price GLOB '*[^0-9.]*' OR CAST(NEW.price AS REAL)<=0 OR CAST(NEW.price AS REAL)>1000000
          OR NEW.ytm_status!='NOT_EVALUATED' OR NEW.ytm_value IS NOT NULL
          OR NEW.ytm_origin!='SYSTEM_CALCULATED' OR NEW.ytm_reason!='CURRENT_CONVENTIONS_UNPROVEN'
          OR json_extract(NEW.field_provenance,'$.row_source_quotation_date') IS NOT NULL
          OR json_type(NEW.field_provenance,'$.official_source_timezone_claim') IS NOT 'false'
          OR NOT EXISTS(SELECT 1 FROM market_bondquotesnapshot s, json_each(s.manifest,'$.sides') p
              WHERE s.id=NEW.snapshot_id AND json_extract(p.value,'$.instrument_code')=NEW.instrument_code
                AND json_extract(p.value,'$.side')=NEW.side AND json_extract(p.value,'$.price')=NEW.price
                AND json_extract(p.value,'$.coupon')=NEW.coupon AND json_extract(p.value,'$.category')=NEW.category
                AND json_extract(p.value,'$.bond_name')=NEW.bond_name
                AND json_extract(p.value,'$.source_bond_type')=NEW.source_bond_type
                AND json_extract(p.value,'$.original_tenor')=NEW.original_tenor
                AND json_extract(p.value,'$.remaining_maturity')=NEW.remaining_maturity
                AND json_extract(p.value,'$.raw_quote_time')=NEW.raw_quote_time
                AND json_extract(p.value,'$.provenance')=json(NEW.field_provenance)
                AND json_extract(p.value,'$.maturity_date') IS NEW.maturity_date
                AND replace(json_extract(p.value,'$.maturity_revision_id'),'-','') IS NEW.maturity_revision_id
                AND (json_extract(p.value,'$.quote_timestamp') IS NULL AND NEW.quote_timestamp IS NULL
                  OR julianday(json_extract(p.value,'$.quote_timestamp'))=julianday(NEW.quote_timestamp)))
          OR (NEW.maturity_revision_id IS NOT NULL AND NOT EXISTS(
              SELECT 1 FROM market_bondinstrumentrevision r JOIN market_bondquotesnapshot s ON s.id=NEW.snapshot_id
                JOIN market_bondsourceadmission a ON a.id=r.admission_id
              WHERE r.id=NEW.maturity_revision_id AND r.code=NEW.instrument_code AND r.document_date<=s.quote_date
                AND a.source_id=r.source_id AND a.status='PASS' AND json_extract(r.payload,'$.category')=NEW.category
                AND json_extract(r.payload,'$.fields."兑付日".value')=NEW.maturity_date))
        BEGIN SELECT RAISE(ABORT,'INVALID_WU017_SIDE'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_publication_guard BEFORE INSERT ON market_bondquotepublication
        WHEN pam_market_allowed('bond-quote-publish',NEW.snapshot_id)!=1
          OR EXISTS(SELECT 1 FROM market_bondquoteside q JOIN market_bondinstrumentrevision r ON r.id=q.maturity_revision_id
              JOIN market_rawmarketevidence e ON e.id=r.evidence_id JOIN market_rawbody b ON b.content_hash=e.body_id
              WHERE q.snapshot_id=NEW.snapshot_id AND (b.availability!='PRESENT' OR NOT EXISTS(
                  SELECT 1 FROM market_retentionpin p WHERE p.owner_id='WU017_BOND_QUOTE'
                    AND replace(p.reference,'-','')=NEW.snapshot_id AND p.target_kind='body' AND p.target_identity=b.content_hash
                    AND p.pin_class='LATEST_ACCEPTED_FALLBACK' AND p.durable=1
                    AND NOT EXISTS(SELECT 1 FROM market_pinrelease x WHERE x."group"=p."group"))))
          OR NOT EXISTS(SELECT 1 FROM market_bondquotesnapshot s WHERE s.id=NEW.snapshot_id
              AND json_array_length(s.manifest,'$.sides')=(SELECT count(*) FROM market_bondquoteside WHERE snapshot_id=s.id)
              AND EXISTS(SELECT 1 FROM market_rawmarketevidence e JOIN market_rawbody b ON b.content_hash=e.body_id
                WHERE e.id=s.raw_evidence_id AND b.availability='PRESENT'
                  AND EXISTS(SELECT 1 FROM market_retentionpin p WHERE p.owner_id='WU017_BOND_QUOTE'
                    AND replace(p.reference,'-','')=s.id AND p.target_kind='body' AND p.target_identity=e.body_id
                    AND p.pin_class='LATEST_ACCEPTED_FALLBACK' AND p.durable=1
                    AND NOT EXISTS(SELECT 1 FROM market_pinrelease r WHERE r."group"=p."group"))))
        BEGIN SELECT RAISE(ABORT,'INCOMPLETE_WU017_PUBLICATION'); END;''')
    for operation in ('INSERT','UPDATE'):
        extra = '''OR NEW.source_id IS NOT OLD.source_id OR NEW.instrument_code IS NOT OLD.instrument_code
            OR NEW.side IS NOT OLD.side OR NEW.price_basis IS NOT OLD.price_basis OR NEW.currency IS NOT OLD.currency
            OR NEW.face_unit IS NOT OLD.face_unit OR NEW.previous_quote_id IS NOT OLD.quote_id''' if operation=='UPDATE' else ''
        editor.execute(f'''CREATE TRIGGER market_bond_quote_current_{operation.lower()} BEFORE {operation} ON market_bondquotecurrent
            WHEN NOT EXISTS(SELECT 1 FROM market_bondquoteside q JOIN market_bondquotesnapshot s ON s.id=q.snapshot_id
                JOIN market_bondquotepublication p ON p.snapshot_id=s.id
                WHERE q.id=NEW.quote_id AND s.source_id=NEW.source_id AND q.instrument_code=NEW.instrument_code
                  AND q.side=NEW.side AND q.price_basis=NEW.price_basis AND q.currency=NEW.currency AND q.face_unit=NEW.face_unit
                  AND pam_market_allowed('bond-quote-publish',s.id)=1)
              {extra}
              OR (NEW.previous_quote_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM market_bondquoteside old
                  JOIN market_bondquotesnapshot a ON a.id=old.snapshot_id JOIN market_rawmarketevidence ae ON ae.id=a.raw_evidence_id,
                  market_bondquoteside new JOIN market_bondquotesnapshot b ON b.id=new.snapshot_id
                  JOIN market_rawmarketevidence be ON be.id=b.raw_evidence_id
                  WHERE old.id=NEW.previous_quote_id AND new.id=NEW.quote_id AND a.source_id=b.source_id
                    AND old.instrument_code=new.instrument_code AND old.side=new.side
                    AND (a.quote_date<b.quote_date OR a.quote_date=b.quote_date AND ae.fetched_at<=be.fetched_at)))
            BEGIN SELECT RAISE(ABORT,'GUARDED_WU017_CURRENT'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_current_no_delete BEFORE DELETE ON market_bondquotecurrent
        BEGIN SELECT RAISE(ABORT,'GUARDED_WU017_CURRENT'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_current_no_replace BEFORE INSERT ON market_bondquotecurrent
        WHEN EXISTS(SELECT 1 FROM market_bondquotecurrent WHERE id=NEW.id)
        BEGIN SELECT RAISE(ABORT,'GUARDED_WU017_CURRENT'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_enrichment_origin BEFORE INSERT ON market_bondenrichmentrequest
        WHEN NEW.origin='ABC_QUOTE' AND (NOT json_valid(NEW.quote_identities) OR json_array_length(NEW.quote_identities)<1
          OR EXISTS(SELECT 1 FROM json_each(NEW.quote_identities) i WHERE NOT EXISTS(
              SELECT 1 FROM market_bondquoteside q JOIN market_bondquotesnapshot s ON s.id=q.snapshot_id
                JOIN market_bondquotepublication p ON p.snapshot_id=s.id JOIN market_marketsource src ON src.id=s.source_id
              WHERE q.id=replace(i.value,'-','') AND q.instrument_code=NEW.code
                AND src.identifier='SOURCE05' AND src.version='2' AND s.validator_binding='S05-REAL-OBSERVED-STRICT-v2'
                AND json_extract(s.manifest,'$.producer')='WU017_SOURCE05_V2')))
        BEGIN SELECT RAISE(ABORT,'ACCEPTED_WU017_IDENTITY_REQUIRED'); END;''')
    for operation in ('INSERT','UPDATE'):
        rewind = 'OR NEW.source_id IS NOT OLD.source_id OR NEW.attempted_at<OLD.attempted_at' if operation=='UPDATE' else ''
        editor.execute(f'''CREATE TRIGGER market_bond_quote_refresh_{operation.lower()} BEFORE {operation} ON market_bondquoterefreshstate
            WHEN pam_market_allowed('bond-quote-refresh',NEW.source_id)!=1 {rewind}
              OR NOT EXISTS(SELECT 1 FROM market_marketsource s WHERE s.id=NEW.source_id AND s.identifier='SOURCE05'
                  AND s.version='2' AND json_extract(s.spec,'$.validator_binding')='S05-REAL-OBSERVED-STRICT-v2')
              OR NOT (
                (NEW.outcome='FETCH_FAILED_NO_NEW_QUOTE' AND NEW.snapshot_id IS NULL AND NEW.raw_evidence_id IS NULL AND NEW.request_context_date IS NULL)
                OR (NEW.outcome IN ('PUBLISHED','NO_NEW_QUOTE_FOR_QUERY_CONTEXT') AND EXISTS(
                    SELECT 1 FROM market_rawmarketevidence e JOIN market_rawbodywriteintent i ON i.published_evidence_id=e.id
                    WHERE e.id=NEW.raw_evidence_id AND e.source_id=NEW.source_id AND i.state='PUBLISHED'
                      AND NEW.request_context_date IS NOT NULL AND NEW.request_context_date<=date(NEW.attempted_at,'+8 hours'))
                    AND (NEW.outcome='NO_NEW_QUOTE_FOR_QUERY_CONTEXT' AND NEW.snapshot_id IS NULL
                      OR NEW.outcome='PUBLISHED' AND EXISTS(SELECT 1 FROM market_bondquotepublication p
                        JOIN market_bondquotesnapshot q ON q.id=p.snapshot_id WHERE q.id=NEW.snapshot_id
                          AND q.raw_evidence_id=NEW.raw_evidence_id AND q.quote_date=NEW.request_context_date))))
            BEGIN SELECT RAISE(ABORT,'GUARDED_WU017_REFRESH'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_refresh_no_delete BEFORE DELETE ON market_bondquoterefreshstate
        BEGIN SELECT RAISE(ABORT,'GUARDED_WU017_REFRESH'); END;''')
    editor.execute('''CREATE TRIGGER market_bond_quote_refresh_no_replace BEFORE INSERT ON market_bondquoterefreshstate
        WHEN EXISTS(SELECT 1 FROM market_bondquoterefreshstate WHERE source_id=NEW.source_id)
        BEGIN SELECT RAISE(ABORT,'GUARDED_WU017_REFRESH'); END;''')


class Migration(migrations.Migration):
    dependencies = [('market','0019_bond_quotes')]
    operations = [migrations.RunPython(install)]
