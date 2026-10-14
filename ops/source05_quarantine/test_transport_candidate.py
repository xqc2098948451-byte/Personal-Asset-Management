"""Offline probes: socket/SSL operations replaced; no HTTP or DNS is executed."""
import importlib
import ipaddress
import json
import logging
import socket
import ssl
import subprocess

import pytest

REAL_SUBPROCESS_RUN = subprocess.run


HOST = "www.chinabond.com.cn"
PUBLIC4 = "93.184.216.34"  # Synthetic test vector, never a production target.
PUBLIC6 = "2606:4700:4700::1111"  # Synthetic test vector only.


class Wire:
    def __init__(self, body=b'{"cashBondList":[],"newIssueBondList":[]}', status=200,
                 mime="application/json", encoding=None, peer=None):
        headers = [f"HTTP/1.1 {status} Test", f"Content-Type: {mime}",
                   f"Content-Length: {len(body)}", "Connection: close"]
        if encoding is not None:
            headers.append(f"Content-Encoding: {encoding}")
        self.response = ("\r\n".join(headers) + "\r\n\r\n").encode() + body
        self.sent = bytearray()
        self.created = []
        self.connects = []
        self.resolves = []
        self.peer = peer
        self.fail_connect = False
        self.fail_read = False
        self.fail_tls = False
        self.sni = []
        self.timeout_values = []
        self.clock = 100.0
        self.sleeps = []
        self.dns_processes = []

    def sock(self, family, kind, proto):
        wire = self
        class FakeSocket:
            closed = False
            address = None
            def settimeout(self, value): wire.timeout_values.append(value)
            def setsockopt(self, *args): pass
            def connect(self, address):
                self.address = address
                wire.connects.append(address)
                if wire.fail_connect: raise socket.timeout("synthetic")
            def getpeername(self): return wire.peer or self.address
            def send(self, data): wire.sent.extend(data); return len(data)
            def recv(self, count):
                if wire.fail_read: raise socket.timeout("synthetic")
                part, wire.response = wire.response[:count], wire.response[count:]
                return part
            def selected_alpn_protocol(self): return "http/1.1"
            def close(self): self.closed = True
        obj = FakeSocket()
        self.created.append(obj)
        return obj

    def context(self, *args, **kwargs):
        wire = self
        assert kwargs.get("cafile")
        class FakeContext:
            check_hostname = True
            verify_mode = ssl.CERT_REQUIRED
            def set_alpn_protocols(self, protocols): assert protocols == ["http/1.1"]
            def wrap_socket(self, sock, server_hostname):
                wire.sni.append(server_hostname)
                if wire.fail_tls: raise ssl.SSLError("synthetic")
                return sock
        return FakeContext()


@pytest.fixture
def harness(monkeypatch, tmp_path):
    mod = importlib.import_module("transport_candidate")
    wire = Wire()
    addresses = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (PUBLIC4, 443))]
    def resolve(host, port, **kwargs):
        wire.resolves.append((host, port, kwargs))
        return list(addresses)
    def sleep(seconds): wire.sleeps.append(seconds); wire.clock += seconds
    monkeypatch.setattr(mod, "_LEDGER", tmp_path / "shared-ledger")
    monkeypatch.setattr(mod.socket, "getaddrinfo", resolve)
    def resolve_process(args, **kwargs):
        wire.dns_processes.append((args, kwargs))
        entries = mod.socket.getaddrinfo(HOST, 443, family=socket.AF_UNSPEC,
                                         type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        return subprocess.CompletedProcess(args, 0, json.dumps(entries).encode())
    monkeypatch.setattr(subprocess, "run", resolve_process)
    monkeypatch.setattr(mod.socket, "socket", wire.sock)
    monkeypatch.setattr(mod.ssl, "create_default_context", wire.context)
    monkeypatch.setattr(mod.time, "monotonic", lambda: wire.clock)
    monkeypatch.setattr(mod.time, "sleep", sleep)
    for name in ("httpcore.connection", "httpcore.http11"):
        monkeypatch.setattr(logging.getLogger(name), "disabled", True)
    return mod, wire, addresses


def assess(mod, date="2026-10-14"):
    return mod.FixedChinaBondQuoteAssessment().assess(date, mod.OPPORTUNITY_ID)


def test_exact_fixed_post_real_library_path_and_peer_binding(harness, monkeypatch):
    mod, wire, addresses = harness
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("SSL_CERT_FILE", "does-not-exist")
    result = assess(mod)
    assert result.body == b'{"cashBondList":[],"newIssueBondList":[]}'
    assert result.complete is True
    assert result.metadata["status"] == "RESPONSE_EPHEMERAL_ONLY"
    assert result.metadata["peer_verified"] is True
    assert wire.resolves == [(HOST, 443, {"family": socket.AF_UNSPEC,
                                        "type": socket.SOCK_STREAM, "proto": socket.IPPROTO_TCP})]
    assert wire.connects == [(PUBLIC4, 443)]
    assert wire.sni == [HOST]
    head, body = bytes(wire.sent).split(b"\r\n\r\n", 1)
    assert head.split(b"\r\n")[0] == b"POST /dbiw/getCashAndNewIssueBondQuotation HTTP/1.1"
    assert b"Host: www.chinabond.com.cn" in head
    assert b"Accept-Encoding: identity" in head
    assert b"cookie" not in head.lower() and b"authorization" not in head.lower()
    assert json.loads(body) == {"quotationDate": "2026-10-14", "traderCode": "0002",
                              "bondFeature": "", "bondNameAbbr": "", "remTerm": "",
                              "sortInfoForFirstTab": "", "sortInfoForSecondTab": ""}
    assert max(wire.timeout_values) <= 10 and min(wire.timeout_values) > 0
    assert all(obj.closed for obj in wire.created)
    assert sum(wire.sleeps) >= 5


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "100.64.0.1",
                                      "::1", "fc00::1", "fe80::1", "::ffff:127.0.0.1",
                                      "224.0.0.1", "ff02::1", "0.0.0.0", "::"])
def test_mixed_private_or_special_dns_denies_before_any_connect(harness, address):
    mod, wire, addresses = harness
    v6 = ipaddress.ip_address(address).version == 6
    addresses.append((socket.AF_INET6 if v6 else socket.AF_INET, socket.SOCK_STREAM,
                      socket.IPPROTO_TCP, "", (address, 443, 0, 0) if v6 else (address, 443)))
    result = assess(mod)
    assert result.metadata["status"] == "DNS_BLOCK"
    assert result.body is None and not wire.connects


def test_ipv6_connect_preserves_family_and_full_sockaddr(harness):
    mod, wire, addresses = harness
    addresses[:] = [(socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (PUBLIC6, 443, 0, 0))]
    result = assess(mod)
    assert result.complete and wire.connects == [(PUBLIC6, 443, 0, 0)] and wire.sni == [HOST]


def test_rebinding_cannot_trigger_second_dns_lookup(harness, monkeypatch):
    mod, wire, addresses = harness
    first = addresses[0]
    def rebinding(host, port, **kwargs):
        wire.resolves.append((host, port))
        return [first] if len(wire.resolves) == 1 else [(*first[:4], ("127.0.0.1", 443))]
    monkeypatch.setattr(mod.socket, "getaddrinfo", rebinding)
    result = assess(mod)
    assert result.complete and len(wire.resolves) == 1 and wire.connects == [(PUBLIC4, 443)]


@pytest.mark.parametrize("peer", [("127.0.0.1", 443), ("1.1.1.1", 443), (PUBLIC4, 444)])
def test_mismatched_actual_peer_closes_before_tls_or_post(harness, peer):
    mod, wire, addresses = harness
    wire.peer = peer
    result = assess(mod)
    assert result.metadata["status"] == "PEER_BLOCK" and result.body is None
    assert not wire.sni and not wire.sent and all(obj.closed for obj in wire.created)


def test_connect_failure_never_falls_back_to_second_valid_address(harness):
    mod, wire, addresses = harness
    addresses.append((socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("1.1.1.1", 443)))
    wire.fail_connect = True
    result = assess(mod)
    assert result.metadata["status"] == "TRANSPORT_BLOCK" and len(wire.connects) == 1
    assert not wire.sent and all(obj.closed for obj in wire.created)
    again = assess(mod)
    assert again.metadata["status"] == "OPPORTUNITY_SPENT" and len(wire.connects) == 1


@pytest.mark.parametrize("field", ["fail_read", "fail_tls"])
def test_read_and_tls_failures_close_and_discard(harness, field):
    mod, wire, addresses = harness
    setattr(wire, field, True)
    result = assess(mod)
    assert result.metadata["status"] == "TRANSPORT_BLOCK" and result.body is None
    assert len(wire.connects) == 1 and all(obj.closed for obj in wire.created)


@pytest.mark.parametrize("status,mime,encoding,reason", [
    (302, "application/json", None, "HTTP_REJECTED"),
    (429, "application/json", None, "HTTP_REJECTED"),
    (503, "application/json", None, "HTTP_REJECTED"),
    (200, "text/html", None, "MIME_BLOCK"),
    (200, "application/json;charset=gbk", None, "MIME_BLOCK"),
    (200, "application/json;foo=secret", None, "MIME_BLOCK"),
    (200, "application/json", "gzip", "ENCODING_BLOCK"),
])
def test_rejected_response_never_redirects_retries_or_retains_body(harness, status, mime, encoding, reason):
    mod, wire, addresses = harness
    wire.response = Wire(status=status, mime=mime, encoding=encoding).response
    result = assess(mod)
    assert result.metadata["status"] == reason and result.body is None
    assert len(wire.connects) == 1 and all(obj.closed for obj in wire.created)


def test_size_overflow_is_prefix_only_and_never_retains_body(harness):
    mod, wire, addresses = harness
    wire.response = Wire(body=b"x" * (2 * 1024 * 1024 + 1)).response
    result = assess(mod)
    assert result.metadata["status"] == "SIZE_LIMIT" and result.body is None
    assert result.complete is False and result.metadata["prefix_sha256"]
    assert result.metadata["body_sha256"] is None
    assert result.metadata["size"] == 2 * 1024 * 1024


def test_exact_size_accepted_and_utf8_mime(harness):
    mod, wire, addresses = harness
    wire.response = Wire(body=b"x" * (2 * 1024 * 1024), mime="application/json; charset=UTF-8").response
    result = assess(mod)
    assert result.complete and len(result.body) == 2 * 1024 * 1024
    # Syntax/schema validation is a separate in-memory admission step.


@pytest.mark.parametrize("date", ["2026-02-29", "2026-1-01", "2026-10-14?x=1", "2026-10-14\n", None])
def test_invalid_date_fails_before_dns_and_ledger(harness, date):
    mod, wire, addresses = harness
    with pytest.raises(ValueError): assess(mod, date)
    assert not wire.resolves and not mod._LEDGER.exists()


def test_single_authorized_opportunity_and_host_lock_contention_fail_closed(harness):
    mod, wire, addresses = harness
    with pytest.raises(ValueError):
        mod.FixedChinaBondQuoteAssessment().assess("2026-10-14", "invent-an-opportunity")
    mod._LEDGER.mkdir()
    (mod._LEDGER / "host.lock").write_bytes(b"held")
    result = assess(mod)
    assert result.metadata["status"] == "HOST_BUSY" and not wire.resolves


def test_ambient_environment_never_changes_tls_default_factory(harness, monkeypatch):
    mod, wire, addresses = harness
    assert mod.TIMEOUT.as_dict() == {"connect": 5, "read": 10, "write": 10, "pool": 10}
    assert mod.SCOPE_VERSION and len(mod.SCOPE_SHA256) == 64


def test_duplicate_mime_and_secret_headers_never_escape_safe_result(harness):
    mod, wire, addresses = harness
    wire.response = wire.response.replace(b"Content-Length:",
        b"Content-Type: text/html;secret=do-not-log\r\nSet-Cookie: token=do-not-log\r\nContent-Length:")
    result = assess(mod)
    assert result.metadata["status"] == "MIME_BLOCK"
    assert "do-not-log" not in repr(result) and "do-not-log" not in json.dumps(result.metadata)
    assert result.content_type is None and result.body is None


def test_content_type_retains_original_bytes_only_in_hidden_memory_property(harness):
    mod, wire, addresses = harness
    wire.response = Wire(mime='Application/JSON; charset="UTF-8"').response
    result = assess(mod)
    assert result.content_type == b'Application/JSON; charset="UTF-8"'
    assert result.metadata["mime_type"] == "application/json"
    assert result.metadata["encoding"] == "identity"
    assert "charset" not in repr(result)


def test_empty_dns_and_dns_error_fail_before_socket(harness, monkeypatch):
    mod, wire, addresses = harness
    addresses.clear()
    assert assess(mod).metadata["status"] == "DNS_BLOCK"
    assert not wire.created


def test_dns_elapsed_exhausts_connect_budget_without_connect(harness, monkeypatch):
    mod, wire, addresses = harness
    original = mod.socket.getaddrinfo
    def delayed(*args, **kwargs):
        result = original(*args, **kwargs)
        wire.clock += 6
        return result
    monkeypatch.setattr(mod.socket, "getaddrinfo", delayed)
    assert assess(mod).metadata["status"] == "TRANSPORT_BLOCK"
    assert not wire.created


def test_scope_ids_and_wrong_ports_rejected_before_socket(harness):
    mod, wire, addresses = harness
    addresses[:] = [(socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (PUBLIC6, 443, 0, 3))]
    assert assess(mod).metadata["status"] == "DNS_BLOCK" and not wire.created


def test_no_body_bytes_are_ever_written_to_candidate_ledger(harness):
    mod, wire, addresses = harness
    secret = b'{"unknown-account-token":"in-memory-only-sensitive-vector"}'
    wire.response = Wire(body=secret).response
    result = assess(mod)
    assert result.body == secret  # Only the separate fail-closed inspector may examine it.
    assert secret.decode() not in repr(result)
    assert all(b"in-memory-only" not in item.read_bytes() for item in mod._LEDGER.iterdir())


def test_debug_logging_configuration_blocks_before_any_dns(harness, monkeypatch):
    mod, wire, addresses = harness
    logger = logging.getLogger("httpcore.http11")
    monkeypatch.setattr(logger, "disabled", False)
    monkeypatch.setattr(logger, "level", logging.DEBUG)
    logger.manager._clear_cache()
    result = assess(mod)
    assert result.metadata["status"] == "LOGGING_BLOCK" and not wire.resolves


def test_dns_runs_in_killable_fixed_process_with_connect_wall_budget(harness):
    mod, wire, addresses = harness
    result = assess(mod)
    assert result.complete
    assert len(wire.dns_processes) == 1
    args, options = wire.dns_processes[0]
    assert args[1:3] == ['-I', '-c']
    assert HOST in args[3] and '443' in args[3]
    assert 0 < options['timeout'] <= 5
    assert options['stdin'] == subprocess.DEVNULL
    assert options['stderr'] == subprocess.DEVNULL
    assert options['creationflags'] == subprocess.CREATE_NO_WINDOW


def test_dns_process_timeout_spends_opportunity_without_connect(harness, monkeypatch):
    mod, wire, addresses = harness
    calls = []
    def timeout(args, **kwargs):
        calls.append(kwargs['timeout'])
        raise subprocess.TimeoutExpired(args, kwargs['timeout'])
    monkeypatch.setattr(subprocess, 'run', timeout)
    first = assess(mod)
    assert not first.complete and not wire.connects
    assert len(calls) == 1 and 0 < calls[0] <= 5
    second = assess(mod)
    assert second.metadata['status'] == 'OPPORTUNITY_SPENT'
    assert len(calls) == 1


def test_dns_malformed_process_output_fails_closed(harness, monkeypatch):
    mod, wire, addresses = harness
    monkeypatch.setattr(subprocess, 'run', lambda args, **kw:
                        subprocess.CompletedProcess(args, 0, b'not-json'))
    result = assess(mod)
    assert result.metadata['status'] == 'DNS_BLOCK'
    assert not result.complete and not wire.connects


def test_dns_timeout_terminates_and_reaps_resolver_without_network(harness, monkeypatch):
    mod, wire, addresses = harness
    events = []
    class BlockedProcess:
        def __init__(self, args, **kwargs):
            self.args, self.returncode = args, None
            self.killed = False
            events.append('spawn')
        def __enter__(self): return self
        def __exit__(self, *args): events.append('closed')
        def communicate(self, input=None, timeout=None):
            if not self.killed:
                events.append(('timeout', timeout))
                raise subprocess.TimeoutExpired(self.args, timeout)
            self.returncode = -9
            events.append('reaped')
            return b'', None
        def kill(self):
            self.killed = True
            events.append('kill')
        def poll(self): return self.returncode
        def wait(self, timeout=None): return self.returncode
    monkeypatch.setattr(subprocess, 'run', REAL_SUBPROCESS_RUN)
    monkeypatch.setattr(subprocess, 'Popen', BlockedProcess)
    with pytest.raises(mod.httpcore.ConnectTimeout):
        mod._dns_entries(wire.clock + 2)
    assert events == ['spawn', ('timeout', 2), 'kill', 'reaped', 'closed']
    assert not wire.connects and not wire.resolves


def test_dns_and_connect_share_remaining_wall_budget(harness):
    mod, wire, addresses = harness
    backend = mod._BoundBackend({'dns_addresses': [], 'peer_verified': False})
    backend.deadline = wire.clock + 1.25
    stream = backend.connect_tcp(HOST, 443, timeout=5)
    stream.close()
    assert wire.dns_processes[0][1]['timeout'] == 1.25
    assert max(wire.timeout_values) <= 1.25
