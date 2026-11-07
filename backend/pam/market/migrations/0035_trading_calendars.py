import uuid

import django.db.models.deletion
from django.db import migrations, models
import pam.core.models
from pam.core.immutability import immutable_sql


TABLES = ('market_calendardocument', 'market_calendarrevision', 'market_calendarcheck')


def guards(apps, editor):
    for table in TABLES:
        for sql in immutable_sql(table):
            editor.execute(sql)


def reverse_guards(apps, editor):
    for table in reversed(TABLES):
        for suffix in ('no_update', 'no_delete', 'no_replace', 'safe_insert'):
            editor.execute('DROP TRIGGER ' + table + '_' + suffix)


class Migration(migrations.Migration):
    dependencies = [('market', '0034_dividend_data_revisions')]
    operations = [
        migrations.CreateModel(name='CalendarDocument', fields=[
            ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
            ('source_key', models.CharField(max_length=32)),
            ('request_url', models.CharField(max_length=4096)),
            ('captured_at', pam.core.models.UTCDateTimeField()),
            ('published_on', pam.core.models.BusinessDateField(null=True, blank=True)),
            ('headers', models.JSONField(default=dict, blank=True)),
            ('metadata', models.JSONField(default=list, blank=True)),
            ('metadata_hash', models.CharField(max_length=64)),
            ('body', models.ForeignKey(to='market.rawbody', on_delete=django.db.models.deletion.PROTECT)),
        ], options={'constraints': [models.UniqueConstraint(fields=('source_key', 'request_url', 'body', 'metadata_hash'), name='calendar_document_identity')]}),
        migrations.CreateModel(name='CalendarRevision', fields=[
            ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
            ('calendar_id', models.CharField(max_length=64)), ('year', models.PositiveSmallIntegerField()),
            ('payload', models.JSONField()), ('payload_hash', models.CharField(max_length=64)),
            ('observed_at', pam.core.models.UTCDateTimeField()),
            ('annual_document', models.ForeignKey(to='market.calendardocument', on_delete=django.db.models.deletion.PROTECT)),
        ], options={'indexes': [models.Index(fields=('calendar_id', 'year', 'observed_at'), name='calendar_revision_latest')],
            'constraints': [models.UniqueConstraint(fields=('calendar_id', 'year', 'observed_at'), name='calendar_revision_instant')]}),
        migrations.CreateModel(name='CalendarCheck', fields=[
            ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
            ('slot_at', pam.core.models.UTCDateTimeField()), ('source_key', models.CharField(max_length=32)),
            ('request_key', models.CharField(max_length=64, blank=True, default='')),
            ('request_url', models.CharField(max_length=4096)), ('status', models.CharField(max_length=16)),
            ('checked_at', pam.core.models.UTCDateTimeField()), ('reason', models.CharField(max_length=160, blank=True)),
            ('document', models.ForeignKey(to='market.calendardocument', null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
            ('revision', models.ForeignKey(to='market.calendarrevision', null=True, blank=True, on_delete=django.db.models.deletion.PROTECT)),
        ], options={'constraints': [
            models.UniqueConstraint(fields=('slot_at', 'source_key', 'request_url', 'request_key', 'status'), name='calendar_check_slot_status'),
            models.UniqueConstraint(fields=('slot_at', 'source_key', 'request_url', 'request_key'),
                condition=~models.Q(status='ATTEMPT'), name='calendar_check_terminal')],
            'indexes': [models.Index(fields=('source_key', 'checked_at'), name='calendar_check_latest')]}),
        migrations.RunPython(guards, reverse_guards),
    ]
