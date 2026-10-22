"""Pending facts, revision chains and database-level history protections."""

from copy import deepcopy
from uuid import uuid4
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from tests.account_fixtures import accept, candidate, money, post, preview, quantity, revise


@pytest.mark.parametrize("kind,attribution,cost,cash,status", [
    ("AMOUNT", "HOLDING", "YES", "NO", "CLEAR"), ("UNITS", "HOLDING", "NO", "NO", "CLEAR"),
    ("AMOUNT", "UNKNOWN", "UNKNOWN", "UNKNOWN", "CONFLICT"),
    ("UNITS", "CONFLICT", "NO", "NO", "CONFLICT"), ("AMOUNT", "CASH", "NO", "YES", "CLEAR"),
    ("AMOUNT", "HOLDING", "YES", "YES", "CONFLICT")])
def test_pending_is_separate_exact_and_uncertainty_remains_conflict(strategy_browser, kind, attribution, cost, cash, status):
    from pam.accounts.models import HoldingRevision
    data = candidate(dca=False)
    data["changes"][0]["in_transit"] = {"kind": kind, "value": money("123.45") if kind == "AMOUNT" else quantity("1.234567"),
        "attribution": attribution, "included_in_total_cost": cost, "included_in_cash": cash}
    result, _ = accept(strategy_browser, data)
    revision = HoldingRevision.objects.get()
    assert revision.units_scaled == 12345678 and revision.total_cost_minor == 100025
    assert result["holdings"][0]["conflict_status"] == status
    assert revision.pending_amount_minor == (12345 if kind == "AMOUNT" else None)
    assert revision.pending_units_scaled == (1234567 if kind == "UNITS" else None)
    assert not {"market_value", "estimated_units", "cash_deduction", "return"} & set(result["holdings"][0])


def test_pending_cannot_be_simultaneously_amount_and_units(strategy_browser):
    data = candidate()
    data["changes"][0]["in_transit"] = {"kind": "AMOUNT", "value": money(), "units": quantity(),
        "attribution": "HOLDING", "included_in_total_cost": "YES", "included_in_cash": "NO"}
    assert preview(strategy_browser, data).status_code == 400


@pytest.mark.parametrize("field", ["units_scaled", "total_cost_minor", "pending_amount_minor", "pending_units_scaled"])
def test_orm_financial_fields_reject_float_before_field_coercion(strategy_browser, field):
    from pam.accounts.models import HoldingRevision
    accept(strategy_browser, candidate())
    old = HoldingRevision.objects.get()
    values = {f.attname: getattr(old, f.attname) for f in old._meta.concrete_fields}
    values["revision_id"], values["previous_revision_id"] = uuid4(), old.pk
    values["operation"], values[field] = "REVISE", 1.5
    with pytest.raises((ValidationError, TypeError, ValueError), match="[Ee]xact|[Ii]nteger|[Ff]loat"):
        HoldingRevision.objects.create(**values)


def raw_clone(table, pk, identity, **changes):
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT * FROM "{table}" WHERE "{pk}"=%s', [identity.hex])
        row = cursor.fetchone()
        values = dict(zip([column[0] for column in cursor.description], row))
        values.update(changes)
        fields = ",".join(f'"{key}"' for key in values)
        cursor.execute(f'INSERT INTO "{table}" ({fields}) VALUES ({",".join(["%s"] * len(values))})', list(values.values()))


def test_holding_chain_rejects_second_root_branch_cross_identity_and_self(strategy_browser):
    from pam.accounts.models import HoldingRevision
    first, _ = accept(strategy_browser, candidate(dca=False))
    old = HoldingRevision.objects.get()
    value, bases = revise(first, units="15")
    second, _ = accept(strategy_browser, value, bases, key="revision")
    current = HoldingRevision.objects.get(pk=second["holdings"][0]["revision_id"])
    accept(strategy_browser, candidate(code="SYNTH-B", dca=False), key="other-fund")
    other = HoldingRevision.objects.exclude(holding=old.holding).get()
    invalid = [
        (old, {"revision_id": uuid4().hex}),
        (current, {"revision_id": uuid4().hex}),
        (other, {"revision_id": uuid4().hex, "previous_revision_id": old.pk.hex, "operation": "REVISE"}),
    ]
    identity = uuid4().hex
    invalid.append((current, {"revision_id": identity, "previous_revision_id": identity}))
    for revision, changes in invalid:
        with pytest.raises(IntegrityError):
            raw_clone("accounts_holdingrevision", "revision_id", revision.pk, **changes)
    assert HoldingRevision.objects.count() == 3


def test_all_accepted_account_rows_and_identity_history_protected_in_orm_and_sql(strategy_browser):
    from pam.accounts.models import AccountConfirmation, DCAPlan, DCAPlanRevision, FundInstrument, Holding, HoldingRevision
    from pam.core.errors import ImmutableRecord
    accept(strategy_browser, candidate())
    for model in (AccountConfirmation, DCAPlan, DCAPlanRevision, FundInstrument, HoldingRevision):
        row = model.objects.get()
        with pytest.raises(ImmutableRecord):
            row.save()
        with pytest.raises(ImmutableRecord):
            model.objects.all().delete()
        table, pk = model._meta.db_table, model._meta.pk.column
        for sql in (f'UPDATE "{table}" SET "{pk}"="{pk}"', f'DELETE FROM "{table}"',
                    f'INSERT OR REPLACE INTO "{table}" SELECT * FROM "{table}"'):
            with pytest.raises(IntegrityError):
                with connection.cursor() as cursor:
                    cursor.execute(sql)
    for sql in ("DELETE FROM accounts_holding", "UPDATE accounts_holding SET bucket='nasdaq100'",
                "UPDATE accounts_holding SET archived_at=CURRENT_TIMESTAMP",
                "INSERT OR REPLACE INTO accounts_holding SELECT * FROM accounts_holding"):
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute(sql)
    assert Holding.objects.count() == 1
    with pytest.raises(Exception) as caught:
        Holding.objects.get().owner.delete()
    from django.db.models.deletion import ProtectedError
    assert isinstance(caught.value, ProtectedError)


def test_dca_revision_and_confirmation_audit_never_change_strategy(strategy_browser):
    from pam.accounts.models import DCAPlanRevision
    from pam.core.models import CoreAudit
    from pam.strategy.models import StrategyParameter, StrategyVersion
    from pam.strategy.service import current_activation
    initial = current_activation().strategy_version_id
    parameters = list(StrategyParameter.objects.values_list("id", "canonical_value"))
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, dca=True)
    second, _ = accept(strategy_browser, value, bases, key="dca-update")
    assert second["dca_plans"][0]["amount"]["value"] == "75" and second["dca_plans"][0]["active"] is False
    assert second["dca_plans"][0]["frequency"] == {"schema_version": 1, "kind": "WEEKLY"}
    assert DCAPlanRevision.objects.count() == 2 and CoreAudit.objects.count() == 4
    assert current_activation().strategy_version_id == initial and StrategyVersion.objects.count() == 1
    assert list(StrategyParameter.objects.values_list("id", "canonical_value")) == parameters
    tables = set(connection.introspection.table_names())
    assert {t for t in tables if t.startswith("accounts_")} == {"accounts_fundinstrument", "accounts_holding",
        "accounts_holdingrevision", "accounts_dcaplan", "accounts_dcaplanrevision", "accounts_accountconfirmation",
        "accounts_bondinstrument", "accounts_bondholding", "accounts_bondholdingrevision",
        "accounts_cashposition", "accounts_cashpositionrevision"}
    quote_tables = {"market_bondquotesnapshot", "market_bondquoteside", "market_bondquotepublication",
        "market_bondquotecurrent", "market_bondquoterefreshstate"}
    assert {t for t in tables if t.startswith("market_bondquote")} == quote_tables
    assert not any(any(word in table.lower() for word in ("order", "fill", "transaction", "navobservation",
        "bondquote", "marketobservation", "cashflow", "calculator")) for table in tables - quote_tables)


def test_dca_linear_chain_and_raw_integer_guards(strategy_browser):
    from pam.accounts.models import DCAPlanRevision
    first, _ = accept(strategy_browser, candidate())
    root = DCAPlanRevision.objects.get()
    value, bases = revise(first, dca=True)
    second, _ = accept(strategy_browser, value, bases, key="dca-revise")
    current = DCAPlanRevision.objects.get(pk=second["dca_plans"][0]["revision_id"])
    other, _ = accept(strategy_browser, candidate(code="SYNTH-B"), key="second-fund")
    other_revision = DCAPlanRevision.objects.get(pk=other["dca_plans"][0]["revision_id"])
    identity = uuid4().hex
    mutations = [(root, {"revision_id": uuid4().hex}), (current, {"revision_id": uuid4().hex}),
        (other_revision, {"revision_id": uuid4().hex, "previous_revision_id": root.pk.hex}),
        (current, {"revision_id": identity, "previous_revision_id": identity}),
        (root, {"revision_id": uuid4().hex, "amount_minor": 1.5})]
    for row, change in mutations:
        with pytest.raises(IntegrityError):
            raw_clone("accounts_dcaplanrevision", "revision_id", row.pk, **change)
    values = {f.attname: getattr(root, f.attname) for f in root._meta.concrete_fields}
    values.update(revision_id=uuid4(), amount_minor=1.5)
    with pytest.raises(ValidationError, match="Exact"):
        DCAPlanRevision.objects.create(**values)
    assert DCAPlanRevision.objects.count() == 3


def test_audit_contains_only_old_new_refs_and_real_confirmation_and_challenge(strategy_browser):
    from pam.core.models import CoreAudit
    from pam.core.audit import AuditChange
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, cost="2000")
    second, binding = accept(strategy_browser, value, bases, key="high-audit")
    audits = [AuditChange.from_json(row.payload) for row in CoreAudit.objects.order_by("created_at")]
    assert len(audits) == 3
    changed = next(a for a in audits if a.operation == "REVISE")
    assert str(changed.old_revision.id) == first["holdings"][0]["revision_id"]
    assert str(changed.new_revision.id) == second["holdings"][0]["revision_id"]
    assert str(changed.confirmation.id) == second["id"] and str(changed.challenge.id) == binding["preview_id"]
    for row in CoreAudit.objects.all():
        assert not any(word in row.payload for word in ("total_cost", "units_scaled", "amount_minor", "fund_code", "password"))
