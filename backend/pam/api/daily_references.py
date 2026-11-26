"""Independent display-only closes; no valuation or account reads."""
from django.conf import settings
from django.utils import timezone
from pam.authentication import managed_accounts
from .common import owner_get
from pam.market.daily_reference_store import read_daily_references


def formal_references_enabled():
    return settings.ENVIRONMENT == 'formal' and managed_accounts.enabled()


@owner_get()
def daily_references(owner_id, query):
    from pam.market.intraday_reference_scope import enabled
    if enabled() or formal_references_enabled():
        from pam.market.intraday_reference_store import read_intraday_references
        return dict(schema_version='intraday-market-references-v1',data=read_intraday_references(at=timezone.now()))
    return dict(schema_version="daily-market-references-v2", data=read_daily_references(at=timezone.now()))
