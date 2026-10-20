"""Actual Linux socket/TLS/peer/write evidence, entirely local synthetic data.

The ephemeral CI runner assigns PUBLIC_FIXTURE_IP to its loopback device. The
production numeric-IP and peer checks remain enabled; no loopback exception or
verify=False exists. Only the test resolver and reviewed ephemeral CA are wired.
"""
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import threading
import time

import pytest

from pam.market import official_network as network, official_profiles as profiles
from pam.market import official_transport as transport, source_policy as policy
from pam.market.models import SourceRefreshAttempt, SourceRefreshState
from tests.integration.test_source_refresh_processes import child, finish, race

pytestmark = pytest.mark.skipif(sys.platform != 'linux', reason='Actual Linux admission suite; never Windows substitutes')
PUBLIC_FIXTURE_IP = '93.184.216.34'
HOST = 'fixture.official.example'
NOW = datetime(2026, 10, 19, 1, tzinfo=timezone.utc)


class Clock:
    def __init__(self, utc=NOW):
        self.utc, self.mono = utc, 1000.0

    def __call__(self):
        return policy.ClockSample(self.utc, self.mono)

    def advance(self, seconds):
        self.utc += timedelta(seconds=seconds)
        self.mono += seconds


@pytest.fixture(scope='session')
def certificates(tmp_path_factory):
    root = tmp_path_factory.mktemp('ephemeral-transport-tls')
    ca, ca_key = root / 'root-ca.pem', root / 'root-key.pem'
    cert, key = root / 'server.pem', root / 'server-key.pem'
    other, other_key = root / 'other-ca.pem', root / 'other-key.pem'
    for c, k in [(ca, ca_key), (other, other_key)]:
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-nodes', '-days', '2',
            '-subj', '/CN=SyntheticTestCA', '-addext', 'basicConstraints=critical,CA:TRUE',
            '-keyout', str(k), '-out', str(c)], check=True, capture_output=True)
    csr, extensions = root / 'server.csr', root / 'server.ext'
    extensions.write_text('subjectAltName=DNS:' + HOST + '\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n', encoding='ascii')
    subprocess.run(['openssl', 'req', '-new', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=' + HOST,
        '-keyout', str(key), '-out', str(csr)], check=True, capture_output=True)
    expired = root / 'expired.pem'
    for output, days, serial in [(cert, '2', '2'), (expired, '-1', '3')]:
        subprocess.run(['openssl', 'x509', '-req', '-in', str(csr), '-CA', str(ca), '-CAkey', str(ca_key),
            '-set_serial', serial, '-days', days, '-extfile', str(extensions), '-out', str(output)], check=True, capture_output=True)
    # Keys remain only in pytest's ephemeral fixture directory; never artifacts/Git.
    return dict(ca=ca, cert=cert, key=key, other=other, expired=expired)


class TLSServer:
    def __init__(self, cert, key, *, body=b'{}', status='200 OK', headers=(), before_handshake=None, delay=0):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(certfile=cert, keyfile=key)
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind((PUBLIC_FIXTURE_IP, 0))
        self.listener.listen(4)
        self.listener.settimeout(.2)
        self.port = self.listener.getsockname()[1]
        self.body, self.status, self.headers = body, status, headers
        self.before_handshake, self.delay = before_handshake, delay
        self.requests, self.connections, self.errors = [], 0, []
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stopped.set()
        self.listener.close()
        self.thread.join(timeout=5)
        assert not self.thread.is_alive(), 'Synthetic TLS server failed to stop'

    def run(self):
        while not self.stopped.is_set():
            try:
                raw, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.connections += 1
            try:
                raw.settimeout(3)
                if self.before_handshake:
                    self.before_handshake()
                with self.context.wrap_socket(raw, server_side=True) as tls:
                    request = bytearray()
                    length = None
                    while True:
                        block = tls.recv(16384)
                        if not block:
                            break
                        request.extend(block)
                        if b'\r\n\r\n' in request:
                            head, body = bytes(request).split(b'\r\n\r\n', 1)
                            lengths = [line.split(b':', 1)[1].strip() for line in head.split(b'\r\n') if line.lower().startswith(b'content-length:')]
                            length = int(lengths[0]) if lengths else 0
                            if len(body) >= length:
                                break
                        assert len(request) < 65536, 'Synthetic request unexpectedly large'
                    if request:
                        self.requests.append(bytes(request))
                        if self.delay:
                            time.sleep(self.delay)
                        head = f'HTTP/1.1 {self.status}\r\nContent-Type: application/json\r\nContent-Length: {len(self.body)}\r\nConnection: close\r\n'
                        head += ''.join(f'{k}: {v}\r\n' for k, v in self.headers)
                        tls.sendall(head.encode('ascii') + b'\r\n' + self.body)
            except (OSError, ssl.SSLError) as error:
                self.errors.append(type(error).__name__)
            finally:
                raw.close()


def registration(server, monkeypatch, *, host=HOST, method='POST', timeout=30):
    profile = profiles.RegisteredProfile('SYNTHETIC_LINUX', '1', 'SYNTHETIC_LINUX', 'bond_refresh', host,
        '/fixture', method, 'SYNTHETIC_VALIDATOR_V1', port=server.port, total_timeout=timeout)
    monkeypatch.setattr(profiles, '_PROFILES', {profile.profile_id: profile})
    for scope, identifier in [('source', profile.source_id), ('host', profile.host_id)]:
        SourceRefreshState.objects.create(key=f'{scope}:{identifier}', scope=scope, identifier=identifier, payload=policy.initial_payload())
    policy.configure_policy('bond_refresh', expected_version=1, enabled=True)
    def only_synthetic_dns(current, *_):
        assert current.profile_id == 'SYNTHETIC_LINUX' and current.host in {HOST, 'wrong.official.example'}
        return PUBLIC_FIXTURE_IP
    monkeypatch.setattr(transport, '_resolve_public', only_synthetic_dns)
    return profile


def trust(monkeypatch, cafile):
    original = network._tls_context
    def approved_ephemeral_context():
        value = original()
        if cafile is not None:
            value.load_verify_locations(cafile=str(cafile))
        assert value.verify_mode == ssl.CERT_REQUIRED and value.check_hostname
        assert value.keylog_filename is None
        return value
    monkeypatch.setattr(network, '_tls_context', approved_ephemeral_context)


@pytest.mark.parametrize('method', ['GET', 'POST'])
def test_real_linux_verified_tls_numeric_peer_one_actual_request(strategy_disk, certificates, monkeypatch, method):
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch, method=method)
        trust(monkeypatch, certificates['ca'])
        result = transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(
            profile.profile_id, quotation_date='2026-10-19' if method == 'POST' else None)
        assert result.body == b'{}' and server.connections == len(server.requests) == 1
        assert server.requests[0].startswith(method.encode() + b' /fixture HTTP/1.1')
        assert SourceRefreshAttempt.objects.get().phase == 'COMPLETED'


@pytest.mark.parametrize('failure', ['wrong_ca', 'wrong_hostname', 'expired'])
def test_real_tls_rejects_wrong_trust_hostname_and_expired_certificate_before_http(strategy_disk, certificates, monkeypatch, failure):
    cert = certificates['expired'] if failure == 'expired' else certificates['cert']
    with TLSServer(cert, certificates['key']) as server:
        profile = registration(server, monkeypatch, host='wrong.official.example' if failure == 'wrong_hostname' else HOST)
        trust(monkeypatch, certificates['other'] if failure == 'wrong_ca' else certificates['ca'])
        with pytest.raises(transport.TransportRejected):
            transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(profile.profile_id, quotation_date='2026-10-19')
        assert not server.requests
        assert SourceRefreshAttempt.objects.count() == 1


@pytest.mark.parametrize('already_exists', [False, True])
def test_sslkeylogfile_is_never_created_or_written(strategy_disk, certificates, monkeypatch, tmp_path, already_exists):
    keylog = tmp_path / 'must-not-contain-secrets.log'
    if already_exists:
        keylog.write_bytes(b'sentinel')
    monkeypatch.setenv('SSLKEYLOGFILE', str(keylog))
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        trust(monkeypatch, certificates['ca'])
        transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(profile.profile_id, quotation_date='2026-10-19')
    assert keylog.read_bytes() == b'sentinel' if already_exists else not keylog.exists()


def test_ambient_ca_environment_is_not_an_approved_trust_override(strategy_disk, certificates, monkeypatch):
    monkeypatch.setenv('SSL_CERT_FILE', str(certificates['ca']))
    monkeypatch.setenv('SSL_CERT_DIR', '/synthetic-absent-root-directory')
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        with pytest.raises(transport.TransportRejected):
            transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(profile.profile_id, quotation_date='2026-10-19')
        assert not server.requests


@pytest.mark.parametrize('locations', ['file', 'directory', 'both'])
def test_tls_uses_only_fixed_openssl_locations_without_mutating_environment(certificates, monkeypatch, tmp_path, locations):
    attacker = tmp_path / 'ambient-roots'
    attacker.mkdir()
    monkeypatch.setenv('SSL_CERT_FILE', str(certificates['other']))
    monkeypatch.setenv('SSL_CERT_DIR', str(attacker))
    monkeypatch.setenv('SSLKEYLOGFILE', str(tmp_path / 'keylog'))
    environment = dict(os.environ)
    paths = ssl.get_default_verify_paths()._replace(
        cafile=str(certificates['other']), capath=str(attacker),
        openssl_cafile=str(certificates['ca']) if locations != 'directory' else str(tmp_path / 'absent'),
        openssl_capath=str(certificates['ca'].parent) if locations != 'file' else str(tmp_path / 'absent'))
    monkeypatch.setattr(ssl, 'get_default_verify_paths', lambda: paths)
    loads = []
    original_load = ssl.SSLContext.load_verify_locations
    def observed_load(self, cafile=None, capath=None, cadata=None):
        assert dict(os.environ) == environment
        loads.append((cafile, capath))
        return original_load(self, cafile=cafile, capath=capath, cadata=cadata)
    monkeypatch.setattr(ssl.SSLContext, 'load_verify_locations', observed_load)
    context = network._tls_context()
    assert loads == [(str(certificates['ca']) if locations != 'directory' else None,
                      str(certificates['ca'].parent) if locations != 'file' else None)]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert context.keylog_filename is None
    assert dict(os.environ) == environment and not (tmp_path / 'keylog').exists()


def test_tls_missing_approved_system_roots_fails_closed(certificates, monkeypatch, tmp_path):
    # Even a valid ambient CA cannot rescue an absent fixed system trust store.
    paths = ssl.get_default_verify_paths()._replace(
        cafile=str(certificates['ca']), capath=str(certificates['ca'].parent),
        openssl_cafile=str(tmp_path / 'absent-file'), openssl_capath=str(tmp_path / 'absent-dir'))
    monkeypatch.setattr(ssl, 'get_default_verify_paths', lambda: paths)
    with pytest.raises(network.TransportRejected, match='^TLS_TRUST$'):
        network._tls_context()


@pytest.mark.parametrize('error_type', [ssl.SSLError, OSError])
def test_tls_system_root_load_errors_are_closed_local_categories(certificates, monkeypatch, error_type):
    paths = ssl.get_default_verify_paths()._replace(openssl_cafile=str(certificates['ca']))
    monkeypatch.setattr(ssl, 'get_default_verify_paths', lambda: paths)
    def broken_load(self, **kwargs):
        raise error_type('private filesystem path and loader details')
    monkeypatch.setattr(ssl.SSLContext, 'load_verify_locations', broken_load)
    with pytest.raises(network.TransportRejected, match='^TLS_TRUST$') as rejected:
        network._tls_context()
    assert rejected.value.__suppress_context__ and rejected.value.__cause__ is None


@pytest.mark.parametrize('ambient_file', [False, True], ids=['absent-env', 'nonexistent-ambient-file'])
def test_tls_system_context_is_available_without_valid_ambient_file(monkeypatch, tmp_path, ambient_file):
    for name in ('SSL_CERT_FILE', 'SSL_CERT_DIR', 'SSLKEYLOGFILE'):
        monkeypatch.delenv(name, raising=False)
    if ambient_file:
        monkeypatch.setenv('SSL_CERT_FILE', str(tmp_path / 'absent.pem'))
    environment = dict(os.environ)
    context = network._tls_context()
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2 and context.keylog_filename is None
    assert dict(os.environ) == environment


def test_ambient_hashed_ca_directory_is_not_approved_trust(strategy_disk, certificates, monkeypatch, tmp_path):
    attacker = tmp_path / 'attacker-ca-dir'
    attacker.mkdir()
    (attacker / 'ca.pem').write_bytes(certificates['ca'].read_bytes())
    subprocess.run(['openssl', 'rehash', str(attacker)], check=True, capture_output=True)
    assert list(attacker.glob('*.0'))
    monkeypatch.setenv('SSL_CERT_FILE', str(tmp_path / 'absent.pem'))
    monkeypatch.setenv('SSL_CERT_DIR', str(attacker))
    environment = dict(os.environ)
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        with pytest.raises(transport.TransportRejected):
            transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(
                profile.profile_id, quotation_date='2026-10-19')
        assert not server.requests
    assert dict(os.environ) == environment


@pytest.mark.parametrize('boundary', ['hour', '19', 'date', 'back_08'])
def test_tls_setup_delay_crossing_policy_boundary_performs_zero_application_writes(strategy_disk, certificates, monkeypatch, boundary):
    clock = Clock(NOW.replace(hour=1, minute=59, second=59) if boundary == 'hour' else
        NOW.replace(hour=10, minute=59, second=59) if boundary in {'19', 'date'} else NOW.replace(hour=0))
    def cross():
        if boundary == 'date':
            clock.utc += timedelta(hours=6)
            clock.mono += 1
        elif boundary == 'back_08':
            clock.utc -= timedelta(seconds=1)
            clock.mono += 1
        else:
            clock.advance(2)
    with TLSServer(certificates['cert'], certificates['key'], before_handshake=cross) as server:
        profile = registration(server, monkeypatch)
        trust(monkeypatch, certificates['ca'])
        with pytest.raises(transport.TransportRejected):
            transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=clock)).request(profile.profile_id, quotation_date='2026-10-19')
        assert not server.requests
        assert SourceRefreshAttempt.objects.count() == 1


@pytest.mark.parametrize('commit_number', [1, 2])
def test_persistence_delay_crossing_hour_has_no_dns_or_http(strategy_disk, certificates, monkeypatch, commit_number):
    clock = Clock(NOW.replace(minute=59, second=59))
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        trust(monkeypatch, certificates['ca'])
        original = policy.run_short_write
        calls = 0
        def delay_after_commit(callback):
            nonlocal calls
            calls += 1
            result = original(callback)
            if calls == commit_number:
                clock.advance(2)
            return result
        monkeypatch.setattr(policy, 'run_short_write', delay_after_commit)
        def forbidden_dns(*_):
            raise AssertionError('Expired post-persistence attempt reached DNS')
        monkeypatch.setattr(transport, '_resolve_public', forbidden_dns)
        with pytest.raises((policy.PolicyRejected, transport.TransportRejected)):
            transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=clock)).request(profile.profile_id, quotation_date='2026-10-19')
        assert not server.requests and server.connections == 0
        assert SourceRefreshAttempt.objects.count() == 1


def test_actual_write_is_immediately_after_final_auth_with_no_db_or_callback_wait(strategy_disk, certificates, monkeypatch):
    events = []
    clock = Clock()
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        trust(monkeypatch, certificates['ca'])
        original_boundary, original_authorize, original_send = policy._boundary, policy.SourceCoordinator._authorize, ssl.SSLSocket.sendall
        def boundary(callback):
            events.append('db')
            return original_boundary(callback)
        def authorize(claim, sample):
            result = original_authorize(claim, sample)
            events.append('auth')
            return result
        def send(tls, data, *args, **kwargs):
            if data.startswith(b'POST /fixture '):
                assert events[-1] == 'auth'
                events.append('actual_application_write')
            return original_send(tls, data, *args, **kwargs)
        monkeypatch.setattr(policy, '_boundary', boundary)
        monkeypatch.setattr(policy.SourceCoordinator, '_authorize', staticmethod(authorize))
        monkeypatch.setattr(ssl.SSLSocket, 'sendall', send)
        transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=clock)).request(profile.profile_id, quotation_date='2026-10-19')
        assert events.count('actual_application_write') == 1
        assert server.connections == len(server.requests) == 1


def test_no_proxy_netrc_auth_or_cookie_on_actual_wire(strategy_disk, certificates, monkeypatch, tmp_path):
    netrc = tmp_path / '.netrc'
    netrc.write_text(f'machine {HOST} login synthetic password do-not-send\n', encoding='ascii')
    for name in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy']:
        monkeypatch.setenv(name, 'http://127.0.0.1:1')
    monkeypatch.setenv('NETRC', str(netrc))
    monkeypatch.setenv('HOME', str(tmp_path))
    with TLSServer(certificates['cert'], certificates['key'], headers=[('Set-Cookie', 'synthetic=forbidden')]) as server:
        profile = registration(server, monkeypatch)
        trust(monkeypatch, certificates['ca'])
        result = transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(profile.profile_id, quotation_date='2026-10-19')
        assert b'Authorization:' not in server.requests[0] and b'Cookie:' not in server.requests[0]
        assert not hasattr(result, 'headers')


def test_real_read_timeout_obeys_total_network_deadline(strategy_disk, certificates, monkeypatch):
    with TLSServer(certificates['cert'], certificates['key'], delay=2) as server:
        profile = registration(server, monkeypatch, timeout=1)
        trust(monkeypatch, certificates['ca'])
        coordinator = policy.SourceCoordinator(clock=lambda: policy.ClockSample(NOW, time.monotonic()))
        started = time.monotonic()
        with pytest.raises(transport.TransportRejected):
            transport.GenericOfficialSourceTransport(coordinator).request(profile.profile_id, quotation_date='2026-10-19')
        assert time.monotonic() - started < 2
        assert len(server.requests) == 1


@pytest.mark.parametrize('stage', ['during_dns', 'during_tls', 'before_write', 'during_response', 'before_completion_commit', 'after_completion_commit'])
def test_actual_process_crash_during_network_never_refunds_or_retries(strategy_disk, certificates, monkeypatch, stage):
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        args = ['--action', 'network', '--stage', stage, '--profile', json.dumps(asdict(profile)), '--ca', str(certificates['ca'])]
        finish(child(strategy_disk, args), expected=71)
        row = SourceRefreshAttempt.objects.get()
        state = SourceRefreshState.objects.get(pk='policy:bond_refresh')
        assert row.phase == ('COMPLETED' if stage == 'after_completion_commit' else 'CLAIMED')
        assert state.payload['consumed_count'] == 1
        assert len(server.requests) <= 1
        if stage == 'after_completion_commit':
            assert state.status == 'READY' and state.payload['interval_seconds'] == 3600
        else:
            assert state.status == 'PENDING'
            with pytest.raises(policy.PolicyRejected, match='PENDING'):
                policy.SourceCoordinator(clock=Clock(NOW + timedelta(days=7))).acquire_one_shot(profile.profile_id)


def test_two_processes_can_generate_only_one_actual_application_request(strategy_disk, certificates, monkeypatch, tmp_path):
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        results = race(strategy_disk, tmp_path, 'network', ['--profile', json.dumps(asdict(profile)), '--ca', str(certificates['ca'])])
        assert sorted(r['status'] for r in results) == ['OK', 'REJECTED']
        assert server.connections == len(server.requests) == SourceRefreshAttempt.objects.count() == 1


def test_actual_private_peer_is_rejected_even_with_selected_public_candidate():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        with socket.socket() as client:
            client.connect(listener.getsockname())
            accepted, _ = listener.accept()
            accepted.close()
            with pytest.raises(network.TransportRejected, match='DNS_PEER'):
                network._peer(client, PUBLIC_FIXTURE_IP)


def test_real_numeric_dial_never_reresolves_original_hostname(strategy_disk, certificates, monkeypatch):
    with TLSServer(certificates['cert'], certificates['key']) as server:
        profile = registration(server, monkeypatch)
        trust(monkeypatch, certificates['ca'])
        calls = []
        def first_and_only_resolution(host, port, **kwargs):
            calls.append((host, port))
            assert len(calls) == 1 and host == HOST
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (PUBLIC_FIXTURE_IP, port))]
        monkeypatch.setattr(network.socket, 'getaddrinfo', first_and_only_resolution)
        monkeypatch.setattr(transport, '_resolve_public', network._resolve_public)
        transport.GenericOfficialSourceTransport(policy.SourceCoordinator(clock=Clock())).request(profile.profile_id, quotation_date='2026-10-19')
        assert len(calls) == len(server.requests) == 1
