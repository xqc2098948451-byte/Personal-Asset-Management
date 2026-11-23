"""Two actual SQLite connections and injected failures after actual writes."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from uuid import uuid4
import pytest
from django.core.exceptions import ValidationError
from django.db import connection, connections, IntegrityError
from tests.account_fixtures import commit_body
from tests.bond_fixtures import candidate, converted, direct, revise
from tests.database.test_account_atomicity import service_commit, service_preview
from tests.database.test_account_invariants import raw_clone


def counts():
    from pam.accounts.models import AccountConfirmation, BondInstrument, BondHolding, BondHoldingRevision
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    return tuple(m.objects.count() for m in (BondInstrument, BondHolding, BondHoldingRevision, AccountConfirmation, CoreAudit)) + (read_generation(),)


def test_persistent_idempotency_conflict_consumption_and_historical_replay(strategy_owner):
    from pam.accounts.confirmation import ARCHIVE, serialize_confirmation
    from pam.accounts.errors import ConfirmationError
    binding = service_preview(strategy_owner, candidate(quantity=converted("0", "500", "0"), cost="0"))
    other = service_preview(strategy_owner, candidate(code="SYNTH-BOND-B"))
    accepted = service_commit(strategy_owner, binding)
    original = serialize_confirmation(accepted.confirmation)
    before = counts()
    replay = service_commit(strategy_owner, binding)
    assert replay.replayed and replay.confirmation.pk == accepted.confirmation.pk and counts() == before
    with pytest.raises(ConfirmationError, match="IDEMPOTENCY_CONFLICT"):
        service_commit(strategy_owner, other)
    with pytest.raises(ConfirmationError, match="PREVIEW_CONSUMED"):
        service_commit(strategy_owner, binding, "other-key")
    value, bases = revise(original)
    value["changes"] = [{"operation": "ARCHIVE", "holding_id": original["holdings"][0]["holding_id"]}]
    archive = service_preview(strategy_owner, value, bases, ARCHIVE)
    service_commit(strategy_owner, archive, "archive", ARCHIVE)
    assert serialize_confirmation(service_commit(strategy_owner, binding).confirmation) == original


@pytest.mark.parametrize("scenario", ["same_key", "same_preview", "two_tabs"])
def test_real_connection_race_has_one_confirmation_and_bump(strategy_owner, scenario):
    from pam.accounts.confirmation import serialize_confirmation
    from pam.accounts.errors import ConfirmationError
    from pam.core.errors import PersistenceError
    if scenario == "two_tabs":
        first = service_commit(strategy_owner, service_preview(strategy_owner, candidate())).confirmation
        value, bases = revise(serialize_confirmation(first), quantity=direct("2500"), cost="2000")
        a, b = (service_preview(strategy_owner, value, bases) for _ in range(2))
    else:
        a = b = service_preview(strategy_owner, candidate())
    before = counts()
    gate, database = Barrier(2), connection.settings_dict["NAME"]
    def worker(binding, key):
        conn = connections["default"]
        conn.close()
        conn.settings_dict["NAME"] = database
        try:
            gate.wait(timeout=10)
            try:
                result = service_commit(strategy_owner, deepcopy(binding), key)
                return str(result.confirmation.pk), result.replayed
            except (ConfirmationError, PersistenceError) as exc:
                return exc.code, None
        finally:
            conn.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker, a, "race"), pool.submit(worker, b, "race" if scenario == "same_key" else "race-2")]
        results = [f.result(timeout=20) for f in futures]
    after = counts()
    assert after[2:] == tuple(v+1 for v in before[2:])
    if scenario == "same_key":
        assert results[0][0] == results[1][0] and sorted(r[1] for r in results) == [False, True]
    else:
        assert [r[1] for r in results].count(False) == 1
        assert any(r[0] == ("STALE_REVISION" if scenario == "two_tabs" else "PREVIEW_CONSUMED") for r in results)


@pytest.mark.parametrize("stage", ["confirmation", "instrument", "holding", "revision", "audit", "generation", "before_commit"])
def test_each_failed_write_rolls_back_and_valid_retry_succeeds(strategy_owner, monkeypatch, stage):
    from pam.accounts import confirmation, models
    from pam.core.models import CoreAudit
    binding = service_preview(strategy_owner, candidate(quantity=converted()))
    before = counts()
    with monkeypatch.context() as patch:
        model = {"confirmation": models.AccountConfirmation, "instrument": models.BondInstrument,
            "holding": models.BondHolding, "revision": models.BondHoldingRevision, "audit": CoreAudit}.get(stage)
        if model:
            original = model.save
            def fail(self, *args, **kwargs):
                original(self, *args, **kwargs)
                raise RuntimeError("synthetic failure")
            patch.setattr(model, "save", fail)
        elif stage == "generation":
            original = confirmation.bump_generation
            def fail(*args, **kwargs):
                original(*args, **kwargs)
                raise RuntimeError("synthetic failure")
            patch.setattr(confirmation, "bump_generation", fail)
        else:
            original = confirmation.run_short_write
            def fail(callback, **kwargs):
                def mutate():
                    callback()
                    raise RuntimeError("synthetic failure")
                return original(mutate, **kwargs)
            patch.setattr(confirmation, "run_short_write", fail)
        with pytest.raises(RuntimeError, match="synthetic failure"):
            service_commit(strategy_owner, binding)
    assert counts() == before
    assert not service_commit(strategy_owner, binding).replayed
    assert counts() == (1, 1, 1, 1, 1, 1)


def test_archive_state_failure_and_history_are_atomic(strategy_owner, monkeypatch):
    from pam.accounts.confirmation import ARCHIVE, serialize_confirmation
    from pam.accounts.models import BondHolding, BondHoldingRevision, BondInstrument
    from pam.core.errors import ImmutableRecord
    from django.db.models.query import QuerySet
    first = service_commit(strategy_owner, service_preview(strategy_owner, candidate(quantity=converted("0", "500", "0"), cost="0")))
    value, bases = revise(serialize_confirmation(first.confirmation))
    identity = value["changes"][0]["holding_id"]
    value["changes"] = [{"operation": "ARCHIVE", "holding_id": identity}]
    binding = service_preview(strategy_owner, value, bases, ARCHIVE)
    before = counts()
    original = QuerySet.update
    def fail(self, **kwargs):
        result = original(self, **kwargs)
        if self.model is BondHolding and "archived_at" in kwargs:
            raise RuntimeError("synthetic archive failure")
        return result
    with monkeypatch.context() as patch:
        patch.setattr(QuerySet, "update", fail)
        with pytest.raises(RuntimeError):
            service_commit(strategy_owner, binding, "archive", ARCHIVE)
    assert counts() == before and BondHolding.objects.get().archived_at is None
    service_commit(strategy_owner, binding, "archive", ARCHIVE)
    assert counts() == (1, 1, 2, 2, 2, 2)
    assert BondHolding.objects.get().archived_at is not None and BondInstrument.objects.count() == 1
    assert BondHoldingRevision.objects.get(operation="ARCHIVE").unit_source_confirmation_id == first.confirmation.pk
    with pytest.raises(ImmutableRecord):
        BondHolding.objects.get().delete()
    with pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("UPDATE accounts_bondholding SET archived_at=NULL")


def test_bond_identity_revision_chain_and_raw_integer_guards(strategy_owner):
    from pam.accounts.confirmation import serialize_confirmation
    from pam.accounts.models import BondHoldingRevision, BondHolding, BondInstrument
    from pam.core.errors import ImmutableRecord
    from django.db.models.deletion import ProtectedError
    first = service_commit(strategy_owner, service_preview(strategy_owner, candidate(quantity=converted())))
    root = BondHoldingRevision.objects.get()
    value, bases = revise(serialize_confirmation(first.confirmation), quantity=converted("5", "500", "2500"))
    service_commit(strategy_owner, service_preview(strategy_owner, value, bases), "revise")
    current = BondHoldingRevision.objects.get(previous_revision=root)
    other = service_commit(strategy_owner, service_preview(strategy_owner, candidate(code="SYNTH-BOND-B")), "other")
    other_root = BondHoldingRevision.objects.get(confirmation=other.confirmation)
    self_id = uuid4().hex
    invalid = [(root, {"revision_id": uuid4().hex}), (current, {"revision_id": uuid4().hex}),
        (other_root, {"revision_id": uuid4().hex, "previous_revision_id": root.pk.hex, "operation": "REVISE"}),
        (current, {"revision_id": self_id, "previous_revision_id": self_id})]
    for row, changes in invalid:
        with pytest.raises(IntegrityError):
            raw_clone("accounts_bondholdingrevision", "revision_id", row.pk, **changes)
    for model in (BondInstrument, BondHoldingRevision):
        row = model.objects.first()
        with pytest.raises(ImmutableRecord):
            row.save()
        for sql in (f'UPDATE {model._meta.db_table} SET {model._meta.pk.column}={model._meta.pk.column}',
            f'DELETE FROM {model._meta.db_table}', f'INSERT OR REPLACE INTO {model._meta.db_table} SELECT * FROM {model._meta.db_table}'):
            with pytest.raises(IntegrityError):
                with connection.cursor() as cursor:
                    cursor.execute(sql)
    for sql in ("DELETE FROM accounts_bondholding", "UPDATE accounts_bondholding SET archived_at=CURRENT_TIMESTAMP",
        "UPDATE accounts_bondholding SET instrument_id='00000000000000000000000000000001'",
        "UPDATE accounts_bondholding SET owner_id=999", "INSERT OR REPLACE INTO accounts_bondholding SELECT * FROM accounts_bondholding"):
        with pytest.raises(IntegrityError):
            with connection.cursor() as cursor:
                cursor.execute(sql)
    with pytest.raises(ProtectedError):
        strategy_owner.delete()
    for field in ("face_amount_minor", "original_units_scaled", "face_value_per_unit_minor", "total_cost_minor"):
        values = {f.attname: getattr(current, f.attname) for f in current._meta.concrete_fields}
        values.update(revision_id=uuid4(), previous_revision_id=current.pk, **{field: 1.5})
        with pytest.raises(ValidationError):
            BondHoldingRevision.objects.create(**values)


@pytest.mark.parametrize("units,per,face", [("1", "92233720368547758.07", "92233720368547758.07"),
    ("9223372036854.775807", "10000", "92233720368547758.07"),
    ("0.000001", "10000", "0.01"), ("9223372036854", "1", "9223372036854")])
def test_large_exact_conversion_survives_sqlite_without_real(strategy_owner, units, per, face):
    from pam.accounts.models import BondHoldingRevision
    service_commit(strategy_owner, service_preview(strategy_owner, candidate(quantity=converted(units, per, face))))
    with connection.cursor() as cursor:
        cursor.execute("SELECT typeof(face_amount_minor),typeof(original_units_scaled),typeof(face_value_per_unit_minor) FROM accounts_bondholdingrevision")
        assert cursor.fetchone() == ("integer", "integer", "integer")
    from decimal import Decimal
    assert BondHoldingRevision.objects.get().face_amount_minor == int(Decimal(face)*100)


def test_raw_quantity_conversion_and_source_guards_reject_invalid_then_accept_exact(strategy_owner):
    from pam.accounts.models import BondHoldingRevision
    first = service_commit(strategy_owner, service_preview(strategy_owner, candidate(quantity=converted())))
    root = BondHoldingRevision.objects.get()
    second = service_commit(strategy_owner, service_preview(strategy_owner, candidate(code="SYNTH-BOND-B")), "second")
    common = {"previous_revision_id": root.pk.hex, "confirmation_id": second.confirmation.pk.hex,
        "created_at": second.confirmation.confirmed_at.replace(tzinfo=None), "as_of_date": second.confirmation.as_of_date,
        "operation": "REVISE", "unit_source_confirmation_id": second.confirmation.pk.hex}
    invalid = [{"face_amount_minor": 25000}, {"face_amount_minor": -1}, {"face_amount_minor": 1.5},
        {"total_cost_minor": -1}, {"total_cost_minor": 1.5}, {"original_units_scaled": 2.5},
        {"original_units_scaled": -1}, {"face_value_per_unit_minor": 500.5}, {"unit_source_confirmation_id": None},
        {"unit_source_kind": "OFFICIAL"}, {"quantity_basis": "DIRECT_FACE_AMOUNT"},
        {"original_units_scaled": 1, "face_value_per_unit_minor": 100, "face_amount_minor": 0},
        {"original_units_scaled": 9223372036854775807, "face_value_per_unit_minor": 9223372036854775807, "face_amount_minor": 1}]
    for changes in invalid:
        values = {**common, **changes, "revision_id": uuid4().hex}
        with pytest.raises(IntegrityError):
            raw_clone("accounts_bondholdingrevision", "revision_id", root.pk, **values)
    assert BondHoldingRevision.objects.count() == 2
    valid_id = uuid4()
    raw_clone("accounts_bondholdingrevision", "revision_id", root.pk, **common, revision_id=valid_id.hex)
    assert BondHoldingRevision.objects.get(pk=valid_id).face_amount_minor == 125000
