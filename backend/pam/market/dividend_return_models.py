"""Append-only, source-bound dividend fund report comparisons."""
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import ImmutableModel, UTCDateTimeField


class DividendReturnObservation(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    share_code = models.CharField(max_length=6)
    index_code = models.CharField(max_length=12)
    period = models.CharField(max_length=6)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64, unique=True)
    evidence = models.ForeignKey('market.FundReturnEvidence', on_delete=models.PROTECT)
    observed_at = UTCDateTimeField()

    class Meta:
        app_label = 'market'
        indexes = [models.Index(fields=('share_code', 'period', 'observed_at'),
                                name='dividend_return_latest')]

    def clean(self):
        from .dividend_return_store import validate_observation
        try:
            validate_observation(self)
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            raise ValidationError('Invalid dividend fund return observation.') from exc
