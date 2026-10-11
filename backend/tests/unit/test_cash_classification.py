"""Synthetic cash schema boundaries; values are independent literal vectors."""
from copy import deepcopy
from uuid import uuid4
import pytest

from pam.accounts.errors import ConfirmationError
from pam.accounts.funds import normalize_candidate, normalize_bases


def cash_candidate(amount="20000", kind="PENDING_ALLOCATION", intended=None):
    return {"schema_version": 1, "module": "cash", "period": "2026-09", "as_of": "2026-09-30",
        "changes": [{"operation": "CREATE", "position_id": str(uuid4()), "cash_kind": kind,
            "amount": {"value": amount, "unit": "CNY", "scale": 2}, "currency": "CNY", "intended_asset": intended}],
        "carry_forward": [], "dca_changes": []}


@pytest.mark.parametrize("value,want", [("20000", "20000"), ("0", "0"), (0, "0"), (12, "12"),
    ("12.3400", "12.34"), ("92233720368547758.07", "92233720368547758.07")])
def test_cash_exact_money_is_canonical_without_rounding(value, want):
    normalized = normalize_candidate(cash_candidate(value))
    assert normalized["changes"][0]["amount"] == {"value": want, "unit": "CNY", "scale": 2}


@pytest.mark.parametrize("value", ["-0.01", 1.5, True, "NaN", "Infinity", "-Infinity",
    float("nan"), float("inf"), "0.001", "92233720368547758.08", "1e1000", None])
def test_cash_rejects_inexact_nonfinite_negative_or_overflow(value):
    with pytest.raises(ConfirmationError):
        normalize_candidate(cash_candidate(value))


@pytest.mark.parametrize("kind", ["EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION"])
def test_each_closed_cash_kind_accepts_zero(kind):
    result = normalize_candidate(cash_candidate("0", kind))
    assert result["changes"][0]["cash_kind"] == kind


@pytest.mark.parametrize("intended", [None,
    {"asset_class": "equity", "equity_bucket": "sp500"},
    {"asset_class": "equity", "equity_bucket": "nasdaq100"},
    {"asset_class": "equity", "equity_bucket": "china_low_vol_dividend"},
    {"asset_class": "bond", "equity_bucket": None}, {"asset_class": "gold", "equity_bucket": None}])
def test_pending_intended_asset_is_typed_optional_description(intended):
    assert normalize_candidate(cash_candidate(intended=intended))["changes"][0]["intended_asset"] == intended


@pytest.mark.parametrize("kind", ["EMERGENCY", "INVESTMENT"])
def test_nonpending_cash_cannot_claim_an_intended_asset(kind):
    with pytest.raises(ConfirmationError):
        normalize_candidate(cash_candidate(kind=kind, intended={"asset_class": "bond", "equity_bucket": None}))


@pytest.mark.parametrize("intended", [{"asset_class": "cash", "equity_bucket": None},
    {"asset_class": "equity", "equity_bucket": None}, {"asset_class": "equity", "equity_bucket": "unknown"},
    {"asset_class": "bond", "equity_bucket": "sp500"}, {"asset_class": "gold", "equity_bucket": "nasdaq100"},
    {"asset_class": "equity", "equity_bucket": "sp500", "fund_code": "SYNTH"},
    {"asset_class": "bond"}, "nasdaq100"])
def test_intended_asset_rejects_ambiguous_or_product_based_shapes(intended):
    with pytest.raises(ConfirmationError):
        normalize_candidate(cash_candidate(intended=intended))


@pytest.mark.parametrize("currency", ["USD", "JPY", "HKD", "", None, 1])
def test_cash_currency_does_not_guess_scale_or_fx(currency):
    candidate = cash_candidate()
    candidate["changes"][0]["currency"] = currency
    with pytest.raises(ConfirmationError):
        normalize_candidate(candidate)


def test_cash_revision_schema_uses_typed_bases_and_no_reclassification():
    candidate = cash_candidate()
    change = candidate["changes"][0]
    identity = change["position_id"]
    change["operation"] = "REVISE"
    del change["cash_kind"]
    assert normalize_candidate(candidate)["changes"] == [change]
    revision = str(uuid4())
    assert normalize_bases({identity: {"cash_revision": revision}}, 0, module="cash") == {identity: {"cash_revision": revision}}
    with pytest.raises(ConfirmationError):
        normalize_bases({identity: {"holding_revision": revision, "dca_revision": None}}, 0, module="cash")
    change["cash_kind"] = "INVESTMENT"
    with pytest.raises(ConfirmationError):
        normalize_candidate(candidate)


def test_cash_carry_has_no_fictitious_dca_flag():
    candidate = cash_candidate()
    selection = {"position_id": candidate["changes"][0]["position_id"], "confirmation_id": str(uuid4())}
    candidate.update(changes=[], carry_forward=[selection])
    assert normalize_candidate(candidate)["carry_forward"] == [selection]
    selection["include_dca"] = False
    with pytest.raises(ConfirmationError):
        normalize_candidate(candidate)


def test_duplicate_kind_and_identity_are_rejected_within_one_candidate():
    candidate = cash_candidate()
    duplicate = deepcopy(candidate["changes"][0])
    duplicate["position_id"] = str(uuid4())
    candidate["changes"].append(duplicate)
    with pytest.raises(ConfirmationError):
        normalize_candidate(candidate)
    duplicate["cash_kind"] = "EMERGENCY"
    duplicate["position_id"] = candidate["changes"][0]["position_id"]
    with pytest.raises(ConfirmationError):
        normalize_candidate(candidate)
