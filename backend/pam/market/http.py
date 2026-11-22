"""Anonymous bounded HTTP on exact reviewed routes. Redirects are rejected."""
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
import ipaddress
import random
import socket
import threading
import time

import httpx


def public_addresses(host):
    return list({entry[4][0] for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})


@dataclass(frozen=True)
class PublicResponse:
    body: bytes
    headers: dict
    url: str
    fetched_at: datetime


class PublicHTTP:
    def __init__(self, registry, *, transport=None, resolve_host=public_addresses, sleep=time.sleep,
                 max_attempts=3, max_retry_delay=30, clock=time.monotonic, request_guard=None,
                 post_identifiers=()):
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3 or not 0 < max_retry_delay <= 60:
            raise ValueError("Invalid retry budget.")
        self.registry, self.transport, self.resolve_host = registry, transport, resolve_host
        self.post_identifiers = frozenset(post_identifiers)
        if not self.post_identifiers <= set(registry.specs):
            raise ValueError('POST requires a registered exact route.')
        self.sleep, self.max_attempts, self.max_retry_delay, self.clock = sleep, max_attempts, max_retry_delay, clock
        self.next_request = {}
        self.lock = threading.Lock()
        if request_guard is not None and not callable(request_guard):
            raise ValueError('A callable request guard is required.')
        self.request_guard = request_guard

    def _wait(self, delay):
        from pam.jobs.collection_context import check, remaining_seconds
        remaining = remaining_seconds()
        self.sleep(delay if remaining is None else min(delay, remaining))
        check()

    def _budget(self, spec):
        with self.lock:
            now = self.clock()
            delay = max(0, self.next_request.get(spec.host, now) - now)
            if delay > self.max_retry_delay:
                raise ValueError("Host rate budget is unavailable within the bounded request wait.")
            self.next_request[spec.host] = now + delay + spec.min_interval_seconds
        if delay:
            self._wait(delay)

    def get(self, identifier, path):
        from pam.jobs.collection_diagnostics import request, stage
        with request(), stage('wire'):
            return self._get(identifier, path)

    def _get(self, identifier, path):
        from pam.jobs.collection_context import check, remaining_seconds, wait_for_host
        from pam.jobs.collection_diagnostics import record, response_status, stage
        check()
        spec = self.registry.specs[identifier]
        url = f"https://{spec.host}{path}"
        self.registry.resolve(identifier, url)
        method = 'POST' if identifier in self.post_identifiers else 'GET'
        with stage('dns', default_error='DNS'):
            addresses = self.resolve_host(spec.host)
            if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
                raise ValueError("Source DNS is not wholly public.")
        for attempt in range(self.max_attempts):
            check()
            self._budget(spec)
            if self.request_guard is not None:
                self.request_guard()
            wait_for_host(spec.host,self.request_guard or (lambda:None))
            record('send', 'START', retry=attempt)
            remaining = remaining_seconds()
            timeout = httpx.Timeout(10, connect=5) if remaining is None else httpx.Timeout(
                min(10, remaining), connect=min(5, remaining))
            try:
                # Each request has a fresh empty cookie jar; environment proxy/auth is disabled.
                with httpx.Client(transport=self.transport, auth=None, cookies={}, trust_env=False,
                                  follow_redirects=False, timeout=timeout,
                                  limits=httpx.Limits(max_connections=1, max_keepalive_connections=0)) as client:
                    with client.stream(method, url, headers={"Accept": ", ".join(spec.mime_types)}) as response:
                        response_status(response.status_code)
                        check()
                        if response.is_redirect:
                            raise ValueError("Redirect requires separate source review.")
                        if response.status_code == 429 or 500 <= response.status_code <= 599:
                            if attempt + 1 == self.max_attempts:
                                response.raise_for_status()
                            retry = response.headers.get("Retry-After", "")
                            try:
                                delay = float(retry)
                            except ValueError:
                                try:
                                    delay = (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                                except (ValueError, TypeError):
                                    delay = 2 ** attempt + random.random()
                            self._wait(min(self.max_retry_delay, max(0, delay)))
                            continue
                        response.raise_for_status()
                        mime = response.headers.get("Content-Type", "").split(";", 1)[0].lower().strip()
                        if mime not in spec.mime_types:
                            raise ValueError("Unexpected source MIME type.")
                        body = bytearray()
                        chunks = response.iter_bytes()
                        while True:
                            check()
                            try: chunk = next(chunks)
                            except StopIteration: break
                            check()
                            body.extend(chunk)
                            if len(body) > spec.max_bytes:
                                raise ValueError("Source response size exceeded.")
                        check()
                        if self.request_guard is not None:
                            self.request_guard()
                        record('receive', 'OK')
                        return PublicResponse(bytes(body), {"content-type": mime}, url, datetime.now(timezone.utc))
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt + 1 == self.max_attempts:
                    raise
                self._wait(min(self.max_retry_delay, 2 ** attempt + random.random()))
        raise RuntimeError("Unreachable request budget.")
