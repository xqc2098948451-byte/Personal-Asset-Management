"""Durable local backup, lease and isolated restore evidence."""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class BackupRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=8, default="RUNNING")
    copy_scope = models.CharField(max_length=16, default="LOCAL_ONLY")
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True)
    snapshot_at = models.DateTimeField(null=True)
    package_name = models.CharField(max_length=80, blank=True)
    manifest_sha256 = models.CharField(max_length=64, blank=True)
    encrypted_sha256 = models.CharField(max_length=64, blank=True)
    recipient_fingerprint = models.CharField(max_length=64, blank=True)
    error_category = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(status__in=("RUNNING", "READY", "FAILED", "RETIRING", "RETIRED")),
            name="backup_known_status"), models.CheckConstraint(condition=Q(copy_scope="LOCAL_ONLY"),
            name="backup_local_only")]


class BackupLease(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    record = models.ForeignKey(BackupRecord, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)
    acquired_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(id=1), name="backup_single_lease")]


class RestoreTestRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    backup = models.ForeignKey(BackupRecord, on_delete=models.PROTECT)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=8, default="RUNNING")
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True)
    error_category = models.CharField(max_length=40, blank=True)
    integrity = models.JSONField(default=dict)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(status__in=("RUNNING", "PASS", "FAILED")),
            name="restore_known_status")]
