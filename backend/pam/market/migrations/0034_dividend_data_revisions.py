import uuid
import django.db.models.deletion
import pam.core.models
from django.db import migrations, models
from pam.core.immutability import immutable_sql


def guards(apps, editor):
    for sql in immutable_sql('market_dividenddatarevision'):
        editor.execute(sql)


def reverse_guards(apps, editor):
    for suffix in ('no_update', 'no_delete', 'no_replace', 'safe_insert'):
        editor.execute('DROP TRIGGER market_dividenddatarevision_' + suffix)


class Migration(migrations.Migration):
    dependencies = [('market', '0033_dividend_return_observations')]
    operations = [migrations.CreateModel(name='DividendDataRevision', fields=[
        ('id', models.UUIDField(default=uuid.uuid4, primary_key=True, editable=False, serialize=False)),
        ('kind', models.CharField(max_length=12)), ('key', models.CharField(max_length=60)),
        ('payload', models.JSONField()), ('payload_hash', models.CharField(max_length=64, unique=True)),
        ('observed_at', pam.core.models.UTCDateTimeField()),
        ('evidence', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='market.fundreturnevidence')),
    ], options={'indexes': [models.Index(fields=['kind', 'key', 'observed_at'], name='dividend_data_latest')]}),
        migrations.RunPython(guards, reverse_guards)]
