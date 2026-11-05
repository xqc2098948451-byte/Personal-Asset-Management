"""Append-only public closes and durable per-feed prepaid opportunities."""
from uuid import uuid4
from django.db import models
from django.core.exceptions import ValidationError
from pam.core.models import ImmutableModel, BusinessDateField, UTCDateTimeField


class DailyReferenceAttempt(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    feed_key = models.CharField(max_length=24)
    local_date = BusinessDateField()
    sequence = models.PositiveSmallIntegerField()
    host = models.CharField(max_length=64)
    request_url = models.CharField(max_length=256)
    requested_date = BusinessDateField()
    claimed_at = UTCDateTimeField()
    initial = models.BooleanField(default=False)

    class Meta:
        app_label = "market"
        constraints = [models.UniqueConstraint(fields=("feed_key", "local_date", "sequence"), name="daily_reference_spent_slot")]

    def clean(self):
        from .daily_reference_store import validate_attempt
        try:
            validate_attempt(self)
        except (ValueError, KeyError, TypeError, StopIteration) as exc:
            raise ValidationError("Invalid prepaid daily reference opportunity.") from exc


class DailyReferenceSnapshot(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    feed_key = models.CharField(max_length=24)
    business_date = BusinessDateField()
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64, unique=True)
    captured_at = UTCDateTimeField()

    class Meta:
        app_label = "market"
        constraints = [models.UniqueConstraint(fields=("feed_key", "business_date"), name="daily_reference_close_identity")]

    def clean(self):
        from .daily_reference_store import validate_snapshot
        try:
            validate_snapshot(self)
        except (ValueError, KeyError, TypeError, StopIteration, UnicodeError) as exc:
            raise ValidationError("Invalid source-bound daily close.") from exc


class DailyReferenceResult(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    attempt = models.OneToOneField(DailyReferenceAttempt, on_delete=models.PROTECT)
    status = models.CharField(max_length=12)
    reason = models.CharField(max_length=64)
    snapshot = models.ForeignKey(DailyReferenceSnapshot, null=True, blank=True, on_delete=models.PROTECT)
    completed_at = UTCDateTimeField()
    retry_at = UTCDateTimeField(null=True, blank=True)

    class Meta:
        app_label = "market"

    def clean(self):
        from .daily_reference_store import validate_result
        try:
            validate_result(self)
        except (ValueError, KeyError, TypeError, StopIteration) as exc:
            raise ValidationError("Invalid daily reference result.") from exc
