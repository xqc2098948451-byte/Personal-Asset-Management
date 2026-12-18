"""Exact share identities from packaged catalogs only."""
from functools import lru_cache

from . import dividend_catalog
from .fund_return_contracts import catalog_data


US_NAMES = {'SP500': '标普500指数', 'NASDAQ100': '纳斯达克100指数'}


@lru_cache(maxsize=1)
def _us_shares():
    return catalog_data()['shares']


def _unknown(reason):
    return dict(index_id=None, index_name=None, verification_status='UNVERIFIED', reason=reason)


def resolve_fund_index(share_code, parent_code=None):
    """A parent may corroborate a share, but cannot identify an unknown share."""
    try:
        us = _us_shares().get(share_code)
        scope = dividend_catalog.identity_scope()
        dividend = scope['shares'].get(share_code)
        if us and dividend:
            return _unknown('AMBIGUOUS_INDEX')
        share = us or dividend
        if not share:
            return _unknown('UNKNOWN_SHARE')
        parent = share['parent_code']
        if parent_code is not None and parent_code != parent:
            return _unknown('PARENT_MISMATCH')
        if us:
            index = us['target_index']
            name = US_NAMES.get(index) if isinstance(index, str) else None
        else:
            index = dividend['index_code']
            leads = [row for row in scope['leads'] if row['parent_code'] == parent]
            if not leads or any(row['review_flag'] for row in leads):
                return _unknown('REVIEW_REQUIRED')
            if (scope['parents'][parent]['index_code'] != index
                    or any(row['index_code'] != index for row in leads)):
                return _unknown('AMBIGUOUS_INDEX')
            names = [row['index_name'] for row in scope['methods'] if row['index_code'] == index]
            name = names[0] if len(names) == 1 else None
        if not isinstance(index, str) or not index or not isinstance(name, str) or not name:
            return _unknown('SINGLE_INDEX_UNCONFIRMED')
        return dict(index_id=index, index_name=name, verification_status='VERIFIED', reason=None)
    except (OSError, KeyError, TypeError, ValueError):
        return _unknown('CATALOG_UNAVAILABLE')
