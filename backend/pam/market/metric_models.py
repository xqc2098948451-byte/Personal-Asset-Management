"""Immutable derived public metrics, kept outside personal valuation history."""
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import ImmutableModel,UTCDateTimeField


class BondMetricSnapshot(ImmutableModel):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    quote=models.ForeignKey('market.BondQuoteSide',on_delete=models.PROTECT)
    reference=models.ForeignKey('market.BondReferenceSnapshot',on_delete=models.PROTECT,null=True,blank=True)
    input_key=models.CharField(max_length=64,unique=True)
    payload=models.JSONField()
    payload_hash=models.CharField(max_length=64)
    computed_at=UTCDateTimeField()

    class Meta:
        app_label='market'

    def clean(self):
        from .bond_metric_store import validate_snapshot
        try:validate_snapshot(self)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError)as exc:
            raise ValidationError('Invalid exact-input bond metric snapshot.')from exc
