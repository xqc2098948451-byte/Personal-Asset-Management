"""Append-only public closing-curve bundles; separate from personal snapshots."""
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import ImmutableModel, BusinessDateField, UTCDateTimeField


class YieldBenchmarkSnapshot(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    business_date = BusinessDateField()
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64, unique=True)
    captured_at = UTCDateTimeField()

    class Meta:
        app_label = "market"
        indexes = [models.Index(fields=("business_date", "captured_at"), name="market_yield_date_capture")]

    def clean(self):
        from .yield_store import validate_snapshot
        try:
            validate_snapshot(self)
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
            raise ValidationError("Invalid complete public closing-yield bundle.") from exc


class YieldCollectionAttempt(ImmutableModel):
    """A spent daily opportunity survives failure, interruption and restart."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    local_date = BusinessDateField(unique=True)
    claimed_at = UTCDateTimeField()
    source_key = models.CharField(max_length=32, default="UDR015_CLOSING_YIELD")
    request_budget = models.PositiveSmallIntegerField(default=6)

    class Meta:
        app_label = "market"

    def clean(self):
        from .yield_runtime import validate_attempt
        try:
            validate_attempt(self)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValidationError("Invalid daily closing-yield opportunity.") from exc


class YieldWireReceipt(ImmutableModel):
    """Prepaid request identity, not a claim that an HTTP response succeeded."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    attempt = models.ForeignKey(YieldCollectionAttempt, on_delete=models.PROTECT)
    sequence = models.PositiveSmallIntegerField()
    request_url = models.CharField(max_length=1024)
    claimed_at = UTCDateTimeField()

    class Meta:
        app_label = "market"
        constraints = [models.UniqueConstraint(fields=("attempt", "sequence"), name="yield_wire_attempt_sequence")]

    def clean(self):
        from .yield_runtime import validate_receipt
        try:
            validate_receipt(self)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValidationError("Invalid prepaid closing-yield request.") from exc


class YieldCollectionResult(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    attempt = models.OneToOneField(YieldCollectionAttempt, on_delete=models.PROTECT)
    status = models.CharField(max_length=12)
    reason = models.CharField(max_length=64)
    request_count = models.PositiveSmallIntegerField()
    snapshot = models.ForeignKey(YieldBenchmarkSnapshot, null=True, blank=True, on_delete=models.PROTECT)
    completed_at = UTCDateTimeField()

    class Meta:
        app_label = "market"

    def clean(self):
        from .yield_runtime import validate_result
        try:
            validate_result(self)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValidationError("Invalid closing-yield collection result.") from exc
