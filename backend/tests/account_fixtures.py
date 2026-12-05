"""Synthetic account data only; no operator assets or credentials."""

from copy import deepcopy
from uuid import uuid4


def quantity(value="12.345678"):
    return {"value": value, "unit": "fund_units", "scale": 6}


def money(value="1000.25"):
    return {"value": value, "unit": "CNY", "scale": 2}


def candidate(module="equity", *, bucket="sp500", dca=True, code="SYNTH-A"):
    identity = str(uuid4())
    return {"schema_version": 1, "module": module, "period": "2026-09", "as_of": "2026-09-30",
        "changes": [{"operation": "CREATE", "holding_id": identity, "fund_code": code,
                     "bucket": bucket if module == "equity" else None,
                     "units": quantity(), "total_cost": money(), "in_transit": {"kind": "NONE"}}],
        "carry_forward": [], "dca_changes": ([{"operation": "CREATE", "holding_id": identity,
            "amount": money("50.25"), "frequency": {"schema_version": 1, "kind": "MONTHLY"},
            "active": True, "effective_date": "2026-09-01"}] if dca else [])}


def post(browser, route, body, key=None):
    headers = {"HTTP_X_CSRFTOKEN": browser.cookies["csrftoken"].value}
    if key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    return browser.post(route, body, content_type="application/json", **headers)


def preview(browser, value, bases=None, generation=None, route="/api/v1/manual-confirmations/preview/"):
    from pam.core.transactions import read_generation
    return post(browser, route, {"candidate": value, "base_revisions": bases or {},
        "base_generation": read_generation() if generation is None else generation})


def commit_body(binding):
    return deepcopy({key: binding[key] for key in ("candidate", "base_revisions", "base_generation",
        "preview_id", "content_hash", "preview_binding", "challenge")})


def accept(browser, value, bases=None, key="synthetic-create"):
    response = preview(browser, value, bases)
    assert response.status_code == 200, response.content
    binding = response.json()["data"]
    response = post(browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), key)
    assert response.status_code == 201, response.content
    return response.json()["data"], binding


def revise(accepted, *, cost=None, units=None, dca=False):
    old = accepted["holdings"][0]
    if (cost is None and "total_cost" not in old) or (units is None and "units" not in old):
        from pam.accounts.confirmation import holding_fact
        from pam.accounts.models import HoldingRevision

        old = {**old, **holding_fact(HoldingRevision.objects.get(pk=old["revision_id"]))}
    cost = old["total_cost"]["value"] if cost is None else cost
    units = old["units"]["value"] if units is None else units
    value = {"schema_version": 1, "module": accepted["module"], "period": "2026-10", "as_of": "2026-10-01",
        "changes": [{"operation": "REVISE", "holding_id": old["holding_id"], "units": quantity(units),
                     "total_cost": money(cost), "in_transit": {"kind": "NONE"}}],
        "carry_forward": [], "dca_changes": []}
    bases = {old["holding_id"]: {"holding_revision": old["revision_id"],
        "dca_revision": accepted["dca_plans"][0]["revision_id"] if accepted["dca_plans"] else None}}
    if dca:
        value["dca_changes"] = [{"operation": "REVISE", "holding_id": old["holding_id"],
            "amount": money("75"), "frequency": {"schema_version": 1, "kind": "WEEKLY"},
            "active": False, "effective_date": "2026-10-01"}]
    return value, bases
