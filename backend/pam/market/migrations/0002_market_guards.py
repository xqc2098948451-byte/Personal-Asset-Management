"""Forward-only market guards; no business guard is altered."""
from django.db import migrations
from pam.core.immutability import immutable_sql


IMMUTABLE = {"market_marketsource": "id", "market_retentionpolicy": "id", "market_rawmarketevidence": "id",
    "market_observation": "id", "market_evidenceparse": "id", "market_bodyreference": "id",
    "market_protectionowner": "name", "market_retentionpin": "id", "market_pinrelease": "group",
    "market_activescope": "id", "market_sourcevalidationrecord": "id"}


def install(apps, editor):
    state = apps.get_model("market", "MarketState")
    state.objects.create(id=1)
    editor.execute("""CREATE TRIGGER market_generation_bounds BEFORE UPDATE ON market_marketstate
        WHEN typeof(NEW.data_generation)!='integer' OR typeof(NEW.protection_generation)!='integer'
          OR NEW.data_generation<0 OR NEW.protection_generation<0 OR NEW.id!=OLD.id
        BEGIN SELECT RAISE(ABORT, 'INVALID_MARKET_GENERATION'); END;""")
    for table, pk in IMMUTABLE.items():
        for sql in immutable_sql(table, pk):
            if table in {"market_observation", "market_bodyreference"} and "_no_delete\"" in sql:
                operation = "observation" if table == "market_observation" else "reference"
                sql = (f'CREATE TRIGGER "{table}_no_delete" BEFORE DELETE ON "{table}" '
                       f"WHEN pam_market_allowed('{operation}', OLD.id) != 1 "
                       "BEGIN SELECT RAISE(ABORT, 'RETENTION_ONLY_DELETE'); END;")
            editor.execute(sql)
    editor.execute("""CREATE TRIGGER market_rawbody_guard BEFORE UPDATE ON market_rawbody
        WHEN pam_market_allowed('body', OLD.content_hash) != 1
          OR NEW.content_hash != OLD.content_hash OR NEW.size != OLD.size
          OR NOT ((OLD.availability='PRESENT' AND NEW.availability='PRUNING' AND NEW.prune_intent IS NOT NULL)
            OR (OLD.availability='PRUNING' AND NEW.availability='PRUNED' AND NEW.prune_intent=OLD.prune_intent)
            OR (OLD.availability='PRUNED' AND NEW.availability='PRESENT' AND NEW.prune_intent IS NULL))
        BEGIN SELECT RAISE(ABORT, 'ILLEGAL_BODY_TRANSITION'); END;""")
    editor.execute("""CREATE TRIGGER market_rawbody_no_delete BEFORE DELETE ON market_rawbody
        BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_BODY_IDENTITY'); END;""")
    editor.execute("""CREATE TRIGGER market_rawbody_no_replace BEFORE INSERT ON market_rawbody
        WHEN NEW.availability != 'PRESENT' OR EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.content_hash)
          OR length(NEW.content_hash)!=64 OR NEW.content_hash GLOB '*[^0-9a-f]*'
        BEGIN SELECT RAISE(ABORT, 'INVALID_BODY_IDENTITY'); END;""")
    editor.execute("""CREATE TRIGGER market_evidence_present BEFORE INSERT ON market_rawmarketevidence
        WHEN NOT EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.body_id
                       AND availability='PRESENT' AND size=NEW.size AND content_hash=NEW.content_hash)
        BEGIN SELECT RAISE(ABORT, 'BODY_NOT_PRESENT'); END;""")
    editor.execute("""CREATE TRIGGER market_observation_provenance BEFORE INSERT ON market_observation
        WHEN NOT json_valid(NEW.payload) OR NOT EXISTS(
            SELECT 1 FROM market_rawmarketevidence e JOIN market_rawbody b ON b.content_hash=e.body_id
            WHERE e.id=NEW.evidence_id AND e.source_id=NEW.source_id AND e.as_of_date=NEW.as_of_date AND b.availability='PRESENT')
        BEGIN SELECT RAISE(ABORT, 'INVALID_OBSERVATION_PROVENANCE'); END;""")
    editor.execute("""CREATE TRIGGER market_parse_present BEFORE INSERT ON market_evidenceparse
        WHEN NOT EXISTS(SELECT 1 FROM market_rawmarketevidence e
            JOIN market_rawbody b ON b.content_hash=e.body_id JOIN market_observation o ON o.id=NEW.observation_identity
            WHERE e.id=NEW.evidence_id AND b.availability='PRESENT' AND e.source_id=o.source_id AND e.as_of_date=o.as_of_date)
        BEGIN SELECT RAISE(ABORT, 'INVALID_PARSED_EVIDENCE'); END;""")
    editor.execute("""CREATE TRIGGER market_reference_present BEFORE INSERT ON market_bodyreference
        WHEN NOT EXISTS(SELECT 1 FROM market_rawbody b JOIN market_rawmarketevidence e ON e.body_id=b.content_hash
            JOIN market_observation o ON o.id=NEW.observation_id
            WHERE b.content_hash=NEW.body_id AND b.availability='PRESENT' AND e.id=NEW.evidence_id
              AND e.source_id=o.source_id AND e.as_of_date=o.as_of_date)
        BEGIN SELECT RAISE(ABORT, 'INVALID_BODY_REFERENCE'); END;""")
    editor.execute("""CREATE TRIGGER market_pin_present BEFORE INSERT ON market_retentionpin
        WHEN (NEW.target_kind='body' AND NOT EXISTS(SELECT 1 FROM market_rawbody
                WHERE content_hash=NEW.target_identity AND availability='PRESENT'))
          OR (NEW.target_kind='observation' AND NOT EXISTS(SELECT 1 FROM market_observation
                WHERE id=replace(NEW.target_identity,'-','')))
        BEGIN SELECT RAISE(ABORT, 'INVALID_PIN_TARGET'); END;""")
    editor.execute("""CREATE TRIGGER market_release_owner BEFORE INSERT ON market_pinrelease
        WHEN pam_market_allowed('release', NEW."group") != 1
          OR NOT EXISTS(SELECT 1 FROM market_retentionpin WHERE "group"=NEW."group" AND owner_id=NEW.owner_id)
          OR EXISTS(SELECT 1 FROM market_retentionpin WHERE "group"=NEW."group" AND owner_id!=NEW.owner_id)
        BEGIN SELECT RAISE(ABORT, 'INVALID_PIN_RELEASE_OWNER'); END;""")
    data_tables = ("market_rawbody", "market_rawmarketevidence", "market_observation", "market_evidenceparse", "market_bodyreference")
    protection_tables = ("market_retentionpin", "market_pinrelease", "market_activescope", "market_protectionowner")
    for generation, tables in (("data_generation", data_tables), ("protection_generation", protection_tables)):
        for table in tables:
            for operation in ("INSERT", "UPDATE", "DELETE"):
                editor.execute(f'CREATE TRIGGER "{table}_{operation.lower()}_generation" AFTER {operation} ON "{table}" '
                    f'BEGIN UPDATE market_marketstate SET {generation}={generation}+1 WHERE id=1; END;')


class Migration(migrations.Migration):
    dependencies = [("market", "0001_initial")]
    operations = [migrations.RunPython(install)]
