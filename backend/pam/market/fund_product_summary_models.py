"""Immutable official legal-document history, separate from platform fee feeds."""
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import ImmutableModel, BusinessDateField, UTCDateTimeField


class SummaryValidated(ImmutableModel):
    class Meta:
        abstract = True

    def clean(self):
        from . import fund_product_summary_store as store
        kind=self._meta.model_name.removeprefix('fundproductsummary')
        try:
            getattr(store, 'validate_'+kind)(self)
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
            raise ValidationError('Invalid official fund product summary evidence.') from exc


class FundProductSummaryAttempt(SummaryValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    code=models.CharField(max_length=6)
    local_date=BusinessDateField()
    claimed_at=UTCDateTimeField()
    slot_at=UTCDateTimeField(null=True,blank=True)

    class Meta:
        app_label='market'
        constraints=[models.UniqueConstraint(fields=('code','local_date'),condition=models.Q(slot_at__isnull=True),name='product_summary_legacy_day'),
            models.UniqueConstraint(fields=('code','slot_at'),name='product_summary_spent_slot')]


class FundProductSummaryEvidence(SummaryValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    attempt=models.ForeignKey(FundProductSummaryAttempt,on_delete=models.PROTECT)
    kind=models.CharField(max_length=8)
    request_url=models.CharField(max_length=4096)
    body=models.ForeignKey('market.RawBody',on_delete=models.PROTECT)
    mime_type=models.CharField(max_length=64)
    captured_at=UTCDateTimeField()

    class Meta:
        app_label='market'
        indexes=[models.Index(fields=('kind','request_url'),name='product_summary_document_cache')]


class FundProductSummarySnapshot(SummaryValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    code=models.CharField(max_length=6)
    payload=models.JSONField()
    payload_hash=models.CharField(max_length=64,unique=True)
    document=models.ForeignKey(FundProductSummaryEvidence,on_delete=models.PROTECT)
    observed_at=UTCDateTimeField()

    class Meta:
        app_label='market'
        indexes=[models.Index(fields=('code','observed_at'),name='product_summary_latest')]


class FundProductSummaryResult(SummaryValidated):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    attempt=models.OneToOneField(FundProductSummaryAttempt,on_delete=models.PROTECT)
    status=models.CharField(max_length=12)
    reason=models.CharField(max_length=64)
    completed_at=UTCDateTimeField()
    snapshot=models.ForeignKey(FundProductSummarySnapshot,null=True,blank=True,on_delete=models.PROTECT)

    class Meta:
        app_label='market'
