"""Owner-only read of the dated A-share dividend research snapshot."""
from .common import owner_get
from pam.market.dividend_research import live_research_snapshot
from .equity_read_cache import research_version


@owner_get(cache_version=research_version)
def dividend_research(owner_id, query):
    return live_research_snapshot(owner_id=owner_id, public=owner_id is None)
