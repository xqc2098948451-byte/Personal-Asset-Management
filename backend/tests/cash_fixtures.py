"""Synthetic cash facts only; no bank details or actual operator balances."""

from uuid import uuid4

from tests.account_fixtures import money


def intended(asset_class="equity", bucket="nasdaq100"):
    return {"asset_class": asset_class, "equity_bucket": bucket if asset_class == "equity" else None}


def candidate(*, kind="EMERGENCY", amount="1000.25", intended=None,
              period="2026-09", as_of="2026-09-30"):
    return {"schema_version": 1, "module": "cash", "period": period, "as_of": as_of,
        "changes": [{"operation": "CREATE", "position_id": str(uuid4()), "cash_kind": kind,
            "amount": money(amount), "currency": "CNY", "intended_asset": intended}],
        "carry_forward": [], "dca_changes": []}


def revise(accepted, *, amount="1000.25", intended=None, index=0,
           period="2026-10", as_of="2026-10-01"):
    old = accepted["cash_positions"][index]
    value = {"schema_version": 1, "module": "cash", "period": period, "as_of": as_of,
        "changes": [{"operation": "REVISE", "position_id": old["position_id"],
            "amount": money(amount), "currency": "CNY", "intended_asset": intended}],
        "carry_forward": [], "dca_changes": []}
    return value, {old["position_id"]: {"cash_revision": old["revision_id"]}}


def carry(positions, *, period="2026-10", as_of="2026-10-01"):
    value = {"schema_version": 1, "module": "cash", "period": period, "as_of": as_of,
        "changes": [], "carry_forward": [{"position_id": old["position_id"],
            "confirmation_id": old["confirmation_id"]} for old in positions], "dca_changes": []}
    return value, {old["position_id"]: {"cash_revision": old["revision_id"]} for old in positions}
