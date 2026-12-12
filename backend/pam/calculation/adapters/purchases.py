"""Collect market evidence for the active purchase scope."""
from ..purchase_scope import purchase_accounts


def purchase_input_ids(accounts, at):
    from pam.core.clock import business_date
    from pam.market.fund_disclosure_store import current_events, is_scope_correction, notice_identity
    from pam.market.models import PurchaseConstraintObservation

    day = business_date(at)
    codes = {row["entity"]["fund_code"] for _, row in purchase_accounts(accounts, day, include_plans=True)}
    latest = {}
    for row in PurchaseConstraintObservation.objects.filter(share_code__in=codes, currency="CNY",
            fetched_at__lte=at, created_at__lte=at).order_by("created_at", "snapshot_version"):
        latest[row.share_code] = row.pk
    rows = current_events(at=at)
    scoped = {row.pk for row in rows if any(event["share_code"] in codes for event in row.payload["events"])}
    related = {notice_identity(row.payload) for row in rows if row.pk in scoped and row.payload['parse_status'] == 'PENDING'}
    disclosures = tuple(row.pk for row in rows if row.pk in scoped or
                        is_scope_correction(row.payload) and notice_identity(row.payload) in related)
    return dict(constraint_ids=tuple(latest[code] for code in sorted(latest)), fund_disclosure_ids=disclosures)
