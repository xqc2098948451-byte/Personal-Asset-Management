"""The fixed official benchmark transport never retries or accepts WAF/redirect data."""
import httpx
import pytest


def test_exact_get_throttles_per_host_and_has_no_credentials():
    from pam.market.dividend_benchmark_collection import BenchmarkHTTP, BenchmarkRequest

    calls, sleeps = [], []
    def respond(request):
        calls.append(request)
        assert 'authorization' not in request.headers and 'cookie' not in request.headers
        return httpx.Response(200, json={'code': '200', 'success': True, 'data': []})
    reader = BenchmarkHTTP(('2026Q3',), transport=httpx.MockTransport(respond),
        resolve_host=lambda host: ['8.8.8.8'], sleep=sleeps.append, clock=lambda: 0.)
    reader.get(BenchmarkRequest('H00922', '2026Q3'), guard=lambda: None)
    reader.get(BenchmarkRequest('H00821', '2026Q3'), guard=lambda: None)
    assert len(calls) == 2 and sleeps == [5.1]
    assert str(calls[0].url).endswith('indexCode=H00922&startDate=20260616&endDate=20260930')


def test_guard_revocation_and_host_admission_happen_before_wire(monkeypatch):
    from pam.market.dividend_benchmark_collection import BenchmarkHTTP, BenchmarkRequest
    from pam.jobs import collection_context

    events = []
    def respond(request):
        events.append('wire')
        return httpx.Response(200, json={})
    def admitted(host, guard):
        guard()
        events.append('admission')
    monkeypatch.setattr(collection_context, 'wait_for_host', admitted)
    reader = BenchmarkHTTP(('2026Q3',), transport=httpx.MockTransport(respond),
        resolve_host=lambda host: ['8.8.8.8'])
    reader.get(BenchmarkRequest('H00922', '2026Q3'), guard=lambda: None)
    assert events == ['admission', 'wire']

    events.clear()
    def revoked():
        raise ValueError('Revoked before wire')
    with pytest.raises(ValueError):
        reader.get(BenchmarkRequest('H00922', '2026Q3'), guard=revoked)
    assert events == []


@pytest.mark.parametrize('status,mime,body,headers', [
    (403, 'application/json', b'{}', {}),
    (429, 'application/json', b'{}', {'retry-after': '0'}),
    (503, 'application/json', b'{}', {}),
    (302, 'application/json', b'{}', {'location': 'https://elsewhere.example/'}),
    (200, 'text/html', b'<title>WAF</title>', {}),
    (200, 'application/json', b'<html>web application firewall</html>', {}),
])
def test_security_or_error_response_stops_source_without_retry(status, mime, body, headers):
    from pam.market.dividend_benchmark_collection import BenchmarkHTTP, BenchmarkRequest

    calls = []
    def respond(request):
        calls.append(request)
        return httpx.Response(status, content=body, headers={'content-type': mime, **headers})
    reader = BenchmarkHTTP(('2026Q3',), transport=httpx.MockTransport(respond),
        resolve_host=lambda host: ['8.8.8.8'])
    request = BenchmarkRequest('H00922', '2026Q3')
    with pytest.raises((ValueError, httpx.HTTPError)):
        reader.get(request, guard=lambda: None)
    assert reader.is_blocked(request)
    with pytest.raises(ValueError):
        reader.get(request, guard=lambda: None)
    assert len(calls) == 1


def test_huazheng_post_is_exact_anonymous_and_isolated_from_csi_failure():
    from pam.market.dividend_benchmark_collection import BenchmarkHTTP, BenchmarkRequest

    calls = []
    def respond(request):
        calls.append(request)
        if request.url.host == 'www.csindex.com.cn':
            return httpx.Response(503, json={})
        return httpx.Response(200, json={})

    reader = BenchmarkHTTP(('2026Q3',), transport=httpx.MockTransport(respond),
        resolve_host=lambda host: ['8.8.8.8'])
    csi = BenchmarkRequest('H00015', '2026Q3')
    hz = BenchmarkRequest('T95082', '2026Q3')
    with pytest.raises(httpx.HTTPError):
        reader.get(csi, guard=lambda: None)
    assert reader.is_blocked(csi) and not reader.is_blocked(hz)
    reader.get(hz, guard=lambda: None)
    assert [(r.method, str(r.url)) for r in calls] == [('GET', csi.url), ('POST', hz.url)]
    assert not calls[1].content and 'authorization' not in calls[1].headers and 'cookie' not in calls[1].headers


@pytest.mark.parametrize('status,body', [(403, b'{}'), (200, b'<html>access denied</html>')])
def test_worker_defers_and_reports_congestion_on_security_error(monkeypatch, status, body):
    from datetime import timedelta
    from unittest.mock import Mock
    from pam.jobs import collection_context
    from pam.market import dividend_benchmark_collection as collector, host_admission

    now = collector.utc_now()
    defer, feedback = Mock(), Mock()
    monkeypatch.setattr(collector, 'utc_now', lambda: now)
    monkeypatch.setattr(host_admission, 'wait_for_turn', Mock())
    monkeypatch.setattr(host_admission, 'defer', defer)
    monkeypatch.setattr(host_admission, 'feedback', feedback)
    transport = httpx.MockTransport(lambda _: httpx.Response(
        status, content=body, headers={'content-type': 'application/json'}))
    reader = collector.BenchmarkHTTP(('2026Q3',), transport=transport, resolve_host=lambda _: ['8.8.8.8'])
    request = collector.BenchmarkRequest('H00922', '2026Q3')
    with collection_context.worker_context('dividend-returns', now, now + timedelta(minutes=5), lambda: None):
        with pytest.raises(httpx.HTTPStatusError if status == 403 else ValueError):
            reader.get(request, guard=lambda: None)
    defer.assert_called_once_with(request.host, now + timedelta(hours=1))
    feedback.assert_called_with(request.host, congested=True)
