from importlib import import_module
from django.db import migrations,models
import pam.core.models


def old():return import_module(__package__+'.0030_fund_product_summaries')
def remove(apps,editor):old().reverse_guards(apps,editor)


def guards(apps,editor):
    old().guards(apps,editor)
    # Attempts/checks/evidence are operational metadata. Only a genuinely new
    # accepted business snapshot changes the valuation input generation.
    for table in old().TABLES:
        if not table.endswith('snapshot'):editor.execute(f'DROP TRIGGER {table}_generation')
    editor.execute('''CREATE TRIGGER product_summary_slot_binding BEFORE INSERT ON market_fundproductsummaryattempt
        WHEN NEW.slot_at IS NOT NULL AND (date(NEW.slot_at,'+8 hours')!=NEW.local_date
          OR strftime('%H:%M:%S',NEW.slot_at,'+8 hours') NOT IN ('18:00:00','19:00:00','20:00:00','21:00:00','22:00:00')
          OR NEW.claimed_at<NEW.slot_at OR julianday(NEW.claimed_at)>=julianday(NEW.slot_at)+15.0/1440
          OR (SELECT count(*) FROM market_fundproductsummaryattempt a WHERE a.code=NEW.code AND a.local_date=NEW.local_date)>=5)
        BEGIN SELECT RAISE(ABORT,'INVALID_PRODUCT_SUMMARY_SLOT'); END;''')
    editor.execute('DROP TRIGGER product_summary_result_binding')
    editor.execute('''CREATE TRIGGER product_summary_result_binding BEFORE INSERT ON market_fundproductsummaryresult
        WHEN NEW.status NOT IN ('SUCCEEDED','FAILED') OR NEW.reason NOT GLOB 'EID_SUMMARY_*'
          OR NOT EXISTS(SELECT 1 FROM market_fundproductsummaryattempt a WHERE a.id=NEW.attempt_id AND a.claimed_at<=NEW.completed_at)
          OR (NEW.status='FAILED' AND NEW.snapshot_id IS NOT NULL)
          OR (NEW.status='SUCCEEDED' AND (NEW.reason NOT IN ('EID_SUMMARY_PUBLISHED','EID_SUMMARY_UNCHANGED') OR NOT EXISTS(
            SELECT 1 FROM market_fundproductsummarysnapshot s JOIN market_fundproductsummaryattempt a ON a.id=NEW.attempt_id
            WHERE s.id=NEW.snapshot_id AND s.code=a.code AND s.observed_at<=NEW.completed_at
              AND (NEW.reason='EID_SUMMARY_UNCHANGED' OR s.observed_at>=a.claimed_at))))
        BEGIN SELECT RAISE(ABORT,'INVALID_PRODUCT_SUMMARY_RESULT'); END;''')
    tables=('observation','sourceadmission','fundmetadatarevision','bondsourceadmission','bondinstrumentrevision',
        'bondreferencesnapshot','bondmetricsnapshot','funddisclosure','yieldbenchmarksnapshot','fundproductsummarysnapshot',
        'funduniversesnapshot','funduniversemember','funduniverseartifact','funduniversepublication','funduniversecurrent',
        'purchaseconstraintobservation','purchaseconstraintartifact','bondquotesnapshot','bondquoteside',
        'bondquotepublication','bondquotecurrent','activescope','marketsource')
    bump="UPDATE jobs_systemsetting SET version=version+1,value=json_set(value,'$.generation',json_extract(value,'$.generation')+1) WHERE key='collection-business-generation-v1';"
    for name in tables:
        for event in ('INSERT','UPDATE','DELETE'):
            editor.execute(f'CREATE TRIGGER collection_business_{name}_{event.lower()} AFTER {event} ON market_{name} BEGIN {bump} END;')
    editor.execute(f'''CREATE TRIGGER collection_business_body_update AFTER UPDATE ON market_rawbody
        WHEN NEW.availability IS NOT OLD.availability OR NEW.size IS NOT OLD.size BEGIN {bump} END;''')
    editor.execute(f'CREATE TRIGGER collection_business_body_delete AFTER DELETE ON market_rawbody BEGIN {bump} END;')
    with editor.connection.cursor()as cursor:
        sql=cursor.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='intraday_result_binding'").fetchone()[0]
    assert "NEW.reason IS NOT 'INTRADAY_PUBLISHED'"in sql and 'AND a.claimed_at<=s.captured_at'in sql
    sql=sql.replace("NEW.reason IS NOT 'INTRADAY_PUBLISHED'","NEW.reason NOT IN ('INTRADAY_PUBLISHED','INTRADAY_UNCHANGED')")
    sql=sql.replace('AND a.claimed_at<=s.captured_at',"AND (NEW.reason='INTRADAY_UNCHANGED' OR a.claimed_at<=s.captured_at)")
    editor.execute('DROP TRIGGER intraday_result_binding');editor.execute(sql)


class Migration(migrations.Migration):
    dependencies=[('market','0030_fund_product_summaries'),('jobs','0002_execution_guards')]
    operations=[migrations.RunPython(remove,migrations.RunPython.noop),
        migrations.AddField(model_name='fundproductsummaryattempt',name='slot_at',field=pam.core.models.UTCDateTimeField(null=True,blank=True)),
        migrations.RemoveConstraint(model_name='fundproductsummaryattempt',name='product_summary_spent_day'),
        migrations.AddConstraint(model_name='fundproductsummaryattempt',constraint=models.UniqueConstraint(fields=('code','local_date'),condition=models.Q(slot_at__isnull=True),name='product_summary_legacy_day')),
        migrations.AddConstraint(model_name='fundproductsummaryattempt',constraint=models.UniqueConstraint(fields=('code','slot_at'),name='product_summary_spent_slot')),
        migrations.RunPython(guards)]
