"""External throwaway assessment candidate, NOT WU-017 or source admission.

No network at import. Only assess() can send the single sealed request. Raw body
is ephemeral and must pass a separately reviewed validator before persistence.
The fixed local ledger supports this one manual assessment opportunity only.
"""
from dataclasses import dataclass, field
from datetime import date
import hashlib
import ipaddress
import json
import logging
import math
import os
import re
import socket
import ssl
import stat
import subprocess
import sys
import time
from pathlib import Path

import certifi
import httpcore
import httpx

_LEDGER = Path(os.environ['LOCALAPPDATA']) / 'PAM-Private-Quarantine' / 'source05-udr008-once-20261014' / '.transport-ledger'
OPPORTUNITY_ID = "source05-udr008-reviewed-private-quarantine-once-20261014"
HOST = "www.chinabond.com.cn"
URL = "https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation"
LIMIT = 2 * 1024 * 1024
TIMEOUT = httpx.Timeout(10, connect=5)
SCOPE_VERSION = "source05-udr008-fixed-quote-private-quarantine-v2"
_SCOPE = {"version": SCOPE_VERSION, "url": URL, "method": "POST", "traderCode": "0002",
          "keys": ["quotationDate", "traderCode", "bondFeature", "bondNameAbbr", "remTerm",
                   "sortInfoForFirstTab", "sortInfoForSecondTab"], "max_bytes": LIMIT,
          "opportunity": OPPORTUNITY_ID, "connects": 1, "redirects": 0, "retries": 0,
          "connect_timeout": 5, "read_timeout": 10, "minimum_host_interval": 5,
          "default_verified_tls": True, "proxy": False, "cookies": False,
          "wall_timeout": 30, "dns_killable_within_connect_budget": True}
SCOPE_SHA256 = hashlib.sha256(json.dumps(_SCOPE, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class _Reject(Exception):
    pass


@dataclass(frozen=True)
class AssessmentResult:
    body: bytes | None = field(repr=False)
    complete: bool
    metadata: dict
    content_type: bytes | None = field(default=None, repr=False)


def _public(value):
    ip = ipaddress.ip_address(value)
    if ("%" in value or not ip.is_global or ip.is_multicast or ip.is_reserved
            or ip.is_loopback or ip.is_link_local or ip.is_unspecified):
        raise _Reject("DNS_BLOCK")
    return ip


_DNS_SCRIPT = (
    "import json,socket;print(json.dumps(socket.getaddrinfo('www.chinabond.com.cn',443,"
    "family=socket.AF_UNSPEC,type=socket.SOCK_STREAM,proto=socket.IPPROTO_TCP)))"
)


def _dns_entries(deadline):
    remaining = deadline - time.monotonic()
    if not math.isfinite(remaining) or remaining <= 0:
        raise httpcore.ConnectTimeout("DNS budget exhausted.")
    try:
        # subprocess.run terminates and reaps the resolver on TimeoutExpired;
        # the child can resolve only this fixed host/port, never connect or POST.
        result = subprocess.run([sys.executable, '-I', '-c', _DNS_SCRIPT],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=min(5, remaining),
                                creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        if result.returncode != 0 or len(result.stdout) > 16384:
            raise _Reject("DNS_BLOCK")
        entries = json.loads(result.stdout.decode('utf-8', errors='strict'))
        if not isinstance(entries, list) or not 1 <= len(entries) <= 256:
            raise _Reject("DNS_BLOCK")
        if any(not isinstance(row, list) or len(row) != 5 for row in entries):
            raise _Reject("DNS_BLOCK")
        return entries
    except subprocess.TimeoutExpired:
        raise httpcore.ConnectTimeout("DNS budget exhausted.") from None
    except (OSError, ValueError, UnicodeError, TypeError):
        raise _Reject("DNS_BLOCK") from None


def _secure_path(path):
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
            raise _Reject("LEDGER_BLOCK")


def _create_marker(path):
    _secure_path(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, b"reserved-no-refund\n")
        os.fsync(fd)
    finally:
        os.close(fd)


class _Stream(httpcore.NetworkStream):
    def __init__(self, sock, selected, deadline):
        self.sock, self.selected, self.deadline = sock, selected, deadline
        self.secure = False

    def _timeout(self, timeout):
        remaining = self.deadline - time.monotonic()
        if not math.isfinite(remaining) or remaining <= 0:
            raise httpcore.ReadTimeout("Assessment wall-clock budget.")
        if timeout is None or not math.isfinite(timeout) or timeout <= 0:
            raise _Reject("TIMEOUT_BLOCK")
        return min(timeout, remaining)

    def verify_peer(self):
        try:
            peer = self.sock.getpeername()
            expected = self.selected
            if (not isinstance(peer, tuple) or len(peer) not in (2, 4) or peer[1] != 443
                    or _public(peer[0]) != _public(expected[0])
                    or (len(peer) == 4 and (peer[2] != 0 or peer[3] != 0))):
                raise _Reject("PEER_BLOCK")
        except (ValueError, OSError, TypeError, IndexError, _Reject) as exc:
            self.close()
            raise _Reject("PEER_BLOCK") from None

    def read(self, max_bytes, timeout=None):
        try:
            self.sock.settimeout(self._timeout(timeout))
            return self.sock.recv(min(max_bytes, 64 * 1024))
        except socket.timeout:
            raise httpcore.ReadTimeout("Read timeout.") from None
        except OSError:
            raise httpcore.ReadError("Read failed.") from None

    def write(self, buffer, timeout=None):
        try:
            while buffer:
                self.sock.settimeout(self._timeout(timeout))
                written = self.sock.send(buffer)
                if written <= 0:
                    raise httpcore.WriteError("Write failed.")
                buffer = buffer[written:]
        except socket.timeout:
            raise httpcore.WriteTimeout("Write timeout.") from None
        except OSError:
            raise httpcore.WriteError("Write failed.") from None

    def close(self):
        self.sock.close()

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        try:
            if (self.secure or server_hostname != HOST or ssl_context.check_hostname is not True
                    or ssl_context.verify_mode != ssl.CERT_REQUIRED):
                raise _Reject("TLS_POLICY_BLOCK")
            self.sock.settimeout(self._timeout(timeout))
            self.sock = ssl_context.wrap_socket(self.sock, server_hostname=HOST)
            self.secure = True
            self.verify_peer()
            return self
        except BaseException:
            self.close()
            raise

    def get_extra_info(self, info):
        if info == "ssl_object": return self.sock if self.secure else None
        if info == "server_addr": return self.sock.getpeername()
        if info == "socket": return self.sock
        if info == "is_readable": return False  # No connection reuse is permitted.
        return None


class _BoundBackend(httpcore.NetworkBackend):
    def __init__(self, metadata):
        self.used = False
        self.metadata = metadata
        self.deadline = time.monotonic() + 30

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if self.used or host != HOST or port != 443 or local_address is not None or socket_options:
            raise _Reject("CONNECT_POLICY_BLOCK")
        self.used = True
        if timeout != 5:
            raise _Reject("TIMEOUT_BLOCK")
        connect_deadline = min(self.deadline, time.monotonic() + timeout)
        try:
            # Resolve once, validate ALL IPv4/IPv6 answers, then use a numeric
            # sockaddr directly. No create_connection/getaddrinfo fallback.
            entries = _dns_entries(connect_deadline)
            validated = []
            for family, kind, proto, _, address in entries:
                address = tuple(address)
                if (family not in (socket.AF_INET, socket.AF_INET6) or kind != socket.SOCK_STREAM
                        or proto not in (0, socket.IPPROTO_TCP) or address[1] != 443):
                    raise _Reject("DNS_BLOCK")
                ip = _public(address[0])
                if ((family == socket.AF_INET and (ip.version != 4 or len(address) != 2))
                        or (family == socket.AF_INET6 and
                            (ip.version != 6 or len(address) != 4 or address[2] != 0 or address[3] != 0))):
                    raise _Reject("DNS_BLOCK")
                validated.append((family, address))
            if not validated:
                raise _Reject("DNS_BLOCK")
        except (OSError, ValueError, TypeError, IndexError):
            raise _Reject("DNS_BLOCK") from None
        remaining = connect_deadline - time.monotonic()
        if not math.isfinite(remaining) or remaining <= 0:
            raise httpcore.ConnectTimeout("Connect budget exhausted during DNS.")
        family, selected = validated[0]
        self.metadata["dns_addresses"] = sorted({str(ipaddress.ip_address(a[0])) for _, a in validated})
        sock = socket.socket(family, socket.SOCK_STREAM, socket.IPPROTO_TCP)
        stream = _Stream(sock, selected, self.deadline)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(remaining)
            sock.connect(selected)  # Exactly one TCP attempt, no address fallback.
            stream.verify_peer()  # Before TLS and before any request bytes.
            self.metadata["peer_verified"] = True
            return stream
        except BaseException:
            stream.close()
            raise

    def connect_unix_socket(self, *args, **kwargs):
        raise _Reject("CONNECT_POLICY_BLOCK")

    def sleep(self, seconds):
        raise _Reject("RETRY_BLOCK")


class FixedChinaBondQuoteAssessment:
    def assess(self, quotation_date, opportunity_id):
        if (type(quotation_date) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", quotation_date) is None
                or date.fromisoformat(quotation_date).isoformat() != quotation_date):
            raise ValueError("A single strict calendar date is required.")
        if type(opportunity_id) is not str or opportunity_id != OPPORTUNITY_ID:
            raise ValueError("Only the sealed assessment opportunity is allowed.")
        payload = json.dumps({"quotationDate": quotation_date, "traderCode": "0002", "bondFeature": "",
                              "bondNameAbbr": "", "remTerm": "", "sortInfoForFirstTab": "",
                              "sortInfoForSecondTab": ""}, separators=(",", ":")).encode("ascii")
        metadata = {"scope_version": SCOPE_VERSION, "scope_sha256": SCOPE_SHA256,
                    "source_status": "NOT_VALIDATED", "status": "NO_RESPONSE",
                    "peer_verified": False, "dns_addresses": [], "status_code": None,
                    "body_sha256": None, "prefix_sha256": None, "size": 0,
                    "body_retention": "EPHEMERAL_ONLY", "attempt_limit": 1}
        body = bytearray()
        content_type = None
        complete = False
        owned_lock = False
        try:
            # httpcore DEBUG traces contain raw headers; an assessment process
            # must have these loggers disabled before any upstream interaction.
            for name in ("httpcore.connection", "httpcore.http11"):
                if logging.getLogger(name).isEnabledFor(logging.DEBUG):
                    raise _Reject("LOGGING_BLOCK")
            _secure_path(_LEDGER)
            _LEDGER.mkdir(mode=0o700, exist_ok=True)
            _secure_path(_LEDGER)
            try:
                _create_marker(_LEDGER / (OPPORTUNITY_ID + ".consumed"))
            except FileExistsError:
                raise _Reject("OPPORTUNITY_SPENT") from None
            try:
                _create_marker(_LEDGER / "host.lock")
                owned_lock = True
            except FileExistsError:
                raise _Reject("HOST_BUSY") from None
            # Match HTTPX verify=True/trust_env=False: default verified TLS
            # against bundled certifi, no ambient CA override or client cert.
            context = ssl.create_default_context(cafile=certifi.where())
            backend = _BoundBackend(metadata)
            with httpcore.ConnectionPool(ssl_context=context, proxy=None, network_backend=backend,
                                         max_connections=1, max_keepalive_connections=0,
                                         http1=True, http2=False, retries=0) as pool:
                with pool.stream("POST", URL, content=payload,
                                 headers=[(b"Host", HOST.encode()), (b"Content-Type", b"application/json"),
                                          (b"Accept", b"application/json"), (b"Accept-Encoding", b"identity")],
                                 extensions={"timeout": TIMEOUT.as_dict()}) as response:
                    metadata["status_code"] = response.status
                    if not 200 <= response.status <= 299:
                        raise _Reject("HTTP_REJECTED")
                    mimes = [v for k, v in response.headers if k.lower() == b"content-type"]
                    content_type = mimes[0] if len(mimes) == 1 else None
                    if (len(mimes) != 1 or re.fullmatch(
                            rb'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?\s*',
                            mimes[0], re.IGNORECASE) is None):
                        raise _Reject("MIME_BLOCK")
                    encodings = [v for k, v in response.headers if k.lower() == b"content-encoding"]
                    if len(encodings) > 1 or (encodings and encodings[0].strip().lower() != b"identity"):
                        raise _Reject("ENCODING_BLOCK")
                    metadata["mime_type"] = "application/json"
                    metadata["encoding"] = "identity"
                    for chunk in response.iter_stream():
                        room = LIMIT - len(body)
                        body.extend(chunk[:room])
                        if len(chunk) > room:
                            raise _Reject("SIZE_LIMIT")
                    complete = True
                    metadata["status"] = "RESPONSE_EPHEMERAL_ONLY"
        except _Reject as exc:
            metadata["status"] = exc.args[0]  # Closed local enum, never upstream text.
        except (httpcore.TimeoutException, httpcore.NetworkError, httpcore.ProtocolError,
                httpcore.ProxyError, OSError):
            metadata["status"] = "TRANSPORT_BLOCK"
        finally:
            if owned_lock:
                # Global candidate lock spans request completion plus >=5 sec;
                # crashes leave a blocking marker and never silently reset it.
                deadline = time.monotonic() + 5
                time.sleep(5)
                wake = time.monotonic()
                if not math.isfinite(wake) or wake < deadline:
                    metadata["status"] = "CLOCK_BLOCK"
                    complete = False
                else:
                    (_LEDGER / "host.lock").unlink()
        metadata["size"] = len(body)
        if body or complete:
            metadata["body_sha256" if complete else "prefix_sha256"] = hashlib.sha256(body).hexdigest()
        return AssessmentResult(bytes(body) if complete else None, complete, metadata, content_type)
