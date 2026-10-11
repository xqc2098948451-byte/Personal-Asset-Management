"""Synthetic identities and balances; no actual operator holdings."""
from uuid import uuid4
from tests.account_fixtures import money


def direct(face="1250"):
    return {"basis": "DIRECT_FACE_AMOUNT", "face_amount": money(face)}


def converted(units="2.5", per="500", face="1250"):
    return {"basis": "UNITS_CONVERSION", "face_amount": money(face),
        "original_units": {"value": units, "unit": "bond_units", "scale": 6},
        "face_value_per_unit": money(per), "unit_source": {"kind": "USER_MANUAL"}}


def candidate(*, code="SYNTH-BOND-A", quantity=None, cost="1000.25"):
    return {"schema_version": 1, "module": "bond", "period": "2026-09", "as_of": "2026-09-30",
        "changes": [{"operation": "CREATE", "holding_id": str(uuid4()), "bond_code": code,
            "quantity": direct() if quantity is None else quantity, "total_cost": money(cost)}],
        "carry_forward": [], "dca_changes": []}


def revise(accepted, *, quantity=None, cost="1000.25", period="2026-10", as_of="2026-10-01"):
    old = accepted["holdings"][0]
    return {"schema_version": 1, "module": "bond", "period": period, "as_of": as_of,
        "changes": [{"operation": "REVISE", "holding_id": old["holding_id"],
            "quantity": old["quantity"] if quantity is None else quantity, "total_cost": money(cost)}],
        "carry_forward": [], "dca_changes": []}, {
        old["holding_id"]: {"holding_revision": old["revision_id"], "dca_revision": None}}
