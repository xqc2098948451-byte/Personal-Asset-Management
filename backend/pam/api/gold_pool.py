"""Owner-only current gold market metadata; never reads personal facts or fetches."""
from .common import AssetReadError, owner_get
from pam.market.gold_store import pool


@owner_get(selectors=('kind',))
def gold_pool(owner_id, query):
    kind = query.get('kind', 'quarter')
    if kind not in ('quarter', 'annual'):
        raise AssetReadError('INVALID_REQUEST', 400)
    return pool(kind)
