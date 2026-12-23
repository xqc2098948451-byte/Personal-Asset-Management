"""Sparse operational evidence. Only bounded, sanitized host and backup projections."""
from datetime import datetime, timedelta, timezone
import re

from django.conf import settings
from django.db.models import Q
from django.utils.timezone import now

from pam.jobs.collection_schedule import JOB_LANES
from pam.jobs.models import JobAttempt, JobRun, MaintenanceRecord
from pam.market.intraday_reference_contracts import TARGETS
from pam.market.models import IntradayReferenceAttempt, SourceRefreshAttempt, SourceRefreshState, RawMarketEvidence
from pam.market.calendar_models import CalendarCheck
from pam.market.fund_product_summary_models import FundProductSummaryResult
from pam.market.yield_models import YieldCollectionResult
from .system_health import SERVICES
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES
from .common import AssetReadError
from .formal_backup_health import read_backup_history
from .formal_runtime_observation import read_runtime_history, runtime_band

PARAMS = {'v', 'window', 'entity_type', 'entity_id', 'end'}
WINDOWS = {'24h': (300, 288), '7d': (1800, 336)}
REFRESH = frozenset(QUOTE_SOURCE_PROFILES) | {'SOURCE01', 'SOURCE02', 'SOURCE03', 'SOURCE04', 'SOURCE06'}
ENTITIES = {'all': (), 'job': JOB_LANES, 'source': REFRESH.union(TARGETS),
            'runtime': ('host',), 'backup': ('daily', 'restore', 'independent')}
EXTRA = {'calendar', 'fx-rate', 'UDR015_CLOSING_YIELD', 'EID_PRODUCT_SUMMARIES'}
V2_ENTITIES = {**ENTITIES, 'source': ENTITIES['source'] | EXTRA, 'service': SERVICES,
               'job': set(JOB_LANES) | {'market-reference-refresh', 'bond-contract-refresh'}}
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
    v3 = query.get('v') == '3'
    v2 = v3 or query.get('v') == '2'
    entities = V2_ENTITIES if v2 else ENTITIES
    if window not in WINDOWS or kind not in entities or (key is not None and key not in entities[kind]):
        raise AssetReadError('INVALID_REQUEST')
    start, end, step, count = bounds(window, query.get('end'))
    buckets = [dict(at=start + step * i, succeeded=0, failed=0, skipped=0, retries=0,
                    coalesced_slots=0) for i in range(count)]
    samples = [[] for _ in buckets]
    requests = [row.copy() for row in buckets] if v2 else buckets
    request_samples = [[] for _ in buckets] if v2 else samples
    evidence = {}
    latest = {}
    measured = {}
    failed_runs = {}
    capped = []
    truncated = False

    def project(rows, field, *fields):
        nonlocal truncated
        limit = ROW_CAP
        projection = rows.order_by('-' + field, '-pk').values_list(field, *fields)[:limit + 1]
        for index, row in enumerate(projection.iterator()):
            if index == limit:
                truncated = True
                capped.append(rows.model.__name__)
                break
            yield row

    def within(field):
        return Q(**{field + '__gte': start, field + '__lt': end})

    def outcome(at, entity, status, slots=0, run_id=None, *, metric=True):
        if status not in STATES:
            return
        i = (at - start) // step
        target = buckets if entity.startswith('job:') else requests
        if metric:
            target[i][status.lower()] += 1
            target[i]['coalesced_slots'] += slots
            if v3:
                counts = measured.setdefault((i, entity), [0, 0, 0])
                counts[STATES.index(status)] += 1
                if status == 'FAILED' and entity.startswith('job:'):
                    # project() yields newest finished_at first, then descending PK.
                    failed_runs.setdefault((i, entity), run_id)
        if v2:
            # Equal timestamps cannot establish recovery. Keep the worse outcome on ties.
            previous = latest.get((i, entity))
            if not previous or (at, STATES.index(status)) > (previous[0], STATES.index(previous[1])):
                latest[i, entity] = (at, status, run_id)
        # Worst observed outcome per entity and bucket. Gaps remain unknown.
        evidence[i, entity] = max(evidence.get((i, entity), status), status, key=STATES.index)

    def latency(begin, finish, target=samples):
        if begin and finish and start <= finish < end and finish > begin:
            ms = max(1, (finish - begin) // timedelta(milliseconds=1))
            target[(finish - start) // step].append(ms)

    if kind in ('all', 'job'):
        keys = [key] if key else list(entities['job'])
        runs = JobRun.objects.filter(within('finished_at'), definition__job_key__in=keys)
        for at, job, status, slots, pk in project(runs, 'finished_at', 'definition__job_key', 'status', 'coalesced_slots', 'pk'):
            outcome(at, 'job:' + job, status, slots, str(pk))
        attempts = JobAttempt.objects.filter(within('started_at') | within('finished_at'),
                                             run__definition__job_key__in=keys)
        for begin, finish, number in project(attempts, 'started_at', 'finished_at', 'number'):
            if number > 1 and start <= begin < end:
                buckets[(begin - start) // step]['retries'] += 1
            latency(begin, finish)

    if kind in ('all', 'source', 'service'):
        sources = set()
        if kind != 'service':
            sources.update(REFRESH)
            if v2:
                sources.update(EXTRA)
        if v2 and kind != 'source':
            sources.update(SERVICES)
        if key:
            sources.intersection_update([key])
        selection = Q(source_id__in=sources)
        if v2 and 'SOURCE06' in sources:
            selection |= Q(source_id__startswith='SOURCE06_REFERENCE_')
        if v2 and 'fx-rate' in sources:
            selection |= Q(source_id='cfets-usd-cny-midpoint')
        rows = SourceRefreshAttempt.objects.filter(within('completed_at'), selection,
                                                   phase__in=['COMPLETED', 'BLOCKED'])
        for at, source, begin, result, phase in project(rows, 'completed_at', 'source_id', 'claimed_at',
                                                       'outcome', 'phase'):
            success = phase == 'COMPLETED' and result == 'OK'
            if source.startswith('SOURCE06_REFERENCE_'):
                source = 'SOURCE06'
            elif source == 'cfets-usd-cny-midpoint':
                source = 'fx-rate'
            if source not in sources:
                continue
            prefix = 'service:' if source in SERVICES else 'source:'
            outcome(at, prefix + source, 'SUCCEEDED' if success else 'FAILED')
            latency(begin, at, request_samples)
        feeds = set(TARGETS) if not key else set(TARGETS).intersection([key])
        if kind == 'service':
            feeds.clear()
        result = 'intradayreferenceresult__'
        rows = IntradayReferenceAttempt.objects.filter(within(result + 'completed_at'), feed_key__in=feeds)
        for at, feed, begin, status in project(rows, result + 'completed_at', 'feed_key', 'claimed_at',
                                               result + 'status'):
            outcome(at, 'source:' + feed, status)
            latency(begin, at, request_samples)

        if v2:
            for source, model in (('UDR015_CLOSING_YIELD', YieldCollectionResult),
                                  ('EID_PRODUCT_SUMMARIES', FundProductSummaryResult)):
                if source in sources:
                    results = model.objects.filter(within('completed_at'))
                    for at, begin, status in project(results, 'completed_at', 'attempt__claimed_at', 'status'):
                        outcome(at, 'source:' + source, status)
                        latency(begin, at, request_samples)
            if 'calendar' in sources:
                checks = CalendarCheck.objects.filter(within('checked_at'), status__in=('SUCCESS', 'NOT_MODIFIED', 'FAILED'))
                for at, status in project(checks, 'checked_at', 'status'):
                    outcome(at, 'source:calendar', 'FAILED' if status == 'FAILED' else 'SUCCEEDED')
            if 'fx-rate' in sources:
                receipts = RawMarketEvidence.objects.filter(within('fetched_at'), source__identifier='cfets-usd-cny-midpoint')
                for at, in project(receipts, 'fetched_at'):
                    outcome(at, 'source:fx-rate', 'SUCCEEDED')
            states = SourceRefreshState.objects.filter(scope='source', identifier__in=sources & (SERVICES | EXTRA))
            for source, payload in states.values_list('identifier', 'payload'):
                if not isinstance(payload, dict) or not isinstance(payload.get('error'), str) or not payload['error']:
                    continue
                try:
                    at = datetime.fromisoformat(payload.get('last_attempt'))
                    if at.tzinfo is None or not start <= at < end:
                        continue
                except (TypeError, ValueError, OverflowError):
                    continue
                entity = ('service:' if source in SERVICES else 'source:') + source
                # Mutable heartbeat is a point observation, never another request.
                if ((at - start) // step, entity) not in evidence:
                    outcome(at, entity, 'SUCCEEDED' if payload['error'] == 'OK' else 'FAILED', metric=False)

    def summarize(rows, durations, prefix):
        for bucket, values in zip(rows, durations):
            values.sort()
            n = len(values)
            bucket.update(n=n, small_sample=n < 20)
            bucket[prefix + 'p50_ms'] = values[(n - 1) // 2] if n else None
            bucket[prefix + 'p95_ms'] = values[(95 * n - 1) // 100] if n else None

    summarize(buckets, samples, 'job_' if v2 else '')
    if v2:
        summarize(requests, request_samples, 'source_')
    segments = [dict(index=i, entity=entity, status=status)
                for (i, entity), status in sorted(evidence.items())]
    events = MaintenanceRecord.objects.filter(within('occurred_at'), event__in=EVENTS)
    unique = events.values_list('occurred_at', 'event').distinct().order_by('-occurred_at', 'event')
    annotations = [dict(at=at, event=event) for at, event in unique[:EVENT_CAP + 1]]
    root = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None) if getattr(settings, "ENVIRONMENT", None) == 'formal' else None
    points = read_runtime_history(root, start, end) if kind in ('all', 'runtime') else []
    band = runtime_band(points, start, end) if kind in ('all', 'runtime') else []
    backups = read_backup_history(root, start, end, key) if kind in ('all', 'backup') else []
    data = dict(runtime=points, runtime_band=band, backup_events=backups,
                window=window, entity_type=kind, entity_id=key, start=start, end=end,
                bucket_seconds=step.seconds, buckets=buckets, segments=segments,
                annotations=annotations[:EVENT_CAP][::-1], truncated=truncated or len(annotations) > EVENT_CAP)
    if v2:
        for segment in segments:
            _, status, run = latest[segment['index'], segment['entity']]
            failed = segment['status'] == 'FAILED'
            segment.update(latest_status=status, had_failure=failed,
                           recovered_in_bucket=failed and status == 'SUCCEEDED', sample_run_id=run)
            if v3:
                point = segment['index'], segment['entity']
                succeeded, skipped, failures = measured.get(point, (0, 0, 0))
                segment.update(failed_run_id=failed_runs.get(point), succeeded_count=succeeded,
                               failed_count=failures, skipped_count=skipped)
        if len(annotations) > EVENT_CAP:
            capped.append('MaintenanceRecord')
        data.update(job_buckets=data.pop('buckets'), source_buckets=requests,
                    unsupported_entities=['dataset:*', 'consumer:*', 'source:unmapped'],
                    coverage_notes=['服务心跳仅保留最近一次，缺少请求回执时仅标记状态。',
                                    '来源按采集回执计数，收益率按整次采集统计，汇率归档仅覆盖新增记录。'],
                    truncation=dict(row_cap=ROW_CAP, event_cap=EVENT_CAP, tables=capped))
    return data
