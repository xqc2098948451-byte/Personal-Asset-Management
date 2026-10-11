"""Catch fabricated units, source guessing, rounding and large-product loss."""
from copy import deepcopy
import pytest
from pam.accounts.errors import ConfirmationError
from tests.bond_fixtures import converted, direct


@pytest.mark.parametrize("value,want", [("0", "0"), ("1250.25", "1250.25"),
    ("92233720368547758.07", "92233720368547758.07")])
def test_direct_face_has_no_invented_units(value, want):
    from pam.accounts.bonds import quantity
    result = quantity(direct(value))
    assert result == {"basis": "DIRECT_FACE_AMOUNT", "face_amount": {"value": want, "unit": "CNY", "scale": 2}}


@pytest.mark.parametrize("units,per,face", [("2.5", "500", "1250"), ("0.125", "80", "10"),
    ("0", "73.25", "0"), ("10", "0", "0"), ("0.000001", "10000", "0.01"),
    ("1", "92233720368547758.07", "92233720368547758.07"),
    ("9223372036854.775807", "10000", "92233720368547758.07"),
    ("9223372036854.775807", "1", "9223372036854.775807")])
def test_conversion_is_exact_or_rejects_subcent(units, per, face):
    from pam.accounts.bonds import quantity
    value = converted(units, per, face)
    if face == "9223372036854.775807":
        with pytest.raises(ConfirmationError):
            quantity(value)
    else:
        result = quantity(value)
        assert result["face_amount"]["value"] == face
        assert result["original_units"]["value"] == units
        assert result["unit_source"] == {"kind": "USER_MANUAL"}


@pytest.mark.parametrize("field,bad", [("face_amount", -1), ("face_amount", 1.5),
    ("face_amount", "NaN"), ("face_amount", "Infinity"), ("face_amount", "-0.01"),
    ("face_amount", "0.001"), ("face_amount", "92233720368547758.08"), ("face_amount", "1e999999999999999999999"),
    ("original_units", 1.5), ("original_units", "NaN"), ("original_units", "-1"),
    ("original_units", "0.0000001"), ("original_units", "9223372036854.775808"),
    ("face_value_per_unit", 500.0), ("face_value_per_unit", "-1"),
    ("face_value_per_unit", "0.001"), ("face_value_per_unit", "92233720368547758.08")])
def test_invalid_exact_quantities_rejected(field, bad):
    from pam.accounts.bonds import quantity
    value = converted()
    value[field]["value"] = bad
    with pytest.raises(ConfirmationError):
        quantity(value)


@pytest.mark.parametrize("change", ["missing_source", "official", "public", "abc", "wrong_product", "missing_unit", "direct_fabrication"])
def test_source_and_closed_quantity_shapes(change):
    from pam.accounts.bonds import quantity
    value = converted()
    if change == "missing_source":
        del value["unit_source"]
    elif change in ("official", "public", "abc"):
        value["unit_source"]["kind"] = {"official": "OFFICIAL", "public": "PUBLIC_CONTRACT", "abc": "ABC_VERIFIED"}[change]
    elif change == "wrong_product":
        value["face_amount"]["value"] = "250"
    elif change == "missing_unit":
        del value["face_value_per_unit"]
    else:
        value["basis"] = "DIRECT_FACE_AMOUNT"
    with pytest.raises(ConfirmationError):
        quantity(value)


def test_conversion_rejects_subcent_product_without_rounding():
    from pam.accounts.bonds import quantity
    with pytest.raises(ConfirmationError):
        quantity(converted("0.000001", "1", "0"))
