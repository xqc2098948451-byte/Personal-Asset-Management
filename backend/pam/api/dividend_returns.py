"""Owner-only accepted official dividend report benchmark deviations."""
from django.utils import timezone

from .common import owner_get, AssetReadError
from pam.market.dividend_return_store import build_comparisons
from pam.market.dividend_live_nav import catalog
from .equity_read_cache import dividend_return_version


@owner_get(selectors=('index', 'period', 'kind', 'mode'), cache_version=dividend_return_version)
def dividend_returns(owner_id, query):
    from pam.market.fund_return_collection import target_periods
    kind = query.get('kind', 'quarter')
    if kind not in ('quarter', 'year') or 'period' in query and 'kind' in query:
        raise AssetReadError('INVALID_REQUEST', 400)
    periods = target_periods(timezone.now())
    period = query.get('period', periods[0] if kind == 'quarter' else periods[1])
    index = query.get('index')
    try:
        if index is not None and index not in {row['index_code'] for row in catalog()['shares'].values()}:
            raise ValueError('DIVIDEND_RETURN_INDEX')
        result = build_comparisons(period, query.get('mode', 'TRACKED_TOTAL_RETURN'), at=timezone.now())
    except (ValueError, TypeError):
        raise AssetReadError('INVALID_REQUEST', 400) from None
    if index is not None:
        result['rows'] = [row for row in result['rows'] if row['index_code'] == index]
    from pam.market.nav_collection_scope import read_nav_codes, nav_mode
    active = read_nav_codes(at=timezone.now(), owner_id=owner_id)
    for row in result['rows']:
        row['nav_collection_mode'] = nav_mode(row['share_code'], active)
    return result
