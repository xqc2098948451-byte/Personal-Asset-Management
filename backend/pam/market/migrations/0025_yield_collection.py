"""Durable daily opportunity, prepaid wires and final receipt; no scheduler seed."""
from django.db import migrations, models
import django.db.models.deletion
import pam.core.models
import uuid

from pam.core.immutability import immutable_sql


TABLES = ("market_yieldcollectionattempt", "market_yieldwirereceipt", "market_yieldcollectionresult")


def guards(apps, editor):
    for table in TABLES:
        for sql in immutable_sql(table):
            editor.execute(sql)
    editor.execute('''CREATE TRIGGER yield_attempt_binding BEFORE INSERT ON market_yieldcollectionattempt
        WHEN NEW.source_key IS NOT 'UDR015_CLOSING_YIELD' OR NEW.request_budget IS NOT 6
          OR NEW.local_date IS NOT date(NEW.claimed_at,'+8 hours')
          OR time(NEW.claimed_at,'+8 hours')<'17:15:00' OR time(NEW.claimed_at,'+8 hours')>'19:00:00'
        BEGIN SELECT RAISE(ABORT,'INVALID_YIELD_DAILY_ATTEMPT'); END;''')
    editor.execute('''CREATE TRIGGER yield_wire_binding BEFORE INSERT ON market_yieldwirereceipt
        WHEN NEW.sequence NOT BETWEEN 1 AND 6
          OR NEW.sequence IS NOT (SELECT count(*)+1 FROM market_yieldwirereceipt WHERE attempt_id=NEW.attempt_id)
          OR EXISTS(SELECT 1 FROM market_yieldcollectionresult WHERE attempt_id=NEW.attempt_id)
          OR NOT EXISTS(SELECT 1 FROM market_yieldcollectionattempt a WHERE a.id=NEW.attempt_id
            AND NEW.claimed_at>=a.claimed_at AND date(NEW.claimed_at,'+8 hours')=a.local_date)
          OR time(NEW.claimed_at,'+8 hours')<'17:15:00' OR time(NEW.claimed_at,'+8 hours')>'19:00:00'
          OR EXISTS(SELECT 1 FROM market_yieldwirereceipt r WHERE r.attempt_id=NEW.attempt_id
            AND julianday(NEW.claimed_at)<julianday(r.claimed_at)+(5.0/86400.0)-0.000000001)
          OR (NEW.sequence=1 AND NEW.request_url IS NOT 'https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvCurvData')
          OR (NEW.sequence>1 AND (NEW.request_url NOT LIKE 'https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvXml?lang=CN&bondType=CYCC%&interestRateDate=____-__-__&maturityYield=1&currentYield=&futureYield='
            OR instr(NEW.request_url,'bondType='||(CASE NEW.sequence WHEN 2 THEN 'CYCC000' WHEN 3 THEN 'CYCC021'
                WHEN 4 THEN 'CYCC023' WHEN 5 THEN 'CYCC024' WHEN 6 THEN 'CYCC84A' END)||'&')=0))
        BEGIN SELECT RAISE(ABORT,'INVALID_YIELD_PREPAID_WIRE'); END;''')
    editor.execute('''CREATE TRIGGER yield_result_binding BEFORE INSERT ON market_yieldcollectionresult
        WHEN NEW.status NOT IN ('SUCCEEDED','SKIPPED','FAILED')
          OR NEW.reason NOT IN ('YIELD_COMPLETE','YIELD_COLLECTION_FAILED','YIELD_TRANSPORT_REJECTED',
            'YIELD_SCOPE_OR_WINDOW_REVOKED','YIELD_METADATA_INVALID','YIELD_CAPTURE_DAY_ALREADY_SUCCEEDED','YIELD_BUSINESS_DATE_ALREADY_PRESENT')
          OR NEW.request_count NOT BETWEEN 0 AND 6
          OR NEW.request_count IS NOT (SELECT count(*) FROM market_yieldwirereceipt WHERE attempt_id=NEW.attempt_id)
          OR NOT EXISTS(SELECT 1 FROM market_yieldcollectionattempt a WHERE a.id=NEW.attempt_id AND NEW.completed_at>=a.claimed_at)
          OR (NEW.status='SUCCEEDED' AND (NEW.request_count IS NOT 6 OR NEW.reason IS NOT 'YIELD_COMPLETE'
            OR NOT EXISTS(SELECT 1 FROM market_yieldbenchmarksnapshot s JOIN market_yieldcollectionattempt a ON a.id=NEW.attempt_id
              WHERE s.id=NEW.snapshot_id AND s.captured_at>=a.claimed_at AND s.captured_at<=NEW.completed_at)))
          OR (NEW.status!='SUCCEEDED' AND NEW.snapshot_id IS NOT NULL)
        BEGIN SELECT RAISE(ABORT,'INVALID_YIELD_COLLECTION_RESULT'); END;''')


def reverse(apps, editor):
    for table in TABLES:
        for suffix in ("no_update", "no_delete", "no_replace", "safe_insert"):
            editor.execute(f'DROP TRIGGER IF EXISTS "{table}_{suffix}"')
    for trigger in ("yield_attempt_binding", "yield_wire_binding", "yield_result_binding"):
        editor.execute(f'DROP TRIGGER IF EXISTS "{trigger}"')


class Migration(migrations.Migration):
    dependencies = [("market", "0024_yield_benchmark")]
    operations = [
        migrations.CreateModel(name="YieldCollectionAttempt", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("local_date", pam.core.models.BusinessDateField(unique=True)),
            ("claimed_at", pam.core.models.UTCDateTimeField()),
            ("source_key", models.CharField(default="UDR015_CLOSING_YIELD", max_length=32)),
            ("request_budget", models.PositiveSmallIntegerField(default=6)),
        ]),
        migrations.CreateModel(name="YieldWireReceipt", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("sequence", models.PositiveSmallIntegerField()),
            ("request_url", models.CharField(max_length=1024)),
            ("claimed_at", pam.core.models.UTCDateTimeField()),
            ("attempt", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="market.yieldcollectionattempt")),
        ], options={"constraints": [models.UniqueConstraint(fields=("attempt", "sequence"), name="yield_wire_attempt_sequence")]}),
        migrations.CreateModel(name="YieldCollectionResult", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("status", models.CharField(max_length=12)),
            ("reason", models.CharField(max_length=64)),
            ("request_count", models.PositiveSmallIntegerField()),
            ("completed_at", pam.core.models.UTCDateTimeField()),
            ("attempt", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to="market.yieldcollectionattempt")),
            ("snapshot", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="market.yieldbenchmarksnapshot")),
        ]),
        migrations.RunPython(guards, reverse),
    ]
