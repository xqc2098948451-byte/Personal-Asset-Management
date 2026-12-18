"""Append-only public portfolio evidence and collection receipts."""
from uuid import uuid4

from django.db import models
from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField


class PortfolioFact(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)

    class Meta:
        abstract = True

    def clean(self):
        from .fund_portfolio_store import validate
        validate(self)


class FundShareParentEvidence(PortfolioFact):
    share_code = models.CharField(max_length=6, db_index=True)
    parent_code = models.CharField(max_length=6)
    share_class = models.CharField(max_length=16, blank=True)
    report_end_date = BusinessDateField()
    discovery_source = models.CharField(max_length=32)
    verified_document_id = models.CharField(max_length=9)
    evidence = models.ForeignKey('RawMarketEvidence', on_delete=models.PROTECT)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    parser_version = models.CharField(max_length=64)
    observed_at = UTCDateTimeField()


class FundPortfolioDisclosure(PortfolioFact):
    parent_code = models.CharField(max_length=6, db_index=True)
    report_type = models.CharField(max_length=5, choices=[('FB030', 'Quarter'), ('FB010', 'Annual')])
    report_end_date = BusinessDateField()
    published_at = BusinessDateField()
    observed_at = UTCDateTimeField()
    document_id = models.CharField(max_length=9)
    source = models.ForeignKey('MarketSource', on_delete=models.PROTECT)
    evidence = models.ForeignKey('RawMarketEvidence', on_delete=models.PROTECT)
    catalog_evidence = models.ForeignKey('RawMarketEvidence', related_name='+', null=True, blank=True,
                                       on_delete=models.PROTECT)
    target_etf_code = models.CharField(max_length=6, null=True, blank=True)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)


class FundPortfolioAttempt(PortfolioFact):
    request_key = models.CharField(max_length=64)
    slot_at = UTCDateTimeField()
    claimed_at = UTCDateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('request_key', 'slot_at'), name='portfolio_slot_claim')]


class FundPortfolioResult(PortfolioFact):
    attempt = models.OneToOneField(FundPortfolioAttempt, on_delete=models.PROTECT)
    status = models.CharField(max_length=16)
    reason = models.CharField(max_length=64, blank=True)
    evidence = models.ForeignKey('RawMarketEvidence', null=True, blank=True, on_delete=models.PROTECT)
    disclosure = models.ForeignKey(FundPortfolioDisclosure, null=True, blank=True, on_delete=models.PROTECT)
    completed_at = UTCDateTimeField()
    retry_at = UTCDateTimeField(null=True, blank=True)
