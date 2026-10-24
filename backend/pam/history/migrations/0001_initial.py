import django.db.models.deletion
import pam.core.models
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('calculation', '0003_finding_calculation_current_rule_scope'),
        ('strategy', '0003_immutable_guards'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='MonthlySnapshot',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('period', models.CharField(max_length=7)),
                ('snapshot_kind', models.CharField(default='INITIAL', max_length=16)),
                ('period_end', pam.core.models.BusinessDateField()),
                ('captured_at', pam.core.models.UTCDateTimeField()),
                ('strategy_hash', models.CharField(blank=True, max_length=64)),
                ('coverage_status', models.CharField(max_length=16)),
                ('payload', models.TextField()),
                ('payload_hash', models.CharField(max_length=64)),
                ('input_manifest', models.TextField()),
                ('input_root', models.CharField(max_length=64)),
                ('manifest_hash', models.CharField(max_length=64)),
                ('selection_hash', models.CharField(max_length=64)),
                ('schema_version', models.CharField(default='wu022-snapshot-v1', max_length=32)),
                ('canonicalization_version', models.CharField(default='sorted-ascii-json-v1', max_length=32)),
                ('hash_algorithm_version', models.CharField(default='sha256-v1', max_length=16)),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ('risk_assessment', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='calculation.riskassessment')),
                ('strategy_version', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='strategy.strategyversion')),
                ('valuation_run', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='calculation.valuationrun')),
            ],
        ),
        migrations.CreateModel(
            name='MonthlySnapshotItem',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('item_key', models.CharField(max_length=256)),
                ('item_type', models.CharField(max_length=32)),
                ('status', models.CharField(max_length=32)),
                ('frozen_value', models.JSONField(blank=True, null=True)),
                ('unit', models.CharField(blank=True, max_length=64)),
                ('reason', models.CharField(blank=True, max_length=128, null=True)),
                ('business_dates', models.JSONField(blank=True, default=list)),
                ('provenance', models.JSONField(blank=True, default=list)),
                ('metadata', models.JSONField(blank=True, default=dict)),
                ('leaf_digest', models.CharField(max_length=64)),
                ('snapshot', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='items', to='history.monthlysnapshot')),
            ],
            options={
                'ordering': ('item_key',),
            },
        ),
        migrations.AddConstraint(
            model_name='monthlysnapshot',
            constraint=models.UniqueConstraint(fields=('owner', 'period', 'snapshot_kind'), name='history_unique_initial_period'),
        ),
        migrations.AddConstraint(
            model_name='monthlysnapshot',
            constraint=models.CheckConstraint(condition=models.Q(('snapshot_kind', 'INITIAL')), name='history_initial_kind'),
        ),
        migrations.AddConstraint(
            model_name='monthlysnapshot',
            constraint=models.CheckConstraint(condition=models.Q(('coverage_status__in', ('COMPLETE', 'INCOMPLETE'))), name='history_coverage'),
        ),
        migrations.AddConstraint(
            model_name='monthlysnapshot',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('risk_assessment__isnull', True), ('valuation_run__isnull', True)), models.Q(('risk_assessment__isnull', False), ('strategy_version__isnull', False), ('valuation_run__isnull', False)), _connector='OR'), name='history_run_assessment_pair'),
        ),
        migrations.AddConstraint(
            model_name='monthlysnapshotitem',
            constraint=models.UniqueConstraint(fields=('snapshot', 'item_key'), name='history_item_key'),
        ),
    ]
