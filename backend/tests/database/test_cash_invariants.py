"""Cash identity and accepted history contracts, including raw SQLite bypasses."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from tests.database.test_account_invariants import raw_clone


def cash_models():
    from pam.accounts import models
    assert hasattr(models, "CashPosition"), "CashPosition identity is missing"
    assert hasattr(models, "CashPositionRevision"), "CashPositionRevision history is missing"
    return models.CashPosition, models.CashPositionRevision


def confirmation(owner, *, module="cash", as_of=date(2026, 9, 30), **changes):
    from pam.accounts.models import AccountConfirmation
    from pam.core.transactions import bump_generation, read_generation
    values = dict(owner=owner, module=module, period="2026-09", as_of_date=as_of,
        source_kind="USER_MANUAL", content_hash="a" * 64, request_hash="b" * 64,
        preview_id=uuid4(), idempotency_key="cash-db-" + uuid4().hex,
        published_generation=bump_generation(read_generation()), purpose="MANUAL_CONFIRMATION_V1")
    values.update(changes)
    return AccountConfirmation.objects.create(**values)


def create_revision(position, accepted, *, previous=None, **changes):
    _, model = cash_models()
    values = dict(position=position, confirmation=accepted, logical_entity_type="cash_position",
        logical_entity_id=position.id, previous_revision=previous, amount_minor=0, currency="CNY",
        cash_kind=position.cash_kind, storage_label=None, intended_asset_class=None, intended_equity_bucket=None, as_of_date=accepted.as_of_date,
        created_at=accepted.confirmed_at, source_timezone="Asia/Shanghai", operation="REVISE" if previous else "CREATE")
    values.update(changes)
    return model.objects.create(**values)


def test_cash_tables_are_created_by_forward_migrations(db):
    tables = set(connection.introspection.table_names())
    assert {"accounts_cashposition", "accounts_cashpositionrevision"} <= tables


def test_three_distinct_cash_kinds_coexist_with_zero_and_int64_max(owner):
    model, revisions = cash_models()
    accepted = confirmation(owner)
    for kind, amount in (("EMERGENCY", 0), ("INVESTMENT", 9223372036854775807), ("PENDING_ALLOCATION", 2000000)):
        position = model.objects.create(owner=owner, cash_kind=kind)
        current = create_revision(position, accepted, amount_minor=amount,
            **({"intended_asset_class": "equity", "intended_equity_bucket": "nasdaq100"} if kind == "PENDING_ALLOCATION" else {}))
        assert current.amount_minor == amount and current.currency == "CNY"
        assert position.reference.entity_type == "cash_position"
        assert current.reference.entity_type == "cash_position_revision"
    with connection.cursor() as cursor:
        cursor.execute("SELECT typeof(amount_minor) FROM accounts_cashpositionrevision")
        assert cursor.fetchall() == [("integer",)] * 3
    assert model.objects.count() == revisions.objects.count() == 3


@pytest.mark.parametrize("kind", ["EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION"])
def test_duplicate_owner_cash_kind_is_allowed_for_distinct_accounts(owner, kind):
    model, _ = cash_models()
    position = model.objects.create(owner=owner, cash_kind=kind)
    other = model.objects.create(owner=owner, cash_kind=kind)
    assert other.pk != position.pk
    assert model.objects.filter(owner=owner, cash_kind=kind).count() == 2


def test_revision_category_can_change_while_identity_and_history_stay_immutable(owner):
    model, revisions = cash_models()
    position = model.objects.create(owner=owner, cash_kind="EMERGENCY")
    original = create_revision(position, confirmation(owner), amount_minor=10000)
    revised = create_revision(position, confirmation(owner), previous=original,
        cash_kind="INVESTMENT", storage_label="招商银行活期", amount_minor=12000)
    original.refresh_from_db()
    assert position.cash_kind == original.cash_kind == "EMERGENCY"
    assert revised.cash_kind == "INVESTMENT"
    assert revised.storage_label == "招商银行活期"
    assert revisions.objects.count() == 2
    with transaction.atomic(), pytest.raises(IntegrityError):
        with connection.cursor() as cursor:
            cursor.execute("UPDATE accounts_cashpositionrevision SET cash_kind='INVESTMENT' WHERE revision_id=?",
                [original.pk.hex])


def test_fixed_expense_and_free_text_purpose_survive_revision_with_sql_length_guard(owner):
    model, revisions = cash_models()
    position = model.objects.create(owner=owner, cash_kind="FIXED_EXPENSE")
    original = create_revision(position, confirmation(owner), amount_minor=250000,
        planned_use="房租、水电")
    revised = create_revision(position, confirmation(owner), previous=original,
        amount_minor=260000, planned_use="房租、水电、物业费")
    assert revised.planned_use == "房租、水电、物业费"
    assert revisions.objects.count() == 2

    accepted = confirmation(owner)
    with transaction.atomic(), pytest.raises(IntegrityError):
        raw_clone("accounts_cashpositionrevision", "revision_id", revised.pk,
            revision_id=uuid4().hex, previous_revision_id=revised.pk.hex,
            confirmation_id=accepted.id.hex,
            created_at=accepted.confirmed_at.replace(tzinfo=None),
            planned_use="x" * 161)


@pytest.mark.parametrize("kind", ["PENDING", "CASH", "emergency", ""])
def test_cash_kind_is_closed_in_orm_and_sql(owner, kind):
    model, _ = cash_models()
    position = model.objects.create(owner=owner, cash_kind="EMERGENCY")
    with pytest.raises(ValidationError):
        model.objects.create(owner=owner, cash_kind=kind)
    with transaction.atomic(), pytest.raises(IntegrityError):
        raw_clone("accounts_cashposition", "id", position.id, id=uuid4().hex, cash_kind=kind)


def test_identity_and_revision_are_immutable_and_no_history_can_be_deleted(owner):
    from pam.core.errors import ImmutableRecord
    from django.db.models.deletion import ProtectedError
    model, revisions = cash_models()
    accepted = confirmation(owner)
    position = model.objects.create(owner=owner, cash_kind="EMERGENCY")
    create_revision(position, accepted)
    for cls in (model, revisions):
        row = cls.objects.get()
        for operation in (row.save, row.delete, cls.objects.all().delete):
            with pytest.raises(ImmutableRecord):
                operation()
        table, key = cls._meta.db_table, cls._meta.pk.column
        for sql in (f'UPDATE "{table}" SET "{key}"="{key}"', f'DELETE FROM "{table}"',
                    f'INSERT OR REPLACE INTO "{table}" SELECT * FROM "{table}"'):
            with transaction.atomic(), pytest.raises(IntegrityError):
                with connection.cursor() as cursor:
                    cursor.execute(sql)
    position.cash_kind = "INVESTMENT"
    with pytest.raises(ImmutableRecord):
        position.save()
    with pytest.raises(ProtectedError):
        owner.delete()
    with pytest.raises(ImmutableRecord):
        accepted.delete()


@pytest.mark.parametrize("amount", [-1, 1.5, True, float("nan"), float("inf"), 9223372036854775808])
def test_orm_amount_rejects_lossy_or_out_of_range_values_before_coercion(owner, amount):
    model, _ = cash_models()
    position = model.objects.create(owner=owner, cash_kind="EMERGENCY")
    with pytest.raises((ValidationError, ValueError, TypeError), match="[Ee]xact|[Ii]nteger|[Ff]loat"):
        create_revision(position, confirmation(owner), amount_minor=amount)


@pytest.mark.parametrize("kind,asset,bucket,valid", [
    ("EMERGENCY", None, None, True), ("INVESTMENT", None, None, True),
    ("PENDING_ALLOCATION", None, None, True),
    ("PENDING_ALLOCATION", "equity", "sp500", True),
    ("PENDING_ALLOCATION", "equity", "nasdaq100", True),
    ("PENDING_ALLOCATION", "equity", "china_low_vol_dividend", True),
    ("PENDING_ALLOCATION", "bond", None, True), ("PENDING_ALLOCATION", "gold", None, True),
    ("EMERGENCY", "bond", None, False), ("INVESTMENT", "gold", None, False),
    ("PENDING_ALLOCATION", "equity", None, False), ("PENDING_ALLOCATION", "equity", "unknown", False),
    ("PENDING_ALLOCATION", "bond", "sp500", False), ("PENDING_ALLOCATION", "gold", "nasdaq100", False),
    ("PENDING_ALLOCATION", "cash", None, False), ("PENDING_ALLOCATION", None, "sp500", False),
])
def test_intended_asset_is_typed_and_exclusive_to_pending_in_orm_and_sql(owner, kind, asset, bucket, valid):
    model, revisions = cash_models()
    position = model.objects.create(owner=owner, cash_kind=kind)
    accepted = confirmation(owner)
    kwargs = dict(intended_asset_class=asset, intended_equity_bucket=bucket)
    if valid:
        create_revision(position, accepted, **kwargs)
        assert revisions.objects.get().intended_asset_class == asset
    else:
        with pytest.raises(ValidationError):
            create_revision(position, accepted, **kwargs)
        root = create_revision(position, accepted)
        next_confirmation = confirmation(owner)
        with transaction.atomic(), pytest.raises(IntegrityError):
            raw_clone("accounts_cashpositionrevision", "revision_id", root.pk, revision_id=uuid4().hex,
                previous_revision_id=root.pk.hex, operation="REVISE", confirmation_id=next_confirmation.id.hex,
                created_at=next_confirmation.confirmed_at.replace(tzinfo=None), **kwargs)


@pytest.mark.parametrize("changes", [
    {"amount_minor": -1}, {"amount_minor": 1.5}, {"amount_minor": "9223372036854775808"},
    {"currency": "USD"}, {"currency": "JPY"}, {"operation": "ARCHIVE"},
    {"logical_entity_type": "holding"}, {"logical_entity_id": "f" * 32},
    {"as_of_date": None}, {"as_of_date": "2026-09-29"}, {"created_at": "2000-01-01 00:00:00"},
    {"source_timezone": "UTC"}, {"calendar_id": "synthetic"},
    {"source_reference": "{}"}, {"evidence_reference": "{}"},
])
def test_raw_revision_rejects_invalid_exact_values_and_confirmation_metadata(owner, changes):
    model, _ = cash_models()
    position = model.objects.create(owner=owner, cash_kind="EMERGENCY")
    root = create_revision(position, confirmation(owner))
    accepted = confirmation(owner)
    values = dict(revision_id=uuid4().hex, previous_revision_id=root.pk.hex, operation="REVISE",
        confirmation_id=accepted.id.hex, created_at=accepted.confirmed_at.replace(tzinfo=None))
    values.update(changes)
    with transaction.atomic(), pytest.raises(IntegrityError):
        raw_clone("accounts_cashpositionrevision", "revision_id", root.pk, **values)


def test_cash_chain_rejects_second_root_branch_cross_position_self_and_wrong_confirmation(owner):
    model, revisions = cash_models()
    position = model.objects.create(owner=owner, cash_kind="EMERGENCY")
    root = create_revision(position, confirmation(owner))
    accepted = confirmation(owner)
    current = create_revision(position, accepted, previous=root, amount_minor=100)
    other_position = model.objects.create(owner=owner, cash_kind="INVESTMENT")
    other = create_revision(other_position, accepted)
    wrong_module = confirmation(owner, module="bond")
    from django.contrib.auth import get_user_model
    alien = get_user_model().objects.create(username="alien")
    wrong_owner = confirmation(alien)
    identity = uuid4().hex
    invalid = [
        (root, {"revision_id": uuid4().hex}), (current, {"revision_id": uuid4().hex}),
        (other, {"revision_id": uuid4().hex, "operation": "REVISE", "previous_revision_id": root.pk.hex}),
        (current, {"revision_id": identity, "previous_revision_id": identity}),
        (current, {"revision_id": uuid4().hex, "previous_revision_id": current.pk.hex}),
    ]
    for rejected in (wrong_module, wrong_owner):
        invalid.append((current, {"revision_id": uuid4().hex, "previous_revision_id": current.pk.hex,
            "confirmation_id": rejected.pk.hex, "created_at": rejected.confirmed_at.replace(tzinfo=None)}))
    for row, changes in invalid:
        with transaction.atomic(), pytest.raises(IntegrityError):
            raw_clone("accounts_cashpositionrevision", "revision_id", row.pk, **changes)
    assert revisions.objects.count() == 3


def test_orm_confirmation_metadata_must_match_cash_identity(owner):
    model, _ = cash_models()
    position = model.objects.create(owner=owner, cash_kind="PENDING_ALLOCATION")
    accepted = confirmation(owner)
    for changes in ({"currency": "USD"}, {"operation": "ARCHIVE"},
        {"as_of_date": date(2026, 9, 29)}, {"created_at": accepted.confirmed_at + timedelta(seconds=1)},
        {"calendar_id": "synthetic"}, {"source_timezone": "UTC"}):
        with pytest.raises(ValidationError):
            create_revision(position, accepted, **changes)
    root = create_revision(position, accepted)
    with pytest.raises(ValidationError):
        create_revision(position, accepted, previous=root)
    with pytest.raises(ValidationError):
        create_revision(position, confirmation(owner, module="bond"), previous=root)
    from django.contrib.auth import get_user_model
    alien = get_user_model().objects.create(username="alien")
    with pytest.raises(ValidationError):
        create_revision(position, confirmation(alien), previous=root)


def test_cash_confirmation_has_only_manual_purpose_in_orm_and_sql(owner):
    from pam.accounts.models import AccountConfirmation
    from pam.core.transactions import read_generation
    accepted = confirmation(owner)
    with pytest.raises(ValidationError):
        confirmation(owner, purpose="HOLDING_ARCHIVE_V1")
    with pytest.raises(IntegrityError), transaction.atomic():
        raw_clone("accounts_accountconfirmation", "id", accepted.id, id=uuid4().hex,
            preview_id=uuid4().hex, idempotency_key="cash-archive-" + uuid4().hex,
            published_generation=read_generation(),
            purpose="HOLDING_ARCHIVE_V1")
    assert AccountConfirmation.objects.filter(module="cash").count() == 1
