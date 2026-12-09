"""Synthetic wire/framing tests; Linux real socket/TLS evidence is separate."""
from dataclasses import replace
from datetime import datetime, timezone
import importlib.util
import json
from hashlib import sha256
from uuid import uuid4

import pytest

from pam.market import official_profiles, source_policy


def feature():
    assert importlib.util.find_spec('pam.market.official_transport') is not None, 'Generic official transport is not implemented'
    from pam.market import official_transport
    return official_transport


class Clock:
    def __init__(self):
        self.utc = datetime(2026, 10, 19, 1, 0, tzinfo=timezone.utc)
        self.mono = 100.0

    def __call__(self):
        return source_policy.ClockSample(self.utc, self.mono)


class Coordinator:
    """Unit seam only, never evidence of durable coordination."""
    def __init__(self, clock):
        self.clock, self.events = clock, []
        self.completion = None

    def acquire_one_shot(self, profile_id):
        self.events.append('reserve')
        return source_policy._Attempt(uuid4())

    def _claim_send(self, attempt):
        self.events.append('claim')
        sample = self.clock()
        profile = official_profiles.CHINABOND_ABC_0002
        return source_policy._Claim(attempt, profile, 1, sample.utc.astimezone(source_policy.ZoneInfo('Asia/Shanghai')).date(),
            9, sample.utc, None, sample.mono, sample)

    def _sample(self):
        return self.clock()

    _authorize = staticmethod(source_policy.SourceCoordinator._authorize)

    def _complete(self, attempt, **kwargs):
        self.events.append('complete')
        self.completion = kwargs


class TLS:
    def __init__(self, response):
        self.response, self.sent, self.closed, self.timeouts = response, [], False, []

    def sendall(self, value):
        assert not self.closed
        self.sent.append(value)

    def recv(self, size):
        data, self.response = self.response[:size], self.response[size:]
        return data

    def settimeout(self, value):
        self.timeouts.append(value)

    def close(self):
        self.closed = True


def response(body=b'{}', *, status=b'200 OK', headers=b''):
    return b'HTTP/1.1 ' + status + b'\r\nContent-Type: application/json\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n' + headers + b'\r\n' + body


@pytest.mark.parametrize('profile', official_profiles.BANK_PROFILES.values())
def test_captured_bond_quote_transport_uses_exact_registered_profile(profile):
    from pam.market.quote_capture import CapturedQuoteResponse

    module = feature()
    clock = Clock()
    coordinator = Coordinator(clock)
    attempt = source_policy._Attempt(uuid4())
    guard_calls = []

    def reserve(profile_id):
        assert profile_id == profile.profile_id
        return attempt

    def claim(value):
        assert value is attempt
        return replace(Coordinator._claim_send(coordinator, value), profile=profile)

    coordinator.acquire_one_shot = reserve
    coordinator._claim_send = claim
    response_bytes = b'{}'
    captured = CapturedQuoteResponse(module.WireResponse(
        profile.profile_id, profile.version, profile.validator_binding, 200, response_bytes,
        'application/json', sha256(response_bytes).hexdigest(), clock().utc), None, ())

    def capture(before_send):
        before_send()
        return captured

    transport = module.GenericOfficialSourceTransport(coordinator)
    assert transport.request_captured(profile.profile_id, quotation_date='2026-10-19', capture=capture,
                                      request_guard=lambda: guard_calls.append(True)) is captured
    assert coordinator.completion['outcome'] == 'OK'
    assert guard_calls == [True, True]


@pytest.mark.parametrize('profile_id', [None, 'CHINABOND_UNKNOWN_1111', 'CHINABOND_REFERENCE_250003'])
def test_captured_transport_rejects_non_quote_profile_before_reservation(profile_id):
    module = feature()
    transport = module.GenericOfficialSourceTransport(None)

    with pytest.raises(module.TransportRejected, match='PROFILE_REQUEST'):
        transport.request_captured(profile_id, quotation_date='2026-10-19',
                                   capture=lambda _: pytest.fail('capture'), request_guard=lambda: None)


@pytest.fixture
def wire(monkeypatch):
    transport = feature()
    clock = Clock()
    coordinator = Coordinator(clock)
    tls = TLS(response())
    events = coordinator.events
    def resolve(profile, deadline, sample):
        events.append('dns')
        return '93.184.216.34'
    def connect(profile, address, deadline, sample):
        events.append('tls')
        return tls
    monkeypatch.setattr(transport, '_resolve_public', resolve)
    monkeypatch.setattr(transport, '_connect_tls', connect)
    return transport, transport.GenericOfficialSourceTransport(coordinator), coordinator, clock, tls


def test_fixed_profile_emits_exact_one_post_and_completes_after_socket_close(wire):
    module, transport, coordinator, clock, tls = wire
    original = coordinator._complete
    def complete(*args, **kwargs):
        assert tls.closed
        return original(*args, **kwargs)
    coordinator._complete = complete
    result = transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert result.body == b'{}'
    assert result.mime_type == 'application/json'
    assert coordinator.events == ['reserve', 'claim', 'dns', 'tls', 'complete']
    assert len(tls.sent) == 1
    head, body = tls.sent[0].split(b'\r\n\r\n', 1)
    assert head.startswith(b'POST /dbiw/getCashAndNewIssueBondQuotation HTTP/1.1\r\n')
    assert b'Host: www.chinabond.com.cn\r\n' in head + b'\r\n'
    assert b'?' not in head and b'Authorization:' not in head and b'Cookie:' not in head
    value = json.loads(body)
    assert value == dict(quotationDate='2026-10-19', traderCode='0002', bondFeature='',
        bondNameAbbr='', remTerm='', sortInfoForFirstTab='', sortInfoForSecondTab='')
    assert coordinator.completion['feedback'] == ()


@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.1', '169.254.1.1', '224.0.0.1', '240.0.0.1',
    '::1', 'fc00::1', 'fe80::1', 'ff02::1', '::ffff:93.184.216.34', 'not-an-ip', 'fe80::1%eth0'])
def test_public_address_gate_rejects_all_bypass_classes(address):
    module = feature()
    with pytest.raises(module.TransportRejected):
        module._public_ip(address)


def test_unknown_profile_and_all_request_overrides_reject_before_reserve(wire):
    module, transport, coordinator, clock, tls = wire
    with pytest.raises(module.TransportRejected):
        transport.request('UNKNOWN', quotation_date='2026-10-19')
    for key in ['url', 'headers', 'proxy', 'auth', 'cookies', 'verify', 'method', 'follow_redirects']:
        with pytest.raises(TypeError):
            transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19', **{key: 'forbidden'})
    assert not coordinator.events and not tls.sent


@pytest.mark.parametrize('day', ['2026-02-30', '2026-1-1', '2026-10-19&traderCode=0001', None, 20261019])
def test_only_one_strict_explicit_quotation_date_is_allowed_before_reserve(wire, day):
    module, transport, coordinator, clock, tls = wire
    with pytest.raises(module.TransportRejected):
        transport.request('CHINABOND_ABC_0002', quotation_date=day)
    assert not coordinator.events and not tls.sent


@pytest.mark.parametrize('status', [b'301 Moved', b'302 Found', b'307 Temporary Redirect', b'429 Too Many', b'503 Unavailable'])
def test_error_status_is_not_retried_or_redirected(wire, status):
    module, transport, coordinator, clock, tls = wire
    tls.response = response(status=status, headers=b'Retry-After: 7200\r\nSet-Cookie: synthetic-session=forbidden\r\n')
    with pytest.raises(module.TransportRejected):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert len(tls.sent) == 1 and tls.closed
    assert coordinator.completion['feedback'] == ('7200',)


@pytest.mark.parametrize('raw', [
    b'HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nshort',
    b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nabc',
    b'HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n',
    b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nContent-Encoding: gzip\r\n\r\n{}',
    b'HTTP/1.1 200 OK\r\nContent-Length: 1\r\nContent-Length: 2\r\n\r\n{}',
])
def test_ambiguous_truncated_or_encoded_responses_fail_closed(wire, raw):
    module, transport, coordinator, clock, tls = wire
    tls.response = raw
    with pytest.raises(module.TransportRejected):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert len(tls.sent) == 1 and tls.closed


def test_body_limit_is_exact_and_does_not_decompress(wire):
    module, transport, coordinator, clock, tls = wire
    tls.response = response(body=b'x' * (2 * 1024 * 1024 + 1))
    with pytest.raises(module.TransportRejected, match='SIZE'):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert len(tls.sent) == 1


def test_tls_setup_crossing_hour_must_not_write(wire, monkeypatch):
    from datetime import timedelta
    module, transport, coordinator, clock, tls = wire
    def delayed_tls(profile, address, deadline, sample):
        clock.utc += timedelta(hours=1)
        clock.mono += 1
        return tls
    monkeypatch.setattr(module, '_connect_tls', delayed_tls)
    with pytest.raises(module.TransportRejected):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert not tls.sent and tls.closed


def test_total_monotonic_deadline_is_not_reset_per_chunk(wire):
    module, transport, coordinator, clock, tls = wire
    original = tls.recv
    def slow_read(size):
        clock.mono += 31
        return original(size)
    tls.recv = slow_read
    with pytest.raises(module.TransportRejected, match='TIME'):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert len(tls.sent) == 1 and tls.closed


def test_response_does_not_expose_headers_cookies_or_a_printable_raw_body(wire):
    module, transport, coordinator, clock, tls = wire
    tls.response = response(body=b'{"synthetic":true}', headers=b'Set-Cookie: forbidden=yes\r\n')
    result = transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert not hasattr(result, 'headers')
    assert 'synthetic' not in repr(result) and 'forbidden' not in repr(result)


@pytest.mark.parametrize('changes', [{'scheme': 'http'}, {'host': '127.0.0.1'}, {'path': '/x\r\nBad: yes'},
    {'redirect_policy': 'ALLOW'}, {'proxy_policy': 'ENV'}, {'auth_policy': 'BASIC'},
    {'cookie_policy': 'JAR'}, {'tls_policy': 'INSECURE'}, {'max_bytes': 2 * 1024 * 1024 + 1},
    {'dns_timeout': 6}, {'connect_timeout': 6}, {'read_timeout': 11}, {'total_timeout': 31},
    {'host_interval_seconds': 4}, {'source_interval_seconds': 3599}])
def test_profile_declaration_cannot_relax_frozen_security(changes):
    with pytest.raises(ValueError):
        replace(official_profiles.CHINABOND_ABC_0002, **changes)


def test_known_no_http_write_failure_completes_with_known_empty_feedback(wire, monkeypatch):
    module, transport, coordinator, clock, tls = wire
    def fail_dns(*args):
        raise module.TransportRejected('DNS')
    monkeypatch.setattr(module, '_resolve_public', fail_dns)
    with pytest.raises(module.TransportRejected, match='DNS'):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert not tls.sent
    assert coordinator.completion['feedback'] == ()


def test_buffered_second_response_is_protocol_failure_without_second_request(wire):
    module, transport, coordinator, clock, tls = wire
    tls.response = response() + response(body=b'forbidden-extra')
    with pytest.raises(module.TransportRejected, match='PROTOCOL'):
        transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19')
    assert len(tls.sent) == 1


@pytest.mark.parametrize('addresses', [[], ['93.184.216.34', '127.0.0.1'], ['93.184.216.34', '::ffff:93.184.216.34']])
def test_dns_rejects_empty_or_any_nonpublic_result_not_only_selected(monkeypatch, addresses):
    import socket
    from pam.market import official_network as network
    clock = Clock()
    monkeypatch.setattr(network.socket, 'getaddrinfo', lambda *args, **kwargs:
        [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443)) for address in addresses])
    with pytest.raises(network.TransportRejected):
        network._resolve_public(official_profiles.CHINABOND_ABC_0002, clock.mono + 30, clock)


def test_tcp_and_tls_share_one_connect_phase_deadline(monkeypatch):
    import ssl
    from pam.market import official_network as network
    clock = Clock()
    class Raw:
        def settimeout(self, value): pass
        def connect(self, target): clock.mono += 3
        def getpeername(self): return ('93.184.216.34', 443)
        def close(self): pass
    class Encrypted(Raw):
        def do_handshake(self): clock.mono += 3
    class Context:
        verify_mode, check_hostname, keylog_filename = ssl.CERT_REQUIRED, True, None
        def wrap_socket(self, *args, **kwargs): return Encrypted()
    monkeypatch.setattr(network.socket, 'socket', lambda *args: Raw())
    monkeypatch.setattr(network, '_tls_context', lambda: Context())
    with pytest.raises(network.TransportRejected, match='TIME'):
        network._connect_tls(official_profiles.CHINABOND_ABC_0002, '93.184.216.34', clock.mono + 30, clock)


def test_exact_two_mib_body_is_transport_eligible_without_becoming_source_pass(wire):
    module, transport, coordinator, clock, tls = wire
    body = b'x' * (2 * 1024 * 1024)
    tls.response = response(body=body)
    assert transport.request('CHINABOND_ABC_0002', quotation_date='2026-10-19').body == body


def test_dns_phase_elapsed_limit_is_not_replaced_by_total_deadline(monkeypatch):
    import socket
    from pam.market import official_network as network
    clock = Clock()
    def resolve(*args, **kwargs):
        clock.mono += 6
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))]
    monkeypatch.setattr(network.socket, 'getaddrinfo', resolve)
    with pytest.raises(network.TransportRejected, match='TIME'):
        network._resolve_public(official_profiles.CHINABOND_ABC_0002, clock.mono + 30, clock)
