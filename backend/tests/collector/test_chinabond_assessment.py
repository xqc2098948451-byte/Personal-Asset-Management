"""ACR-002/003 isolated transport; response bytes are synthetic, never source validation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import threading

import httpx
import pytest


QUOTE = "https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation"
DETAIL = "https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode"
CODES = ("250420", "230407", "250220", "269953", "2604103", "260016")
QUOTED = b'{"cashBondList":[{"bondCode":"250420","sellDirtyPrice":"101.2"}],"newIssueBondList":[]}'


def test_assessment_contract_has_an_isolated_implementation():
    assert importlib.util.find_spec("pam.market.chinabond_assessment") is not None, "ACR-002 assessment transport missing"


class Clock:
    def __init__(self):
        self.wall = datetime(2026, 10, 13, 4, tzinfo=timezone.utc)
        self.tick = 0.0
        self.waits = []

    def advance(self, seconds):
        self.tick += seconds
        self.wall += timedelta(seconds=seconds)

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.advance(seconds)


@pytest.fixture
def harness(monkeypatch, tmp_path):
    assert importlib.util.find_spec("pam.market.chinabond_assessment") is not None, "ACR-002 assessment transport missing"
    from pam.market import chinabond_assessment as module
    clock = Clock()
    requests, factories, dns = [], [], []
    answers = []

    def respond(request):
        requests.append((clock.tick, request))
        if answers:
            answer = answers.pop(0)
            response = answer(request) if callable(answer) else answer
        elif str(request.url) == QUOTE:
            response = httpx.Response(200, content=QUOTED, headers={"Content-Type": "application/json"})
        else:
            code = request.content.decode().split("=", 1)[1]
            response = httpx.Response(200, json={"success": True, "data": {"list": [{"bondCode": code, "couponIntrstRate": None}]}})
        # Real HTTPTransport provides an unread stream. Turn preloaded synthetic
        # JSON fixtures into that boundary; compressed cases already use streams.
        if response.is_stream_consumed:
            return httpx.Response(response.status_code, headers=response.headers, stream=httpx.ByteStream(response.content))
        return response

    def factory(**kwargs):
        factories.append(kwargs)
        return httpx.MockTransport(respond)

    def resolve(host):
        dns.append(host)
        return ["8.8.8.8", "2001:4860:4860::8888"]

    monkeypatch.setattr(module.httpx, "HTTPTransport", factory)
    monkeypatch.setattr(module, "public_addresses", resolve)
    monkeypatch.setattr(module, "_utcnow", lambda: clock.wall)
    monkeypatch.setattr(module, "_monotonic", lambda: clock.tick)
    monkeypatch.setattr(module, "_sleep", clock.sleep)
    phase = tmp_path / "private-phase"
    service = module.ChinaBondAssessment(phase)
    return module, service, phase, clock, requests, factories, dns, answers


def test_fixed_quote_wire_and_exclusive_evidence(harness):
    _, service, phase, _, requests, factories, dns, _ = harness
    result = service.quote()
    request = requests[0][1]
    assert request.method == "POST" and str(request.url) == QUOTE
    assert request.url.raw_path == b"/dbiw/getCashAndNewIssueBondQuotation"
    assert request.content == b'{"quotationDate":"2026-10-13","bondFeature":"","bondNameAbbr":"","remTerm":"","traderCode":"0002","sortInfoForFirstTab":"","sortInfoForSecondTab":""}'
    assert request.headers["content-type"] == "application/json"
    assert request.headers["accept-encoding"] == "identity"
    assert all(name not in request.headers for name in ("authorization", "cookie", "origin", "referer", "x-requested-with"))
    assert dns == ["www.chinabond.com.cn"]
    assert factories[0]["verify"] is True and factories[0]["trust_env"] is False and factories[0]["retries"] == 0
    assert factories[0]["limits"].max_connections == 1 and factories[0]["limits"].max_keepalive_connections == 0
    assert request.extensions["timeout"] == {"connect": 5, "read": 10, "write": 10, "pool": 10}
    assert result["status_code"] == 200 and result["http_success"] is True and result["schema_valid"] is True
    assert result["body_sha256"] == hashlib.sha256(QUOTED).hexdigest() and result["prefix_sha256"] is None
    assert result["body_path"] is None and result["body_retention"] == "NOT_RETAINED"
    projection = json.loads(Path(result["projection_path"]).read_text())
    assert projection["body_sha256"] == hashlib.sha256(QUOTED).hexdigest()
    assert projection["rows"][0]["bond_code"] == "250420"
    assert projection["rows"][0]["body_sha256"] == projection["body_sha256"]
    assert projection["rows"][0]["fetched_at"] == projection["fetched_at"]
    assert projection["rows"][0]["fields"]["sellDirtyPrice"]["value"] == "101.2"
    stored = json.loads(Path(result["metadata_path"]).read_text())
    assert stored["request_body_sha256"] == hashlib.sha256(request.content).hexdigest()
    assert stored["target"] == str(request.url) and len(stored["git_sha"]) == 40
    assert stored["source_status"] == "NOT_VALIDATED" and stored["contract_version"] == "ACR-004-v1"
    assert stored["started_at"] == "2026-10-13T04:00:00+00:00"


@pytest.mark.parametrize("code", CODES)
def test_six_detail_codes_have_exact_form_wire_and_identity(harness, code):
    _, service, _, _, requests, _, _, _ = harness
    result = service.detail(code)
    assert result["schema_valid"] and not result["missing"]
    assert str(requests[0][1].url) == DETAIL and requests[0][1].content == ("bondCode=" + code).encode("ascii")
    assert requests[0][1].headers["content-type"] == "application/x-www-form-urlencoded; charset=UTF-8"


@pytest.mark.parametrize("code", [250420, True, None, "", "250421", "2604106", "0250420", "250420&token=x", "250420 ", "２５０４２０", "%32%35%30%34%32%30"])
def test_unapproved_code_never_resolves_or_requests(harness, code):
    _, service, _, _, requests, _, dns, _ = harness
    with pytest.raises(ValueError):
        service.detail(code)
    assert requests == dns == []


def test_public_surface_has_no_passthrough_or_resume(harness):
    module, service, phase, _, requests, _, _, _ = harness
    for kwargs in ({"url": QUOTE}, {"body": {}}, {"headers": {}}, {"date": "2026-10-13"}, {"transport": httpx.MockTransport(lambda _: None)}, {"cookie": "x"}, {"verify": False}):
        with pytest.raises(TypeError):
            service.quote(**kwargs)
        with pytest.raises(TypeError):
            module.ChinaBondAssessment(phase.parent / "other", **kwargs)
    with pytest.raises(FileExistsError):
        module.ChinaBondAssessment(phase)
    assert not hasattr(service, "post") and requests == []


@pytest.mark.parametrize("target,body,mime,code", [
    ("https://other.test/private", b"x", "application/json", None),
    (QUOTE + "?extra=1", b"{}", "application/json", None),
    ("http://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation", b"{}", "application/json", None),
    (DETAIL, b"bondCode=250420&extra=1", "application/x-www-form-urlencoded; charset=UTF-8", "250420"),
    (DETAIL, b"bondCode=250421", "application/x-www-form-urlencoded; charset=UTF-8", "250420"),
    (DETAIL, b"bondCode=%32%35%30%34%32%30", "application/x-www-form-urlencoded; charset=UTF-8", "250420"),
    (DETAIL, b"bondCode=250420", "text/plain", "250420"),
    (DETAIL, b"bondCode=250421", "application/x-www-form-urlencoded; charset=UTF-8", "250421"),
    (QUOTE, b'{"quotationDate":"2026-10-13","traderCode":"0001"}', "application/json", None),
    (QUOTE, b"{}", "application/json", "250420"),
])
def test_internal_request_boundary_rejects_unapproved_tuple_before_evidence_or_network(harness, target, body, mime, code):
    _, service, phase, _, requests, _, dns, _ = harness
    before = {p: p.read_bytes() for p in phase.rglob("*") if p.is_file()}
    with pytest.raises(ValueError):
        service._request(target, body, mime, code)
    assert requests == dns == []
    assert {p: p.read_bytes() for p in phase.rglob("*") if p.is_file()} == before
    assert service.quote()["schema_valid"]


def test_internal_boundary_rejects_string_subclass_equality_spoof(harness):
    _, service, phase, _, requests, _, dns, _ = harness
    class Spoof(str):
        def __eq__(self, other):
            return True
    body = b'{"quotationDate":"2026-10-13","bondFeature":"","bondNameAbbr":"","remTerm":"","traderCode":"0002","sortInfoForFirstTab":"","sortInfoForSecondTab":""}'
    before = list(phase.rglob("*"))
    with pytest.raises(ValueError):
        service._request(Spoof("https://other.test/private"), body, "application/json", None)
    assert requests == dns == [] and list(phase.rglob("*")) == before


def test_oversize_prefix_is_hashed_without_body_or_projection(harness):
    _, service, _, _, _, _, _, answers = harness
    prefix = QUOTED + b" " * (2 * 1024 * 1024 - len(QUOTED))
    answers.append(httpx.Response(200, stream=Chunks([prefix, b"overflow"]), headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["reason"] == "SIZE_LIMIT" and not result["schema_valid"] and result["body_sha256"] is None
    assert result["body_retention"] == "NOT_RETAINED" and result["body_path"] is None
    assert result["projection_path"] is None
    assert result["prefix_sha256"] == hashlib.sha256(prefix).hexdigest()


def test_phase_preserves_existing_files_and_rejects_symlink_parent(harness):
    module, _, phase, _, _, _, _, _ = harness
    sentinel = phase / "old"
    sentinel.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        module.ChinaBondAssessment(phase)
    assert sentinel.read_bytes() == b"original"
    link = phase.parent / "link"
    try:
        link.symlink_to(phase, target_is_directory=True)
    except OSError:
        # A directory junction exercises the same real reparse-point boundary
        # on Windows accounts without the symbolic-link privilege.
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(phase)], check=True, capture_output=True)
    with pytest.raises(ValueError):
        module.ChinaBondAssessment(link / "escape")
    assert not (phase / "escape").exists()


def test_eight_attempts_two_quotes_sixty_seconds_six_details_once(harness):
    _, service, _, _, requests, factories, dns, _ = harness
    first = service.quote()
    second = service.quote()
    for code in CODES:
        service.detail(code)
    assert [item[0] for item in requests] == [0, 60, 65, 70, 75, 80, 85, 90]
    assert len(factories) == len(dns) == 8
    assert first["metadata_path"] != second["metadata_path"]
    assert first["body_path"] is second["body_path"] is None
    assert json.loads(Path(first["projection_path"]).read_text())["body_sha256"] == json.loads(Path(second["projection_path"]).read_text())["body_sha256"]
    with pytest.raises(ValueError):
        service.quote()
    for code in CODES:
        with pytest.raises(ValueError):
            service.detail(code)
    assert len(requests) == 8


def test_concurrent_duplicate_detail_is_reserved_once(harness):
    _, service, _, _, requests, _, _, _ = harness
    start = threading.Barrier(3)
    def invoke():
        start.wait()
        try:
            return service.detail("250420")["schema_valid"]
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(invoke), pool.submit(invoke)]
        start.wait()
        assert sorted(f.result() for f in pending) == [False, True]
    assert len(requests) == 1


def test_midnight_before_send_refuses_phase_date_even_after_wait(harness):
    _, service, _, clock, requests, _, _, _ = harness
    clock.wall = datetime(2026, 10, 13, 15, 59, 59, tzinfo=timezone.utc)
    service.quote()
    result = service.quote()
    assert len(requests) == 1 and result["reason"] == "DATE_ROLLOVER" and result["status_code"] is None


def test_stalled_clock_cannot_send_before_minimum_interval(harness, monkeypatch):
    module, service, _, _, requests, _, _, _ = harness
    service.quote()
    monkeypatch.setattr(module, "_sleep", lambda _: None)
    result = service.quote()
    assert result["reason"] == "CLOCK_BUDGET" and len(requests) == 1


@pytest.mark.parametrize("kind,minimum", [("detail", 5), ("quote", 60)])
def test_transport_construction_delay_cannot_shorten_actual_send_interval(harness, monkeypatch, kind, minimum):
    module, service, _, clock, requests, _, _, _ = harness
    original_factory = module.httpx.HTTPTransport
    creations = 0

    def delayed_factory(**kwargs):
        nonlocal creations
        creations += 1
        if creations == 1:
            clock.advance(10)
        return original_factory(**kwargs)

    monkeypatch.setattr(module.httpx, "HTTPTransport", delayed_factory)
    if kind == "detail":
        service.detail("250420")
        service.detail("230407")
    else:
        service.quote()
        service.quote()
    assert len(requests) == 2
    assert requests[1][0] - requests[0][0] >= minimum


def test_date_rollover_during_transport_construction_cannot_send(harness, monkeypatch):
    module, service, _, clock, requests, _, _, _ = harness
    original_factory = module.httpx.HTTPTransport

    def delayed_factory(**kwargs):
        clock.advance(13 * 3600)
        return original_factory(**kwargs)

    monkeypatch.setattr(module.httpx, "HTTPTransport", delayed_factory)
    result = service.quote()
    assert result["reason"] == "DATE_ROLLOVER"
    assert requests == [] and result["status_code"] is None


def test_nonfinite_clock_refuses_network_and_retains_negative_evidence(harness, monkeypatch):
    module, service, _, _, requests, _, dns, _ = harness
    monkeypatch.setattr(module, "_monotonic", lambda: float("nan"))
    result = service.quote()
    assert result["reason"] == "CLOCK_BUDGET" and requests == dns == []
    assert Path(result["metadata_path"]).is_file()


@pytest.mark.parametrize("addresses", [[], ["127.0.0.1"], ["8.8.8.8", "198.18.0.1"], ["::1"], ["bad"], ["192.168.1.1"]])
def test_dns_block_is_preserved_and_latched(harness, monkeypatch, addresses):
    module, service, _, _, requests, _, _, _ = harness
    monkeypatch.setattr(module, "public_addresses", lambda _: addresses)
    result = service.quote()
    assert result["reason"] == "DNS_BLOCK" and result["status_code"] is None
    assert Path(result["metadata_path"]).is_file() and result["body_sha256"] is None
    monkeypatch.setattr(module, "public_addresses", lambda _: ["8.8.8.8"])
    with pytest.raises(ValueError):
        service.detail("250420")
    assert requests == []


def test_dns_is_rechecked_each_request_and_resolution_exception_has_no_raw_exception_secret(harness, monkeypatch):
    module, service, phase, _, requests, _, _, _ = harness
    service.detail("250420")
    def fail(_):
        raise OSError("unsafe token=server-secret")
    monkeypatch.setattr(module, "public_addresses", fail)
    result = service.detail("230407")
    assert result["reason"] == "DNS_BLOCK" and len(requests) == 1
    assert b"server-secret" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


@pytest.mark.parametrize("status", [401, 403, 412, 429, 500, 503])
def test_upstream_block_is_one_attempt_and_body_evidence_survives(harness, status):
    _, service, phase, _, requests, _, _, answers = harness
    body = b'{"message":"synthetic upstream block"}'
    answers.append(httpx.Response(status, content=body, headers={"Content-Type": "application/json", "Location": "https://user:secret@other.test/path?token=secret#secret", "Set-Cookie": "session=secret"}))
    result = service.quote()
    assert result["status_code"] == status and not result["http_success"] and not result["schema_valid"]
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest() and result["body_path"] is None
    assert result["body_retention"] == "NOT_RETAINED"
    assert result["location"] is None and result["location_present"] is True and result["location_redacted"] is True
    with pytest.raises(ValueError):
        service.detail("250420")
    assert len(requests) == 1
    assert b"session=secret" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


@pytest.mark.parametrize("status", [301, 302, 307, 308, 400, 404])
def test_path_failure_stops_quote_but_allows_independent_detail(harness, status):
    _, service, _, _, requests, _, _, answers = harness
    body = b'{"message":"synthetic path failure"}'
    answers.append(httpx.Response(status, content=body, headers={"Content-Type": "application/json", "Location": "https://other.test/path"}))
    result = service.quote()
    assert result["status_code"] == status and result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["body_path"] is None and not result["schema_valid"]
    assert result["body_retention"] == "NOT_RETAINED"
    with pytest.raises(ValueError):
        service.quote()
    assert service.detail("250420")["schema_valid"] and len(requests) == 2


def test_detail_404_stops_detail_endpoint_but_allows_quote(harness):
    _, service, _, _, requests, _, _, answers = harness
    answers.append(httpx.Response(404, json={"message": "synthetic not found"}))
    assert service.detail("250420")["status_code"] == 404
    with pytest.raises(ValueError):
        service.detail("230407")
    assert service.quote()["schema_valid"] and len(requests) == 2


@pytest.mark.parametrize("body,mime", [(b'{"cashBondList":{}}', "application/json"), (b'{broken', "application/json"), (b'plain', "text/html")])
def test_schema_or_mime_failure_stops_only_its_endpoint(harness, body, mime):
    _, service, _, _, requests, _, _, answers = harness
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": mime}))
    assert not service.quote()["schema_valid"]
    with pytest.raises(ValueError):
        service.quote()
    assert service.detail("250420")["schema_valid"] and len(requests) == 2


@pytest.mark.parametrize("exception", [httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError])
def test_transport_error_latches_without_retry_or_secret_error_text(harness, exception):
    _, service, phase, _, requests, _, _, answers = harness
    def fail(request):
        raise exception("token=private synthetic failure", request=request)
    answers.append(fail)
    result = service.quote()
    assert result["reason"] == "TRANSPORT_BLOCK" and result["status_code"] is None and result["body_sha256"] is None
    with pytest.raises(ValueError):
        service.quote()
    assert len(requests) == 1 and b"private synthetic" not in Path(result["metadata_path"]).read_bytes()


@pytest.mark.parametrize("body,mime", [
    (b'{"cashBondList":[],"newIssueBondList":[]}', "text/html"),
    (b'{"cashBondList":[],"cashBondList":[],"newIssueBondList":[]}', "application/json"),
    (b'{"cashBondList":[],"newIssueBondList":[],"x":NaN}', "application/json"),
    (b'{"cashBondList":[],"newIssueBondList":[],"x":Infinity}', "application/json"),
    (b'[]', "application/json"), (b'{broken', "application/json"), (b'\xff', "application/json"),
    (b'{"cashBondList":{},"newIssueBondList":[]}', "application/json"),
    (b'{"cashBondList":[1],"newIssueBondList":[]}', "application/json"),
    (b'{"cashBondList":[]}', "application/json"),
    (b'{"cashBondList":[],"newIssueBondList":[],"nested":' + b'[' * 40 + b'0' + b']' * 40 + b'}', "application/json"),
])
def test_unknown_schema_mime_json_keeps_exact_negative_evidence(harness, body, mime):
    _, service, _, _, _, _, _, answers = harness
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": mime}))
    result = service.quote()
    assert result["http_success"] is True and result["schema_valid"] is False and result["reason"] in {"MIME_UNKNOWN", "JSON_INVALID", "SCHEMA_UNKNOWN"}
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["body_path"] is None


def test_html_challenge_token_is_never_persisted_even_with_bad_mime(harness):
    _, service, phase, _, _, _, _, answers = harness
    body = b'<html><input name="token" value="synthetic-secret-token"></html>'
    answers.append(httpx.Response(412, content=body, headers={"Content-Type": "text/html", "Location": "https://other.test/one-time-secret-path?session=private"}))
    result = service.quote()
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest() and result["body_path"] is None
    assert result["location"] is None and result["location_present"] is True
    saved = b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
    assert b"synthetic-secret-token" not in saved and b"one-time-secret-path" not in saved


def test_untrusted_mime_header_is_saved_only_as_fixed_category(harness):
    _, service, phase, _, _, _, _, answers = harness
    answers.append(httpx.Response(200, content=b"FORBIDDEN-SENTINEL",
                                  headers={"Content-Type": "text/FORBIDDEN-SENTINEL"}))
    result = service.quote()
    assert result["mime_type"] == "UNKNOWN" and result["reason"] == "MIME_UNKNOWN"
    assert result["body_retention"] == "NOT_RETAINED" and result["body_path"] is None
    assert b"FORBIDDEN-SENTINEL" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


def test_redirect_hostname_is_not_retained_even_when_it_contains_a_secret(harness):
    _, service, phase, _, _, _, _, answers = harness
    location = "https://synthetic-secret-from-header.example/path?token=hidden"
    answers.append(httpx.Response(302, content=b"", headers={"Location": location}))
    result = service.quote()
    assert result["status_code"] == 302 and result["location_present"] is True
    assert result["location"] is None and result["location_redacted"] is True
    assert b"synthetic-secret-from-header" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


def test_exact_decimal_never_rounds_a_json_number_into_a_projected_price(harness):
    _, service, _, _, _, _, _, answers = harness
    body = b'{"cashBondList":[{"bondCode":"250420","sellDirtyPrice":0.10000000000000001}],"newIssueBondList":[]}'
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["schema_valid"] and result["body_sha256"] == hashlib.sha256(body).hexdigest()
    field = json.loads(Path(result["projection_path"]).read_text())["rows"][0]["fields"]["sellDirtyPrice"]
    assert field["status"] == "INVALID" and "value" not in field


@pytest.mark.parametrize("payload", [
    {"success": "true", "data": {"list": []}}, {"success": 1, "data": {"list": []}},
    {"success": True, "data": {"list": [{"bondCode": "250421"}]}},
    {"success": True, "data": {"list": [{"bondCode": 250420}]}},
    {"success": True, "data": {"list": [{"bondCode": "250420"}, {"bondCode": "250420"}]}},
    {"success": True, "data": {"list": [None]}}, {"success": True},
])
def test_detail_rejects_wrong_identity_or_conditional_structure(harness, payload):
    _, service, _, _, _, _, _, answers = harness
    answers.append(httpx.Response(200, json=payload))
    result = service.detail("250420")
    assert not result["schema_valid"] and result["reason"] == "SCHEMA_UNKNOWN"


@pytest.mark.parametrize("payload", [{"success": False}, {"success": True, "data": {"list": []}}])
def test_detail_explicit_missing_is_not_fabricated_or_host_block(harness, payload):
    _, service, _, _, requests, _, _, answers = harness
    answers.append(httpx.Response(200, json=payload))
    result = service.detail("250420")
    assert result["schema_valid"] is True and result["missing"] is True
    assert service.detail("230407")["schema_valid"] and len(requests) == 2


def test_unsuccessful_detail_never_projects_embedded_rows(harness):
    _, service, phase, _, _, _, _, answers = harness
    body = b'{"success":false,"data":{"list":[{"bondCode":"250420","remark":"FORBIDDEN-SENTINEL"}]}}'
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.detail("250420")
    assert result["schema_valid"] and result["missing"]
    assert json.loads(Path(result["projection_path"]).read_text())["rows"] == []
    assert b"FORBIDDEN-SENTINEL" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


@pytest.mark.parametrize("body", [
    b'{"cashBondList":[],"newIssueBondList":[],"api_key":"synthetic-secret"}',
    b'{"cashBondList":[],"newIssueBondList":[],"api\\u005fkey":"synthetic-secret"}',
    b'{"cashBondList":[],"newIssueBondList":[],"token":"synthetic-secret"}',
    b'{"cashBondList":[],"newIssueBondList":[],"extra":{"sessionId":"synthetic-secret"}}',
    b'{"token":"synthetic-secret","token":null}',
    b'{"access\\u0054oken":"synthetic-secret"}',
    b'{"token":"synthetic-secret",broken',
])
def test_unexpected_secret_is_never_retained(harness, body):
    _, service, phase, _, _, _, _, answers = harness
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json", "Set-Cookie": "unsafe=synthetic-secret"}))
    result = service.quote()
    assert result["reason"] in {"MISSING", "SCHEMA_UNKNOWN", "JSON_INVALID"}
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest() and result["body_path"] is None
    assert result["body_retention"] == "NOT_RETAINED"
    assert b"synthetic-secret" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


def test_second_request_has_empty_cookie_jar(harness):
    _, service, _, _, requests, _, _, answers = harness
    answers.append(httpx.Response(200, content=QUOTED, headers={"Content-Type": "application/json", "Set-Cookie": "session=synthetic-only"}))
    service.quote()
    service.detail("250420")
    assert all("cookie" not in request.headers for _, request in requests)


class Chunks(httpx.SyncByteStream):
    def __init__(self, chunks, before=None):
        self.chunks, self.before = chunks, before
        self.closed = False

    def __iter__(self):
        for chunk in self.chunks:
            if self.before:
                self.before()
            yield chunk

    def close(self):
        self.closed = True


def test_exact_size_and_overflow_prefix_have_distinct_hash_semantics(harness):
    _, service, _, _, _, _, _, answers = harness
    exact = b' ' * (2 * 1024 * 1024 - len(QUOTED)) + QUOTED
    answers.append(httpx.Response(200, content=exact, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["schema_valid"] and not result["truncated"] and result["body_sha256"] == hashlib.sha256(exact).hexdigest()
    stream = Chunks([b"x" * (2 * 1024 * 1024), b"overflow"])
    answers.append(httpx.Response(200, stream=stream, headers={"Content-Type": "application/json"}))
    result = service.detail("250420")
    assert result["reason"] == "SIZE_LIMIT" and result["truncated"] and result["body_sha256"] is None
    assert result["size"] == 2 * 1024 * 1024 and result["prefix_sha256"] == hashlib.sha256(b"x" * (2 * 1024 * 1024)).hexdigest()
    assert result["body_path"] is None  # Unparseable prefix cannot exclude secrets.
    assert stream.closed


def test_compressed_response_is_never_decoded_or_accepted(harness, monkeypatch):
    import gzip
    _, service, phase, _, requests, _, _, answers = harness
    wire = gzip.compress(b"synthetic-secret" * 1000000)
    answers.append(httpx.Response(200, stream=Chunks([wire]), headers={"Content-Type": "application/json", "Content-Encoding": "gzip"}))
    monkeypatch.setattr(httpx.Response, "iter_bytes", lambda *args, **kwargs: pytest.fail("compressed response must not invoke a decoder"))
    result = service.quote()
    assert result["reason"] == "UNSUPPORTED_ENCODING" and result["schema_valid"] is False
    assert result["content_encoding"] == "gzip" and result["body_sha256"] == hashlib.sha256(wire).hexdigest() and result["body_path"] is None
    assert result["prefix_sha256"] is None and result["wire_complete"] is True
    with pytest.raises(ValueError):
        service.quote()
    answers.append(httpx.Response(200, stream=Chunks([b'{"success":false}']), headers={"Content-Type": "application/json"}))
    assert service.detail("250420")["schema_valid"] and len(requests) == 2
    assert b"synthetic-secret" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


@pytest.mark.parametrize("encoding", ["br", "deflate", "gzip, identity", "IDENTITY", " identity", "identity "])
def test_unknown_or_nonliteral_encoding_is_hash_only_and_endpoint_latched(harness, encoding):
    _, service, _, _, requests, _, _, answers = harness
    answers.append(httpx.Response(200, stream=Chunks([QUOTED]), headers={"Content-Type": "application/json", "Content-Encoding": encoding}))
    result = service.quote()
    assert result["reason"] == "UNSUPPORTED_ENCODING" and result["body_path"] is None and not result["schema_valid"]
    with pytest.raises(ValueError):
        service.quote()
    assert service.detail("250420")["schema_valid"] and len(requests) == 2


def test_explicit_identity_encoding_is_accepted(harness):
    _, service, _, _, _, _, _, answers = harness
    answers.append(httpx.Response(200, stream=Chunks([QUOTED]), headers={"Content-Type": "application/json", "Content-Encoding": "identity"}))
    result = service.quote()
    assert result["schema_valid"] and result["body_sha256"] == hashlib.sha256(QUOTED).hexdigest()


def test_active_stream_deadline_keeps_incomplete_prefix(harness):
    _, service, _, clock, _, _, _, answers = harness
    stream = Chunks([b'{"cashBondList":', b'[],"newIssueBondList":[]}'], before=lambda: clock.advance(16))
    answers.append(httpx.Response(200, stream=stream, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["reason"] == "STREAM_TIMEOUT" and result["truncated"] and result["body_sha256"] is None
    assert result["prefix_sha256"] == hashlib.sha256(b'{"cashBondList":[],"newIssueBondList":[]}').hexdigest() and stream.closed
    assert result["body_path"] is None and result["projection_path"] is None


def test_read_failure_after_partial_body_has_only_prefix_hash(harness):
    _, service, _, _, _, _, _, answers = harness
    class Broken(httpx.SyncByteStream):
        def __iter__(self):
            yield b'{"cashBondList":'
            raise httpx.ReadTimeout("synthetic interrupted read")
    answers.append(httpx.Response(200, stream=Broken(), headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["reason"] == "TRANSPORT_BLOCK" and result["status_code"] == 200
    assert result["truncated"] and result["body_sha256"] is None
    assert result["prefix_sha256"] == hashlib.sha256(b'{"cashBondList":').hexdigest()
    assert result["body_path"] is None


def test_extra_metadata_is_hash_only_without_financial_normalization(harness):
    _, service, _, _, _, _, _, answers = harness
    body = b'{"cashBondList":[{"bondCode":"999999","currency":null}],"newIssueBondList":[],"metadata":{"date":"not-a-quote-date"}}'
    answers.append(httpx.Response(206, content=body, headers={"Content-Type": "application/json; charset=utf-8"}))
    result = service.quote()
    assert result["status_code"] == 206 and result["schema_valid"]
    assert result["body_path"] is None and result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["body_retention"] == "NOT_RETAINED" and result["source_status"] == "NOT_VALIDATED"
    assert json.loads(Path(result["projection_path"]).read_text())["rows"] == []


def test_unreviewed_large_finite_decimal_is_ignored_without_expansion(harness):
    _, service, phase, _, _, _, _, answers = harness
    body = b'{"cashBondList":[],"newIssueBondList":[],"metadata":{"x":1e999}}'
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["schema_valid"] and result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert json.loads(Path(result["projection_path"]).read_text())["rows"] == []
    assert b"1e999" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
    assert "observations" not in result and "quote_date" not in result and "lag" not in result


@pytest.mark.parametrize("key", ["api_key", "access_key", "authorization", "csrf", "xsrf", "token", "session", "credential", "API-Key", "csrfToken"])
@pytest.mark.parametrize("location", ["quote_root", "cash_row", "detail_data", "detail_row"])
def test_review_credentials_are_never_written_in_raw_json(harness, key, location):
    _, service, phase, _, _, _, _, answers = harness
    if location.startswith("detail"):
        payload = {"success": True, "data": {"list": [{"bondCode": "250420"}]}}
        target = payload["data"] if location == "detail_data" else payload["data"]["list"][0]
    else:
        payload = {"cashBondList": [{"bondCode": "250420"}], "newIssueBondList": []}
        target = payload if location == "quote_root" else payload["cashBondList"][0]
    target[key] = "synthetic-review-secret"
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.detail("250420") if location.startswith("detail") else service.quote()
    assert result["schema_valid"] is True and result["body_path"] is None
    assert result["body_retention"] == "NOT_RETAINED"
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    saved = b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
    assert b"synthetic-review-secret" not in saved


@pytest.mark.parametrize("payload,detail", [
    ({"cashBondList": [], "newIssueBondList": [], "futurePublicField": "unreviewed-value"}, False),
    ({"cashBondList": [{"bondCode": "250420", "futurePublicField": "unreviewed-value"}], "newIssueBondList": []}, False),
    ({"cashBondList": [], "newIssueBondList": [{"bondCode": "250420", "futurePublicField": "unreviewed-value"}]}, False),
    ({"success": True, "data": {"list": [{"bondCode": "250420"}]}, "futurePublicField": "unreviewed-value"}, True),
    ({"success": True, "data": {"list": [{"bondCode": "250420"}], "futurePublicField": "unreviewed-value"}}, True),
    ({"success": True, "data": {"list": [{"bondCode": "250420", "futurePublicField": "unreviewed-value"}]}}, True),
    ({"success": False, "data": {"futurePublicField": "unreviewed-value"}}, True),
    ({"cashBondList": [{"bondCode": "250420", "bondNameAbbr": {"unknown": "unreviewed-value"}}], "newIssueBondList": []}, False),
    ({"cashBondList": [], "newIssueBondList": [{"bondCode": "250420", "fxcs": ["unreviewed-value"]}]}, False),
    ({"success": True, "data": {"list": [{"bondCode": "250420", "remark": {"unknown": "unreviewed-value"}}]}}, True),
])
def test_review_unrecognized_fields_or_nested_values_are_hash_only(harness, payload, detail):
    _, service, phase, _, requests, _, _, answers = harness
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.detail("250420") if detail else service.quote()
    assert result["status_code"] == 200 and result["http_success"] is True
    assert result["schema_valid"] is True and result["body_path"] is None
    assert result["body_retention"] == "NOT_RETAINED"
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert b"unreviewed-value" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
    assert result["projection_path"] is not None
    assert len(requests) == 1


@pytest.mark.parametrize("payload,detail", [
    ({"cashBondList": [{"bondCode": "250420", "couponIntrstRate": None, "sellDirtyPrice": "101.2", "traderNameAbbr": "农业银行"}], "newIssueBondList": []}, False),
    ({"cashBondList": [], "newIssueBondList": [{"bondCode": "250420", "fxcs": "01", "issueInfoStr": None, "distStartDateStr": "2026-10-13", "issuePrice": 100}]}, False),
    ({"success": True, "data": {"list": [{"bondCode": "250420", "couponIntrstRate": None, "currencyDesc": "人民币", "remark": None, "prptlBondFlag": False}]}}, True),
    ({"success": True, "data": {"list": [{"bondCode": "250420", "remark": ""}]}}, True),
])
def test_reviewed_page_fields_only_write_typed_projection(harness, payload, detail):
    _, service, _, _, _, _, _, answers = harness
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.detail("250420") if detail else service.quote()
    assert result["schema_valid"] is True and result["body_retention"] == "NOT_RETAINED"
    assert result["body_path"] is None and result["projection_path"] is not None
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["source_status"] == "NOT_VALIDATED" and "observations" not in result


def test_projection_ignores_unknown_secrets_and_nonselected_bonds(harness):
    _, service, phase, _, _, _, _, answers = harness
    payload = {
        "cashBondList": [
            {"bondCode": "999999", "sellDirtyPrice": "999.9", "secret": "FORBIDDEN-SENTINEL"},
            {"bondCode": "250420", "sellDirtyPrice": "101.2", "traderNameAbbr": "农业银行",
             "bondNameAbbr": "password is FORBIDDEN-SENTINEL", "extra": "FORBIDDEN-SENTINEL"},
        ],
        "newIssueBondList": [],
        "metadata": {"credential": "FORBIDDEN-SENTINEL"},
    }
    body = json.dumps(payload, ensure_ascii=False).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["schema_valid"] and result["body_retention"] == "NOT_RETAINED"
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    projection = json.loads(Path(result["projection_path"]).read_text())
    assert len(projection["rows"]) == 1
    row = projection["rows"][0]
    assert row["bond_code"] == "250420" and row["fields"]["traderNameAbbr"]["value"] == "ABC_MATCH"
    assert row["fields"]["sellDirtyPrice"]["value"] == "101.2"
    assert row["fields"]["bondNameAbbr"]["status"] == "PRESENT_UNPROJECTED"
    saved = b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
    assert b"FORBIDDEN-SENTINEL" not in saved and b"999999" not in saved


@pytest.mark.parametrize("field,value", [
    ("sellDirtyPrice", "Basic YTpi"), ("sellDirtyPrice", "100000000000000000000"),
    ("traderNameAbbr", "农业银行 password is FORBIDDEN-SENTINEL"),
    ("curTimeStr", "2026-10-13 10:30:00 password is FORBIDDEN-SENTINEL"),
])
def test_projection_rejects_free_text_in_reviewed_fields(harness, field, value):
    _, service, phase, _, _, _, _, answers = harness
    body = json.dumps({"cashBondList": [{"bondCode": "250420", field: value}], "newIssueBondList": []},
                      ensure_ascii=False).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["schema_valid"] and result["body_path"] is None
    projection = json.loads(Path(result["projection_path"]).read_text())
    assert projection["rows"][0]["fields"][field]["status"] in {"INVALID", "PRESENT_UNPROJECTED"}
    saved = b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
    assert value.encode() not in saved


@pytest.mark.parametrize("value,kind", [
    ("09:05", "TIME_ONLY_UNZONED"),
    ("09:05:59", "TIME_ONLY_UNZONED"),
    ("2026-10-13 09:05", "DATETIME_UNZONED"),
    ("2026-10-13 09:05:59", "DATETIME_UNZONED"),
    ("2026-10-13T09:05:59+08:00", "DATETIME_ZONED"),
])
def test_cur_time_str_closed_projection_preserves_only_valid_shape(harness, value, kind):
    _, service, phase, _, _, _, _, answers = harness
    payload = {"cashBondList": [{"bondCode": "2604103", "curTimeStr": value}], "newIssueBondList": []}
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    projection = json.loads(Path(result["projection_path"]).read_text())
    assert projection["projection_version"] == "chinabond-six-bond-v2"
    field = projection["rows"][0]["fields"]["curTimeStr"]
    assert field == {"path": "$.cashBondList[0].curTimeStr", "status": "PROJECTED",
                     "value": value, "time_kind": kind, "time_status": "NOT_VALIDATED"}
    assert field["path"] in json.dumps(projection) and result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["body_path"] is None and result["body_retention"] == "NOT_RETAINED"
    assert not any(p.suffix == ".body" for p in phase.rglob("*"))


@pytest.mark.parametrize("value", [
    "24:00", "09:60", "2026-02-30 09:05", "2026-10-13 25:05:00",
    "2026-10-13T09:05:59+25:00", "2026-10-13T09:05:59+08:60",
    "2026-10-13T09:05:59+00:99", "09:05 ", "09:05:59 session=secret",
    "2026-10-13 09:05:00 cookie=secret", 123, True,
])
def test_cur_time_str_invalid_values_never_persist(harness, value):
    _, service, phase, _, _, _, _, answers = harness
    payload = {"cashBondList": [{"bondCode": "2604103", "curTimeStr": value}], "newIssueBondList": []}
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    field = json.loads(Path(result["projection_path"]).read_text())["rows"][0]["fields"]["curTimeStr"]
    assert field["status"] in {"INVALID", "PRESENT_UNPROJECTED"}
    assert "value" not in field and "time_kind" not in field
    assert result["body_path"] is None and result["body_retention"] == "NOT_RETAINED"
    assert not any(p.suffix == ".body" for p in phase.rglob("*"))
    if isinstance(value, str) and "secret" in value:
        assert value.encode() not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


@pytest.mark.parametrize("secret_text", [
    "token=synthetic-inline-secret", "Cookie: session=synthetic-inline-secret",
    "Authorization: Bearer synthetic-inline-secret", "api_key=synthetic-inline-secret",
    "csrf:synthetic-inline-secret", "password = synthetic-inline-secret",
    "client_secret=synthetic-inline-secret", "clientSecret: synthetic-inline-secret",
    "private_key=synthetic-inline-secret", "x-api-key=synthetic-inline-secret",
    "password is SYNTHETIC-REVIEW-SECRET", "Basic YTpi",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzeW50aGV0aWMifQ.c3ludGhldGljLWlubGluZS1zZWNyZXQ",
    "-----BEGIN PRIVATE KEY----- synthetic-inline-secret",
])
@pytest.mark.parametrize("kind", ["remark", "issueInfoStr", "bondNameAbbr"])
def test_review_credentials_inside_approved_scalar_values_are_hash_only(harness, secret_text, kind):
    _, service, phase, _, _, _, _, answers = harness
    row = {"bondCode": "250420", kind: secret_text}
    payload = ({"success": True, "data": {"list": [row]}} if kind == "remark"
               else {"cashBondList": [row] if kind == "bondNameAbbr" else [],
                     "newIssueBondList": [row] if kind == "issueInfoStr" else []})
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.detail("250420") if kind == "remark" else service.quote()
    assert result["schema_valid"] and result["body_path"] is None
    assert result["body_retention"] == "NOT_RETAINED"
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert secret_text.encode() not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


@pytest.mark.parametrize("kind", ["remark", "issueInfoStr"])
def test_review_unstructured_free_text_is_hash_only_even_without_secret_marker(harness, kind):
    _, service, phase, _, _, _, _, answers = harness
    row = {"bondCode": "250420", kind: "synthetic opaque disclosure"}
    payload = ({"success": True, "data": {"list": [row]}} if kind == "remark"
               else {"cashBondList": [], "newIssueBondList": [row]})
    body = json.dumps(payload).encode()
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.detail("250420") if kind == "remark" else service.quote()
    assert result["body_path"] is None and result["body_retention"] == "NOT_RETAINED"
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest() and result["schema_valid"]
    assert b"synthetic opaque disclosure" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())


def test_unreviewed_lowercase_text_in_name_is_hash_only(harness):
    _, service, phase, _, _, _, _, answers = harness
    body = b'{"cashBondList":[{"bondCode":"250420","bondNameAbbr":"ordinary public english text"}],"newIssueBondList":[]}'
    answers.append(httpx.Response(200, content=body, headers={"Content-Type": "application/json"}))
    result = service.quote()
    assert result["schema_valid"] and result["body_path"] is None
    assert result["body_retention"] == "NOT_RETAINED"
    assert result["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert b"ordinary public english text" not in b"".join(p.read_bytes() for p in phase.rglob("*") if p.is_file())
