"""Strict UDR-015 inputs; public captures are examples, not a complete live batch."""
from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest


DAY = date(2026, 11, 2)
CODES = ("CYCC000", "CYCC021", "CYCC023", "CYCC024", "CYCC84A")
TENORS = ("0.25", "0.5", "1", "2", "3", "5", "7", "10")
FIXTURES = Path(__file__).parent / "fixtures" / "weighted_yield"


def request_url(code="CYCC000", day=DAY):
    return ("https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvXml"
            f"?lang=CN&bondType={code}&interestRateDate={day}&maturityYield=1"
            "&currentYield=&futureYield=")


def synthetic_body(values=None):
    """Deliberately synthetic prices, using the complete captured response shape."""
    if values is None:
        values = tuple(str(value) for value in range(1, 9))
    axis = "".join(f"<value xid='{i}'>{term}</value>" for i, term in enumerate(TENORS))
    points = "".join(f"<value xid='{i}'>{value}</value>" for i, value in enumerate(values))
    return json.dumps({"head": {"version": "2.0", "provider": "CWAP", "req_code": "",
        "rep_code": "200", "rep_message": "", "ts": 1793694505281, "producer": "",
        "tstext": "2026-11-03 16:28:25"}, "data": {"dataXml":
        f"<chart><xaxis>{axis}</xaxis><graphs><graph gid='0'>{points}</graph></graphs></chart>"},
        "records": []}, ensure_ascii=False).encode()


def parse(raw=None, code="CYCC000", day=DAY, url=None):
    from pam.market.weighted_yield import parse_closing_curve
    return parse_closing_curve(raw if raw is not None else synthetic_body(), code, day,
                               request_url=url if url is not None else request_url(code, day))


def mutate_xml(raw, change):
    payload = json.loads(raw)
    root = ET.fromstring(payload["data"]["dataXml"])
    change(root)
    payload["data"]["dataXml"] = ET.tostring(root, encoding="unicode")
    return json.dumps(payload).encode()


def synthetic_batch():
    return [parse(synthetic_body(tuple(str(value + offset) for value in range(1, 9))), code)
            for offset, code in enumerate(CODES)]


def test_strategy_weights_change_result_and_bind_provenance_without_mutating_old_result():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    curves = synthetic_batch()
    old = calculate_weighted_benchmark(curves)
    categories = dict(zip(CODES, map(Decimal, ('.5','.2','.1','.1','.1'))))
    tenors = dict(zip((3,6,12,24,36,60,84,120), map(Decimal, ('.1','.15','.25','.25','.15','.05','.03','.02'))))
    new = calculate_weighted_benchmark(curves, curve_weights=categories, tenor_weights=tenors)
    assert new.rate_fraction == Decimal('.0467')
    assert new.source_hash != old.source_hash
    assert old.rate_fraction == Decimal('.061')
    assert new.provenance['curve_weights']['CYCC000'] == '0.5'
    categories['CYCC000'] = Decimal('.6')
    assert new.provenance['curve_weights']['CYCC000'] == '0.5'
    with pytest.raises(ValueError, match='WEIGHT'):
        calculate_weighted_benchmark(curves, curve_weights=categories, tenor_weights=tenors)


def test_only_zero_weight_curve_may_be_missing_without_redistribution():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    weights = dict(zip(CODES, map(Decimal, ('.5','.2','.1','.2','0'))))
    assert calculate_weighted_benchmark(synthetic_batch()[:-1], curve_weights=weights).rate_fraction == Decimal('.0575')
    weights[CODES[-1]] = Decimal('.1'); weights[CODES[0]] = Decimal('.4')
    with pytest.raises(ValueError, match='COMPLETE'):
        calculate_weighted_benchmark(synthetic_batch()[:-1], curve_weights=weights)


def test_actual_official_capture_joins_by_xid_and_preserves_percent_and_fraction():
    raw = (FIXTURES / "CYCC000-20261102.json").read_bytes()
    manifest = json.loads((FIXTURES / "CYCC000-20261102.manifest.json").read_text(encoding="utf-8"))
    curve = parse(raw, url=manifest["request_url"])
    assert curve.business_date == DAY  # Never use head.tstext's collection date.
    assert curve.source_hash == manifest["body_sha256"] == sha256(raw).hexdigest()
    assert [(point.months, point.source_percent, point.rate_fraction) for point in curve.points] == [
        (3, Decimal("1.1644"), Decimal(".011644")),
        (6, Decimal("1.1650"), Decimal(".011650")),
        (12, Decimal("1.1754"), Decimal(".011754")),
        (24, Decimal("1.2402"), Decimal(".012402")),
        (36, Decimal("1.2542"), Decimal(".012542")),
        (60, Decimal("1.3397"), Decimal(".013397")),
        (84, Decimal("1.4531"), Decimal(".014531")),
        (120, Decimal("1.6471"), Decimal(".016471")),
    ]
    assert curve.identity_binding == "REQUEST_URL_NOT_RESPONSE_ECHO"
    assert curve.source_unit == "PERCENT" and curve.rate_unit == "FRACTION"


def test_curve_payload_preserves_exact_capture_binding_and_explicit_units():
    curve = parse()
    payload = curve.payload()
    assert payload["curve_id"] == "CYCC000"
    assert payload["business_date"] == "2026-11-02"
    assert payload["request_url"] == request_url()
    assert payload["body_sha256"] == sha256(synthetic_body()).hexdigest()
    assert payload["identity_binding"] == "REQUEST_URL_NOT_RESPONSE_ECHO"
    assert payload["points"][0] == {"months": 3, "source_percent": "1", "rate_fraction": "0.01"}
    assert payload["yield_kind"] == "CLOSING_YIELD_TO_MATURITY"
    assert payload["source_unit"] == "PERCENT" and payload["rate_unit"] == "FRACTION"
    assert json.loads(json.dumps(payload)) == payload


@pytest.mark.parametrize("code,first,last", [
    ("CYCC021", ".013089", ".017001"),
    ("CYCC023", ".012866", ".017032"),
    ("CYCC84A", ".010808", ".016995"),
])
def test_other_real_captures_and_aaa_identity(code, first, last):
    curve = parse((FIXTURES / f"{code}-20261102.json").read_bytes(), code)
    assert curve.points[0].rate_fraction == Decimal(first)
    assert curve.points[-1].rate_fraction == Decimal(last)


def test_missing_date_and_unbound_raw_response_are_rejected():
    from pam.market.weighted_yield import parse_closing_curve
    with pytest.raises(ValueError, match="DATE"):
        parse_closing_curve(synthetic_body(), "CYCC000", None, request_url=request_url())
    with pytest.raises(ValueError, match="PROVENANCE"):
        parse_closing_curve(synthetic_body(), "CYCC000", DAY)


@pytest.mark.parametrize("replacement", [
    ("CYCC000", "CYCC84B"), ("2026-11-02", "2026-11-01"),
    ("maturityYield=1", "maturityYield="), ("currentYield=", "currentYield=0"),
    ("futureYield=", "futureYield=1"), ("lang=CN", "lang=EN"),
    ("www.chinamoney.com.cn", "example.com"), ("https://", "http://"),
    ("ClsYldCurvXml", "ClsYldCurvHis"), ("&futureYield=", ""),
])
def test_request_binding_rejects_wrong_identity_date_or_non_ytm_mode(replacement):
    with pytest.raises(ValueError, match="PROVENANCE"):
        parse(url=request_url().replace(*replacement))


@pytest.mark.parametrize("suffix", ["&bondType=CYCC000", "#ignored", "&unreviewed=1"])
def test_ambiguous_or_extended_request_binding_is_rejected(suffix):
    with pytest.raises(ValueError, match="PROVENANCE"):
        parse(url=request_url() + suffix)


def test_aaa_minus_cannot_replace_approved_aaa_curve():
    with pytest.raises(ValueError, match="CURVE"):
        parse(code="CYCC84B")


@pytest.mark.parametrize("value", ["---", "", "NaN", "Infinity", "1,234", " 1.2 ", "1e-2"])
def test_malformed_selected_yields_never_become_zero(value):
    with pytest.raises(ValueError, match="VALUE"):
        parse(synthetic_body((value, "2", "3", "4", "5", "6", "7", "8")))


def test_outside_benchmark_tenor_with_invalid_yield_does_not_block_publication():
    def add_outside_point(root):
        root.find('xaxis').append(ET.fromstring("<value xid='8'>15</value>"))
        root.find('graphs/graph').append(ET.fromstring("<value xid='8'>---</value>"))

    assert parse(mutate_xml(synthetic_body(), add_outside_point)).points == parse().points


@pytest.mark.parametrize('where,xml', [
    ('xaxis', "<value xid='8'>0.25</value>"),
    ('xaxis', "<value xid='0'>0.75</value>"),
    ('graphs/graph', "<value xid='0'>99</value>"),
])
def test_partial_curve_quarantines_only_ambiguous_tenor(where, xml):
    from pam.market.weighted_yield import inspect_closing_curve

    raw = mutate_xml(synthetic_body(), lambda root: root.find(where).append(ET.fromstring(xml)))
    result = inspect_closing_curve(raw, 'CYCC000', DAY, request_url=request_url())
    assert result['issues'] == {'3': 'YIELD_TENOR_DUPLICATE'}
    assert len(result['points']) == 7 and result['points']['120'] == '8'


def test_negative_and_zero_yields_are_exact_financial_values():
    curve = parse(synthetic_body(("-0.1234", "0", "3", "4", "5", "6", "7", "8")))
    assert curve.points[0].rate_fraction == Decimal("-.001234")
    assert curve.points[1].rate_fraction == Decimal(0)


@pytest.mark.parametrize("change,reason", [
    (lambda r: r.find("graphs/graph").remove(r.find("graphs/graph/value")), "TENOR"),
    (lambda r: r.find("xaxis").append(ET.fromstring("<value xid='8'>0.25</value>")), "DUPLICATE"),
    (lambda r: r.find("xaxis").append(ET.fromstring("<value xid='0'>0.75</value>")), "DUPLICATE"),
    (lambda r: r.find("graphs/graph").append(ET.fromstring("<value xid='0'>1</value>")), "DUPLICATE"),
    (lambda r: r.find("graphs/graph").append(ET.fromstring("<value xid='0'>99</value>")), "DUPLICATE"),
    (lambda r: r.find("graphs/graph").append(ET.fromstring("<value xid='999'>1</value>")), "AXIS"),
    (lambda r: r.find("graphs").append(ET.fromstring("<graph gid='1'><value xid='0'>2</value></graph>")), "YTM"),
    (lambda r: r.find("graphs/graph").set("gid", "1"), "YTM"),
    (lambda r: r.find("xaxis/value").__setattr__("text", "0.249999"), "TENOR"),
])
def test_incomplete_duplicate_and_substitute_series_fail_closed(change, reason):
    with pytest.raises(ValueError, match=reason):
        parse(mutate_xml(synthetic_body(), change))


@pytest.mark.parametrize("raw", [b"not JSON", b"{}", b'{"head":{},"head":{}}',
    b'{"head":{"rep_code":"500"},"data":{},"records":[]}', b"\xff"])
def test_malformed_json_or_error_envelope_is_rejected(raw):
    with pytest.raises(ValueError, match="CURVE_"):
        parse(raw)


def test_xml_entities_and_excessive_bodies_are_rejected():
    payload = json.loads(synthetic_body())
    payload["data"]["dataXml"] = '<!DOCTYPE chart [<!ENTITY e "1">]><chart>&e;</chart>'
    with pytest.raises(ValueError, match="XML"):
        parse(json.dumps(payload).encode())
    with pytest.raises(ValueError, match="BOUND"):
        parse(b" " * (1024 * 1024 + 1))


def test_two_stage_weighting_includes_ten_years_and_all_five_curves():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    result = calculate_weighted_benchmark(synthetic_batch())
    assert result.business_date == DAY
    assert result.rate_fraction == Decimal(".061")
    assert dict(result.curve_rates) == dict(zip(CODES, map(Decimal, (
        ".0475", ".0575", ".0675", ".0775", ".0875"))))
    payload = result.payload()
    assert Decimal(payload["rate_fraction"]) == Decimal(".061")
    assert payload["yield_kind"] == "CLOSING_YIELD_TO_MATURITY"
    assert payload["rate_unit"] == "FRACTION" and payload["source_unit"] == "PERCENT"
    assert payload["provenance"]["point_count"] == 40
    assert len(payload["source_hash"]) == 64


def test_decimal_calculation_does_not_inherit_caller_rounding_context():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    curves = [parse(synthetic_body(("1.123456789123",) * 8), code) for code in CODES]
    with localcontext() as context:
        context.prec = 5
        result = calculate_weighted_benchmark(curves)
    assert result.rate_fraction == Decimal(".01123456789123")


def test_missing_curve_is_rejected_instead_of_renormalized():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    with pytest.raises(ValueError, match="COMPLETE"):
        calculate_weighted_benchmark(synthetic_batch()[:-1])


def test_four_actual_captures_do_not_establish_complete_live_benchmark():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    curves = [parse((FIXTURES / f"{code}-20261102.json").read_bytes(), code)
              for code in ("CYCC000", "CYCC021", "CYCC023", "CYCC84A")]
    with pytest.raises(ValueError, match="COMPLETE"):
        calculate_weighted_benchmark(curves)


def test_duplicate_curve_and_mixed_dates_are_rejected():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    curves = synthetic_batch()
    with pytest.raises(ValueError, match="DUPLICATE"):
        calculate_weighted_benchmark(curves[:-1] + [curves[0]])
    curves[-1] = parse(code="CYCC84A", day=date(2026, 11, 1))
    with pytest.raises(ValueError, match="DATE"):
        calculate_weighted_benchmark(curves)


def test_benchmark_hash_is_order_independent_and_binds_raw_sources():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    curves = synthetic_batch()
    original = calculate_weighted_benchmark(curves)
    assert calculate_weighted_benchmark(reversed(curves)).source_hash == original.source_hash
    # JSON whitespace leaves prices identical, but is a different immutable raw input.
    curves[0] = parse(b" " + synthetic_body())
    changed = calculate_weighted_benchmark(curves)
    assert changed.rate_fraction == original.rate_fraction
    assert changed.source_hash != original.source_hash


def test_calculation_revalidates_reconstructed_inputs():
    from pam.market.weighted_yield import calculate_weighted_benchmark
    curves = synthetic_batch()
    curves[0] = replace(curves[0], points=curves[0].points[:-1])
    with pytest.raises(ValueError, match="TENOR"):
        calculate_weighted_benchmark(curves)



def test_reweighting_frozen_capture_uses_its_strategy_and_keeps_legacy_bundle_unchanged():
    from copy import deepcopy
    from pam.market.weighted_yield import benchmark_for_strategy, calculate_weighted_benchmark
    from tests.unit.test_strategy_schema import configured_candidate
    curves = synthetic_batch()
    payload = {'business_date': str(DAY), 'benchmark': calculate_weighted_benchmark(curves).payload(),
        'captures': [{'request_url': curve.request_url, 'raw_body': synthetic_body(tuple(str(value + offset) for value in range(1,9))).decode(), 'parsed': curve.payload()} for offset,curve in enumerate(curves)]}
    before = deepcopy(payload)
    config = configured_candidate()
    new = benchmark_for_strategy(payload, config['parameters'])
    assert Decimal(new['rate_fraction']) == Decimal('.0467')
    assert new['version'] == 'STRATEGY_CLOSING_YTM_V2'
    assert benchmark_for_strategy(payload, {}) == before['benchmark']
    assert payload == before
