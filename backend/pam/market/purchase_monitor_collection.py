"""Bounded rolling purchase-notice review after the existing SOURCE04 collection."""

from datetime import date, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ValidationError
import httpx

from pam.core.transactions import run_short_write
from pam.jobs import collection_context
from pam.jobs.models import SystemSetting
from pam.jobs.scheduler import BatchResult, _check_context, commit_batch
from .contracts import canonical
from .evidence import archive
from .purchase_monitor_parser import relevant_title
from .purchase_monitor_scope import MonitorEIDRequest, PAGE_SIZE, catalogue_page, universe
from .purchase_monitor_store import RAW_PARSER, monitor_spec, publish_notice
from .registry import register_source


CHECK_PREFIX = 'purchase-monitor-v1:'
ACTIVATION_KEY = 'purchase-monitor-enabled'
REQUEST_LIMIT = 12
WINDOW_RESERVE_SECONDS = 75
SHANGHAI = ZoneInfo('Asia/Shanghai')


def due_parents(parents, checks, preferred_codes, day):
    due = [parent for parent in parents if checks.get(parent, {}).get('reviewed_on') != day.isoformat()]
    return sorted(due, key=lambda parent: (checks.get(parent, {}).get('attempt_on') == day.isoformat(),
        not preferred_codes.intersection(parents[parent]['shares']),
        checks.get(parent, {}).get('attempt_at', ''), parent))


def review_window(day, previous):
    cursor = previous.get('cursor')
    if cursor:
        return date.fromisoformat(cursor['start']), date.fromisoformat(cursor['end']), cursor['offset']
    checked = previous.get('checked_on')
    start = date.fromisoformat(checked) - timedelta(days=7) if checked else day - timedelta(days=365)
    if previous.get('pending_from'):
        start = min(start, date.fromisoformat(previous['pending_from']))
    start = max(day - timedelta(days=365), start)
    return start, day, 0


def checks_state():
    from .models import RawMarketEvidence

    checks = {key.removeprefix(CHECK_PREFIX): value for key, value in SystemSetting.objects.filter(
        key__startswith=CHECK_PREFIX).values_list('key', 'value')}
    ids = {pk for value in checks.values() for pk in value.get('pages', {}).values()}
    retained = {str(pk) for pk in RawMarketEvidence.objects.filter(pk__in=ids, body__availability='PRESENT')
                .values_list('pk', flat=True)}
    for parent, check in checks.items():
        if not set(check.get('pages', {}).values()) <= retained:
            # A backup or retention boundary can leave a receipt without public originals.
            checks[parent] = dict(check, checked_on=None, checked_at=None, cursor=None,
                                  reviewed_on=None, pages={}, status='CHECK_FAILED',
                                  reason='OFFICIAL_CATALOGUE_EVIDENCE_UNAVAILABLE')
    return checks


def _save_check(context, parent, previous, current):
    key = CHECK_PREFIX + parent
    def mutation():
        row = SystemSetting.objects.select_for_update().filter(pk=key).first()
        if row and row.value.get('attempt_at') != previous.get('attempt_at') or not row and previous:
            raise ValueError('PURCHASE_MONITOR_CURSOR_CHANGED')
        if row:
            SystemSetting.objects.filter(pk=key, version=row.version).update(version=row.version+1, value=current)
        else:
            SystemSetting.objects.create(key=key, value=current)
        return BatchResult(accepted=1)
    commit_batch(context, 'purchase-monitor-check:' + parent, current, mutation)


def _collect_page(collector, context, parent, previous, day, read, has_capacity):
    from .fund_disclosure_models import FundDisclosure
    from .fund_disclosure_store import MONITOR_SOURCE_PREFIX

    start, end, offset = review_window(day, previous)
    cursor = previous.get('cursor')
    pages = dict(previous.get('pages', {})) if cursor else {}
    request = MonitorEIDRequest.fc(parent, start, end, offset)
    if cursor and cursor.get('previous_page'):
        if not has_capacity():
            return previous
        boundary = MonitorEIDRequest.fc(parent, start, end, offset - PAGE_SIZE)
        boundary_body, _ = read(boundary, 'CATALOG')
        count, boundary_rows = catalogue_page(boundary, boundary_body, observed_on=day)
        if (count != cursor['total'] or sha256(canonical(boundary_rows).encode()).hexdigest()
                != cursor['previous_page']):
            return dict(previous, cursor=None, pages={}, status='CHECK_FAILED', reason='CATALOGUE_CHANGED')
        if not has_capacity():
            return previous
    body, catalogue = read(request, 'CATALOG')
    total, rows = catalogue_page(request, body, observed_on=day)
    if cursor and cursor['total'] != total:
        return dict(previous, cursor=None, pages={}, status='CHECK_FAILED', reason='CATALOGUE_CHANGED')
    pages[str(offset)] = str(catalogue.pk)
    base_cursor = dict(start=start.isoformat(), end=end.isoformat(), offset=offset, total=total,
                       previous_page=cursor.get('previous_page') if cursor else None)
    pending_from = cursor.get('pending_from') if cursor else None
    failed = set(cursor.get('failed', ())) if cursor else set()
    identities = [str(row['uploadInfoId']) for row in rows]
    saved = dict(FundDisclosure.objects.filter(kind='ANNOUNCEMENT', parent_code=parent,
        source__identifier=MONITOR_SOURCE_PREFIX + 'document-' + parent, document_id__in=identities)
        .order_by('observed_at', 'id').values_list('document_id', 'payload__catalog_row_sha256'))
    for row in rows:
        identity = str(row['uploadInfoId'])
        title = row['reportName']
        row_hash = sha256(canonical(row).encode()).hexdigest()
        if not relevant_title(title) or saved.get(identity) == row_hash or identity in failed:
            continue
        if not has_capacity():
            return dict(previous, pages=pages, cursor=dict(base_cursor, pending_from=pending_from, failed=sorted(failed)),
                        status='IN_PROGRESS', reason='REQUEST_BUDGET')
        try:
            raw, document = read(MonitorEIDRequest.document(parent, identity), 'DOCUMENT')
            publish_notice(parent, raw, row, evidence=document, catalog_evidence=catalogue, owners=collector.owners,
                commit=lambda op: collector._batch(context, 'purchase-monitor-doc:' + parent + ':' + identity,
                                                   'SOURCE04', op))
        except (ValueError, KeyError, ValidationError, httpx.HTTPError):
            published = row['reportSendDate']
            pending_from = min(pending_from, published) if pending_from else published
            failed.add(identity)
    if offset + PAGE_SIZE < total:
        return dict(previous, pages=pages, cursor=dict(base_cursor, offset=offset + PAGE_SIZE,
                    previous_page=sha256(canonical(rows).encode()).hexdigest(), pending_from=pending_from),
                    status='IN_PROGRESS', reason='MORE_CATALOGUE_PAGES')
    status = 'CHECKED_WITH_PENDING_DOCUMENTS' if pending_from else 'CHECKED'
    return dict(checked_on=end.isoformat(), checked_at=collector.clock().isoformat(), reviewed_on=day.isoformat(),
                pages=pages, cursor=None, pending_from=pending_from, status=status,
                reason='OFFICIAL_CATALOGUE_REVIEWED')


def run_monitor(collector, context):
    """Reuse the admitted job's permission and time budget, with independent receipts."""
    worker = collection_context.current()
    if worker is None or worker[0] != 'fund-announcements':
        return
    if (getattr(settings, 'ENVIRONMENT', None) != 'formal'
            and not SystemSetting.objects.filter(pk=ACTIVATION_KEY, value=True).exists()):
        return
    from pam.authentication import managed_accounts
    from pam.authentication.owner import get_owner
    from .nav_collection_scope import collection_nav_codes

    now = collector.clock()
    day = now.astimezone(SHANGHAI).date()
    owner = get_owner()
    owners = (owner.pk,) if owner else tuple(managed_accounts.investor_ids())
    preferred = collection_nav_codes(owner_ids=owners, at=now) if owners else set()
    parents, previous_checks = universe(), checks_state()
    requests = 0

    def has_capacity():
        return (requests < REQUEST_LIMIT and not getattr(collector.client, 'blocked', False)
                and (worker[2] - collector.clock()).total_seconds() > WINDOW_RESERVE_SECONDS)

    def guard():
        collector.scope_checker(context, 'wire')

    def read(request, kind):
        nonlocal requests
        requests += 1
        started = collector.clock()
        response = collector.client.get(request, guard=guard)
        if (response.url not in (request.url, request.url.replace('https://', 'http://', 1))
                or not started <= response.fetched_at <= collector.clock()):
            raise ValueError('PURCHASE_MONITOR_RESPONSE_IDENTITY')
        collector.scope_checker(context, 'publication')
        spec = monitor_spec(kind, request.code)
        def register():
            _check_context(context)
            return register_source(spec)
        source = run_short_write(register)
        evidence = archive(source, collector.store, response.body, fetched_at=response.fetched_at,
            mime_type=response.headers['content-type'], request_path=request.path, parser_version=RAW_PARSER,
            write_guard=lambda: _check_context(context))
        return response.body, evidence

    for parent in due_parents(parents, previous_checks, preferred, day):
        if not has_capacity():
            break
        previous = previous_checks.get(parent, {})
        try:
            current = _collect_page(collector, context, parent, previous, day, read, has_capacity)
        except (ValueError, KeyError, ValidationError, PermissionError, httpx.HTTPError):
            current = dict(previous, status='CHECK_FAILED', reason='OFFICIAL_CATALOGUE_OR_NOTICE_UNCONFIRMED')
        collector.scope_checker(context, 'publication')
        _save_check(context, parent, previous,
                    dict(current, attempt_on=day.isoformat(), attempt_at=collector.clock().isoformat()))
