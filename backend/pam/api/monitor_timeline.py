"""Sparse operational evidence. Only bounded, sanitized host and backup projections."""
from datetime import datetime, timedelta, timezone
import re

from django.conf import settings
from django.db.models import Q
from django.utils.timezone import now

from pam.jobs.collection_schedule import JOB_LANES
from pam.jobs.models import JobAttempt, JobRun, MaintenanceRecord
from pam.market.intraday_reference_contracts import TARGETS
from pam.market.models import IntradayReferenceAttempt, SourceRefreshAttempt
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES
from .common import AssetReadError
from .formal_backup_health import read_backup_history
from .formal_runtime_observation import read_runtime_history, runtime_band

PARAMS = {'window', 'entity_type', 'entity_id', 'end'}
WINDOWS = {'24h': (300, 288), '7d': (1800, 336)}
REFRESH = frozenset(QUOTE_SOURCE_PROFILES) | {'SOURCE01', 'SOURCE02', 'SOURCE03', 'SOURCE04', 'SOURCE06'}
ENTITIES = {'all': (), 'job': JOB_LANES, 'source': REFRESH.union(TARGETS),
            'runtime': ('host',), 'backup': ('daily', 'restore', 'independent')}
EVENTS = ('RELEASE', 'MANUAL_MAINTENANCE', 'RECOVERY')
STATES = ('SUCCEEDED', 'SKIPPED', 'FAILED')
ROW_CAP = 12000
EVENT_CAP = 256


def bounds(window, raw):
    seconds, count = WINDOWS[window]
    step = timedelta(seconds=seconds)
    utc = now().astimezone(timezone.utc)
    latest = utc.replace(minute=utc.minute - utc.minute % (seconds // 60), second=0, microsecond=0)
    end = latest
    try:
        if raw is not None:
            if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:00(?:\.0{1,6})?(?:Z|\+00:00)', raw):
                raise ValueError
            end = datetime.fromisoformat(raw.replace('Z', '+00:00'))
            if end > latest or end.minute % (seconds // 60):
                raise ValueError
        return end - step * count, end, step, count
    except (ValueError, OverflowError):
        raise AssetReadError('INVALID_REQUEST') from None


def build(query):
    window = query.get('window', '24h')
    kind = query.get('entity_type', 'all')
    key = query.get('entity_id')
    if window not in WINDOWS or kind not in ENTITIES or (key is not None and key not in ENTITIES[kind]):
        raise AssetReadError('INVALID_REQUEST')
    start, end, step, count = bounds(window, query.get('end'))
    buckets = [dict(at=start + step * i, succeeded=0, failed=0, skipped=0, retries=0,
                    coalesced_slots=0) for i in range(count)]
    samples = [[] for _ in buckets]
    evidence = {}
    truncated = False

    def project(rows, field, *fields, limit=ROW_CAP):
        nonlocal truncated
        projection = rows.order_by('-' + field, '-pk').values_list(field, *fields)[:limit + 1]
        for index, row in enumerate(projection.iterator()):
            if index == limit:
                truncated = True
                break
            yield row

    def within(field):
        return Q(**{field + '__gte': start, field + '__lt': end})

    def outcome(at, entity, status, slots=0):
        if status not in STATES:
            return
        i = (at - start) // step
        buckets[i][status.lower()] += 1
        buckets[i]['coalesced_slots'] += slots
        # Worst observed outcome per entity and bucket. Gaps remain unknown.
        evidence[i, entity] = max(evidence.get((i, entity), status), status, key=STATES.index)

    def latency(begin, finish):
        if begin and finish and start <= finish < end and finish > begin:
            ms = max(1, (finish - begin) // timedelta(milliseconds=1))
            samples[(finish - start) // step].append(ms)

    if kind in ('all', 'job'):
        keys = [key] if key else list(JOB_LANES)
        runs = JobRun.objects.filter(within('finished_at'), definition__job_key__in=keys)
        for at, job, status, slots in project(runs, 'finished_at', 'definition__job_key', 'status', 'coalesced_slots'):
            outcome(at, 'job:' + job, status, slots)
        attempts = JobAttempt.objects.filter(within('started_at') | within('finished_at'),
                                             run__definition__job_key__in=keys)
        for begin, finish, number in project(attempts, 'started_at', 'finished_at', 'number'):
            if number > 1 and start <= begin < end:
                buckets[(begin - start) // step]['retries'] += 1
            latency(begin, finish)

    if kind in ('all', 'source'):
        sources = REFRESH if not key else REFRESH.intersection([key])
        rows = SourceRefreshAttempt.objects.filter(within('completed_at'), source_id__in=sources,
                                                   phase__in=['COMPLETED', 'BLOCKED'])
        for at, source, begin, result, phase in project(rows, 'completed_at', 'source_id', 'claimed_at',
                                                       'outcome', 'phase'):
            success = phase == 'COMPLETED' and result == 'OK'
            outcome(at, 'source:' + source, 'SUCCEEDED' if success else 'FAILED')
            latency(begin, at)
        feeds = set(TARGETS) if not key else set(TARGETS).intersection([key])
        result = 'intradayreferenceresult__'
        rows = IntradayReferenceAttempt.objects.filter(within(result + 'completed_at'), feed_key__in=feeds)
        for at, feed, begin, status in project(rows, result + 'completed_at', 'feed_key', 'claimed_at',
                                               result + 'status'):
            outcome(at, 'source:' + feed, status)
            latency(begin, at)

    for bucket, values in zip(buckets, samples):
        values.sort()
        n = len(values)
        bucket.update(n=n, small_sample=n < 20, p50_ms=values[(n - 1) // 2] if n else None,
                      p95_ms=values[(95 * n - 1) // 100] if n else None)
    segments = [dict(index=i, entity=entity, status=status)
                for (i, entity), status in sorted(evidence.items())]
    events = MaintenanceRecord.objects.filter(within('occurred_at'), event__in=EVENTS)
    unique = events.values_list('occurred_at', 'event').distinct().order_by('-occurred_at', 'event')
    annotations = [dict(at=at, event=event) for at, event in unique[:EVENT_CAP + 1]]
    root = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None) if getattr(settings, "ENVIRONMENT", None) == 'formal' else None
    points = read_runtime_history(root, start, end) if kind in ('all', 'runtime') else []
    band = runtime_band(points, start, end) if kind in ('all', 'runtime') else []
    backups = read_backup_history(root, start, end, key) if kind in ('all', 'backup') else []
    return dict(runtime=points, runtime_band=band, backup_events=backups,
                window=window, entity_type=kind, entity_id=key, start=start, end=end,
                bucket_seconds=step.seconds, buckets=buckets, segments=segments,
                annotations=annotations[:EVENT_CAP][::-1], truncated=truncated or len(annotations) > EVENT_CAP)
