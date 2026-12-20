"""Compatibility entry point for old workers. Retired feeds never claim a slot."""
from pam.core.values import require_utc
from .intraday_reference_contracts import feed_catalog


def run_intraday_references(*, at, guard, transport=None, feed_keys=None, formal=False):
    require_utc(at)
    if feed_keys is not None and (type(feed_keys) is not tuple or len(feed_keys) != 1
                                  or feed_keys[0] not in {row['key'] for row in feed_catalog()}):
        raise ValueError('INTRADAY_SINGLE_FEED_SCOPE')
    return dict(status='SKIPPED', reason='INTRADAY_REFERENCE_RETIRED', requests=0, items=[])
