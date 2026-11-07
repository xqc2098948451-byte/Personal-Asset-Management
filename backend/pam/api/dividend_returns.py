"""Owner-only accepted official dividend report benchmark deviations."""
from django.utils import timezone

from .common import owner_get, AssetReadError
from pam.market.dividend_return_store import SCHEMA, read
from pam.market.dividend_live_nav import catalog


@owner_get(selectors=('index', 'period', 'kind'))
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
        rows = read(period, at=timezone.now())
    except (ValueError, TypeError):
        raise AssetReadError('INVALID_REQUEST', 400) from None
    if index is not None:
        rows = [row for row in rows if row['index_code'] == index]
    return dict(schema_version=SCHEMA, period=period, index=index,
                benchmark_policy='PER_FUND_OFFICIAL_REPORT_COLUMN_3',
                deviation_unit='PERCENTAGE_POINTS', rows=rows)
