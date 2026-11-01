"""One fixed form lookup using the existing bounded pinned TLS primitives."""
from datetime import datetime,timezone
import time
from types import SimpleNamespace
import h11
from .official_network import _resolve_public,_connect_tls,_remaining,TransportRejected
from .official_transport import _receive
from .source_policy import ClockSample

def exchange(code,guard,mark_sent):
    from .bond_reference import reference_spec,LIMIT
    spec=reference_spec(code)
    profile=SimpleNamespace(host=spec['host'],port=443,dns_timeout=5,connect_timeout=5,read_timeout=10,max_bytes=LIMIT)
    sample=lambda:ClockSample(datetime.now(timezone.utc),time.monotonic())
    deadline=sample().mono+30
    body=spec['request_body'].encode('ascii')
    protocol=h11.Connection(h11.CLIENT,max_incomplete_event_size=16384)
    headers=[(b'Host',spec['host'].encode()),(b'Accept',b'application/json'),(b'Accept-Encoding',b'identity'),
        (b'Connection',b'close'),(b'User-Agent',b'PAM-Official-Transport/1'),
        (b'Content-Type',b'application/x-www-form-urlencoded; charset=UTF-8'),(b'Content-Length',str(len(body)).encode())]
    wire=protocol.send(h11.Request(method=b'POST',target=spec['path'].encode(),headers=headers))
    wire+=protocol.send(h11.Data(data=body))+protocol.send(h11.EndOfMessage())
    selected=_resolve_public(profile,deadline,sample)
    tls=_connect_tls(profile,selected,deadline,sample)
    try:
        tls.settimeout(_remaining(deadline,sample,10))
        guard();_remaining(deadline,sample,10)
        mark_sent()
        tls.sendall(wire)
        status,raw,mime,feedback=_receive(tls,protocol,profile,deadline,sample)
        return status,raw,mime,feedback,sample().utc
    finally:
        try:tls.close()
        except Exception:raise TransportRejected('BOND_REFERENCE_CLOSE_UNKNOWN')from None
