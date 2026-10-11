"""Exact value, identity and chronology contracts; no business scales chosen."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from uuid import UUID, uuid4

import pytest


@pytest.fixture
def values():
    from pam.core import values
    return values


@pytest.mark.parametrize("text,integer,canonical", [
    ("123.4500", 12345, "123.45"), ("-123.45", -12345, "-123.45"),
    ("-0.00", 0, "0"), ("1E+2", 10000, "100"),
    ("92233720368547758.07", 9223372036854775807, "92233720368547758.07"),
    ("-92233720368547758.08", -9223372036854775808, "-92233720368547758.08"),
])
def test_exact_currency_roundtrip(values, text, integer, canonical):
    unit = values.ValueUnit.currency("CNY", minor_unit_scale=2)
    value = values.DecimalValue(text, unit)
    scaled = value.to_scaled()
    assert scaled.integer == integer
    assert scaled.to_decimal().canonical == canonical
    assert scaled.to_decimal().value == Decimal(text)


@pytest.mark.parametrize("text", ["0.001", "NaN", "sNaN", "Infinity", "-Infinity",
                                     "92233720368547758.08", "-92233720368547758.09", "1E+999999"])
def test_precision_nonfinite_and_overflow_rejected(values, text):
    with pytest.raises(ValueError):
        values.DecimalValue(text, values.ValueUnit.currency("CNY", minor_unit_scale=2)).to_scaled()


@pytest.mark.parametrize("value", [1.2, True, None, "", " 1.20 ", "1_000"])
def test_non_decimal_inputs_rejected(values, value):
    with pytest.raises((TypeError, ValueError)):
        values.DecimalValue(value, values.ValueUnit("quantity", 4))


def test_scale_unit_and_decimal_context_independence(values):
    unit = values.ValueUnit("nav", 8)
    with localcontext() as context:
        context.prec = 3
        value = values.DecimalValue("123456789.12345678", unit)
        assert value.to_scaled().integer == 12345678912345678
        assert value.canonical == "123456789.12345678"
    assert values.DecimalValue("0.125", values.ValueUnit.fraction(6)).to_scaled().integer == 125000
    with pytest.raises(ValueError):
        value.require_unit(values.ValueUnit("quantity", 8))
    with pytest.raises(ValueError):
        values.ValueUnit("percent", 4)
    for scale in [-1, 19, True]:
        with pytest.raises(ValueError):
            values.ValueUnit("nav", scale)
    for integer in [2**63, -(2**63)-1, True, 1.2]:
        with pytest.raises((TypeError, ValueError)):
            values.ScaledInteger(integer, unit)


def test_business_date_is_explicit_and_distinct_from_timestamp(values):
    business = values.BusinessDate(date(2026, 9, 30), "exchange_calendar_v1", "Asia/Shanghai")
    assert business.to_dict() == {"as_of_date": "2026-09-30", "calendar_id": "exchange_calendar_v1",
                                  "source_timezone": "Asia/Shanghai"}
    created = datetime(2026, 10, 1, tzinfo=timezone.utc)
    assert values.require_utc(created) == created
    assert business.as_of_date != created.date()
    for bad in [created, "2026-09-30"]:
        with pytest.raises((TypeError, ValueError)):
            values.BusinessDate(bad)
    for bad in [datetime(2026, 10, 1), datetime(2026, 10, 1, tzinfo=timezone(timedelta(hours=8))), date.today()]:
        with pytest.raises((TypeError, ValueError)):
            values.require_utc(bad)
    with pytest.raises(ValueError):
        values.BusinessDate(date(2026, 9, 30), source_timezone="unknown/timezone")


def test_typed_reference_validation_and_canonical_serialization():
    from pam.core.references import EntityRef, RevisionRef, SourceRef, EvidenceRef
    identity = UUID("b6de35d0-cf39-4d01-a9bc-dc622ea26cda")
    assert EntityRef("synthetic_entity", identity, 2).to_dict() == {
        "entity_type": "synthetic_entity", "id": str(identity), "version": 2}
    assert RevisionRef("synthetic_revision", identity).id == identity
    assert SourceRef("market_source", identity).to_dict()["entity_type"] == "market_source"
    assert EvidenceRef("raw_market_evidence", identity, 1).version == 1
    for cls, kind in [(SourceRef, "holding"), (EvidenceRef, "market_source"), (RevisionRef, "entity")]:
        with pytest.raises(ValueError):
            cls(kind, identity)
    for kind in ["", "UPPER", "bad kind", "password", "session_token"]:
        with pytest.raises(ValueError):
            EntityRef(kind, identity)
    for bad_id in ["invalid", str(identity), 1, UUID(int=0)]:
        with pytest.raises((TypeError, ValueError)):
            EntityRef("synthetic_entity", bad_id)
    for version in [0, -1, True, "2"]:
        with pytest.raises((TypeError, ValueError)):
            EntityRef("synthetic_entity", identity, version)


def test_confirmation_and_amendment_protocols_have_separate_dates():
    from pam.core.references import EntityRef, SourceRef
    from pam.core.revision import ConfirmationReference, AmendmentReference
    from pam.core.values import BusinessDate
    entity = EntityRef("synthetic_entity", uuid4())
    now = datetime(2026, 10, 1, tzinfo=timezone.utc)
    business = BusinessDate(date(2026, 9, 30))
    confirmation = ConfirmationReference(uuid4(), "synthetic", "module", business, now,
                                         "USER_MANUAL", "a" * 64, entity)
    assert confirmation.to_dict()["as_of"]["as_of_date"] == "2026-09-30"
    assert confirmation.to_dict()["confirmed_at"] == "2026-10-01T00:00:00Z"
    amendment = AmendmentReference(uuid4(), entity, now, EntityRef("correction_run", uuid4()))
    assert amendment.to_dict()["schema_version"] == 1
    assert amendment.previous_amendment is None
    with pytest.raises(ValueError):
        ConfirmationReference(uuid4(), "synthetic", "module", business, now, "UNKNOWN", "a" * 64, entity)
    with pytest.raises(ValueError):
        ConfirmationReference(uuid4(), "synthetic", "module", business, now, "USER_CARRY_FORWARD_CONFIRMATION",
                              "a" * 64, entity)
    with pytest.raises(ValueError):
        ConfirmationReference(uuid4(), "synthetic", "module", business, now, "USER_MANUAL", "bad", entity)
    with pytest.raises(ValueError):
        AmendmentReference(uuid4(), entity, now.replace(tzinfo=None), EntityRef("correction_run", uuid4()))


def test_confirmation_can_reference_existing_django_auth_owner_identity():
    from pam.core.references import AuthUserRef
    from pam.core.revision import ConfirmationReference
    from pam.core.values import BusinessDate
    owner = AuthUserRef(7)
    confirmation = ConfirmationReference(uuid4(), "synthetic", "module", BusinessDate(date(2026, 9, 30)),
                                         datetime(2026, 10, 1, tzinfo=timezone.utc), "USER_MANUAL", "a" * 64, owner)
    assert confirmation.to_dict()["actor"] == {"entity_type": "auth_user", "id": 7, "version": None}
    for invalid in [0, -1, True, "7", uuid4()]:
        with pytest.raises(ValueError):
            AuthUserRef(invalid)


def test_audit_serialization_is_versioned_bounded_and_reference_only():
    from pam.core.audit import AuditChange
    from pam.core.references import EntityRef, RevisionRef
    entity = EntityRef("synthetic_entity", UUID("b6de35d0-cf39-4d01-a9bc-dc622ea26cda"))
    revision = RevisionRef("synthetic_revision", UUID("e6de35d0-cf39-4d01-a9bc-dc622ea26cda"))
    change = AuditChange(entity, None, revision, datetime(2026, 10, 1, tzinfo=timezone.utc), "CREATE")
    serialized = change.canonical_json()
    assert serialized.startswith('{"challenge":null,"confirmation":null,"entity":')
    assert AuditChange.from_json(serialized) == change
    assert '"schema_version":1' in serialized
    for bad in [serialized.replace('"schema_version":1', '"schema_version":2'),
                serialized[:-1] + ',"password":"private"}', " " * 4097,
                serialized.replace('"CREATE"', '"BUY"')]:
        with pytest.raises(ValueError):
            AuditChange.from_json(bad)
