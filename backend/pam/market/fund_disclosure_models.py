"""Additive immutable current public fund disclosures; historical freezes remain intact."""
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import ImmutableModel, UTCDateTimeField, BusinessDateField


class FundDisclosure(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey('market.MarketSource', on_delete=models.PROTECT)
    evidence = models.ForeignKey('market.RawMarketEvidence', on_delete=models.PROTECT, related_name='+')
    catalog_evidence = models.ForeignKey('market.RawMarketEvidence', on_delete=models.PROTECT,
        related_name='+', null=True, blank=True)
    kind = models.CharField(max_length=16)
    parent_code = models.CharField(max_length=6)
    document_id = models.CharField(max_length=9, null=True, blank=True)
    source_date = BusinessDateField(null=True, blank=True)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    observed_at = UTCDateTimeField()

    class Meta:
        app_label = 'market'
        indexes = [models.Index(fields=('parent_code','kind','observed_at'), name='market_fund_disclosure_current')]

    def clean(self):
        from .fund_disclosure_store import validate_record
        try: validate_record(self)
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
            raise ValidationError('Invalid exact public fund disclosure.') from exc
