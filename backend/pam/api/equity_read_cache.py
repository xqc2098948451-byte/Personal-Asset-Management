"""Data versions for the owner equity read endpoints."""
from django.utils import timezone

from pam.market.dividend_data_models import DividendDataRevision
from pam.market.dividend_return_models import DividendReturnObservation
from pam.market.fund_product_summary_models import FundProductSummaryResult
from pam.market.fund_return_models import FundReturnComparison, FundReturnResult
from pam.market.models import FundDisclosure, FundUniverseCurrent, PurchaseConstraintObservation

from .read_cache import china_day, market_generation, publication_stamp, valuation_stamp


def pool_version(owner_id, query):
    at = timezone.now()
    publication = FundUniverseCurrent.objects.filter(pk=1).values_list(
        'publication_id', 'publication__snapshot_id').first()
    constraints = PurchaseConstraintObservation.objects.filter(upstream_snapshot_id=publication[1] if publication else None)
    return (valuation_stamp(owner_id), market_generation(), publication, china_day(at),
        publication_stamp(constraints, 'created_at'),
        publication_stamp(FundDisclosure.objects.filter(kind='METADATA'), 'observed_at'),
        publication_stamp(FundDisclosure.objects.filter(kind='ANNOUNCEMENT'), 'observed_at', at=at),
        publication_stamp(FundProductSummaryResult.objects.filter(status='SUCCEEDED'), 'completed_at', at=at))


def fund_return_version(owner_id, query):
    at = timezone.now()
    rows = FundReturnComparison.objects.filter(index=query.get('index', 'SP500'))
    return china_day(at), publication_stamp(rows, 'observed_at', at=at)


def research_version(owner_id, query):
    at = timezone.now()
    revisions = DividendDataRevision.objects.filter(kind__in=('PROFILE', 'FEE'))
    results = FundReturnResult.objects.filter(attempt__request_key__startswith='dividend-fee/document/')
    return (market_generation(), publication_stamp(revisions, 'observed_at', at=at),
        publication_stamp(results, 'completed_at', at=at))


def dividend_return_version(owner_id, query):
    at = timezone.now()
    revisions = DividendDataRevision.objects.filter(kind__in=('BENCHMARK', 'PROFILE'))
    returns = DividendReturnObservation.objects.all()
    return (china_day(at), publication_stamp(revisions, 'observed_at', at=at),
        publication_stamp(returns, 'observed_at', at=at))
