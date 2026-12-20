"""Independent display-only closes; no valuation or account reads."""
from django.utils import timezone
from .common import owner_get
from pam.market.daily_reference_store import read_daily_references


@owner_get()
def daily_references(owner_id, query):
    return dict(schema_version="daily-market-references-v2", data=read_daily_references(at=timezone.now()))
