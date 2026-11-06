"""Append-only display snapshots; do not mutate valuation generations."""
from uuid import uuid4
from django.db import models
from django.core.exceptions import ValidationError
from pam.core.models import ImmutableModel, UTCDateTimeField


class IntradayReferenceAttempt(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    feed_key = models.CharField(max_length=24)
    slot_at = UTCDateTimeField()
    claimed_at = UTCDateTimeField()
    token = models.UUIDField()
    host = models.CharField(max_length=64)
    request_url = models.CharField(max_length=256)

    class Meta:
        app_label = 'market'
        constraints = [models.UniqueConstraint(fields=('feed_key','slot_at'), name='intraday_reference_spent_slot')]

    def clean(self):
        from .intraday_reference_store import validate_attempt
        try:
            validate_attempt(self)
        except (ValueError, TypeError, KeyError, StopIteration) as exc:
            raise ValidationError('Invalid intraday opportunity.') from exc


class IntradayReferenceSnapshot(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    feed_key = models.CharField(max_length=24)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64, unique=True)
    captured_at = UTCDateTimeField()

    class Meta:
        app_label = 'market'

    def clean(self):
        from .intraday_reference_store import validate_snapshot
        try:
            validate_snapshot(self)
        except (ValueError, TypeError, KeyError, UnicodeError, StopIteration) as exc:
            raise ValidationError('Invalid source-bound intraday quote.') from exc


class IntradayReferenceResult(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    attempt = models.OneToOneField(IntradayReferenceAttempt, on_delete=models.PROTECT)
    status = models.CharField(max_length=12)
    reason = models.CharField(max_length=64)
    snapshot = models.ForeignKey(IntradayReferenceSnapshot, null=True, blank=True, on_delete=models.PROTECT)
    completed_at = UTCDateTimeField()
    retry_at = UTCDateTimeField(null=True, blank=True)

    class Meta:
        app_label = 'market'

    def clean(self):
        from .intraday_reference_store import validate_result
        try:
            validate_result(self)
        except (ValueError, TypeError, KeyError, StopIteration) as exc:
            raise ValidationError('Invalid intraday result.') from exc
