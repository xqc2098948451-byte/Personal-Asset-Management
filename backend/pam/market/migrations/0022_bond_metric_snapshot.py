from django.db import migrations,models
import django.db.models.deletion
import pam.core.models
import uuid
from pam.core.immutability import immutable_sql


def guards(apps,editor):
    table='market_bondmetricsnapshot'
    for sql in immutable_sql(table):editor.execute(sql)
    editor.execute(f'''CREATE TRIGGER {table}_generation AFTER INSERT ON {table}
        BEGIN UPDATE market_marketstate SET data_generation=data_generation+1 WHERE id=1; END;''')
    editor.execute(f'''CREATE TRIGGER {table}_binding BEFORE INSERT ON {table}
        WHEN NOT json_valid(NEW.payload)
          OR json_extract(NEW.payload,'$.quote_id') IS NOT substr(NEW.quote_id,1,8)||'-'||substr(NEW.quote_id,9,4)||'-'||substr(NEW.quote_id,13,4)||'-'||substr(NEW.quote_id,17,4)||'-'||substr(NEW.quote_id,21,12)
          OR length(NEW.payload_hash)!=64 OR NEW.payload_hash GLOB '*[^0-9a-f]*'
          OR length(NEW.input_key)!=64 OR NEW.input_key GLOB '*[^0-9a-f]*'
          OR NOT EXISTS(SELECT 1 FROM market_bondquoteside q WHERE q.id=NEW.quote_id
            AND q.instrument_code=json_extract(NEW.payload,'$.code') AND q.side=json_extract(NEW.payload,'$.side'))
        BEGIN SELECT RAISE(ABORT,'INVALID_BOND_METRIC_BINDING'); END;''')


class Migration(migrations.Migration):
    dependencies=[('market','0021_bond_reference_snapshot')]
    operations=[migrations.CreateModel(name='BondMetricSnapshot',fields=[
        ('id',models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False,serialize=False)),
        ('input_key',models.CharField(max_length=64,unique=True)),('payload',models.JSONField()),
        ('payload_hash',models.CharField(max_length=64)),('computed_at',pam.core.models.UTCDateTimeField()),
        ('quote',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='market.bondquoteside')),
        ('reference',models.ForeignKey(null=True,blank=True,on_delete=django.db.models.deletion.PROTECT,to='market.bondreferencesnapshot')),
    ]),migrations.RunPython(guards,migrations.RunPython.noop)]
