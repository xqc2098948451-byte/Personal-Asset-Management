"""Read-only projections. Never serialize a model or a diagnostic event wholesale."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re

from django.conf import settings
from django.core import signing
from django.db.models import Min
from django.utils.timezone import now

from pam.jobs import collection_diagnostics as diagnostics
from pam.jobs.collection_schedule import JOB_LANES
from pam.jobs.models import JobRun
from .common import AssetReadError

TERMINAL = {'FAILED', 'SUCCEEDED', 'SKIPPED'}
MAX_EVIDENCE = 200


def duration(start, end):
    if start is None or end is None or end < start:
        return None
    return (end - start) // timedelta(milliseconds=1)


def runs_query():
    return JobRun.objects.filter(definition__job_key__in=JOB_LANES).select_related(
        'definition').only('definition__job_key', 'scheduled_slot', 'status', 'error_category', 'checkpoint',
        'finished_at', 'attempt',
        'config_version', 'fencing_generation', 'coalesced_slots', 'version_bindings',
        'latest_source_as_of', 'last_success_data_date').annotate(first_started_at=Min('attempts__started_at'))


def summary(run):
    return dict(error_category=diagnostics.safe_category(run.error_category),
                error_summary=diagnostics.safe_job_summary(run), run_id=str(run.pk),
                job_key=run.definition.job_key, status=run.status,
                scheduled_slot=run.scheduled_slot, first_started_at=run.first_started_at,
                finished_at=run.finished_at, duration_ms=duration(run.first_started_at, run.finished_at),
                attempt=run.attempt, config_version=run.config_version,
                fencing_generation=run.fencing_generation, coalesced_slots=run.coalesced_slots)


def page(query, account):
    key = query.get('job_key')
    window = query.get('window', '24h')
    limit = query.get('limit', '20')
    if (key not in JOB_LANES or window not in ('24h', '7d')
            or not re.fullmatch(r'[1-9]|[1-4][0-9]|50', limit)):
        raise AssetReadError('INVALID_REQUEST')
    limit = int(limit)
    # A job's logical slot is unique. Bind the cursor to its filter and reader.
    signer = signing.Signer(salt=f'monitor:{account}:{key}:{window}')
    at = now()
    rows = runs_query().filter(definition__job_key=key, scheduled_slot__lte=at,
                               scheduled_slot__gte=at - timedelta(days=1 if window == '24h' else 7))
    if 'cursor' in query:
        try:
            cursor = query['cursor']
            if len(cursor) > 160:
                raise ValueError
            before = datetime.fromisoformat(signer.unsign(cursor))
        except (ValueError, signing.BadSignature):
            raise AssetReadError('INVALID_REQUEST') from None
        rows = rows.filter(scheduled_slot__lt=before)
    selected = list(rows.order_by('-scheduled_slot')[:limit + 1])
    following = signer.sign(selected[limit - 1].scheduled_slot.isoformat()) if len(selected) > limit else None
    return dict(runs=[summary(row) for row in selected[:limit]], next_cursor=following)


def project_events(run, numbers):
    root = os.environ.get('PAM_DATA_ROOT') or getattr(settings, 'PAM_PG_COLLECTION_DATA_ROOT', None)
    if not root:
        operations = getattr(settings, 'PAM_FORMAL_OPERATIONS_ROOT', None) or os.environ.get('PAM_FORMAL_OPERATIONS_ROOT')
        if operations:
            root = str(Path(operations) / 'collection-data')
    if not root or not numbers:
        return [], False, False, 'DISABLED' if not root else 'MISSING'
    slot = run.scheduled_slot
    lane = JOB_LANES[run.definition.job_key]
    try:
        events, status = diagnostics.read_events_with_status(
            root, slot.astimezone(diagnostics.SHANGHAI).date(), lane=lane, slot=slot, run_id=run.pk)
    except (OSError, ValueError, OverflowError, RecursionError):
        return [], False, False, 'UNREADABLE'
    groups = defaultdict(list)
    seen = set()
    truncated = status == 'TRUNCATED'
    for event in events:
        number = event.get('attempt')
        if number not in numbers:
            continue
        if event.get('code') == 'EVIDENCE_LIMIT':
            truncated = True
            continue
        seen.add(number)
        key = tuple(event.get(k) for k in ('attempt', 'origin', 'phase', 'operation', 'request', 'item', 'retry'))
        groups[key].append((datetime.fromisoformat(event['at']).astimezone(timezone.utc), event['state'], event))
    spans = []
    complete = seen == numbers and status == 'OK'
    for (number, origin, phase, *_), rows in groups.items():
        rows.sort(key=lambda pair: pair[0])
        paired = (not truncated and len(rows) == 2 and rows[0][1] == 'START'
                  and rows[1][1] not in ('START', 'WAIT'))
        if not paired:
            complete = False
        for at, state, event in rows[1:] if paired else rows:
            start = rows[0][0] if paired or state == 'START' else None
            end = None if state == 'START' else at
            extra = {}
            code = event.get('code')
            if isinstance(code, str) and code in diagnostics.CODES:
                extra['code'] = code
            reason = event.get('reason', code)
            if isinstance(reason, str) and diagnostics.SOURCE_REASONS.fullmatch(reason):
                extra['reason'] = reason
            http = event.get('http_status')
            if type(http) is int and 100 <= http <= 599:
                extra['http_status'] = http
            item = event.get('item')
            if isinstance(item, str) and not item.isdecimal() and diagnostics.ITEM.fullmatch(item):
                extra['item'] = item
            spans.append(dict(**extra, attempt=number, origin=origin, phase=phase, state=state,
                              started_at=start, finished_at=end, duration_ms=duration(start, end)))
    spans.sort(key=lambda row: row['started_at'] or row['finished_at'])
    truncated |= len(spans) > MAX_EVIDENCE
    if truncated:
        status = 'TRUNCATED'
    elif not seen and status == 'OK':
        status = 'MISSING'
    return spans[:MAX_EVIDENCE], complete and not truncated, truncated, status


def detail(run_id):
    run = runs_query().get(pk=run_id)
    attempts = [dict(number=a.number, error_category=diagnostics.safe_category(a.error_category),
                     status=a.status, started_at=a.started_at, finished_at=a.finished_at,
                     duration_ms=duration(a.started_at, a.finished_at), fencing_generation=a.fencing_generation)
                for a in run.attempts.filter(number__range=(1, 3))]
    numbers = {a['number'] for a in attempts}
    spans, complete, truncated, diagnostic_status = project_events(run, numbers)
    commits = list(run.batches.order_by('committed_at', 'pk').values_list('committed_at', flat=True)[:MAX_EVIDENCE + 1])
    truncated |= len(commits) > MAX_EVIDENCE
    complete = (complete and not truncated and run.status in TERMINAL
                and numbers == set(range(1, run.attempt + 1)) and all(a['finished_at'] for a in attempts))
    previous = JobRun.objects.filter(definition_id=run.definition_id, status='SUCCEEDED',
        scheduled_slot__lt=run.scheduled_slot).only('config_version', 'version_bindings').order_by('-scheduled_slot').first()
    version = dict(config_version=run.config_version,
                   previous_config_version=previous.config_version if previous else None,
                   bindings_changed=run.version_bindings != previous.version_bindings if previous else None)
    facets = dict(execution=dict(status=run.status, attempt_count=len(attempts)),
                  schedule=dict(scheduled_slot=run.scheduled_slot, coalesced_slots=run.coalesced_slots),
                  inputs=dict(lane=JOB_LANES[run.definition.job_key], latest_source_as_of=run.latest_source_as_of),
                  outputs=dict(last_success_data_date=run.last_success_data_date, batch_count=run.batches.count()),
                  quality=dict(failed_attempts=sum(a['status'] == 'FAILED' for a in attempts)),
                  version=version, evidence=dict(complete=complete, truncated=truncated))
    return dict(diagnostic_status='TRUNCATED' if truncated else diagnostic_status, run=summary(run),
                attempts=attempts, spans=spans, facets=facets,
                milestones=[dict(committed_at=t) for t in commits[:MAX_EVIDENCE]],
                complete=complete, truncated=truncated)
