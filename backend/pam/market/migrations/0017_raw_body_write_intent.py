"""Forward V19 identity/transition guards; legacy schemas and rows are retained."""
import uuid
from django.db import migrations, models
import django.db.models.deletion
import pam.core.models
import pam.core.values


def install(apps,editor):
    table = 'market_rawbodywriteintent'
    editor.execute(f"""CREATE TRIGGER {table}_insert_guard BEFORE INSERT ON {table}
      WHEN pam_market_allowed('write_intent',NEW.id)!=1 OR NEW.state!='PREPARED'
        OR NEW.published_evidence_id IS NOT NULL OR NEW.reconciliation_reason!=''
        OR EXISTS(SELECT 1 FROM {table} WHERE id=NEW.id)
        OR length(NEW.response_sha256)!=64 OR NEW.response_sha256 GLOB '*[^0-9a-f]*'
        OR length(NEW.request_sha256)!=64 OR NEW.request_sha256 GLOB '*[^0-9a-f]*'
        OR NOT json_valid(NEW.request_context)
        OR EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.response_sha256 AND availability='PRUNING')
        OR NOT EXISTS(SELECT 1 FROM market_marketsource s WHERE s.id=NEW.source_id
           AND s.identifier='SOURCE05' AND s.version='1' AND s.validation_status='NOT_VALIDATED'
           AND json_extract(s.spec,'$.spec_kind')='RAW_EVIDENCE_V1'
           AND json_extract(s.spec,'$.profile_id')=NEW.profile_id
           AND json_extract(s.spec,'$.profile_version')=NEW.profile_version
           AND json_extract(s.spec,'$.validator_binding')=NEW.validator_binding
           AND json_extract(s.spec,'$.method')=NEW.http_method
           AND json_extract(s.spec,'$.host')=NEW.host AND json_extract(s.spec,'$.path')=NEW.path)
      BEGIN SELECT RAISE(ABORT,'INVALID_WRITE_INTENT'); END;""")
    immutable = ('id','source_id','profile_id','profile_version','validator_binding','http_method','host','path',
                 'request_sha256','request_context','response_sha256','expected_size','mime_type','captured_at','prepared_at')
    changed = ' OR '.join(f'NEW.{name} IS NOT OLD.{name}' for name in immutable)
    editor.execute(f"""CREATE TRIGGER {table}_update_guard BEFORE UPDATE ON {table}
      WHEN pam_market_allowed('write_intent',OLD.id)!=1 OR ({changed}) OR OLD.state!='PREPARED'
        OR NEW.state NOT IN ('PUBLISHED','CLOSED_NO_BODY','BLOCKED_INTEGRITY')
        OR NEW.reconciliation_reason=''
        OR (NEW.state='PUBLISHED' AND NOT EXISTS(
          SELECT 1 FROM market_rawmarketevidence e JOIN market_rawbody b ON e.body_id=b.content_hash
          JOIN market_retentionpin p ON p."group"=NEW.id
          WHERE e.id=NEW.published_evidence_id AND e.source_id=NEW.source_id
            AND e.content_hash=NEW.response_sha256 AND e.body_id=NEW.response_sha256
            AND e.size=NEW.expected_size AND e.mime_type=NEW.mime_type
            AND e.fetched_at=NEW.captured_at AND e.as_of_date IS NULL
            AND e.request_path=NEW.path AND e.parser_version=NEW.validator_binding
            AND b.availability='PRESENT' AND b.size=NEW.expected_size
            AND p.target_kind='body' AND p.target_identity=NEW.response_sha256
            AND p.pin_class='SOURCE_VALIDATION' AND p.owner_id='SOURCE05_SOURCE_VALIDATION'
            AND p.durable=1 AND p.expires_at IS NULL
            AND replace(json_extract(p.scope,'$.intent'),'-','')=NEW.id
            AND replace(json_extract(p.scope,'$.evidence'),'-','')=e.id))
        OR (NEW.state='CLOSED_NO_BODY' AND (
          EXISTS(SELECT 1 FROM market_rawbody WHERE content_hash=NEW.response_sha256)
          OR EXISTS(SELECT 1 FROM market_rawmarketevidence WHERE body_id=NEW.response_sha256)))
      BEGIN SELECT RAISE(ABORT,'ILLEGAL_WRITE_INTENT_TRANSITION'); END;""")
    editor.execute(f"""CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table}
      BEGIN SELECT RAISE(ABORT,'IMMUTABLE_WRITE_INTENT'); END;""")
    for operation in ('INSERT','UPDATE'):
        editor.execute(f"""CREATE TRIGGER {table}_{operation.lower()}_generation AFTER {operation} ON {table}
          BEGIN UPDATE market_marketstate SET protection_generation=protection_generation+1 WHERE id=1; END;""")
    editor.execute("""CREATE TRIGGER market_raw_only_no_observation BEFORE INSERT ON market_observation
      WHEN EXISTS(SELECT 1 FROM market_marketsource WHERE id=NEW.source_id AND json_extract(spec,'$.spec_kind')='RAW_EVIDENCE_V1')
      BEGIN SELECT RAISE(ABORT,'RAW_EVIDENCE_CANNOT_BACK_OBSERVATION'); END;""")
    editor.execute("""CREATE TRIGGER market_raw_only_evidence BEFORE INSERT ON market_rawmarketevidence
      WHEN EXISTS(SELECT 1 FROM market_marketsource WHERE id=NEW.source_id AND json_extract(spec,'$.spec_kind')='RAW_EVIDENCE_V1')
        AND (NEW.as_of_date IS NOT NULL OR NOT EXISTS(SELECT 1 FROM market_marketsource s
          WHERE s.id=NEW.source_id AND NEW.request_path=json_extract(s.spec,'$.path')
          AND NEW.parser_version=json_extract(s.spec,'$.validator_binding') AND NEW.size<=json_extract(s.spec,'$.max_bytes')))
      BEGIN SELECT RAISE(ABORT,'INVALID_RAW_ONLY_EVIDENCE'); END;""")


class Migration(migrations.Migration):
    dependencies = [('market','0016_source_refresh_policy_guards')]
    operations = [migrations.CreateModel(name='RawBodyWriteIntent',fields=[
        ('id',models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
        ('profile_id',models.CharField(max_length=100)),('profile_version',models.CharField(max_length=64)),
        ('validator_binding',models.CharField(max_length=100)),('http_method',models.CharField(max_length=8)),
        ('host',models.CharField(max_length=253)),('path',models.CharField(max_length=512)),
        ('request_sha256',models.CharField(max_length=64)),('request_context',models.JSONField()),
        ('response_sha256',models.CharField(db_index=True,max_length=64)),('expected_size',models.PositiveIntegerField()),
        ('mime_type',models.CharField(max_length=128)),('captured_at',pam.core.models.UTCDateTimeField()),
        ('prepared_at',pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now)),
        ('state',models.CharField(default='PREPARED',max_length=17)),
        ('reconciliation_reason',models.CharField(blank=True,default='',max_length=256)),
        ('published_evidence',models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='market.rawmarketevidence')),
        ('source',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='market.marketsource')),
    ],options={'constraints':[
        models.CheckConstraint(condition=models.Q(state__in=('PREPARED','PUBLISHED','CLOSED_NO_BODY','BLOCKED_INTEGRITY')),name='market_write_intent_state'),
        models.CheckConstraint(condition=(models.Q(state='PUBLISHED',published_evidence__isnull=False)|(~models.Q(state='PUBLISHED')&models.Q(published_evidence__isnull=True))),name='market_write_intent_link'),
        models.CheckConstraint(condition=models.Q(expected_size__lte=2097152),name='market_write_intent_size'),
    ]}),migrations.RunPython(install)]
