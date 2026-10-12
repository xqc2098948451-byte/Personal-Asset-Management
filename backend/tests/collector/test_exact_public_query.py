"""Exact anonymous GET targets; synthetic bytes never validate a business source."""
from dataclasses import replace
from datetime import timezone
import hashlib

from django.core.management import call_command
from django.db import connection, connections
import httpx
import pytest

from pam.market.http import PublicHTTP
from pam.market.registry import BUSINESS_SOURCES, SourceRegistry, SourceSpec


HOST = "www.nffund.com"
TARGET = "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452"
URL = "https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452"


def specification(*targets):
    return SourceSpec("exact-query-fixture", "v1", HOST, targets or (TARGET,),
        ("application/octet-stream",), 4096, "FIXTURE_ONLY / NOT_BUSINESS_SOURCE / NOT_VALIDATED",
        0.1, "unvalidated-fixture-calendar", "Asia/Shanghai")


@pytest.fixture
def isolated_market_db(tmp_path, django_db_blocker):
    # archive() owns its outermost short transaction. Do not wrap it in TestCase's
    # atomic block or flush immutable seed rows during transaction-test teardown.
    original = connection.settings_dict["NAME"]
    connection.close()
    database = tmp_path / "query-evidence.scratch.sqlite3"
    connection.settings_dict["NAME"] = str(database)
    with django_db_blocker.unblock():
        try:
            call_command("migrate", verbosity=0, interactive=False)
            yield database
        finally:
            connections.close_all()
            connection.settings_dict["NAME"] = original


def test_complete_literal_target_is_allowed_without_creating_a_business_source():
    spec = specification()
    registry = SourceRegistry([spec])
    assert registry.resolve("exact-query-fixture", URL) is spec
    assert BUSINESS_SOURCES == ()


@pytest.mark.parametrize("target", [
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016453",
    "/nfwebApi/fund/historyNewValue?startDate=2026-10-12&endDate=&fundCode=016452",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=2026-10-12&fundCode=016452",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452&fundCode=016452",
    "/nfwebApi/fund/historyNewValue?startDate=&fundCode=016452",
    "/nfwebApi/fund/historyNewValue?endDate=&fundCode=016452",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452&extra=1",
    "/nfwebApi/fund/historyNewValue?fundCode=016452&startDate=&endDate=",
    "/nfwebApi/fund/historyNewValue?endDate=&startDate=&fundCode=016452",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452&",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452?",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=%30%31%36%34%35%32",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=+016452",
    "/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452+",
    "/nfwebApi/fund/%68istoryNewValue?startDate=&endDate=&fundCode=016452",
    "/nfwebApi/fund/./historyNewValue?startDate=&endDate=&fundCode=016452",
    "/nfwebApi/fund/historyNewValue",
    "/nfwebApi/fund/historyNewValue?",
])
def test_query_variants_are_rejected_before_dns_or_http(target):
    requests = []
    client = PublicHTTP(SourceRegistry([specification()]),
        transport=httpx.MockTransport(lambda request: requests.append(request)),
        resolve_host=lambda _: pytest.fail("an unapproved target must never resolve DNS"))
    with pytest.raises(ValueError):
        client.get("exact-query-fixture", target)
    assert requests == []


@pytest.mark.parametrize("url", [
    "http://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "HTTPS://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://WWW.NFFUND.COM/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://www.nffund.com:443/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://www.nffund.com:444/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://user:secret@www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://@www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://www.nffund.com.evil.test/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://www.nffund.com./nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://%77ww.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452#",
    "https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452#fragment",
    " https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
    "https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452\n",
    "https://www.nf\tfund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452",
])
def test_only_the_complete_canonical_url_is_accepted(url):
    with pytest.raises(ValueError):
        SourceRegistry([specification()]).resolve("exact-query-fixture", url)


@pytest.mark.parametrize("url", [
    "https://www.nffund.com/legacy?fundCode=016452",
    "https://www.nffund.com/legacy?",
    "https://www.nffund.com/legacy#",
    "https://WWW.NFFUND.COM/legacy",
    "https://www.nffund.com:443/legacy",
    "https://@www.nffund.com/legacy",
    "https://www.nffund.com/legacy\n",
])
def test_existing_no_query_source_has_no_implicit_query_or_url_normalization(url):
    registry = SourceRegistry([specification("/legacy")])
    assert registry.resolve("exact-query-fixture", "https://www.nffund.com/legacy") is registry.specs["exact-query-fixture"]
    with pytest.raises(ValueError):
        registry.resolve("exact-query-fixture", url)


def test_unregistered_source_and_cross_target_combinations_cannot_request():
    # Each literal is independent. A registry cannot assemble a third combination.
    registry = SourceRegistry([specification("/one?code=A&date=", "/two?code=B&date=2026-10-12")])
    for url in ["https://www.nffund.com/one?code=B&date=2026-10-12",
                "https://www.nffund.com/two?code=A&date=",
                "https://www.nffund.com/one?code=A&date=2026-10-12"]:
        with pytest.raises(ValueError):
            registry.resolve("exact-query-fixture", url)
    with pytest.raises(KeyError):
        registry.resolve("not-registered", URL)


@pytest.mark.django_db
def test_existing_stored_source_version_has_identical_serialization_and_zero_query():
    from pam.market.models import MarketSource
    from pam.market.registry import register_source
    # Literal serialization from the original no-query contract, including lists.
    old_payload = dict(identifier="exact-query-fixture", version="v1", host="www.nffund.com",
        paths=["/legacy"], mime_types=["application/octet-stream"], max_bytes=4096,
        terms_review="FIXTURE_ONLY / NOT_BUSINESS_SOURCE / NOT_VALIDATED", min_interval_seconds=0.1,
        calendar_id="unvalidated-fixture-calendar", timezone="Asia/Shanghai")
    old = MarketSource.objects.create(identifier="exact-query-fixture", version="v1", spec=old_payload)
    assert register_source(specification("/legacy")).pk == old.pk
    old.refresh_from_db()
    assert old.spec == old_payload
    registry = SourceRegistry([SourceSpec(**old.spec)])
    assert registry.resolve(old.identifier, "https://www.nffund.com/legacy").version == "v1"
    with pytest.raises(ValueError):
        registry.resolve(old.identifier, URL)
    with pytest.raises(ValueError, match="immutable"):
        register_source(specification())
    revised = register_source(replace(specification(), version="v2"))
    assert revised.pk != old.pk and revised.spec["paths"] == [TARGET]
    old.refresh_from_db()
    assert old.spec == old_payload
    assert MarketSource.objects.count() == 2


@pytest.mark.parametrize("target", [
    "/one?", "/one??code=A", "/one?code=A?extra=B", "/one?code=A&code=A",
    "/one?code=A&", "/one?code", "/one?=A", "/one?code=A+B", "/one?code=%41",
    "/%6fne?code=A", "/one?code=A#fragment", "/one?code=A\n", "/one?code= A",
    "/one\two?code=A", "/one/../two?code=A", "/one/./two?code=A", "//evil.test/one?code=A",
    "/one?code=\uFF21", "/o\uFF4Ee?code=A", "/one?code=A;code=B", "/one?code=A=other",
])
def test_ambiguous_or_encoded_query_targets_cannot_be_declared(target):
    with pytest.raises(ValueError):
        specification(target)


def test_full_target_survives_actual_httpx_url_and_immutable_evidence(tmp_path, isolated_market_db):
    from pam.market.evidence import BodyStore, archive
    from pam.market.models import RawMarketEvidence
    from pam.market.registry import register_source
    requests = []
    body = b"synthetic query response; NOT_BUSINESS_SOURCE / NOT_VALIDATED"

    def respond(request):
        requests.append(request)
        return httpx.Response(200, content=body, headers={"Content-Type": "application/octet-stream"})

    spec = specification()
    result = PublicHTTP(SourceRegistry([spec]), transport=httpx.MockTransport(respond),
        resolve_host=lambda _: ["8.8.8.8"]).get("exact-query-fixture", TARGET)
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert requests[0].url.raw_path == b"/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452"
    assert str(requests[0].url) == URL == result.url
    assert requests[0].url.raw_host == b"www.nffund.com"
    assert "authorization" not in requests[0].headers and "cookie" not in requests[0].headers
    assert result.body == body and result.fetched_at.tzinfo is timezone.utc
    source = register_source(spec)
    store = BodyStore(tmp_path / "private-query-bodies")
    record = archive(source, store, result.body, fetched_at=result.fetched_at,
        mime_type=result.headers["content-type"], request_path=TARGET,
        parser_version="synthetic-unparsed-query-v1")
    saved = RawMarketEvidence.objects.get(pk=record.pk)
    saved.full_clean()
    assert saved.request_path == TARGET
    assert "https://" + source.spec["host"] + saved.request_path == str(requests[0].url)
    assert saved.content_hash == hashlib.sha256(body).hexdigest()
    assert store.read(saved.body_id) == body
    assert source.validation_status == "NOT_VALIDATED"
    assert connection.settings_dict["NAME"] == str(isolated_market_db)
    assert isolated_market_db.is_file()
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode")
        assert cursor.fetchone()[0] == "delete"
        cursor.execute("PRAGMA foreign_keys")
        assert cursor.fetchone()[0] == 1
        cursor.execute("PRAGMA foreign_key_check")
        assert cursor.fetchall() == []


@pytest.mark.parametrize("failure", ["private-dns", "mixed-dns", "redirect", "mime", "size", "429"])
def test_explicit_query_keeps_all_http_safety_boundaries(failure):
    requests = []

    def respond(request):
        requests.append(request)
        if failure == "redirect":
            return httpx.Response(302, headers={"Location": URL + "&extra=1", "Set-Cookie": "secret=x"})
        if failure == "429":
            return httpx.Response(429, headers={"Retry-After": "3600"})
        return httpx.Response(200, content=b"x" * (4097 if failure == "size" else 1),
            headers={"Content-Type": "text/html" if failure == "mime" else "application/octet-stream"})

    addresses = {"private-dns": ["127.0.0.1"], "mixed-dns": ["8.8.8.8", "198.18.0.1"]}.get(failure, ["8.8.8.8"])
    delays = []
    client = PublicHTTP(SourceRegistry([specification()]), transport=httpx.MockTransport(respond),
        resolve_host=lambda _: addresses, max_retry_delay=2, sleep=delays.append)
    with pytest.raises((ValueError, httpx.HTTPError)):
        client.get("exact-query-fixture", TARGET)
    assert len(requests) == (0 if failure in {"private-dns", "mixed-dns"} else 3 if failure == "429" else 1)
    assert all(0 <= delay <= 2 for delay in delays)
    assert all(request.url.raw_path == TARGET.encode("ascii") for request in requests)
    assert all("authorization" not in request.headers and "cookie" not in request.headers for request in requests)
