import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='MaintenanceRecord',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('event', models.CharField(max_length=32)),
                ('release_ref', models.CharField(max_length=80)),
                ('occurred_at', models.DateTimeField()),
                ('recorded_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='SchedulerLease',
            fields=[
                ('id', models.PositiveSmallIntegerField(default=1, primary_key=True, serialize=False)),
                ('owner', models.CharField(max_length=80)),
                ('generation', models.PositiveBigIntegerField(default=0)),
                ('expires_at', models.DateTimeField()),
                ('heartbeat_at', models.DateTimeField(null=True)),
            ],
        ),
        migrations.CreateModel(
            name='SystemSetting',
            fields=[
                ('key', models.CharField(max_length=80, primary_key=True, serialize=False)),
                ('version', models.PositiveBigIntegerField(default=1)),
                ('value', models.JSONField()),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name='JobDefinition',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('job_key', models.CharField(max_length=80, unique=True)),
                ('handler_key', models.CharField(max_length=80)),
                ('enabled', models.BooleanField(default=True)),
                ('config_version', models.PositiveBigIntegerField(default=1)),
                ('config', models.JSONField(default=dict)),
                ('version_bindings', models.JSONField(default=dict)),
                ('start_at', models.DateTimeField()),
                ('interval_seconds', models.PositiveIntegerField()),
                ('next_slot', models.DateTimeField(null=True)),
                ('missed_policy', models.CharField(choices=[('LATEST', 'LATEST'), ('SKIP', 'SKIP')], default='LATEST', max_length=8)),
                ('misfire_grace_seconds', models.PositiveIntegerField(default=120)),
                ('max_attempts', models.PositiveSmallIntegerField(default=3)),
                ('last_success_at', models.DateTimeField(null=True)),
                ('last_success_data_date', models.DateField(null=True)),
            ],
            options={
                'constraints': [models.CheckConstraint(condition=models.Q(('interval_seconds__gte', 1), ('interval_seconds__lte', 31622400)), name='job_bounded_interval'), models.CheckConstraint(condition=models.Q(('misfire_grace_seconds__gte', 1), ('misfire_grace_seconds__lte', 86400)), name='job_bounded_misfire'), models.CheckConstraint(condition=models.Q(('max_attempts__gte', 1), ('max_attempts__lte', 3)), name='job_bounded_attempts'), models.CheckConstraint(condition=models.Q(('config_version__gte', 1)), name='job_positive_config_version'), models.CheckConstraint(condition=models.Q(('missed_policy__in', ['LATEST', 'SKIP'])), name='job_known_missed_policy')],
            },
        ),
        migrations.CreateModel(
            name='JobRun',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('scheduled_slot', models.DateTimeField()),
                ('status', models.CharField(choices=[('QUEUED', 'QUEUED'), ('RUNNING', 'RUNNING'), ('SUCCEEDED', 'SUCCEEDED'), ('FAILED', 'FAILED'), ('SKIPPED', 'SKIPPED')], default='QUEUED', max_length=9)),
                ('attempt', models.PositiveSmallIntegerField(default=0)),
                ('config_version', models.PositiveBigIntegerField()),
                ('version_bindings', models.JSONField(default=dict)),
                ('owner', models.CharField(blank=True, max_length=80)),
                ('fencing_generation', models.PositiveBigIntegerField(default=0)),
                ('started_at', models.DateTimeField(null=True)),
                ('finished_at', models.DateTimeField(null=True)),
                ('error_category', models.CharField(blank=True, max_length=32)),
                ('checkpoint', models.JSONField(default=dict)),
                ('result', models.JSONField(default=dict)),
                ('coalesced_slots', models.PositiveBigIntegerField(default=0)),
                ('latest_source_as_of', models.DateTimeField(null=True)),
                ('last_success_data_date', models.DateField(null=True)),
                ('definition', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='jobs.jobdefinition')),
            ],
        ),
        migrations.CreateModel(
            name='JobBatch',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('batch_key', models.CharField(max_length=80)),
                ('checkpoint', models.JSONField()),
                ('result', models.JSONField()),
                ('committed_at', models.DateTimeField()),
                ('run', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='batches', to='jobs.jobrun')),
            ],
        ),
        migrations.CreateModel(
            name='JobAttempt',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('number', models.PositiveSmallIntegerField()),
                ('owner', models.CharField(max_length=80)),
                ('fencing_generation', models.PositiveBigIntegerField()),
                ('status', models.CharField(choices=[('QUEUED', 'QUEUED'), ('RUNNING', 'RUNNING'), ('SUCCEEDED', 'SUCCEEDED'), ('FAILED', 'FAILED'), ('SKIPPED', 'SKIPPED')], default='RUNNING', max_length=9)),
                ('started_at', models.DateTimeField()),
                ('finished_at', models.DateTimeField(null=True)),
                ('error_category', models.CharField(blank=True, max_length=32)),
                ('run', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='attempts', to='jobs.jobrun')),
            ],
            options={
                'ordering': ['started_at', 'number'],
            },
        ),
        migrations.CreateModel(
            name='SchedulerHeartbeat',
            fields=[
                ('lease', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, serialize=False, to='jobs.schedulerlease')),
                ('owner', models.CharField(max_length=80)),
                ('generation', models.PositiveBigIntegerField()),
                ('observed_at', models.DateTimeField()),
                ('status', models.CharField(default='HEALTHY', max_length=24)),
            ],
        ),
        migrations.AddConstraint(
            model_name='schedulerlease',
            constraint=models.CheckConstraint(condition=models.Q(('id', 1)), name='scheduler_singleton'),
        ),
        migrations.AddConstraint(
            model_name='systemsetting',
            constraint=models.CheckConstraint(condition=models.Q(('version__gte', 1)), name='setting_positive_version'),
        ),
        migrations.AddIndex(
            model_name='jobrun',
            index=models.Index(fields=['status', 'definition'], name='job_status_definition'),
        ),
        migrations.AddConstraint(
            model_name='jobrun',
            constraint=models.UniqueConstraint(fields=('definition', 'scheduled_slot'), name='job_unique_logical_slot'),
        ),
        migrations.AddConstraint(
            model_name='jobrun',
            constraint=models.CheckConstraint(condition=models.Q(('status__in', ['QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'SKIPPED'])), name='run_known_status'),
        ),
        migrations.AddConstraint(
            model_name='jobrun',
            constraint=models.CheckConstraint(condition=models.Q(('attempt__lte', 3)), name='run_bounded_attempt'),
        ),
        migrations.AddConstraint(
            model_name='jobbatch',
            constraint=models.UniqueConstraint(fields=('run', 'batch_key'), name='job_unique_batch'),
        ),
        migrations.AddConstraint(
            model_name='jobattempt',
            constraint=models.UniqueConstraint(fields=('run', 'number'), name='job_unique_attempt'),
        ),
    ]
