"""Closing YTM with legacy or strategy-captured weights and immutable inputs.

No network, database, interpolation, date fallback or source registration lives
here. The official JSON/XML response does not echo the requested curve/date;
the caller must supply the exact URL from trusted retained capture evidence.
URL binding establishes request context, never an independently echoed date.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256
from itertools import islice
import json
import re
from urllib.parse import parse_qsl, urlsplit
import xml.etree.ElementTree as ET


VERSION = "UDR015_CLOSING_YTM_V1"
SOURCE_PAGE = "https://www.chinamoney.com.cn/chinese/bkcurvclosedy/"
SOURCE_ENDPOINT = "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvXml"
YIELD_KIND = "CLOSING_YIELD_TO_MATURITY"
IDENTITY_BINDING = "REQUEST_URL_NOT_RESPONSE_ECHO"
CURVE_WEIGHTS = (("CYCC000", Decimal(".40")), ("CYCC021", Decimal(".25")),
                 ("CYCC023", Decimal(".10")), ("CYCC024", Decimal(".10")),
                 ("CYCC84A", Decimal(".15")))
TENOR_WEIGHTS = ((3, Decimal(".05")), (6, Decimal(".05")), (12, Decimal(".15")),
                 (24, Decimal(".15")), (36, Decimal(".25")), (60, Decimal(".20")),
                 (84, Decimal(".10")), (120, Decimal(".05")))
_YEARS_TO_MONTHS = {Decimal(years): months for years, months in
                    ((".25", 3), (".5", 6), ("1", 12), ("2", 24),
                     ("3", 36), ("5", 60), ("7", 84), ("10", 120))}
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,12})?\Z")
_XID = re.compile(r"(?:0|[1-9][0-9]{0,4})\Z")
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_MAX_BODY = 1024 * 1024


def _decimal(text):
    if type(text) is not str or _NUMBER.fullmatch(text) is None:
        raise ValueError("CURVE_VALUE_INVALID")
    return Decimal(text)


def _request_binding(url, curve_id, business_date):
    if type(curve_id) is not str or curve_id not in dict(CURVE_WEIGHTS):
        raise ValueError("CURVE_ID_UNAPPROVED")
    if type(business_date) is not date:
        raise ValueError("CURVE_DATE_REQUIRED")
    if type(url) is not str or len(url) > 1024:
        raise ValueError("CURVE_PROVENANCE_REQUIRED")
    try:
        parts = urlsplit(url)
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise ValueError("CURVE_PROVENANCE_INVALID") from exc
    expected = {"lang": "CN", "bondType": curve_id,
                "interestRateDate": business_date.isoformat(), "maturityYield": "1",
                "currentYield": "", "futureYield": ""}
    if (parts.scheme != "https" or parts.netloc != "www.chinamoney.com.cn"
            or parts.path != "/ags/ms/cm-u-bk-currency/ClsYldCurvXml" or parts.fragment
            or len(pairs) != len(expected) or dict(pairs) != expected):
        # Presence with value '0' still selects extra graphs at this endpoint.
        raise ValueError("CURVE_PROVENANCE_INVALID")


def _json_body(body):
    if type(body) is not bytes or not body or len(body) > _MAX_BODY:
        raise ValueError("CURVE_BODY_BOUND")

    def unique_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("CURVE_JSON_DUPLICATE_KEY")
            value[key] = item
        return value

    def reject_constant(_):
        raise ValueError("CURVE_JSON_NONFINITE")

    try:
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique_pairs,
                             parse_float=Decimal, parse_constant=reject_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("CURVE_JSON_INVALID") from exc
    if not isinstance(payload, dict) or set(payload) != {"head", "data", "records"}:
        raise ValueError("CURVE_JSON_SCHEMA")
    head, data = payload["head"], payload["data"]
    if (not isinstance(head, dict) or head.get("rep_code") != "200"
            or head.get("version") != "2.0" or head.get("provider") != "CWAP"
            or not isinstance(data, dict) or set(data) != {"dataXml"}
            or type(data["dataXml"]) is not str or payload["records"] != []):
        raise ValueError("CURVE_JSON_SCHEMA")
    return data["dataXml"]


def _xml_series(xml):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.IGNORECASE):
        raise ValueError("CURVE_XML_DECLARATION")
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, ValueError) as exc:
        raise ValueError("CURVE_XML_INVALID") from exc
    if root.tag != "chart" or [child.tag for child in root] != ["xaxis", "graphs"]:
        raise ValueError("CURVE_XML_SCHEMA")
    axis, graphs = root
    if (axis.attrib or graphs.attrib or len(axis) > 4096 or len(graphs) != 1
            or graphs[0].tag != "graph" or graphs[0].attrib != {"gid": "0"}):
        raise ValueError("CURVE_YTM_SINGLE_SERIES_REQUIRED")
    return axis, graphs[0]


def _xml_points(xml):
    axis, series = _xml_series(xml)
    axes, seen_years = {}, set()
    for node in axis:
        xid = node.get("xid")
        if (node.tag != "value" or len(node) or type(xid) is not str
                or _XID.fullmatch(xid) is None
                or set(node.attrib) - {"xid", "show"}
                or ("show" in node.attrib and node.get("show") != "true")):
            raise ValueError("CURVE_AXIS_INVALID")
        years = _decimal(node.text)
        if years < 0:
            raise ValueError("CURVE_AXIS_INVALID")
        if xid in axes or years in seen_years:
            raise ValueError("CURVE_TENOR_DUPLICATE")
        axes[xid] = years
        seen_years.add(years)
    selected, seen_xids = {}, set()
    for node in series:
        xid = node.get("xid")
        if node.tag != "value" or len(node) or set(node.attrib) != {"xid"} or xid not in axes:
            raise ValueError("CURVE_AXIS_UNKNOWN")
        if xid in seen_xids:
            raise ValueError("CURVE_TENOR_DUPLICATE")
        seen_xids.add(xid)
        months = _YEARS_TO_MONTHS.get(axes[xid])
        if months is not None:
            selected[months] = CurvePoint(months, _decimal(node.text))
    if set(selected) != {months for months, _ in TENOR_WEIGHTS}:
        raise ValueError("CURVE_TENOR_INCOMPLETE")
    return tuple(selected[months] for months, _ in TENOR_WEIGHTS)


def inspect_closing_curve(body, curve_id, business_date, *, request_url):
    """Retain identifiable points without weakening the complete bundle contract."""
    _request_binding(request_url, curve_id, business_date)
    axis, series = _xml_series(_json_body(body))
    axes, tenor_ids = {}, {}
    for node in axis:
        xid = node.get('xid')
        if xid is None or _XID.fullmatch(xid) is None:
            continue
        try:
            months = _YEARS_TO_MONTHS.get(_decimal(node.text))
        except ValueError:
            months = None
        valid = (node.tag == 'value' and not len(node) and not set(node.attrib) - {'xid', 'show'}
                 and node.get('show', 'true') == 'true')
        axes[xid] = axes.get(xid, 0) + 1
        if months is not None:
            tenor_ids.setdefault(months, []).append((xid, valid))

    yields = {}
    for node in series:
        xid = node.get('xid')
        if xid in axes:
            yields.setdefault(xid, []).append(node)

    points, issues = {}, {}
    for months, _ in TENOR_WEIGHTS:
        key = str(months)
        ids = tenor_ids.get(months, [])
        if not ids:
            issues[key] = 'YIELD_TENOR_MISSING'
            continue
        xid, valid_axis = ids[0]
        nodes = yields.get(xid, [])
        if len(ids) != 1 or axes[xid] != 1 or len(nodes) > 1:
            issues[key] = 'YIELD_TENOR_DUPLICATE'
        elif not valid_axis:
            issues[key] = 'YIELD_TENOR_AXIS_INVALID'
        elif not nodes:
            issues[key] = 'YIELD_TENOR_MISSING'
        else:
            node = nodes[0]
            try:
                if node.tag != 'value' or len(node) or set(node.attrib) != {'xid'}:
                    raise ValueError('CURVE_VALUE_INVALID')
                points[key] = format(_decimal(node.text), 'f')
            except ValueError:
                issues[key] = 'YIELD_TENOR_VALUE_INVALID'
    return {'request_url': request_url, 'body_sha256': sha256(body).hexdigest(),
            'points': points, 'issues': issues}


@dataclass(frozen=True)
class CurvePoint:
    months: int
    source_percent: Decimal

    @property
    def rate_fraction(self):
        # Decimal tuple construction shifts units without caller-context rounding.
        sign, digits, exponent = self.source_percent.as_tuple()
        return Decimal((sign, digits, exponent - 2))


@dataclass(frozen=True)
class ClosingCurve:
    curve_id: str
    business_date: date
    points: tuple[CurvePoint, ...]
    source_hash: str
    request_url: str
    parser_version: str = VERSION
    identity_binding: str = IDENTITY_BINDING
    yield_kind: str = YIELD_KIND
    source_unit: str = "PERCENT"
    rate_unit: str = "FRACTION"

    def payload(self):
        self.validate()
        return {"version": self.parser_version, "curve_id": self.curve_id,
            "business_date": self.business_date.isoformat(), "yield_kind": self.yield_kind,
            "source_unit": self.source_unit, "rate_unit": self.rate_unit,
            "identity_binding": self.identity_binding, "request_url": self.request_url,
            "body_sha256": self.source_hash, "points": [{"months": point.months,
                "source_percent": str(point.source_percent),
                "rate_fraction": str(point.rate_fraction)} for point in self.points]}

    def validate(self):
        _request_binding(self.request_url, self.curve_id, self.business_date)
        if (self.parser_version != VERSION or self.identity_binding != IDENTITY_BINDING
                or self.yield_kind != YIELD_KIND or self.source_unit != "PERCENT"
                or self.rate_unit != "FRACTION" or type(self.source_hash) is not str
                or _HASH.fullmatch(self.source_hash) is None):
            raise ValueError("CURVE_PROVENANCE_INVALID")
        if (type(self.points) is not tuple or len(self.points) != 8
                or any(type(point) is not CurvePoint or type(point.months) is not int
                       for point in self.points)
                or tuple(point.months for point in self.points) != tuple(m for m, _ in TENOR_WEIGHTS)):
            raise ValueError("CURVE_TENOR_INCOMPLETE")
        for point in self.points:
            value = point.source_percent
            if type(value) is not Decimal or not value.is_finite() or len(str(value)) > 32:
                raise ValueError("CURVE_VALUE_INVALID")
            _decimal(format(value, "f"))


def parse_closing_curve(body, expected_curve_id, expected_date, *, request_url=None):
    """Parse original public bytes with an exact retained request-context binding.

    Missing response dates are never inferred from head.ts/head.tstext or the
    local clock. An unbound raw response is rejected. The collector is responsible
    for binding this URL and these bytes in immutable raw evidence before publish.
    """
    _request_binding(request_url, expected_curve_id, expected_date)
    points = _xml_points(_json_body(body))
    curve = ClosingCurve(expected_curve_id, expected_date, points, sha256(body).hexdigest(), request_url)
    curve.validate()
    return curve


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class WeightedBenchmark:
    business_date: date
    rate_fraction: Decimal
    curve_rates: tuple[tuple[str, Decimal], ...]
    curves: tuple[ClosingCurve, ...]
    curve_weights: tuple = CURVE_WEIGHTS
    tenor_weights: tuple = TENOR_WEIGHTS
    calculation_version: str = VERSION

    @property
    def provenance(self):
        return {"version": self.calculation_version, "decision": "UDR-015", "source_page": SOURCE_PAGE,
            "yield_kind": YIELD_KIND, "identity_binding": IDENTITY_BINDING,
            "business_date": self.business_date.isoformat(), "point_count": len(self.curves) * 8,
            "curve_weights": {code: str(weight) for code, weight in self.curve_weights},
            "tenor_weights": {str(months): str(weight) for months, weight in self.tenor_weights},
            "sources": [{"curve_id": curve.curve_id, "body_sha256": curve.source_hash,
                "request_url": curve.request_url, "source_unit": curve.source_unit,
                "points_percent": {str(p.months): str(p.source_percent) for p in curve.points}}
                for curve in self.curves]}

    @property
    def source_hash(self):
        return sha256(_canonical(self.provenance).encode("utf-8")).hexdigest()

    def payload(self):
        return {"version": self.calculation_version, "business_date": self.business_date.isoformat(),
            "rate_fraction": str(self.rate_fraction), "yield_kind": YIELD_KIND,
            "rate_unit": "FRACTION", "source_unit": "PERCENT",
            "curve_rates_fraction": {code: str(rate) for code, rate in self.curve_rates},
            "provenance": self.provenance, "source_hash": self.source_hash}


CONFIGURABLE_VERSION = 'STRATEGY_CLOSING_YTM_V2'


def _weights(value, legacy):
    if value is None:
        return legacy
    if type(value) is not dict or set(value) != {key for key, _ in legacy}:
        raise ValueError('BENCHMARK_WEIGHT_KEYS')
    result = tuple((key, value[key]) for key, _ in legacy)
    if any(type(weight) is not Decimal or not weight.is_finite() or not 0 <= weight <= 1
           or not -6 <= weight.as_tuple().exponent <= 6 or len(str(weight)) > 32 for _, weight in result):
        raise ValueError('BENCHMARK_WEIGHT_VALUE')
    # Integer arithmetic also avoids caller Decimal context rounding.
    if sum(int(''.join(map(str, weight.as_tuple().digits))) * 10 ** (6 + weight.as_tuple().exponent) for _, weight in result) != 1000000:
        raise ValueError('BENCHMARK_WEIGHT_TOTAL')
    return result


def calculate_weighted_benchmark(curves, *, curve_weights=None, tenor_weights=None):
    """Require every positive-weight curve on one date; never redistribute missing weights."""
    configured = curve_weights is not None or tenor_weights is not None
    curve_weights, tenor_weights = _weights(curve_weights, CURVE_WEIGHTS), _weights(tenor_weights, TENOR_WEIGHTS)
    curves = tuple(islice(curves, 6))
    if not 1 <= len(curves) <= 5 or any(type(curve) is not ClosingCurve for curve in curves):
        raise ValueError("CURVE_BATCH_COMPLETE_REQUIRED")
    by_code = {}
    for curve in curves:
        curve.validate()
        if curve.curve_id in by_code:
            raise ValueError("CURVE_BATCH_DUPLICATE")
        by_code[curve.curve_id] = curve
    if not {code for code, weight in curve_weights if weight > 0} <= set(by_code):
        raise ValueError("CURVE_BATCH_COMPLETE_REQUIRED")
    if len({curve.business_date for curve in curves}) != 1:
        raise ValueError("CURVE_BATCH_DATE_MISMATCH")
    ordered = tuple(by_code[code] for code, _ in curve_weights if code in by_code)
    # Bounded decimal inputs + at most two .01-scale weights fit exactly in 48
    # digits, regardless of a caller's global Decimal precision or rounding mode.
    with localcontext() as context:
        context.prec = 48
        rates = tuple((curve.curve_id, sum((weight * point.rate_fraction
            for point, (_, weight) in zip(curve.points, tenor_weights)), Decimal(0)))
            for curve in ordered)
        benchmark = sum((dict(curve_weights)[code] * rate for code, rate in rates), Decimal(0))
    return WeightedBenchmark(ordered[0].business_date, benchmark, rates, ordered, curve_weights, tenor_weights,
        CONFIGURABLE_VERSION if configured else VERSION)


def benchmark_for_strategy(payload, parameters):
    """Reweight immutable captured curves, never rewrite the public bundle."""
    if 'bond.benchmark.curve.CYCC000' not in parameters:
        return payload['benchmark']
    curves = [parse_closing_curve(item['raw_body'].encode('utf-8'), item['parsed']['curve_id'],
        date.fromisoformat(payload['business_date']), request_url=item['request_url']) for item in payload['captures']]
    groups = {}
    for group, legacy in (('curve', CURVE_WEIGHTS), ('tenor', TENOR_WEIGHTS)):
        groups[group] = {key: Decimal(parameters[f'bond.benchmark.{group}.{key}']['value']) for key, _ in legacy}
    return calculate_weighted_benchmark(curves, curve_weights=groups['curve'], tenor_weights=groups['tenor']).payload()
