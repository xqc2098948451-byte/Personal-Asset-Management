"""Bounded anonymous GETs after durable claims; no SQLite transaction over I/O."""
from datetime import date, timedelta, time, timezone
from email.utils import parsedate_to_datetime
from time import monotonic, sleep
from types import SimpleNamespace
from urllib.parse import urlsplit
import h11
from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from . import daily_reference_scope as scope
from .daily_reference_contracts import feed_catalog, source_spec, MAX_BYTES
from .daily_reference_store import SHANGHAI, request_url, target_date, build_payload, digest
from .official_network import _resolve_public, _connect_tls, _remaining
from .official_transport import _receive
from .source_policy import ClockSample


class BoundedReferenceTransport:
    def __init__(self, *, guard, spec_for=source_spec, referer_for=None):
        self.guard = guard
        self.spec_for = spec_for
        self.referer_for = referer_for

    def __call__(self, key, url):
        from pam.jobs.collection_diagnostics import record, response_status, stage
        spec = self.spec_for(key)
        if url not in (f"https://{spec.host}{path}" for path in spec.paths):
            raise ValueError("REFERENCE_REQUEST_REJECTED")
        parts = urlsplit(url)
        from pam.jobs.collection_context import wait_for_host
        wait_for_host(spec.host,self.guard)
        target = parts.path + ("?" + parts.query if parts.query else "")
        profile = SimpleNamespace(host=spec.host, port=443, dns_timeout=5, connect_timeout=5,
                                  read_timeout=10, max_bytes=getattr(spec, 'max_bytes', MAX_BYTES))
        sample = lambda: ClockSample(utc_now(), monotonic()).validate()
        deadline = sample().mono + 30
        protocol = h11.Connection(h11.CLIENT, max_incomplete_event_size=16384)
        referer = self.referer_for(key) if self.referer_for else None
        if referer is None:
            referer = ("https://finance.sina.com.cn/futures/quotes/XAU.shtml" if key == 'XAU_CFD' else
                       "https://quote.eastmoney.com/" if key in ('SP500', 'NASDAQ100') else 'https://'+spec.host+'/')
        wire = protocol.send(h11.Request(method=b"GET", target=target.encode("ascii"), headers=[
            (b"Host", spec.host.encode("ascii")), (b"Accept", b"*/*"), (b"Accept-Encoding", b"identity"),
            (b"Referer", referer.encode('ascii')),
            (b"Connection", b"close"), (b"User-Agent", b"PAM-Official-Transport/1")]))
        wire += protocol.send(h11.EndOfMessage())
        tls = None
        try:
            self.guard()
            with stage('dns', default_error='DNS'):
                selected = _resolve_public(profile, deadline, sample)
            with stage('connect', default_error='CONNECT'):
                tls = _connect_tls(profile, selected, deadline, sample)
            tls.settimeout(_remaining(deadline, sample, 10))
            record('send', 'START')
            self.guard()
            tls.sendall(wire)
            record('send', 'OK')
            status, body, mime, feedback = _receive(tls, protocol, profile, deadline, sample)
            response_status(status)
            self.guard()
            return dict(status=status, body=body, mime=mime, feedback=feedback)
        finally:
            if tls is not None:
                tls.close()


def _window(key, at, initial):
    local = at.astimezone(SHANGHAI)
    return initial or time(8) <= local.time() < time(19, 15) and local.hour >= (18 if key == "SGE_AU9999" else 10)


def _retry(feedback, now):
    if not feedback:
        return None
    try:
        if len(feedback) != 1:
            raise ValueError()
        text = feedback[0]
        value = now + timedelta(seconds=int(text)) if text.isascii() and text.isdecimal() else parsedate_to_datetime(text).astimezone(timezone.utc)
        return max(now + timedelta(seconds=5), value)
    except (ValueError, TypeError, OverflowError, AttributeError):
        # Unparseable server feedback cannot be treated as permission to retry.
        return now + timedelta(days=365)


def run_daily_references(*, at, guard, write_guard, transport=None, initial=False):
    from .daily_reference_models import DailyReferenceAttempt as Attempt, DailyReferenceSnapshot as Snapshot, DailyReferenceResult as Result
    require_utc(at)
    from .intraday_reference_scope import enabled as intraday_enabled
    if intraday_enabled():
        return dict(status='SKIPPED',reason='SUPERSEDED_BY_INTRADAY_SCOPE',requests=0,items=[])
    if not scope.enabled():
        return dict(status="SKIPPED", reason="REFERENCE_SCOPE_DISABLED", requests=0, items=[])
    high, high_mono = at, monotonic()

    def check():
        nonlocal high, high_mono
        guard()
        scope.require_live_setting()
        now, mono = utc_now(), monotonic()
        require_utc(now)
        if now < high or mono < high_mono or now.astimezone(SHANGHAI).date() != at.astimezone(SHANGHAI).date():
            raise ValueError("REFERENCE_CLOCK_OR_SCOPE_REVOKED")
        high, high_mono = now, mono

    def writing():
        write_guard()
        check()

    check()
    wire = transport if transport is not None else BoundedReferenceTransport(guard=check)
    outcomes, requests = [], 0
    for item in feed_catalog():
        key = item["key"]
        if not item["enabled"] or not _window(key, utc_now(), initial):
            continue
        check()
        day = target_date(key, utc_now())
        host = source_spec(key).host
        # Waiting is outside the DB boundary; the transaction below rechecks all
        # limits after other processes could have claimed the same host.
        recent = Attempt.objects.filter(host=host).order_by("-claimed_at").first()
        if recent:
            if recent.claimed_at > utc_now():
                raise ValueError("REFERENCE_CLOCK_ROLLBACK")
            completed = Result.objects.filter(attempt=recent).first()
            end = completed.completed_at if completed else recent.claimed_at + timedelta(seconds=30)
            delay = (end + timedelta(seconds=5) - utc_now()).total_seconds()
            if 0 < delay <= 5:
                sleep(delay)
                check()

        def claim():
            writing()
            now = utc_now()
            if not _window(key, now, initial) or target_date(key, now) != day:
                return None
            local_date = now.astimezone(SHANGHAI).date()
            if initial and Attempt.objects.filter(feed_key=key, host=host, initial=True).exists():
                return None
            if Snapshot.objects.filter(feed_key=key, business_date__gte=day).exists():
                return None
            previous = list(Attempt.objects.filter(feed_key=key, local_date=local_date).order_by("sequence"))
            if len(previous) >= 2 or previous and now < previous[-1].claimed_at + timedelta(hours=1):
                return None
            if Result.objects.filter(attempt__host=host, retry_at__gt=now).exists():
                return None
            last = Attempt.objects.filter(host=host).order_by("-claimed_at").first()
            if last:
                finished = Result.objects.filter(attempt=last).first()
                end = finished.completed_at if finished else last.claimed_at + timedelta(seconds=30)
                if now < end + timedelta(seconds=5):
                    return None
            return Attempt.objects.create(feed_key=key, local_date=local_date, sequence=len(previous)+1,
                host=host, request_url=request_url(key, day), requested_date=day, claimed_at=now, initial=initial)
        attempt = run_short_write(claim)
        if attempt is None:
            continue
        requests += 1
        check()
        started = monotonic()
        try:
            response = wire(key, attempt.request_url)
        except Exception:
            check()  # Lease/clock failures propagate; never publish a stale worker result.
            response = None
        check()
        captured = utc_now()
        retry_at, payload, reason = None, None, "REFERENCE_NETWORK_FAILED"
        if response is not None:
            if monotonic() - started > 30 or captured - attempt.claimed_at > timedelta(seconds=30):
                reason = "REFERENCE_NETWORK_FAILED"
            elif response.get("feedback"):
                reason, retry_at = "REFERENCE_RETRY_AFTER", _retry(response["feedback"], captured)
            elif (response.get("status") != 200 or type(response.get("body")) is not bytes
                    or not 0 < len(response["body"]) <= MAX_BYTES
                    or response.get("mime", "").split(";",1)[0].strip().lower() not in source_spec(key).mime_types):
                reason = "REFERENCE_HTTP_REJECTED"
            else:
                try:
                    payload = build_payload(key, attempt.request_url, response["body"], captured_at=captured, requested_date=day)
                except (ValueError, TypeError, KeyError, UnicodeError):
                    reason = "REFERENCE_PARSE_FAILED"
        check()

        def finish():
            writing()
            snapshot = None
            status, why = "FAILED", reason
            if payload is not None:
                business_date = date.fromisoformat(payload["parsed"]["business_date"])
                snapshot = Snapshot.objects.filter(feed_key=key, business_date=business_date).first()
                if snapshot and snapshot.payload["parsed"] != payload["parsed"]:
                    snapshot, why = None, "REFERENCE_SAME_DAY_CONFLICT"
                else:
                    if snapshot is None:
                        snapshot = Snapshot.objects.create(feed_key=key, business_date=business_date, payload=payload,
                            payload_hash=digest(payload), captured_at=captured)
                    status = "SUCCEEDED"
                    why = "REFERENCE_SOURCE_LAG" if business_date < day else "REFERENCE_PUBLISHED"
            return Result.objects.create(attempt=attempt, status=status, reason=why, snapshot=snapshot,
                completed_at=utc_now(), retry_at=retry_at)
        result = run_short_write(finish)
        outcomes.append(dict(key=key, status=result.status, reason=result.reason))
    return dict(status="COMPLETED", requests=requests, items=outcomes)
