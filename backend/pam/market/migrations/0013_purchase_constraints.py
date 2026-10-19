import django.db.models.deletion
import pam.core.models
import pam.core.values
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('market', '0012_fund_universe_guards'),
    ]

    operations = [
        migrations.CreateModel(
            name='PurchaseConstraintValidationWindow',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('snapshot_version', models.CharField(max_length=100, unique=True)),
                ('manifest_hash', models.CharField(max_length=64)),
                ('opened_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now)),
            ],
            options={
                'abstract': False,
            },
        ),
        migrations.CreateModel(
            name='PurchaseConstraintValidationClosure',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('reason', models.CharField(max_length=512)),
                ('authorization_reference', models.CharField(max_length=512)),
                ('closed_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now)),
                ('window', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to='market.purchaseconstraintvalidationwindow')),
            ],
            options={
                'abstract': False,
            },
        ),
        migrations.CreateModel(
            name='PurchaseConstraintArtifact',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('snapshot_version', models.CharField(max_length=100)),
                ('manifest_hash', models.CharField(max_length=64)),
                ('path', models.CharField(max_length=512)),
                ('provenance_kind', models.CharField(max_length=32)),
                ('retention_date', pam.core.models.BusinessDateField()),
                ('provenance_json', models.TextField()),
                ('body', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='market.rawbody')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('snapshot_version', 'path'), name='market_purchase_artifact_path')],
            },
        ),
        migrations.CreateModel(
            name='PurchaseConstraintObservation',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('snapshot_version', models.CharField(max_length=100)),
                ('manifest_hash', models.CharField(max_length=64)),
                ('source_id', models.CharField(max_length=64)),
                ('semantic_key', models.TextField(max_length=1024)),
                ('share_code', models.CharField(max_length=6)),
                ('share_class', models.CharField(max_length=32)),
                ('currency', models.CharField(max_length=3)),
                ('channel', models.CharField(max_length=64)),
                ('constraint_scope', models.CharField(max_length=128)),
                ('status', models.CharField(max_length=16)),
                ('limit_text', models.CharField(blank=True, max_length=64, null=True)),
                ('limit_unit', models.CharField(blank=True, max_length=32, null=True)),
                ('effective_date', pam.core.models.BusinessDateField(blank=True, null=True)),
                ('source_date', pam.core.models.BusinessDateField(blank=True, null=True)),
                ('source_url', models.CharField(max_length=512)),
                ('fetched_at', pam.core.models.UTCDateTimeField()),
                ('checked_at', pam.core.models.UTCDateTimeField()),
                ('evidence_hash', models.CharField(max_length=64)),
                ('parser_version', models.CharField(max_length=64)),
                ('revision', models.CharField(max_length=64)),
                ('validation_status', models.CharField(default='ACCEPTED', max_length=16)),
                ('retention_class', models.CharField(default='B', max_length=1)),
                ('payload', models.JSONField()),
                ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now)),
                ('body', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='market.rawbody')),
                ('upstream_snapshot', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='market.funduniversesnapshot')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('snapshot_version', 'source_id', 'semantic_key', 'revision'), name='market_purchase_exact_revision'), models.CheckConstraint(condition=models.Q(('retention_class', 'B'), ('validation_status', 'ACCEPTED')), name='market_purchase_accepted_b'), models.CheckConstraint(condition=models.Q(('status__in', ('OPEN', 'LIMITED', 'SUSPENDED', 'UNKNOWN'))), name='market_purchase_status')],
            },
        ),
    ]
