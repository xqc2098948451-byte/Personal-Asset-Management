from django.db import migrations, models
import pam.core.models
import uuid
from pam.core.immutability import immutable_sql


TABLE = "market_yieldbenchmarksnapshot"


def guards(apps, editor):
    for sql in immutable_sql(TABLE):
        editor.execute(sql)
    editor.execute(f'''CREATE TRIGGER {TABLE}_generation AFTER INSERT ON {TABLE}
        BEGIN UPDATE market_marketstate SET data_generation=data_generation+1 WHERE id=1; END;''')
    editor.execute(f'''CREATE TRIGGER {TABLE}_binding BEFORE INSERT ON {TABLE}
        WHEN NOT json_valid(NEW.payload)
          OR json_extract(NEW.payload,'$.version') IS NOT 'UDR015_PUBLIC_BUNDLE_V1'
          OR json_extract(NEW.payload,'$.business_date') IS NOT NEW.business_date
          OR json_extract(NEW.payload,'$.metadata.business_date') IS NOT NEW.business_date
          OR json_extract(NEW.payload,'$.benchmark.business_date') IS NOT NEW.business_date
          OR json_extract(NEW.payload,'$.benchmark.yield_kind') IS NOT 'CLOSING_YIELD_TO_MATURITY'
          OR json_extract(NEW.payload,'$.benchmark.provenance.point_count') IS NOT 40
          OR json_array_length(NEW.payload,'$.captures') IS NOT 5
          OR length(NEW.payload_hash)!=64 OR NEW.payload_hash GLOB '*[^0-9a-f]*'
          OR NEW.business_date>date(NEW.captured_at,'+8 hours')
        BEGIN SELECT RAISE(ABORT,'INVALID_YIELD_BUNDLE_BINDING'); END;''')


def reverse_guards(apps, editor):
    for suffix in ("no_update", "no_delete", "no_replace", "safe_insert", "generation", "binding"):
        editor.execute(f'DROP TRIGGER IF EXISTS "{TABLE}_{suffix}"')


class Migration(migrations.Migration):
    dependencies = [("market", "0023_fund_live_disclosure")]
    operations = [migrations.CreateModel(name="YieldBenchmarkSnapshot", fields=[
        ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
        ("business_date", pam.core.models.BusinessDateField()),
        ("payload", models.JSONField()),
        ("payload_hash", models.CharField(max_length=64, unique=True)),
        ("captured_at", pam.core.models.UTCDateTimeField()),
    ], options={"indexes": [models.Index(fields=["business_date", "captured_at"], name="market_yield_date_capture")]}),
    migrations.RunPython(guards, reverse_guards)]
