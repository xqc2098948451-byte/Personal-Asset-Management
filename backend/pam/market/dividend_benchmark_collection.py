"""One bounded anonymous attempt per approved domestic benchmark/period/slot."""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from urllib.parse import urlsplit
import httpx
from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.report_collection_schedule import SHANGHAI
from pam.jobs.calendar_collection_policy import effective_deadline
from .dividend_benchmarks import (MAX_BYTES, approved_codes, history_url, mappings,
                                  ENDPOINT, HUAZHENG_ARCHIVE, HUAZHENG_CODE, parse_history)
from .fund_return_contracts import period_bounds
from .fund_return_store import archive_evidence
from .http import PublicHTTP, public_addresses
from .registry import SourceRegistry, SourceSpec


@dataclass(frozen=True)
class BenchmarkRequest:
    code: str
    period: str

    def __post_init__(self):
        history_url(self.code, self.period)

    @property
    def url(self):
        return history_url(self.code, self.period)

    @property
    def identifier(self):
        return 'dividend-benchmark:' + self.code + ':' + self.period

    @property
    def path(self):
        return self.url.removeprefix('https://' + self.host)

    @property
    def host(self):
        return urlsplit(self.url).hostname


class BenchmarkHTTP:
    """Exact typed routes, 5.1s per host, and a single anonymous attempt."""
    def __init__(self, periods, *, transport=None, resolve_host=public_addresses, **budgets):
        requests = [BenchmarkRequest(code, period) for code in approved_codes() for period in periods]
        specs = [SourceSpec(r.identifier, '1', r.host, (r.path,), ('application/json',), MAX_BYTES,
            'DIVIDEND_OFFICIAL_CNY_TR_BOUNDED_V1', 5.1, 'CN_TRADING', 'Asia/Shanghai') for r in requests]
        self.reader = PublicHTTP(SourceRegistry(specs), transport=transport,
            resolve_host=resolve_host, max_attempts=1,
            post_identifiers=[r.identifier for r in requests if r.code == HUAZHENG_CODE], **budgets)
        self.blocked_hosts = set()

    def is_blocked(self, request):
        return request.host in self.blocked_hosts

    def get(self, request, *, guard):
        if type(request) is not BenchmarkRequest or not callable(guard) or self.is_blocked(request):
            raise ValueError('DIVIDEND_BENCHMARK_REQUEST')
        request.__post_init__()
        if period_bounds(request.period)['end'] >= utc_now().astimezone(SHANGHAI).date().isoformat():
            raise ValueError('DIVIDEND_BENCHMARK_FUTURE_REQUEST')
        guard()
        self.reader.request_guard = guard
        try:
            response = self.reader.get(request.identifier, request.path)
            guard()
            if (response.url != request.url or not 0 < len(response.body) <= MAX_BYTES
                    or any(token in response.body.lower() for token in (
                        b'<html', b'<title>waf', b'access denied', b'web application firewall'))):
                raise ValueError('DIVIDEND_BENCHMARK_SECURITY_RESPONSE')
            return response
        except (ValueError, httpx.HTTPError):
            self.blocked_hosts.add(request.host)
            # The common worker host admission persists backoff across rounds.
            from pam.jobs.collection_context import current
            if current() is not None:
                from .host_admission import defer
                guard()
                defer(request.host, utc_now() + timedelta(hours=1))
            raise


def _slot(slot):
    from pam.jobs.collection_schedule import staggered_lane_slot

    require_utc(slot)
    local = slot.astimezone(SHANGHAI)
    if (not staggered_lane_slot('dividend-returns', slot)
            and (local.hour not in range(18, 23) or any((local.minute, local.second, local.microsecond)))):
        raise ValueError('DIVIDEND_BENCHMARK_SLOT')


def _replay_archived(request, store, check, write_guard):
    from .dividend_data_store import latest_revision, publish_revision
    from .fund_return_models import FundReturnEvidence

    key = request.code + ':' + request.period
    now = utc_now()
    if latest_revision('BENCHMARK', key, now) is not None:
        return False
    candidates = FundReturnEvidence.objects.filter(captured_at__lte=now, body__availability='PRESENT')
    if request.code == HUAZHENG_CODE:
        candidates = candidates.filter(request_url__in=(request.url, HUAZHENG_ARCHIVE))
    else:
        candidates = candidates.filter(request_url__startswith=f'{ENDPOINT}?indexCode={request.code}&startDate=',
            request_url__endswith=request.url.rsplit('&', 1)[-1])
    candidates = candidates.select_related('body').order_by('-captured_at', '-id')
    selected = None
    for evidence in candidates:
        check()
        try:
            evidence.clean()
            payload = parse_history(store.read(evidence.body_id), code=request.code, period=request.period,
                observed_on=evidence.captured_at.astimezone(SHANGHAI).date(), request_url=evidence.request_url)
        except (OSError, ValueError, TypeError, KeyError, ArithmeticError, ValidationError):
            continue
        if selected is not None and selected[0] != payload:
            return False
        if selected is None:
            selected = payload, evidence
    if selected is None:
        return False
    payload, evidence = selected

    def save_once(save):
        def append():
            write_guard()
            if latest_revision('BENCHMARK', key, utc_now()) is None:
                return save()
        return run_short_write(append)

    return publish_revision('BENCHMARK', key, payload, evidence, observed_at=utc_now(),
                            write_guard=lambda: None, _commit=save_once) is not None


def run_collection(*, slot, periods, store, guard, write_guard, transport=None):
    from .dividend_data_store import latest_revision, publish_revision
    from .dividend_data_models import DividendDataRevision
    from .fund_return_models import FundReturnAttempt, FundReturnResult

    _slot(slot)
    if (type(periods) not in (tuple, list) or not 1 <= len(periods) <= 2
            or any(type(p) is not str for p in periods) or len(set(periods)) != len(periods)
            or not callable(guard) or not callable(write_guard)):
        raise ValueError('DIVIDEND_BENCHMARK_JOB_SCOPE')
    today = slot.astimezone(SHANGHAI).date()
    for period in periods:
        if period_bounds(period)['end'] >= today.isoformat():
            raise ValueError('DIVIDEND_BENCHMARK_PERIOD_INCOMPLETE')
    reader = transport or BenchmarkHTTP(periods)
    totals = dict(attempted=0, published=0, failed=0,
                  pending=sum(not r['collector_ready'] for r in mappings().values()) * len(periods))
    until = effective_deadline('dividend-returns', slot)

    def check_window():
        if not slot <= utc_now() < until:
            raise ValueError('DIVIDEND_BENCHMARK_WINDOW_EXPIRED')

    def check():
        guard()
        check_window()

    def writing():
        write_guard()
        check_window()

    def audit_writing():
        # An expired business window cannot publish values; the spent attempt
        # can still record its bounded failure while the caller's fence is live.
        write_guard()

    # Stable per-slot rotation keeps the beginning of a truncated window fair.
    codes = approved_codes()
    offset = (slot.astimezone(SHANGHAI).hour - 18) % len(codes) if codes else 0
    codes = codes[offset:] + codes[:offset]
    requests = [BenchmarkRequest(code, period) for code in codes for period in periods]
    remaining = []
    for request in requests:
        if _replay_archived(request, store, check, writing):
            totals['published'] += 1
        else:
            remaining.append(request)
    existing_keys = set(DividendDataRevision.objects.filter(kind='BENCHMARK',
        key__in=[r.code + ':' + r.period for r in remaining], observed_at__lte=utc_now()).values_list('key', flat=True))
    remaining.sort(key=lambda r: r.code + ':' + r.period in existing_keys)
    is_blocked = getattr(reader, 'is_blocked', None)
    for request in remaining:
        check()
        blocked = is_blocked(request) if is_blocked is not None else getattr(reader, 'blocked', False)
        if blocked:
            totals['pending'] += 1
            continue
        key = 'dividend-benchmark/' + sha256(request.url.encode()).hexdigest()

        def claim():
            writing()
            if FundReturnAttempt.objects.filter(request_key=key, slot_at=slot).exists():
                return None
            return FundReturnAttempt.objects.create(request_key=key, slot_at=slot, claimed_at=utc_now())

        attempt = run_short_write(claim)
        if attempt is None:
            continue
        totals['attempted'] += 1
        evidence = None
        succeeded = False
        unchanged = False
        try:
            response = reader.get(request, guard=check)
            require_utc(response.fetched_at)
            if (response.url != request.url or not attempt.claimed_at <= response.fetched_at <= utc_now()
                    or response.headers.get('content-type', '').partition(';')[0].strip().lower() != 'application/json'
                    or type(response.body) is not bytes or not 0 < len(response.body) <= MAX_BYTES):
                raise ValueError('DIVIDEND_BENCHMARK_RESPONSE_BINDING')
            evidence = archive_evidence(body=response.body, url=request.url,
                captured_at=response.fetched_at, store=store, write_guard=audit_writing)
            check()
            saved = DividendDataRevision.objects.filter(kind='BENCHMARK',
                key=request.code + ':' + request.period, evidence=evidence,
                observed_at__lte=utc_now()).select_related('evidence__body').first()
            if saved is not None:
                saved.clean()
                unchanged = True
            else:
                payload = parse_history(response.body, code=request.code, period=request.period,
                    observed_on=response.fetched_at.astimezone(SHANGHAI).date(), request_url=request.url)
                check()
                prior = (latest_revision('BENCHMARK', request.code + ':' + request.period, utc_now())
                         if request.code == HUAZHENG_CODE else None)
                if prior is not None and prior.payload == payload:
                    unchanged = True
                else:
                    publish_revision('BENCHMARK', request.code + ':' + request.period, payload,
                        evidence, observed_at=utc_now(), write_guard=writing)
                    totals['published'] += 1
            succeeded = True
        except (ValueError, TypeError, KeyError, ArithmeticError, UnicodeError,
                ValidationError, httpx.HTTPError):
            totals['failed'] += 1

        def finish():
            audit_writing()
            FundReturnResult.objects.create(attempt=attempt,
                status='UNCHANGED' if unchanged else 'SUCCEEDED' if succeeded else 'FAILED',
                reason='FUND_RETURN_BENCHMARK_UNCHANGED' if unchanged else 'FUND_RETURN_BENCHMARK_PUBLISHED' if succeeded else 'FUND_RETURN_BENCHMARK_FAILED',
                evidence=evidence, completed_at=utc_now())

        run_short_write(finish)
    return totals
