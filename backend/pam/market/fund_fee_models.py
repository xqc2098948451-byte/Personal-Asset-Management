"""Append-only public fee references, separate from personal account costs."""
from uuid import uuid4
from django.db import models
from django.core.exceptions import ValidationError
from pam.core.models import ImmutableModel, BusinessDateField, UTCDateTimeField


class FeeValidated(ImmutableModel):
    class Meta:
        abstract = True

    def clean(self):
        from . import fund_fee_store
        try:
            getattr(fund_fee_store, 'validate_' + self._meta.model_name.removeprefix('fundfee'))(self)
        except (ValueError, TypeError, KeyError, UnicodeError) as exc:
            raise ValidationError('Invalid public fund fee evidence.') from exc


class FundFeeAttempt(FeeValidated):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    code = models.CharField(max_length=6)
    local_date = BusinessDateField()
    sequence = models.PositiveSmallIntegerField()
    host = models.CharField(max_length=64)
    request_url = models.CharField(max_length=256)
    claimed_at = UTCDateTimeField()
    initial = models.BooleanField(default=False)

    class Meta:
        app_label = 'market'
        constraints = [models.UniqueConstraint(fields=('code', 'local_date', 'sequence'), name='fund_fee_spent_slot')]


class FundFeeSnapshot(FeeValidated):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    code = models.CharField(max_length=6)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64, unique=True)
    captured_at = UTCDateTimeField()

    class Meta:
        app_label = 'market'


class FundFeeResult(FeeValidated):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    attempt = models.OneToOneField(FundFeeAttempt, on_delete=models.PROTECT)
    status = models.CharField(max_length=12)
    reason = models.CharField(max_length=64)
    completed_at = UTCDateTimeField()
    retry_at = UTCDateTimeField(null=True, blank=True)
    snapshot = models.ForeignKey(FundFeeSnapshot, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        app_label = 'market'
