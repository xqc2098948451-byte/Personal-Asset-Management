"""SOURCE-00 contract tests; external HTTP only is replaced by a bounded transport."""
from datetime import date, datetime, time, timezone
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import httpx
import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "public"


@pytest.fixture
def market():
    class Foundation:
        def __getitem__(self, index):
            assert importlib.util.find_spec("pam.market") is not None, "WU-012 market foundation is missing"
            from pam.market import contracts, freshness, http, registry
            return (contracts, freshness, http, registry)[index]
    return Foundation()


def test_official_fixture_has_actual_hash_and_explicit_source_boundary(market):
    body = (FIXTURES / "ecb-eurofxref-daily.xml").read_bytes()
    provenance = json.loads((FIXTURES / "ecb-eurofxref-daily.provenance.json").read_text(encoding="utf-8-sig"))
    assert hashlib.sha256(body).hexdigest() == provenance["sha256"]
    assert provenance["size"] == len(body)
    assert provenance["usage"] == "FIXTURE_ONLY / NOT_BUSINESS_SOURCE / NOT_VALIDATED"
    cube = ET.fromstring(body).find(".//{*}Cube[@time]")
    assert cube.attrib["time"] == "2026-10-12"
    assert cube.find("{*}Cube[@currency='CNY']").attrib["rate"] == "7.4832"
    assert "ecb" not in market[3].BUSINESS_SOURCES


def source(market, **overrides):
    values = dict(identifier="fixture-official", version="fixture-v1", host="www.ecb.europa.eu",
                  paths=("/stats/eurofxref/eurofxref-daily.xml",), mime_types=("text/xml",),
                  max_bytes=4096, terms_review="fixture-only official copyright reviewed 2026-10-12",
                  min_interval_seconds=0.1, calendar_id="TARGET-fixture-v1", timezone="Europe/Berlin")
    return market[3].SourceSpec(**(values | overrides))


@pytest.mark.parametrize("url", ["http://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
    "https://127.0.0.1/stats/eurofxref/eurofxref-daily.xml", "https://www.ecb.europa.eu.evil.test/",
    "https://user:password@www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
    "https://www.ecb.europa.eu:444/stats/eurofxref/eurofxref-daily.xml",
    "https://www.ecb.europa.eu/unknown", "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml?token=x"])
def test_request_boundary_rejects_arbitrary_url(market, url):
    with pytest.raises(ValueError):
        market[3].SourceRegistry([source(market)]).resolve("fixture-official", url)


def test_redirect_cookie_auth_and_private_dns_cannot_reach_second_request(market):
    requests = []
    def response(request):
        requests.append(request)
        return httpx.Response(302, headers={"Location": "https://127.0.0.1/", "Set-Cookie": "secret=x"})
    client = market[2].PublicHTTP(market[3].SourceRegistry([source(market)]),
        transport=httpx.MockTransport(response), resolve_host=lambda _: ["8.8.8.8"], sleep=lambda _: None)
    with pytest.raises(ValueError):
        client.get("fixture-official", source(market).paths[0])
    assert len(requests) == 1
    assert "cookie" not in requests[0].headers and "authorization" not in requests[0].headers
    blocked = market[2].PublicHTTP(market[3].SourceRegistry([source(market)]),
        transport=httpx.MockTransport(response), resolve_host=lambda _: ["127.0.0.1"], sleep=lambda _: None)
    with pytest.raises(ValueError):
        blocked.get("fixture-official", source(market).paths[0])
    assert len(requests) == 1


@pytest.mark.parametrize("failure", ["size", "mime", "429", "timeout"])
def test_http_resources_and_retries_are_bounded(market, failure):
    calls, delays = [], []
    def response(request):
        calls.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        if failure == "429":
            return httpx.Response(429, headers={"Retry-After": "3600"})
        return httpx.Response(200, headers={"Content-Type": "text/html" if failure == "mime" else "text/xml"},
                              content=b"x" * (5000 if failure == "size" else 1))
    client = market[2].PublicHTTP(market[3].SourceRegistry([source(market)]),
        transport=httpx.MockTransport(response), resolve_host=lambda _: ["8.8.8.8"], sleep=delays.append,
        max_attempts=3, max_retry_delay=2)
    with pytest.raises((ValueError, httpx.HTTPError)):
        client.get("fixture-official", source(market).paths[0])
    assert len(calls) == (3 if failure in {"429", "timeout"} else 1)
    assert all(0 <= delay <= 2 for delay in delays)


def test_official_bytes_are_preserved_and_response_secrets_not_retained(market):
    body = (FIXTURES / "ecb-eurofxref-daily.xml").read_bytes()
    client = market[2].PublicHTTP(market[3].SourceRegistry([source(market)]),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body,
            headers={"Content-Type": "text/xml", "Set-Cookie": "private=x", "Authorization": "private"})),
        resolve_host=lambda _: ["8.8.8.8"], sleep=lambda _: None)
    result = client.get("fixture-official", source(market).paths[0])
    assert result.body == body
    assert result.headers == {"content-type": "text/xml"}


def test_nav_unit_date_and_fetch_date_are_independent(market):
    c = market[0]
    nav = c.NAV("000001", "A", "CNY", date(2024, 1, 2), Decimal("1.25"), Decimal("2.50"))
    assert nav.payload()["unit_nav"] == "1.25"
    assert nav.semantic_key().fields == ("000001", "A", "CNY", "UNIT_NAV")
    nav.validate(date(2026, 10, 12))
    for bad in [c.NAV("000001", "A", "USD?", date(2024, 1, 2), Decimal("1")),
                c.NAV("000001", "A", "CNY", date(2027, 1, 2), Decimal("1")),
                c.NAV("000001", "A", "CNY", date(2024, 1, 2), Decimal("NaN")),
                c.FX("EUR", "CNY", date(2024, 1, 2), Decimal("7"), Decimal("0"), "REFERENCE")]:
        with pytest.raises(ValueError):
            bad.validate(date(2026, 10, 12))


def test_each_semantic_key_separates_financial_meaning_without_dates(market):
    c = market[0]
    cases = [
        (c.NAV("X", "A", "CNY", date(2020, 1, 1), Decimal("1")),
         c.NAV("X", "B", "CNY", date(2020, 1, 1), Decimal("1"))),
        (c.FX("USD", "CNY", date(2020, 1, 1), Decimal("7"), Decimal("1"), "MID"),
         c.FX("USD", "CNY", date(2020, 1, 1), Decimal("7"), Decimal("100"), "MID")),
        (c.Index("NDX", "PRICE", "USD", date(2020, 1, 1), Decimal("100")),
         c.Index("NDX", "TOTAL_RETURN", "USD", date(2020, 1, 1), Decimal("100"))),
        (c.Quote("B", "CLIENT_BUY", "CLEAN", "CNY", Decimal("100"), date(2020, 1, 1), Decimal("99")),
         c.Quote("B", "CLIENT_SELL", "CLEAN", "CNY", Decimal("100"), date(2020, 1, 1), Decimal("99"))),
        (c.Constraint("X", "A", "OTC", "DAILY", "CNY", date(2020, 1, 1), "SUSPENDED", None),
         c.Constraint("X", "A", "OTHER", "DAILY", "CNY", date(2020, 1, 1), "SUSPENDED", None)),
    ]
    for left, right in cases:
        assert left.semantic_key() != right.semantic_key()
    assert c.NAV("X", "A", "CNY", date(2020, 1, 1), Decimal("1")).semantic_key() == \
           c.NAV("X", "A", "CNY", date(2026, 1, 1), Decimal("2")).semantic_key()
    assert c.classify("account_history") == "A"
    assert c.classify("bond_contract") == "C"
    assert c.classify("nav") == "B"
    with pytest.raises(ValueError):
        c.classify("unknown")


def test_calendar_disclosure_window_and_unknown_are_explicit(market):
    f = market[1]
    calendar = f.Calendar("official-fixture", "v1", "Asia/Shanghai",
        frozenset({date(2026, 10, 8), date(2026, 10, 9), date(2026, 10, 12)}),
        date(2026, 10, 8), date(2026, 10, 12), time(18))
    assert f.evaluate(date(2026, 10, 9), datetime(2026, 10, 12, 8, tzinfo=timezone.utc), calendar, 0).status == "FRESH"
    assert f.evaluate(date(2026, 10, 9), datetime(2026, 10, 12, 12, tzinfo=timezone.utc), calendar, 0).status == "STALE"
    assert f.evaluate(date(2026, 10, 9), datetime(2026, 10, 12, 8, tzinfo=timezone.utc), None, 3).reason == "CALENDAR_UNKNOWN"
    assert f.evaluate(None, datetime(2026, 10, 12, 8, tzinfo=timezone.utc), calendar, 3).status == "MISSING"
    assert f.evaluate(date(2026, 10, 9), datetime(2026, 10, 12, 8, tzinfo=timezone.utc), calendar, 3, conflict=True).status == "CONFLICT"


def test_parser_failure_partial_coverage_and_qdii_calendar_lag_preserve_uncertainty(market):
    from pam.market.observations import publish_complete_manifest
    with pytest.raises(ValueError):
        publish_complete_manifest(expected_members=["A", "B"], accepted_members=["A"])
    with pytest.raises((ValueError, TypeError)):
        market[0].from_payload("nav", {"cumulative_nav": "2"})
    calendar = market[1].Calendar("QDII-source-specific", "v1", "Asia/Shanghai",
        frozenset({date(2026, 10, 8), date(2026, 10, 9), date(2026, 10, 12)}),
        date(2026, 10, 8), date(2026, 10, 12), time(18))
    result = market[1].evaluate(date(2026, 10, 9), datetime(2026, 10, 12, 12, tzinfo=timezone.utc),
                               calendar, 0, disclosure_lag=1)
    assert result.status == "FRESH" and result.as_of_date == date(2026, 10, 9)


def test_host_budget_never_sleeps_an_unbounded_queue(market):
    client = market[2].PublicHTTP(market[3].SourceRegistry([source(market, min_interval_seconds=100)]),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"fixture", headers={"Content-Type": "text/xml"})),
        resolve_host=lambda _: ["8.8.8.8"], sleep=lambda delay: pytest.fail("host queue must skip instead of sleeping 100 seconds"),
        clock=lambda: 0, max_retry_delay=2)
    assert client.get("fixture-official", source(market).paths[0]).body == b"fixture"
    with pytest.raises(ValueError):
        client.get("fixture-official", source(market).paths[0])


def test_public_decimal_canonicalization_rejects_overflow_without_rounding(market):
    c = market[0]
    left = c.NAV("X", "A", "CNY", date(2020, 1, 1), Decimal("1.00"))
    right = c.NAV("X", "A", "CNY", date(2020, 1, 1), Decimal("1.0"))
    assert left.payload() == right.payload()
    assert left.payload()["unit_nav"] == "1"
    for value in [Decimal("1e10000"), Decimal("0.0000000000000000001")]:
        with pytest.raises(ValueError):
            c.NAV("X", "A", "CNY", date(2020, 1, 1), value).validate(date(2026, 10, 12))
    assert c.FX("USD", "CNY", date(2020, 1, 1), Decimal("7"), Decimal("100.00"), "MID").semantic_key() == \
           c.FX("USD", "CNY", date(2020, 1, 1), Decimal("7"), Decimal("100"), "MID").semantic_key()
