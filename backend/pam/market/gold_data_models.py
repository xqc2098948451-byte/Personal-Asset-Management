"""Immutable original-bound public gold market data only."""
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import ImmutableModel, UTCDateTimeField


class GoldFundDataRevision(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    kind = models.CharField(max_length=12)
    key = models.CharField(max_length=60)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64, unique=True)
    evidence = models.ForeignKey('market.FundReturnEvidence', on_delete=models.PROTECT)
    observed_at = UTCDateTimeField()

    class Meta:
        app_label = 'market'
        indexes = [models.Index(fields=('kind', 'key', 'observed_at'), name='gold_data_latest')]

    def clean(self):
        from .gold_store import validate_revision
        try:
            validate_revision(self)
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            raise ValidationError('Invalid original-bound gold revision.') from exc
