"""Bounded numeric socket/TLS primitives; no requests, retries or ambient clients."""
import ipaddress
from pathlib import Path
import queue
import socket
import ssl
import threading


class TransportRejected(RuntimeError):
    """Only closed local categories cross the transport boundary."""


_DNS_SLOTS = threading.BoundedSemaphore(4)


def _public_ip(value):
    try:
        if type(value) is not str or '%' in value:
            raise ValueError
        ip = ipaddress.ip_address(value)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified
                or ip.is_loopback or ip.is_link_local or getattr(ip, 'ipv4_mapped', None) is not None):
            raise ValueError
        return ip
    except ValueError:
        raise TransportRejected('DNS_PEER') from None


def _remaining(deadline, sample, maximum):
    left = deadline - sample().mono
    if left <= 0:
        raise TransportRejected('TIME')
    return min(left, maximum)


def _resolve_public(profile, deadline, sample):
    deadline = min(deadline, sample().mono + profile.dns_timeout)
    if not _DNS_SLOTS.acquire(blocking=False):
        raise TransportRejected('DNS_BUSY')
    result = queue.Queue(maxsize=1)
    def resolve():
        try:
            addresses = socket.getaddrinfo(profile.host, profile.port, type=socket.SOCK_STREAM)
            result.put((addresses, None))
        except Exception:
            result.put((None, 'DNS'))
        finally:
            _DNS_SLOTS.release()
    threading.Thread(target=resolve, daemon=True, name='official-source-dns').start()
    try:
        addresses, error = result.get(timeout=_remaining(deadline, sample, profile.dns_timeout))
    except queue.Empty:
        raise TransportRejected('DNS_TIME') from None
    if error or not addresses:
        raise TransportRejected('DNS')
    values = sorted({_public_ip(entry[4][0]) for entry in addresses}, key=lambda ip: (ip.version, int(ip)))
    if not values:
        raise TransportRejected('DNS')
    _remaining(deadline, sample, profile.dns_timeout)
    return str(values[0])


def _tls_context():
    # Unlike create_default_context(), constructing this directly does not adopt
    # SSLKEYLOGFILE. Only fixed OpenSSL system paths may supply trust roots;
    # load_default_certs()/resolved cafile/capath accept ambient CA overrides.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        paths = ssl.get_default_verify_paths()
        cafile = paths.openssl_cafile if paths.openssl_cafile and Path(paths.openssl_cafile).is_file() else None
        capath = paths.openssl_capath if paths.openssl_capath and Path(paths.openssl_capath).is_dir() else None
        if cafile is None and capath is None:
            raise TransportRejected('TLS_TRUST')
        context.load_verify_locations(cafile=cafile, capath=capath)
    except (OSError, ValueError):
        raise TransportRejected('TLS_TRUST') from None
    return context


def _peer(connection, selected):
    actual = _public_ip(connection.getpeername()[0])
    if actual != _public_ip(selected):
        raise TransportRejected('DNS_PEER')


def _connect_tls(profile, selected, deadline, sample):
    deadline = min(deadline, sample().mono + profile.connect_timeout)
    selected_ip = _public_ip(selected)
    context = _tls_context()
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname or context.keylog_filename is not None:
        raise TransportRejected('TLS_POLICY')
    raw, tls = None, None
    try:
        raw = socket.socket(socket.AF_INET if selected_ip.version == 4 else socket.AF_INET6, socket.SOCK_STREAM)
        raw.settimeout(_remaining(deadline, sample, profile.connect_timeout))
        # One numeric dial only; never let an HTTP client resolve the hostname again.
        raw.connect((str(selected_ip), profile.port))
        _peer(raw, selected)
        tls = context.wrap_socket(raw, server_hostname=profile.host, do_handshake_on_connect=False)
        raw = None  # TLS owns the descriptor now.
        tls.settimeout(_remaining(deadline, sample, profile.connect_timeout))
        tls.do_handshake()
        _peer(tls, selected)
        _remaining(deadline, sample, profile.connect_timeout)
        return tls
    except BaseException:
        if tls is not None:
            tls.close()
        if raw is not None:
            raw.close()
        raise
