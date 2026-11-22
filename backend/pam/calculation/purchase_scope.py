"""Purchase eligibility scope frozen into valuation captures."""
POLICY = "ACTIVE_DCA_PURCHASE_SCOPE_V1"


def purchase_accounts(accounts, day, *, include_plans):
    holdings = [row for row in accounts if row["reference"]["entity_type"] == "holding_revision"]
    for row in holdings:
        yield "holding", row
    if include_plans:
        codes = {row["entity"]["fund_code"] for row in holdings}
        for row in accounts:
            if row["reference"]["entity_type"] != "dca_plan_revision":
                continue
            data, code = row["data"], row["entity"]["fund_code"]
            if (code not in codes and data["active"] and data["amount_minor"] > 0
                    and data["as_of_date"] <= day.isoformat() and data["effective_date"] <= day.isoformat()):
                codes.add(code)
                yield "dca_plan", row


def purchase_input_ids(accounts, at):
    from zoneinfo import ZoneInfo
    from pam.market.fund_disclosure_store import current_events
    from pam.market.models import PurchaseConstraintObservation

    day = at.astimezone(ZoneInfo("Asia/Shanghai")).date()
    codes = {row["entity"]["fund_code"] for _, row in purchase_accounts(accounts, day, include_plans=True)}
    latest = {}
    for row in PurchaseConstraintObservation.objects.filter(share_code__in=codes, currency="CNY",
            fetched_at__lte=at, created_at__lte=at).order_by("created_at", "snapshot_version"):
        latest[row.share_code] = row.pk
    disclosures = tuple(row.pk for row in current_events(at=at)
                        if any(event["share_code"] in codes for event in row.payload["events"]))
    return dict(constraint_ids=tuple(latest[code] for code in sorted(latest)), fund_disclosure_ids=disclosures)
