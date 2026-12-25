"""Bounded rolling purchase-notice review after the existing SOURCE04 collection."""

from datetime import date, timedelta
from hashlib import sha256
from itertools import takewhile
from zoneinfo import ZoneInfo

from django.conf import settings

from pam.core.transactions import run_short_write
from pam.jobs import collection_context
from pam.jobs.collection_diagnostics import record_failure
from pam.jobs.health import JobFailure
from pam.jobs.collection_schedule import (ANNOUNCEMENT_EXPANSION_DATE, ANNOUNCEMENT_LANE,
                                          ROLLING_ANNOUNCEMENT_LANES, announcement_times)
from pam.jobs.models import SystemSetting
from pam.jobs.scheduler import BatchResult, _check_context, commit_batch
from . import pipeline
from .collection_reports import BudgetUnavailable
from .contracts import canonical
from .eid_transport import CatalogueBusy
from .evidence import archive
from .purchase_monitor_parser import PARSER_VERSION, relevant_title
from .purchase_monitor_scope import (MonitorEIDRequest, PAGE_SIZE, catalogue_page, decode_catalogue,
                                     universe, umbrella_row, UMBRELLA_MANAGERS, CatalogueOverflow)
from .purchase_monitor_store import UnrelatedUmbrella
from .purchase_monitor_store import RAW_PARSER, latest_overrides, monitor_spec, publish_notice
from .registry import register_source


CHECK_PREFIX = 'purchase-monitor-v1:'
ACTIVATION_KEY = 'purchase-monitor-enabled'
REQUEST_LIMIT = 45
DOCUMENT_RETRIES_PER_PARENT = 2
WINDOW_RESERVE_SECONDS = 75
SHANGHAI = ZoneInfo('Asia/Shanghai')
ROUND_BATCH = 'purchase-monitor-round'
CHECK_BATCH_PREFIX = 'purchase-monitor-check:'
ROUND_PAUSES = (BudgetUnavailable, CatalogueBusy)
ALREADY_COMPLETE = 'PURCHASE_MONITOR_ALREADY_COMPLETE'
NOTICE_ERRORS = (*pipeline.ITEM_ERRORS, JobFailure)
PARSER_FAILURES = frozenset({
    'UNSUPPORTED_OR_AMBIGUOUS_NOTICE', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED', 'UNRESOLVED_CUSTOMER_SCOPE',
    'UNRESOLVED_SHARE_SCOPE',
})
REPARSE_REASONS = PARSER_FAILURES | {'NOTICE_CORRECTION_SCOPE_UNVERIFIED'}


def _pending_due(item, day):
    return (item.get('reason') not in PARSER_FAILURES
            or item.get('parser_version') != PARSER_VERSION or item.get('day') != day.isoformat())


def _parser_upgrade(item):
    return item.get('reason') in REPARSE_REASONS and item.get('parser_version') != PARSER_VERSION


BASELINE_DAYS = 730


def _upgrade(check):
    return ('parser_version' in check and (check['parser_version'] != PARSER_VERSION
            or check.get('baseline_days') != BASELINE_DAYS))


def due_parents(parents, checks, preferred_codes, day):
    def needs_work(parent):
        check = checks.get(parent, {})
        return (check.get('reviewed_on') != day.isoformat() or check.get('cursor') or _upgrade(check)
                or any(_pending_due(item, day) for item in check.get('pending_documents', {}).values())
                or ('pending_documents' not in check and bool(check.get('pending_from'))))

    due = [parent for parent in parents if needs_work(parent)]
    def priority(parent):
        check = checks.get(parent, {})
        reviewed_today = check.get('reviewed_on') == day.isoformat()
        upgrade_due = reviewed_today and any(_parser_upgrade(item) for item in check.get('pending_documents', {}).values())
        return (not upgrade_due, reviewed_today, check.get('attempt_on') == day.isoformat(),
                not preferred_codes.intersection(parents[parent]['shares']), check.get('attempt_at', ''), parent)

    return sorted(due, key=priority)


def review_window(day, previous):
    cursor = previous.get('cursor')
    if cursor:
        return date.fromisoformat(cursor['start']), date.fromisoformat(cursor['end']), cursor['offset']
    checked = previous.get('checked_on')
    if not checked or _upgrade(previous):
        return day - timedelta(days=BASELINE_DAYS), day, 0
    start = date.fromisoformat(checked) - timedelta(days=7)
    if 'pending_documents' not in previous and previous.get('pending_from'):
        start = min(start, date.fromisoformat(previous['pending_from']))
    start = max(day - timedelta(days=365), start)
    return start, day, 0


def checks_state(*, overrides=None, parent_code=None):
    from .models import RawMarketEvidence

    rows = SystemSetting.objects.filter(key__startswith=CHECK_PREFIX)
    if parent_code is not None:
        rows = rows.filter(key=CHECK_PREFIX + parent_code)
    checks = {key.removeprefix(CHECK_PREFIX): value for key, value in rows.values_list('key', 'value')}
    if overrides is None:
        overrides = latest_overrides(checks)
    ids = {pk for value in checks.values() for pk in value.get('pages', {}).values()}
    retained = {str(pk) for pk in RawMarketEvidence.objects.filter(pk__in=ids, body__availability='PRESENT')
                .values_list('pk', flat=True)}
    for parent, check in checks.items():
        pending = check.get('pending_documents', {})
        resolved = pending.keys() & overrides.get(parent, {}).keys()
        if resolved:
            remaining = {identity: item for identity, item in pending.items() if identity not in resolved}
            if check.get('status') in ('CHECKED', 'CHECKED_WITH_PENDING_DOCUMENTS'):
                check = _catalogue_outcome(check, remaining)
            else:
                check = dict(check, pending_documents=remaining,
                             pending_from=min((item['published'] for item in remaining.values()), default=None))
            checks[parent] = check
        if not set(check.get('pages', {}).values()) <= retained:
            # A backup or retention boundary can leave a receipt without public originals.
            checks[parent] = dict(check, checked_on=None, checked_at=None, cursor=None,
                                  reviewed_on=None, pages={}, status='CHECK_FAILED',
                                  reason='OFFICIAL_CATALOGUE_EVIDENCE_UNAVAILABLE')
    return checks


def _attempt_key(context, key):
    # A failed run can resume with a different cursor or outcome on its next attempt.
    attempt = getattr(getattr(context, 'ref', None), 'attempt', 1)
    return key if attempt == 1 else f'{key}:{attempt:010d}'


def _summary_fields(state, fields):
    # These protocol fields are short ASCII identifiers, ISO dates and counters.
    summary = {}
    for key in fields:
        if key not in state:
            continue
        value = state[key]
        if (value is None or isinstance(value, int) and 0 <= value < 2**63
                or isinstance(value, str) and len(value) <= 80 and value.isascii() and value.isprintable()):
            summary[key] = value
    return summary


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
    checkpoint = _summary_fields(current, ('status', 'reason', 'reviewed_on', 'checked_on',
                                           'attempt_on', 'parser_version', 'baseline_days'))
    checkpoint.update(pending_count=len(current.get('pending_documents', {})),
                      pages_count=len(current.get('pages', {})))
    if current.get('cursor'):
        checkpoint['cursor'] = _summary_fields(current['cursor'], (
            'manager', 'through', 'floor', 'start', 'end', 'offset', 'total'))
    commit_batch(context, _attempt_key(context, CHECK_BATCH_PREFIX + parent), checkpoint, mutation)


def _retained(collector, identity):
    from .models import RawMarketEvidence

    evidence = RawMarketEvidence.objects.select_related('source').filter(
        pk=identity, body__availability='PRESENT').first() if identity else None
    if evidence is not None:
        try:
            return collector.store.read(evidence.body_id), evidence
        except (OSError, ValueError):
            pass
    return None, None


def _saved_notices(parent, identities):
    from .fund_disclosure_models import FundDisclosure
    from .fund_disclosure_store import MONITOR_SOURCE_PREFIX

    rows = FundDisclosure.objects.filter(kind='ANNOUNCEMENT', parent_code=parent,
        source__identifier=MONITOR_SOURCE_PREFIX + 'document-' + parent, document_id__in=identities)
    return {record.document_id: record for record in rows.select_related('evidence', 'catalog_evidence')
            .order_by('observed_at', 'id')}


def _pending_entry(catalogue, row, day, reason, evidence=None, *, parser_version=None):
    result = dict(catalogue=str(catalogue.pk), document=str(evidence.pk) if evidence else None,
                published=row['reportSendDate'], reason=reason, day=day.isoformat(),
                catalog_row_sha256=sha256(canonical(row).encode()).hexdigest())
    if 'reportName' in row:
        result['title'] = row['reportName']
    if parser_version is not None:
        result['parser_version'] = parser_version
    return result


def _publish_document(collector, context, parent, row, catalogue, day, read, *, retained=None, reparse=False):
    identity = str(row['uploadInfoId'])

    def download():
        return read(MonitorEIDRequest.document(parent, identity), 'DOCUMENT')

    raw, evidence = _retained(collector, retained)
    reobserve = download if evidence is not None and reparse else None
    if evidence is None:
        try:
            raw, evidence = download()
        except ROUND_PAUSES:
            raise
        except NOTICE_ERRORS as exc:
            pipeline.check_item_failure(exc)
            record_failure('receive', exc, item=parent)
            return _pending_entry(catalogue, row, day, 'NOTICE_DOWNLOAD_FAILED')
    try:
        saved = publish_notice(
            parent, raw, row, evidence=evidence, catalog_evidence=catalogue, owners=collector.owners,
            reobserve=reobserve,
            commit=lambda op: collector._batch(context, 'purchase-monitor-doc:' + parent + ':' + identity,
                                               'SOURCE04', op))
    except UnrelatedUmbrella:
        return None
    except ROUND_PAUSES:
        raise
    except NOTICE_ERRORS as exc:
        pipeline.check_item_failure(exc)
        record_failure('parse', exc, item=parent)
        return _pending_entry(catalogue, row, day, 'NOTICE_PARSE_FAILED', evidence)
    if saved is None:
        saved = _saved_notices(parent, [identity]).get(identity)
        if saved is None:
            return _pending_entry(catalogue, row, day, 'NOTICE_PARSE_FAILED', evidence)
        catalogue, evidence = saved.catalog_evidence, saved.evidence
    if saved.payload['disposition'] == 'PENDING':
        return _pending_entry(catalogue, row, day, saved.payload['reason'], evidence,
                              parser_version=saved.payload['parser_version'])
    return None


def _pending_documents(collector, parent, previous, day, overrides=()):
    if 'pending_documents' in previous:
        return {identity: item for identity, item in previous['pending_documents'].items() if identity not in overrides}
    pending = {}
    earliest = previous.get('pending_from') or (previous.get('cursor') or {}).get('pending_from')
    if not earliest and previous.get('status') != 'CHECKED':
        return pending
    # Recover pre-split retry identities from the archived official pages.
    for reference in previous.get('pages', {}).values():
        raw, catalogue = _retained(collector, reference)
        if catalogue is None:
            continue
        _, rows = decode_catalogue(raw)
        saved = _saved_notices(parent, [str(row['uploadInfoId']) for row in rows])
        for row in rows:
            identity = str(row['uploadInfoId'])
            record = saved.get(identity)
            if row.get('fundCode') != parent and not umbrella_row(parent, row):
                continue
            if identity in overrides or not relevant_title(row['reportName']):
                continue
            if record and record.payload['disposition'] == 'PENDING':
                pending[identity] = _pending_entry(record.catalog_evidence, row, day, record.payload['reason'],
                                                   record.evidence, parser_version=record.payload['parser_version'])
            elif record is None and earliest and row['reportSendDate'] >= earliest:
                pending[identity] = _pending_entry(catalogue, row, day, 'NOTICE_RETRY_PENDING')
    return pending


def _retry_documents(collector, context, parent, previous, day, read, has_capacity, overrides=()):
    pending = _pending_documents(collector, parent, previous, day, overrides)
    attempted = 0
    for identity, item in sorted(pending.items(), key=lambda entry: (
            not _parser_upgrade(entry[1]), entry[1].get('last_retry_at', ''), entry[0])):
        if not has_capacity() or attempted == DOCUMENT_RETRIES_PER_PARENT:
            break
        if not _pending_due(item, day):
            continue
        reparse = _parser_upgrade(item)
        raw, catalogue = _retained(collector, item['catalogue'])
        rows = decode_catalogue(raw)[1] if catalogue is not None else ()
        row = next((row for row in rows if str(row['uploadInfoId']) == identity), None)
        if row is None:
            if not reparse:
                pending[identity] = {**item, 'reason': 'OFFICIAL_CATALOGUE_EVIDENCE_UNAVAILABLE'}
            continue
        attempted += 1
        result = _publish_document(collector, context, parent, row, catalogue, day, read,
                                   retained=item.get('document'), reparse=reparse)
        if result is None:
            pending.pop(identity)
        else:
            if reparse and result.get('parser_version') != PARSER_VERSION:
                # Publication did not produce a current-version result. Keep the
                # archived evidence and retry eligibility for the next slot.
                result = item
            pending[identity] = {**result, 'last_retry_at': collector.clock().isoformat()}
    return pending


def _catalogue_outcome(check, pending):
    return dict(check, pending_documents=pending,
                pending_from=min((item['published'] for item in pending.values()), default=None),
                status='CHECKED_WITH_PENDING_DOCUMENTS' if pending else 'CHECKED',
                reason='OFFICIAL_CATALOGUE_REVIEWED')


def _collect_page(collector, context, parent, previous, day, read, has_capacity, overrides=()):
    cursor = previous.get('cursor')
    if cursor and (cursor.get('parser_version') != PARSER_VERSION or cursor.get('baseline_days') != BASELINE_DAYS):
        cursor = None
    window = dict(previous, cursor=cursor)
    if not cursor and previous.get('parser_version') != PARSER_VERSION:
        window = {}
    start, end, offset = review_window(day, window)
    manager = bool(cursor and cursor.get('manager'))
    through = date.fromisoformat(cursor['through']) if cursor else day
    floor = date.fromisoformat(cursor['floor']) if cursor else start
    start = max(start, end - timedelta(days=365))
    pages = dict(previous.get('pages', {})) if cursor else {}
    factory = MonitorEIDRequest.umbrella if manager else MonitorEIDRequest.fc
    page_key = f'{int(manager)}:{start}:{end}:{offset}'
    pending = _pending_documents(collector, parent, previous, day, overrides)
    request = factory(parent, start, end, offset)
    body, catalogue = _retained(collector, pages.get(page_key))
    if catalogue is None and cursor and cursor.get('previous_page'):
        if not has_capacity():
            return previous
        boundary = factory(parent, start, end, offset - PAGE_SIZE)
        boundary_body, _ = read(boundary, 'CATALOG')
        count, boundary_rows = catalogue_page(boundary, boundary_body, observed_on=day)
        if (count != cursor['total'] or sha256(canonical(boundary_rows).encode()).hexdigest()
                != cursor['previous_page']):
            return dict(previous, cursor=None, pages={}, pending_documents=pending,
                        status='CHECK_FAILED', reason='CATALOGUE_CHANGED')
        if not has_capacity():
            return previous
    if catalogue is None:
        if not has_capacity():
            return previous
        body, catalogue = read(request, 'CATALOG')
    try:
        total, rows = catalogue_page(request, body, observed_on=day)
    except CatalogueOverflow:
        if offset or start == end:
            raise
        # Narrow oversized manager windows without accepting truncated pages.
        start = start + timedelta(days=((end - start).days + 1) // 2)
        following = dict(parser_version=PARSER_VERSION, baseline_days=BASELINE_DAYS,
                         through=through.isoformat(), floor=floor.isoformat(), manager=manager,
                         start=start.isoformat(), end=end.isoformat(), offset=0, total=None)
        return dict(previous, reviewed_on=None, pages=pages, cursor=following,
                    pending_documents=pending, status='IN_PROGRESS', reason='MORE_CATALOGUE_WINDOWS')
    if cursor and cursor.get('total') is not None and cursor['total'] != total:
        return dict(previous, cursor=None, pages={}, pending_documents=pending,
                    status='CHECK_FAILED', reason='CATALOGUE_CHANGED')
    pages[page_key] = str(catalogue.pk)
    base_cursor = dict(parser_version=PARSER_VERSION, baseline_days=BASELINE_DAYS, manager=manager,
                       through=through.isoformat(), floor=floor.isoformat(), start=start.isoformat(), end=end.isoformat(), offset=offset, total=total,
                       previous_page=cursor.get('previous_page') if cursor else None)
    identities = [str(row['uploadInfoId']) for row in rows]
    saved = _saved_notices(parent, identities)
    excluded = set(cursor.get('excluded', ())) if cursor else set()
    for row in rows:
        identity = str(row['uploadInfoId'])
        title = row['reportName']
        row_hash = sha256(canonical(row).encode()).hexdigest()
        if manager and not umbrella_row(parent, row):
            continue
        if identity in excluded or identity in overrides or not relevant_title(title):
            continue
        record = saved.get(identity)
        same_original = record and record.payload['catalog_row_sha256'] == row_hash
        upgrade = (same_original and record.payload['parser_version'] != PARSER_VERSION
                   and universe()[parent]['pool'] in ('US_EQUITY', 'DIVIDEND', 'GOLD'))
        if same_original and not upgrade:
            if record.payload['disposition'] == 'PENDING':
                pending[identity] = _pending_entry(record.catalog_evidence, row, day,
                    record.payload['reason'], record.evidence, parser_version=record.payload['parser_version'])
            else:
                pending.pop(identity, None)
            continue
        existing = pending.get(identity, {})
        if not upgrade and existing.get('catalogue') == str(catalogue.pk):
            continue
        if not has_capacity():
            return dict(previous, pages=pages, cursor=dict(base_cursor, excluded=sorted(excluded)), pending_documents=pending,
                        status='IN_PROGRESS', reason='REQUEST_BUDGET')
        retained = existing.get('document') if existing.get('catalog_row_sha256') == row_hash else None
        if upgrade:
            retained, original_catalogue = str(record.evidence_id), record.catalog_evidence
        else:
            _, original_catalogue = _retained(collector, existing.get('catalogue')) if retained else (None, None)
        item = _publish_document(collector, context, parent, row, original_catalogue or catalogue, day, read,
                                 retained=retained if original_catalogue else None, reparse=bool(upgrade))
        if item is not None:
            pending[identity] = item
        else:
            if row.get('fundCode', '') is None:
                excluded.add(identity)
            pending.pop(identity, None)
    if offset + PAGE_SIZE < total:
        return dict(previous, pages=pages, cursor=dict(base_cursor, offset=offset + PAGE_SIZE,
                    previous_page=sha256(canonical(rows).encode()).hexdigest()), pending_documents=pending,
                    status='IN_PROGRESS', reason='MORE_CATALOGUE_PAGES')
    # Keep the original cutoff across slots. Never mark a partial scan reviewed.
    # US manager pages are already handled by SOURCE04.
    if start > floor or (not manager and parent in UMBRELLA_MANAGERS and universe()[parent]['pool'] != 'US_EQUITY'):
        if start > floor:
            next_end = start - timedelta(days=1)
        else:
            manager, next_end = True, through
        width = (end - start).days if start > floor else 365
        next_start = max(floor, next_end - timedelta(days=width))
        following = dict(base_cursor, manager=manager, start=next_start.isoformat(),
                         end=next_end.isoformat(), offset=0, total=None, previous_page=None)
        return dict(previous, parser_version=PARSER_VERSION, baseline_days=BASELINE_DAYS,
                    reviewed_on=None, checked_on=window.get('checked_on') if not _upgrade(window) else None,
                    pages=pages, cursor=following,
                    pending_documents=pending, status='IN_PROGRESS', reason='MORE_CATALOGUE_WINDOWS')
    return _catalogue_outcome(dict(parser_version=PARSER_VERSION, baseline_days=BASELINE_DAYS,
                                  checked_on=through.isoformat(),
                                  checked_at=collector.clock().isoformat(),
                                  reviewed_on=through.isoformat(), pages=pages, cursor=None), pending)


def run_monitor(collector, context, *, group=None, begin=None):
    """Reuse the admitted job's permission and time budget, with independent receipts."""
    worker = collection_context.current()
    if worker is None or worker[0] != ROLLING_ANNOUNCEMENT_LANES.get(group, ANNOUNCEMENT_LANE):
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
    if group is not None:
        parents = {parent: entry for parent, entry in parents.items() if entry['pool'] == group}
    dedicated = group in ROLLING_ANNOUNCEMENT_LANES
    overrides = None
    if dedicated:
        for parent in parents:
            check = previous_checks.get(parent, {})
            if (check.get('reviewed_on') == day.isoformat() and 'pending_documents' not in check
                    and (check.get('pages') or check.get('pending_from'))):
                if overrides is None:
                    overrides = latest_overrides(parents)
                pending = _pending_documents(collector, parent, check, day, overrides.get(parent, {}))
                if pending or check.get('pending_from'):
                    previous_checks[parent] = _catalogue_outcome(check, pending)
    targets = due_parents(parents, previous_checks, preferred, day)
    recheck = set()
    if dedicated and worker[1].astimezone(SHANGHAI).time() == announcement_times(worker[0], day)[-1]:
        targets.sort(key=lambda parent: previous_checks.get(parent, {}).get('reviewed_on') != day.isoformat())
        if day >= ANNOUNCEMENT_EXPANSION_DATE:
            # Reopen the catalogue for active shares within the existing final batch.
            recheck = {parent for parent, entry in parents.items()
                       if preferred.intersection(entry['shares'])
                       and previous_checks.get(parent, {}).get('reviewed_on') == day.isoformat()}
            targets.extend(sorted(recheck.difference(targets)))
            targets.sort(key=lambda parent: not preferred.intersection(parents[parent]['shares']))
    requests = collection_context.SlotRequests(REQUEST_LIMIT)
    pause_reason = None

    def finish_round(reason):
        if dedicated or reason is not None:
            commit_batch(context, _attempt_key(context, ROUND_BATCH),
                         {'reason': reason, 'requests': requests.used}, BatchResult)

    def pause(error):
        nonlocal pause_reason
        collection_context.check()
        pause_reason = ('SOURCE_BUDGET_UNAVAILABLE' if isinstance(error, BudgetUnavailable)
                        else 'EID_CATALOGUE_BACKOFF')

    if dedicated and not targets:
        complete = all(previous_checks.get(parent, {}).get('status') == 'CHECKED' for parent in parents)
        reason = ALREADY_COMPLETE if complete else 'PURCHASE_MONITOR_DOCUMENTS_PENDING'
        finish_round(reason)
        return
    if begin is not None:
        try:
            started = begin()
        except ROUND_PAUSES as exc:
            pause(exc)
            finish_round(pause_reason)
            return
        if started is None:
            finish_round('SOURCE_BUDGET_UNAVAILABLE')
            return
    if overrides is None:
        overrides = latest_overrides(targets)

    def has_capacity():
        return (pause_reason is None and requests.used < REQUEST_LIMIT and not getattr(collector.client, 'blocked', False)
                and (worker[2] - collector.clock()).total_seconds() > WINDOW_RESERVE_SECONDS)

    def guard():
        collector.scope_checker(context, 'wire')

    def read(request, kind):
        def fetch():
            if not has_capacity():
                raise ValueError('PURCHASE_MONITOR_REQUEST_BUDGET')
            with requests.request():
                return collector.clock(), collector.client.get(request, guard=guard)

        started, response = pipeline.retry_transient(
            fetch, reserve_seconds=WINDOW_RESERVE_SECONDS, can_retry=has_capacity,
        )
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

    def collect_parent(parent):
        previous = previous_checks.get(parent, {})
        current = previous
        # Finish a small split scan in the same slot when possible. Larger
        # catalogues yield to other parents after one page or four windows.
        for step in range(4):
            try:
                if (not step and parent not in recheck and previous.get('reviewed_on') == day.isoformat()
                        and not previous.get('cursor') and not _upgrade(previous)):
                    pending = _retry_documents(collector, context, parent, previous, day, read, has_capacity,
                                               overrides.get(parent, {}))
                    return _catalogue_outcome(previous, pending)
                current = _collect_page(collector, context, parent, current, day, read, has_capacity,
                                        overrides.get(parent, {}))
            except ROUND_PAUSES as exc:
                pause(exc)
                record_failure('receive', exc, item=parent)
                # Only publish fully returned windows. Leave the original receipt untouched otherwise.
                return None if current is previous else current
            except (*pipeline.ITEM_ERRORS, OSError) as exc:
                if not step:
                    raise
                pipeline.check_item_failure(exc)
                record_failure('receive', exc, item=parent)
                return dict(current, status='CHECK_FAILED', reason='OFFICIAL_CATALOGUE_OR_NOTICE_UNCONFIRMED')
            if current.get('reason') != 'MORE_CATALOGUE_WINDOWS' or not has_capacity():
                break
        return current

    def save_parent(parent, current):
        if current is None:
            return
        collector.scope_checker(context, 'publication')
        _save_check(context, parent, previous_checks.get(parent, {}),
                    dict(current, attempt_on=day.isoformat(), attempt_at=collector.clock().isoformat()))

    def fail_parent(parent, _error):
        record_failure('update', _error, item=parent)
        save_parent(parent, dict(previous_checks.get(parent, {}), status='CHECK_FAILED',
                                 reason='OFFICIAL_CATALOGUE_OR_NOTICE_UNCONFIRMED'))

    pipeline.run_items_isolated(
        takewhile(lambda _: has_capacity(), targets), collect_parent,
        on_error=fail_parent, on_success=save_parent, errors=(*pipeline.ITEM_ERRORS, OSError),
    )
    finish_round(pause_reason)
