"""WU-005 carry provenance must satisfy the unchanged WU-003 contract at every boundary."""

from uuid import uuid4
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from tests.account_fixtures import accept, candidate, revise
from tests.database.test_account_invariants import raw_clone


@pytest.mark.parametrize("kind", ["manual", "single_source", "multi_source"])
def test_persisted_account_confirmation_satisfies_wu003_reference(strategy_browser, kind):
    from pam.accounts.models import AccountConfirmation
    from pam.core.references import AuthUserRef
    from pam.core.revision import ConfirmationReference
    from pam.core.values import BusinessDate
    first, _ = accept(strategy_browser, candidate(code="SYNTH-A"))
    accepted = first
    if kind != "manual":
        selected = [first]
        if kind == "multi_source":
            second, _ = accept(strategy_browser, candidate(code="SYNTH-B"), key="second")
            selected.append(second)
        value, bases = revise(first)
        value["changes"] = []
        value["carry_forward"] = [{"holding_id": item["holdings"][0]["holding_id"],
            "confirmation_id": item["id"], "include_dca": True} for item in selected]
        for item in selected[1:]:
            bases.update(revise(item)[1])
        accepted, _ = accept(strategy_browser, value, bases, key="carry")
    record = AccountConfirmation.objects.get(pk=accepted["id"])
    reference = ConfirmationReference(confirmation_id=record.pk, module=record.module,
        scope="monthly_account_facts", as_of=BusinessDate(record.as_of_date, source_timezone="Asia/Shanghai"),
        confirmed_at=record.confirmed_at, source_kind=record.source_kind, content_hash=record.content_hash,
        actor=AuthUserRef(record.owner_id), carry_from=record.carry_from.reference if record.carry_from_id else None)
    assert reference.confirmation_id == record.pk
    assert (reference.carry_from is None) == (kind == "manual")
    assert reference.to_dict()["carry_from"] == (record.carry_from.reference.to_dict() if record.carry_from_id else None)


@pytest.mark.parametrize("include_dca", [False, True])
def test_carry_parent_uses_only_actual_selected_holding_and_dca_sources(strategy_browser, include_dca):
    from pam.accounts.models import DCAPlanRevision, HoldingRevision
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, dca=True)
    value.update(changes=[], period="2026-09", as_of="2026-09-30")
    second, _ = accept(strategy_browser, value, bases, key="dca-source")
    accept(strategy_browser, candidate("gold", code="SYNTH-G"), key="unrelated-module")
    carry, bases = revise(first)
    bases[first["holdings"][0]["holding_id"]]["dca_revision"] = second["dca_plans"][0]["revision_id"]
    carry["changes"] = []
    carry["carry_forward"] = [{"holding_id": first["holdings"][0]["holding_id"],
        "confirmation_id": first["id"], "include_dca": include_dca}]
    third, _ = accept(strategy_browser, carry, bases, key="carry")
    assert third["carry_from"] == (second["id"] if include_dca else first["id"])
    assert str(HoldingRevision.objects.get(confirmation_id=third["id"]).previous_revision.confirmation_id) == first["id"]
    carried_dca = DCAPlanRevision.objects.filter(confirmation_id=third["id"])
    if include_dca:
        assert str(carried_dca.get().previous_revision.confirmation_id) == second["id"]
    else:
        assert not carried_dca.exists()


def cloned_confirmation(row, **changes):
    values = {f.attname: getattr(row, f.attname) for f in row._meta.concrete_fields}
    values.update(id=uuid4(), preview_id=uuid4(), idempotency_key="negative-" + uuid4().hex)
    values.update(changes)
    return type(row)(**values)


@pytest.mark.parametrize("source_kind,has_parent", [("USER_MANUAL", True), ("USER_CARRY_FORWARD_CONFIRMATION", False)])
def test_model_clean_rejects_inconsistent_carry_source(strategy_browser, source_kind, has_parent):
    from pam.accounts.models import AccountConfirmation
    first, _ = accept(strategy_browser, candidate())
    row = AccountConfirmation.objects.get(pk=first["id"])
    invalid = cloned_confirmation(row, source_kind=source_kind, carry_from_id=row.pk if has_parent else None, period="2026-10")
    with pytest.raises(ValidationError, match="confirmation binding"):
        invalid.clean()


@pytest.mark.parametrize("source_kind,has_parent", [("USER_MANUAL", True), ("USER_CARRY_FORWARD_CONFIRMATION", False)])
def test_raw_db_rejects_inconsistent_carry_source(strategy_browser, source_kind, has_parent):
    from pam.accounts.models import AccountConfirmation
    first, _ = accept(strategy_browser, candidate())
    row = AccountConfirmation.objects.get(pk=first["id"])
    with pytest.raises(IntegrityError, match="INVALID_ACCOUNT_CONFIRMATION_CARRY"):
        raw_clone("accounts_accountconfirmation", "id", row.pk, id=uuid4().hex, preview_id=uuid4().hex,
            idempotency_key="raw-negative-" + uuid4().hex, source_kind=source_kind,
            carry_from_id=row.pk.hex if has_parent else None, period="2026-10")
    assert AccountConfirmation.objects.count() == 1


@pytest.mark.parametrize("mismatch", ["owner", "module", "period"])
def test_carry_parent_owner_module_and_earlier_period_protections_remain(strategy_browser, mismatch):
    from django.contrib.auth import get_user_model
    from pam.accounts.models import AccountConfirmation
    first, _ = accept(strategy_browser, candidate())
    parent = AccountConfirmation.objects.get(pk=first["id"])
    changes = dict(source_kind="USER_CARRY_FORWARD_CONFIRMATION", carry_from_id=parent.pk, period="2026-10")
    if mismatch == "owner":
        changes["owner_id"] = get_user_model().objects.create(username="synthetic-other").pk
    elif mismatch == "module":
        changes["module"] = "gold"
    else:
        changes["period"] = parent.period
    invalid = cloned_confirmation(parent, **changes)
    with pytest.raises(ValidationError, match="confirmation binding"):
        invalid.clean()
    changes["carry_from_id"] = parent.pk.hex
    with pytest.raises(IntegrityError, match="INVALID_ACCOUNT_CONFIRMATION"):
        raw_clone("accounts_accountconfirmation", "id", parent.pk, id=uuid4().hex, preview_id=uuid4().hex,
            idempotency_key="raw-negative-" + uuid4().hex, **changes)
    assert AccountConfirmation.objects.count() == 1
