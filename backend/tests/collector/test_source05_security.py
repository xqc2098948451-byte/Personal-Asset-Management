"""Synthetic structure only; no captured scalar, network, store or source claims."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict
import hashlib
import importlib.util
import json
from pathlib import Path
import socket

import pytest

REPO = Path(__file__).resolve().parents[3]
ANCHOR = json.loads((REPO / "docs/work-units/SOURCE05-real-strict-schema-20261014-v1.json").read_text(encoding="utf-8-sig"))
PROFILE_KEYS = ("objects", "arrays", "scalars", "unknown_field_policy")
QUOTE = "https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation"
VERSION = "S05-REAL-OBSERVED-STRICT-v1"
RISK = "USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK"
KEY_WORDS = ("account", "acct", "cookie", "token", "session", "password", "passwd", "secret", "auth", "credential", "customer", "client", "user", "login", "identitycard", "mobile", "telephone", "email", "privatekey")
SENSITIVE = ("Bearer synthetic", "Basic dGVzdDpub25zZWNyZXQ=", "synthetic@example.invalid", "password=synthetic", "8888888888888888", "eyJtest.eyJtest.signature")


@pytest.fixture(autouse=True)
def forbid_external_io(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Security fixture attempted external IO")
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)


def module():
    assert importlib.util.find_spec("pam.market.source05_security") is not None, "Exact SOURCE05 security validator missing"
    from pam.market import source05_security
    return source05_security


def synthetic():
    row = {}
    for key, info in ANCHOR["objects"]["$.cashBondList[]"]["fields"].items():
        if info["types"] == ["NULL"]:
            row[key] = None
        elif info["types"] == ["INTEGER"]:
            row[key] = 0
        else:
            row[key] = "X" * ANCHOR["scalars"]["$.cashBondList[]." + key]["string_length_bounds_observed"][0]
    row["issuerAcct"] = "A0000000000"  # Fabricated test marker, never an observed value.
    return {"cashBondList": [row], "newIssueBondList": []}


def context():
    return dict(endpoint=QUOTE, method="POST", request={"quotationDate": "2026-10-14", "traderCode": "0002", "bondFeature": "", "bondNameAbbr": "", "remTerm": "", "sortInfoForFirstTab": "", "sortInfoForSecondTab": ""}, mime="application/json; charset=utf-8", schema_version=VERSION)


def check(value=None, *, body=None, **changes):
    args = context()
    args.update(changes)
    payload = json.dumps(synthetic() if value is None else value, ensure_ascii=True, separators=(",", ":")).encode("ascii") if body is None else body
    result = module().validate_source05_response(payload, **args)
    assert set(asdict(result)) == {"accepted", "reason", "risk_acceptance"}
    assert type(result.accepted) is bool
    assert result.risk_acceptance in {None, RISK}
    if not result.accepted:
        assert result.risk_acceptance is None
    return result


def test_reviewed_structural_shape_passes_only_exact_field_role_gate():
    value = synthetic()
    value["cashBondList"] *= 218
    result = check(value)
    assert result.accepted and result.risk_acceptance == RISK
    assert "A0000000000" not in repr(result)
    with pytest.raises(FrozenInstanceError):
        result.accepted = False


def test_resource_is_exact_original_structural_profile():
    module()
    profile = json.loads((REPO / "backend/pam/market/data/source05-shape-v1.json").read_text(encoding="utf-8-sig"))
    assert profile == {k: ANCHOR[k] for k in PROFILE_KEYS}
    canonical = json.dumps(profile, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    assert hashlib.sha256(canonical).hexdigest() == "8d5bdc64575db67d1ce8eeb9afa613bea3221c5f4fe09fe582f10bf99edfd54a"
    assert check().accepted


@pytest.mark.parametrize("bad", [None, 12345678901, True, [], {}, "", "A000000000", "A00000000000", "00000000000", "AA000000000", "A0000000000\n", " A0000000000", "A００００００００００", "Bearer test", "%410000000000", "QTAwMDAwMDAwMDA="])
def test_issuer_type_shape_and_normalization_mismatch_fail_closed(bad):
    value = synthetic()
    value["cashBondList"][0]["issuerAcct"] = bad
    assert not check(value).accepted


def test_first_json_escape_decoding_is_valid_but_secondary_decoding_is_not():
    body = json.dumps(synthetic()).replace("A0000000000", r"\u00410000000000").encode()
    assert check(body=body).accepted


@pytest.mark.parametrize("location", ["root", "nested", "newIssue"])
def test_issuer_at_wrong_path_fails_closed(location):
    value = synthetic()
    if location == "root":
        value["issuerAcct"] = "A0000000000"
    elif location == "nested":
        value["cashBondList"][0]["issuerAcct"] = {"issuerAcct": "A0000000000"}
    else:
        value["newIssueBondList"] = [deepcopy(value["cashBondList"][0])]
    assert not check(value).accepted


@pytest.mark.parametrize("key", ["anotherAcct", "issuerAcct2", "unreviewedField", *KEY_WORDS])
def test_other_account_sensitive_and_unknown_fields_still_block(key):
    value = synthetic()
    value["cashBondList"][0][key] = "synthetic"
    result = check(value)
    assert not result.accepted and key not in repr(result)


@pytest.mark.parametrize("key", list(ANCHOR["objects"]["$.cashBondList[]"]["fields"]))
def test_every_observed_field_remains_required(key):
    value = synthetic()
    del value["cashBondList"][0][key]
    assert not check(value).accepted


@pytest.mark.parametrize("key", list(ANCHOR["objects"]["$.cashBondList[]"]["fields"]))
def test_every_field_type_remains_strict_including_bool_integer(key):
    value = synthetic()
    allowed = ANCHOR["objects"]["$.cashBondList[]"]["fields"][key]["types"]
    value["cashBondList"][0][key] = "X" if allowed == ["NULL"] else False if allowed == ["INTEGER"] else None
    assert not check(value).accepted


@pytest.mark.parametrize("sensitive", SENSITIVE)
def test_all_value_rules_block_even_after_valid_issuer_in_later_rows(sensitive):
    value = synthetic()
    row = value["cashBondList"][0]
    row = {"issuerAcct": row.pop("issuerAcct"), **row}
    value["cashBondList"] = [deepcopy(row) for _ in range(3)]
    value["cashBondList"][-1]["bondFeatureEn"] = sensitive
    result = check(value)
    assert not result.accepted and result.reason == "SENSITIVE_VALUE_REJECTED"
    assert sensitive not in repr(result)


@pytest.mark.parametrize("changes", [{"endpoint": QUOTE + "?x=1"}, {"endpoint": QUOTE.replace("www.", "")}, {"endpoint": "https://example.invalid/"}, {"method": "GET"}, {"method": "post"}, {"schema_version": "S05-REAL-OBSERVED-STRICT-v2"}, {"schema_version": ANCHOR["schema_version"]}, {"mime": "text/plain"}, {"mime": "application/json; charset=gbk"}, {"mime": "application/json; unknown=x"}])
def test_exact_context_and_schema_version_fail_closed(changes):
    assert not check(**changes).accepted


@pytest.mark.parametrize("key", list(context()["request"]))
def test_every_request_key_is_required_and_strict(key):
    request = context()["request"]
    del request[key]
    assert not check(request=request).accepted
    request = context()["request"]
    request[key] = 2 if key == "traderCode" else None
    assert not check(request=request).accepted


@pytest.mark.parametrize("key,bad", [("traderCode", "0001"), ("traderCode", "0002 "), ("quotationDate", "2026-02-30"), ("quotationDate", "2026-1-14"), ("quotationDate", "２０２６-10-14"), *[(k, "x") for k in ("bondFeature", "bondNameAbbr", "remTerm", "sortInfoForFirstTab", "sortInfoForSecondTab")]])
def test_request_value_and_date_variants_fail_closed(key, bad):
    request = context()["request"]
    request[key] = bad
    assert not check(request=request).accepted


def test_extra_request_key_rejected_and_calendar_leap_date_accepted():
    request = context()["request"]
    request["extra"] = ""
    assert not check(request=request).accepted
    request = context()["request"]
    request["quotationDate"] = "2024-02-29"
    assert check(request=request).accepted  # No row-business-date assertion.


@pytest.mark.parametrize("body", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}', b'[]', b'{', b'{} trailing', b'\xff', b'{' + b' ' * (2 * 1024 * 1024), b'[' * 40 + b']' * 40], ids=["duplicate", "nan", "infinity", "negative-infinity", "array-root", "truncated", "trailing", "invalid-utf8", "oversized", "depth"])
def test_unsafe_json_framing_and_limits_fail_closed(body):
    assert not check(body=body).accepted


def test_duplicate_known_field_is_not_hidden_by_json_last_wins():
    body = json.dumps(synthetic()).replace('"issuerAcct": "A0000000000"', '"issuerAcct": "A0000000000", "issuerAcct": "A0000000000"').encode()
    assert not check(body=body).accepted


@pytest.mark.parametrize("body", [b'{"x":1e999999999999999999999999}', b'{"x":1e-999999999999999999999999}'], ids=["decimal-exponent-overflow", "decimal-exponent-underflow"])
def test_decimal_parser_exceptions_become_closed_rejections(body):
    result = check(body=body)
    assert not result.accepted and result.reason == "JSON_REJECTED"


def test_observed_upper_length_is_enforced_without_inventing_minimum():
    value = synthetic()
    value["cashBondList"][0]["bondFeatureEn"] = ""
    assert check(value).accepted
    value["cashBondList"][0]["bondFeatureEn"] = "X" * 46
    assert not check(value).accepted


def test_arrays_and_node_budget_fail_closed(monkeypatch):
    value = synthetic()
    value["cashBondList"] = [{}] * 10001
    assert not check(value).accepted
    monkeypatch.setattr(module(), "_MAX_NODES", 4)
    assert not check().accepted


def test_no_cash_rows_is_only_structural_acceptance():
    result = check({"cashBondList": [], "newIssueBondList": []})
    assert result.accepted and result.risk_acceptance is None


def test_resource_tamper_and_missing_resource_fail_closed(monkeypatch, tmp_path):
    profile = {k: deepcopy(ANCHOR[k]) for k in PROFILE_KEYS}
    profile["objects"]["$.cashBondList[]"]["fields"]["issuerAcct"]["types"] = ["STRING", "NULL"]
    path = tmp_path / "tampered.json"
    with path.open("w", encoding="utf-8") as stream:
        json.dump(profile, stream)
    monkeypatch.setattr(module(), "_PROFILE_PATH", path)
    assert not check().accepted
    monkeypatch.setattr(module(), "_PROFILE_PATH", tmp_path / "missing.json")
    assert not check().accepted


def test_body_type_must_be_exact_bytes():
    assert not check(body=bytearray(b"{}")).accepted

