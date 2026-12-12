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
    from .adapters.purchases import purchase_input_ids as collect
    return collect(accounts, at)
