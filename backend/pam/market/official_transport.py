"""One registered-profile request over a durable opportunity; no source admission.

The ephemeral body is neither a normalized quote nor permission to store raw
data. Source-specific MIME/schema validation remains at the bound validator.
"""
from dataclasses import dataclass, field
import hashlib

import h11

from .official_profiles import registered_profile
from .source_policy import PolicyRejected
from .official_network import TransportRejected, _public_ip, _resolve_public, _connect_tls, _remaining


@dataclass(frozen=True, slots=True)
class WireResponse:
    profile_id: str
    profile_version: str
    validator_binding: str
    status: int
    body: bytes = field(repr=False)
    mime_type: str = field(repr=False)
    sha256: str
    captured_at: object


def _request(profile, quotation_date):
    body = profile.request_body(quotation_date)
    host = profile.host if profile.port == 443 else f'{profile.host}:{profile.port}'
    headers = [(b'Host', host.encode('ascii')), (b'Accept', b'application/json' if profile.method == 'POST' else b'*/*'),
        (b'Accept-Encoding', b'identity'), (b'Connection', b'close'), (b'User-Agent', b'PAM-Official-Transport/1')]
    if profile.method == 'POST':
        headers += [(b'Content-Type', b'application/json'), (b'Content-Length', str(len(body)).encode('ascii'))]
    connection = h11.Connection(h11.CLIENT, max_incomplete_event_size=16384)
    request = connection.send(h11.Request(method=profile.method.encode('ascii'), target=profile.path.encode('ascii'), headers=headers))
    if body:
        request += connection.send(h11.Data(data=body))
    request += connection.send(h11.EndOfMessage())
    return connection, request


def _receive(tls, protocol, profile, deadline, sample):
    body = bytearray()
    headers = []
    status, mime = None, ''
    saw_eof = False
    while True:
        _remaining(deadline, sample, profile.read_timeout)
        event = protocol.next_event()
        if event is h11.NEED_DATA:
            if saw_eof:
                raise TransportRejected('TRUNCATED')
            tls.settimeout(_remaining(deadline, sample, profile.read_timeout))
            data = tls.recv(16384)
            _remaining(deadline, sample, profile.read_timeout)
            saw_eof = not data
            protocol.receive_data(data)
        elif isinstance(event, h11.Response):
            if status is not None or len(event.headers) > 100 or sum(len(k) + len(v) for k, v in event.headers) > 16384:
                raise TransportRejected('HEADERS')
            status, headers = event.status_code, list(event.headers)
            encodings = [v.lower() for k, v in headers if k == b'content-encoding']
            if encodings and encodings != [b'identity']:
                raise TransportRejected('ENCODING')
            types = [v for k, v in headers if k == b'content-type']
            if len(types) == 1 and len(types[0]) <= 128:
                mime = types[0].decode('ascii', errors='strict')
            lengths = [v for k, v in headers if k == b'content-length']
            if lengths and int(lengths[0]) > profile.max_bytes:
                raise TransportRejected('SIZE')
        elif isinstance(event, h11.Data):
            body.extend(event.data)
            if len(body) > profile.max_bytes:
                raise TransportRejected('SIZE')
        elif isinstance(event, h11.EndOfMessage):
            if status is None or protocol.trailing_data[0]:
                raise TransportRejected('PROTOCOL')
            headers += list(event.headers)
            feedback = tuple(value.decode('ascii', errors='strict') for key, value in headers if key == b'retry-after')
            return status, bytes(body), mime, feedback
        else:
            # No informational response loop, protocol switch or unbounded reads.
            raise TransportRejected('PROTOCOL')


class GenericOfficialSourceTransport:
    def __init__(self, coordinator):
        self._coordinator = coordinator

    def request(self, profile_id, *, quotation_date=None):
        # All declaration/shape/client construction precedes opportunity ownership.
        try:
            profile = registered_profile(profile_id)
            protocol, request = _request(profile, quotation_date)
        except (ValueError, TypeError, h11.LocalProtocolError):
            raise TransportRejected('PROFILE_REQUEST') from None
        attempt = self._coordinator.acquire_one_shot(profile_id)
        # Claim failure/uncertain commit has no send capability and leaves the
        # durable opportunity spent/pending. There is no caller recovery route.
        claim = self._coordinator._claim_send(attempt)
        tls, wire, feedback, result, failure = None, None, (), None, None
        try:
            start = self._coordinator._sample()
            self._coordinator._authorize(claim, start)  # post-persistence boundary
            deadline = start.mono + profile.total_timeout
            selected = _resolve_public(profile, deadline, self._coordinator._sample)
            tls = _connect_tls(profile, selected, deadline, self._coordinator._sample)
            tls.settimeout(_remaining(deadline, self._coordinator._sample, profile.read_timeout))
            # No DB, lock, sleep, setup, queue or external callback after this
            # fresh authorization. The sole first application write is adjacent.
            feedback = None  # From this point any actual-write failure has unknown feedback.
            wire = self._coordinator._sample()
            if wire.mono >= deadline:
                raise TransportRejected('TIME')
            try:
                self._coordinator._authorize(claim, wire)
            except PolicyRejected:
                feedback = ()  # The pure authorization failed before any HTTP write.
                raise
            tls.sendall(request)
            status, body, mime, feedback = _receive(tls, protocol, profile, deadline, self._coordinator._sample)
            if not 200 <= status < 300:
                raise TransportRejected('HTTP_STATUS')
            result = WireResponse(profile.profile_id, profile.version, profile.validator_binding,
                status, body, mime, hashlib.sha256(body).hexdigest(), self._coordinator._sample().utc)
        except TransportRejected as error:
            failure = str(error)
        except PolicyRejected:
            failure = 'TIME'
        except Exception:
            # Never surface arbitrary DNS/TLS/HTTP exception text or headers/body.
            failure = 'NETWORK'
        finally:
            if tls is not None:
                try:
                    tls.close()
                except Exception:
                    # A failed close cannot prove the network is no longer active.
                    raise TransportRejected('CLOSE_UNKNOWN') from None
        # Completion is strictly after network close, all debt + status in one
        # transaction. Unknown/truncated feedback blocks; no free-without-debt.
        try:
            self._coordinator._complete(attempt, outcome='OK' if failure is None else 'NETWORK', feedback=feedback, wire=wire)
        except Exception:
            raise TransportRejected('COMPLETION') from None
        if failure is not None:
            raise TransportRejected(failure)
        return result
