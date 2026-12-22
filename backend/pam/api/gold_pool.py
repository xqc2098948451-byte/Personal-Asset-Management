"""Owner-only current gold market metadata; includes NAV collection mode without fetching."""
from django.utils import timezone
from pam.market.gold_store import pool
from pam.market.models import FundDisclosure
from .common import AssetReadError, owner_get
from .display_snapshot_response import display_get
from .read_cache import china_day, market_generation, publication_stamp


def gold_pool_version(owner_id, query):
    at = timezone.now()
    from pam.market.nav_collection_scope import read_nav_codes
    return (
        tuple(sorted(read_nav_codes(at=at, owner_id=owner_id))),
        china_day(at),
        market_generation(),
        query.get('kind', 'quarter'),
        publication_stamp(FundDisclosure.objects.filter(kind='ANNOUNCEMENT'), 'observed_at', at=at),
    )


@display_get(owner_get, selectors=('kind',), cache_version=gold_pool_version)
def gold_pool(owner_id, query):
    kind = query.get('kind', 'quarter')
    if kind not in ('quarter', 'annual'):
        raise AssetReadError('INVALID_REQUEST', 400)
    return pool(kind, owner_id=owner_id, public=owner_id is None)
