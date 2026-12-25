"""Persistent execution evidence. MemoryJobStore never owns execution state."""

import uuid
from django.db import models
from django.db.models import Q


STATUSES = [(status, status) for status in ("QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "SKIPPED")]


class JobDefinition(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job_key = models.CharField(max_length=80, unique=True)
    handler_key = models.CharField(max_length=80)
    enabled = models.BooleanField(default=True)
    config_version = models.PositiveBigIntegerField(default=1)
    config = models.JSONField(default=dict)
    version_bindings = models.JSONField(default=dict)
    start_at = models.DateTimeField()
    interval_seconds = models.PositiveIntegerField()
    next_slot = models.DateTimeField(null=True)
    missed_policy = models.CharField(max_length=8, default="LATEST", choices=[("LATEST", "LATEST"), ("SKIP", "SKIP")])
    misfire_grace_seconds = models.PositiveIntegerField(default=120)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    last_success_at = models.DateTimeField(null=True)
    last_success_data_date = models.DateField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(interval_seconds__gte=1, interval_seconds__lte=31622400), name="job_bounded_interval"),
            models.CheckConstraint(condition=Q(misfire_grace_seconds__gte=1, misfire_grace_seconds__lte=86400), name="job_bounded_misfire"),
            models.CheckConstraint(condition=Q(max_attempts__gte=1, max_attempts__lte=3), name="job_bounded_attempts"),
            models.CheckConstraint(condition=Q(config_version__gte=1), name="job_positive_config_version"),
            models.CheckConstraint(condition=Q(missed_policy__in=["LATEST", "SKIP"]), name="job_known_missed_policy"),
        ]


class SchedulerLease(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    owner = models.CharField(max_length=80)
    generation = models.PositiveBigIntegerField(default=0)
    expires_at = models.DateTimeField()
    heartbeat_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(id=1), name="scheduler_singleton")]


class SchedulerHeartbeat(models.Model):
    lease = models.OneToOneField(SchedulerLease, primary_key=True, on_delete=models.PROTECT)
    owner = models.CharField(max_length=80)
    generation = models.PositiveBigIntegerField()
    observed_at = models.DateTimeField()
    status = models.CharField(max_length=24, default="HEALTHY")


class JobRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    definition = models.ForeignKey(JobDefinition, on_delete=models.PROTECT)
    scheduled_slot = models.DateTimeField()
    status = models.CharField(max_length=9, choices=STATUSES, default="QUEUED")
    attempt = models.PositiveSmallIntegerField(default=0)
    config_version = models.PositiveBigIntegerField()
    version_bindings = models.JSONField(default=dict)
    owner = models.CharField(max_length=80, blank=True)
    fencing_generation = models.PositiveBigIntegerField(default=0)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    error_category = models.CharField(max_length=32, blank=True)
    checkpoint = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    coalesced_slots = models.PositiveBigIntegerField(default=0)
    latest_source_as_of = models.DateTimeField(null=True)
    last_success_data_date = models.DateField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["definition", "scheduled_slot"], name="job_unique_logical_slot"),
            models.CheckConstraint(condition=Q(status__in=[s[0] for s in STATUSES]), name="run_known_status"),
            models.CheckConstraint(condition=Q(attempt__lte=3), name="run_bounded_attempt"),
        ]
        indexes = [
            models.Index(fields=["status", "definition"], name="job_status_definition"),
            models.Index(fields=["definition", "-started_at", "-scheduled_slot", "-id"],
                         name="job_def_latest_run"),
        ]


class JobAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(JobRun, on_delete=models.PROTECT, related_name="attempts")
    number = models.PositiveSmallIntegerField()
    owner = models.CharField(max_length=80)
    fencing_generation = models.PositiveBigIntegerField()
    status = models.CharField(max_length=9, choices=STATUSES, default="RUNNING")
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True)
    error_category = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ["started_at", "number"]
        constraints = [models.UniqueConstraint(fields=["run", "number"], name="job_unique_attempt")]


class JobBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(JobRun, on_delete=models.PROTECT, related_name="batches")
    batch_key = models.CharField(max_length=80)
    checkpoint = models.JSONField()
    result = models.JSONField()
    committed_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "batch_key"], name="job_unique_batch")]


class SystemSetting(models.Model):
    """Non-secret operational values only; no product/strategy defaults."""
    key = models.CharField(max_length=80, primary_key=True)
    version = models.PositiveBigIntegerField(default=1)
    value = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(version__gte=1), name="setting_positive_version")]


class MaintenanceRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.CharField(max_length=32)
    release_ref = models.CharField(max_length=80)
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(auto_now_add=True)
