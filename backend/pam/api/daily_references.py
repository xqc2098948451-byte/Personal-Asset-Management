"""Independent display-only closes; no valuation or account reads."""
from django.utils import timezone
from .common import owner_get
from pam.market.daily_reference_store import read_daily_references


@owner_get()
def daily_references(owner_id, query):
    from pam.market.intraday_reference_scope import enabled
    if enabled():
        from pam.market.intraday_reference_store import read_intraday_references
        return dict(schema_version='intraday-market-references-v1',data=read_intraday_references(at=timezone.now()))
    return dict(schema_version="daily-market-references-v2", data=read_daily_references(at=timezone.now()))
