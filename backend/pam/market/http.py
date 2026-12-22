"""Anonymous bounded HTTP on exact reviewed routes. Redirects are rejected."""
from contextlib import contextmanager
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone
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


def retry_after(headers, now):
    value = headers.get("retry-after", "").strip()
    try:
        seconds = float(value)
    except ValueError:
        try:
            target = parsedate_to_datetime(value)
            if target.tzinfo is not None and target > now:
                return target.astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            pass
    else:
        if seconds > 0:
            try:
                return now + timedelta(seconds=seconds)
            except OverflowError:
                return datetime.max.replace(tzinfo=timezone.utc)
    return None


def retry_delay(attempt, now, target=None, cap=30):
    jitter = random.uniform(0, min(cap, 2 ** attempt))
    return max(jitter, (target - now).total_seconds()) if target else jitter


def request_timeout(remaining, *, default=30, connect=10, document=False):
    ceiling = min(30, remaining) if remaining is not None else 30
    seconds = min(default, ceiling)
    read = ceiling if document else seconds
    return httpx.Timeout(seconds, connect=min(connect, seconds), read=read)


def anonymous_client(timeout, transport=None):
    def strip_credentials(request):
        request.headers.pop("cookie", None)
        request.headers.pop("authorization", None)

    def discard_cookies(response):
        client.cookies.clear()

    client = httpx.Client(transport=transport, auth=None, cookies={}, trust_env=False,
        follow_redirects=False, timeout=timeout,
        event_hooks={"request": [strip_credentials], "response": [discard_cookies]},
        limits=httpx.Limits(max_connections=2, max_keepalive_connections=2, keepalive_expiry=30))
    return client


class AnonymousSession:
    transport = None
    _client = None

    def session(self, timeout):
        from pam.jobs.collection_context import worker_client
        client = worker_client(('anonymous', self.transport), lambda: anonymous_client(timeout, self.transport))
        if client is not None:
            return client
        if self._client is None:
            self._client = anonymous_client(timeout, self.transport)
        return self._client

    def close(self):
        if self._client is not None:
            self._client.close()
            self._client = None


@contextmanager
def paced_stream(client, feedback, method, url, **kwargs):
    try:
        with client.stream(method, url, **kwargs) as response:
            yield response
    except (httpx.TimeoutException, httpx.NetworkError):
        if feedback:
            feedback(True)
        raise
    except httpx.HTTPStatusError as exc:
        if feedback and (exc.response.status_code == 429 or exc.response.status_code >= 500):
            feedback(True)
        raise
    else:
        if feedback:
            feedback(False)


class PublicHTTP(AnonymousSession):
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
        from pam.jobs.collection_context import COMMIT_RESERVE, check, remaining_seconds, wait_for_host
        from pam.jobs.collection_diagnostics import RedirectRejected, record, response_status, stage
        check()
        spec = self.registry.specs[identifier]
        url = f"https://{spec.host}{path}"
        self.registry.resolve(identifier, url)
        method = 'POST' if identifier in self.post_identifiers else 'GET'
        for attempt in range(self.max_attempts):
            check()
            self._budget(spec)
            if self.request_guard is not None:
                self.request_guard()
            with stage('dns', default_error='DNS'):
                addresses = self.resolve_host(spec.host)
                if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
                    raise ValueError("Source DNS is not wholly public.")
            feedback = wait_for_host(spec.host,self.request_guard or (lambda:None))
            record('send', 'START', retry=attempt)
            timeout = request_timeout(remaining_seconds(reserve=COMMIT_RESERVE), default=10, connect=5,
                                      document='application/pdf' in spec.mime_types or path.lower().endswith('.pdf'))
            try:
                with paced_stream(self.session(timeout), feedback, method, url, timeout=timeout,
                                  headers={"Accept": ", ".join(spec.mime_types)}) as response:
                    response_status(response.status_code)
                    check()
                    if response.is_redirect:
                        raise RedirectRejected("Redirect requires separate source review.", response.status_code)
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
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if attempt + 1 == self.max_attempts or not (status == 429 or 500 <= status <= 599):
                    raise
                now = datetime.now(timezone.utc)
                target = retry_after(exc.response.headers, now)
                self._wait(min(self.max_retry_delay, retry_delay(attempt, now, target, self.max_retry_delay)))
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt + 1 == self.max_attempts:
                    raise
                self._wait(retry_delay(attempt, datetime.now(timezone.utc), cap=self.max_retry_delay))
        raise RuntimeError("Unreachable request budget.")
