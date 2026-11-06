from django.utils import timezone
from .common import owner_get,AssetReadError
from pam.market.fund_return_store import read_comparisons
from pam.market.fund_return_contracts import SCHEMA,INDEX_TICKERS,period_bounds


@owner_get(selectors=('index','period'))
def fund_returns(owner_id,query):
    index=query.get('index','SP500');period=query.get('period')
    try:
        if index not in INDEX_TICKERS:raise ValueError('INDEX')
        if period is not None:period_bounds(period)
    except (ValueError,TypeError):raise AssetReadError('INVALID_REQUEST',400) from None
    return dict(schema_version=SCHEMA,data=read_comparisons(index,period,at=timezone.now()))
