"""Durable, fair and bounded EID summary checks for admitted dividend shares.

The shared EID transport owns its anonymous host gate and backoff. A checked
catalogue is refreshed each round; a PDF URL is immutable and reuses archived
bytes. A fetched body is not a parsed fee success.
"""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from itertools import groupby
from zoneinfo import ZoneInfo

import httpx
from django.core.exceptions import ValidationError
from django.db import DatabaseError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.collection_context import COMMIT_RESERVE, SlotRequests
from pam.jobs.collection_diagnostics import record_failure, source_result
from pam.jobs import weekly_fund_policy as weekly
from .collection_reports import assert_eid_host_available, BudgetUnavailable
from .dividend_live_nav import DividendEIDRequest, FEE_HISTORY_START, catalog
from .dividend_data_store import verified_fee
from .dividend_fee_parser import (
    AMBIGUOUS_RATE, COMPREHENSIVE_PARSER_VERSIONS, PAGE_BREAK_VERSION,
    WRAPPED_SHARES_VERSION, parse_fee, summary_identities, title_share_code,
)
from .eid_fee_document import advisory_fee_scope, catalog_page
from .eid_product_summaries import document_url
from .eid_transport import EIDHTTP
from .disclosure_reuse import archive_shared_fee, archived_fee_pdf, cache_root, fee_document_lock, fee_text
from .fund_announcements import extract_pdf
from .collector_engine import CapturePolicy, CollectorEngine
from pam.jobs.calendar_collection_policy import effective_deadline
from . import dividend_fee_scope, fee_monthly_policy as monthly


MAX_PARENTS_PER_SLOT = 14
MAX_REQUESTS_PER_SLOT = 32
SHANGHAI = ZoneInfo('Asia/Shanghai')


def _fee_slot_valid(slot):
    from pam.jobs.collection_schedule import staggered_lane_slot

    local = slot.astimezone(SHANGHAI)
    return (staggered_lane_slot('dividend-fees', slot)
            or local.hour in range(18, 23) and not any((local.minute, local.second, local.microsecond)))
PREFIX = 'dividend-fee/'
ERRORS = (ValueError, TypeError, KeyError, UnicodeError, ArithmeticError,
          ValidationError, httpx.HTTPError)


def latest_revision(kind, key, at):
    from .dividend_data_store import latest_revision as read
    return read(kind, key, at)


def publish_revision(kind, key, payload, evidence, **kwargs):
    from .dividend_data_store import publish_revision as publish
    return publish(kind, key, payload, evidence, **kwargs)


def _recover_archived_fees(store, check, write_guard, *, progress=None, signals=None, due_codes=None):
    """The offline replay entry has no collection round. Live callers always supply signals."""
    from pam.jobs.collection_diagnostics import source_result
    from .dividend_data_models import DividendDataRevision
    from .dividend_data_store import current_fee_payloads

    at = utc_now()
    verified_times = {}
    current = current_fee_payloads(at, verified_times=verified_times)
    recoverable = {(None, 'EID_COMPREHENSIVE_NOT_DISCLOSED')}
    recoverable.update((v, AMBIGUOUS_RATE) for v in (None, *COMPREHENSIVE_PARSER_VERSIONS)
                       if v != PAGE_BREAK_VERSION)
    items = progress.read()['items'] if progress else {}

    def confirm(code):
        if not progress:
            return
        parent = shares[code]['parent_code']
        if signals and signals[parent]['changed']:
            return
        check()
        progress.succeed(code)
        if due_codes is not None:
            due_codes[parent].discard(code)

    shares = catalog()['shares']
    pending = [code for code, fee in current.items() if code in shares
               and ((fee.get('comprehensive_parser_version'), fee['reason']) in recoverable
                    or items.get(code, {}).get('debt') and verified_fee(fee))]
    originals = DividendDataRevision.objects.filter(kind='FEE', key__in=pending, observed_at__lte=at).select_related(
        'evidence__body').order_by('-payload__publication_date', '-observed_at', '-id')
    selected, texts = set(), {}
    published = 0
    for row in originals:
        if row.key in selected:
            continue
        selected.add(row.key)
        if row.payload != current[row.key]:
            continue
        check()
        evidence = row.evidence
        if evidence.body.availability != 'PRESENT':
            continue
        # Do not promote a previous month's document or a deferred check to a new success.
        item = items.get(row.key, {})
        # An ambiguous revision has no verified time yet. If parsing repairs it,
        # the original check must still cover this claim, not just today's replay.
        checked = verified_times.get(row.key, row.observed_at)
        checked_day = checked.astimezone(SHANGHAI).date().isoformat()
        stale = (item.get('debt') and not item.get('deferred_day') and item.get('attempt_day')
                 and checked_day[:7] == progress.month and checked_day >= item['attempt_day'])
        if (row.payload.get('comprehensive_parser_version'), row.payload['reason']) not in recoverable:
            if stale:
                confirm(row.key)
            continue
        try:
            if evidence.body_id not in texts:
                texts[evidence.body_id] = fee_text(cache_root(store), store.read(evidence.body_id),
                                                   extract=extract_pdf, guard=check)
            payload = parse_fee(row.key, texts[evidence.body_id], row=row.payload['catalog_row'], body_sha256=evidence.body_id)
        except (OSError, *ERRORS) as exc:
            record_failure('parse', exc, item=row.key)
            source_result(row.key, 'parse', 'FAILED', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_PARSE_FAILED')
            continue
        if stale and payload == row.payload and verified_fee(payload):
            confirm(row.key)
        if verified_fee(payload) and payload != row.payload:
            check()
            try:
                latest = latest_revision('FEE', row.key, utc_now())
                if latest is not None and latest.pk != row.pk:
                    continue
                publish_revision('FEE', row.key, payload, evidence, observed_at=utc_now(), write_guard=write_guard)
            except (DatabaseError, *ERRORS):
                source_result(row.key, 'publish', 'FAILED', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_PUBLISH_FAILED')
                continue
            source_result(row.key, 'publish', 'OK', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_REPARSED')
            published += 1
            if stale:
                confirm(row.key)
    if signals is None and progress is None and due_codes is None:
        from .dividend_live_nav import recover_archived_profiles
        published += _recover_advisory_fees(store, check, write_guard, at=at)
        published += recover_archived_profiles(store, check, write_guard, at=at)
    return published


def _unique_archived_update(parent, result, directory, store):
    """Bind a failed PDF to the unique newest row of a complete update page."""
    day = result.attempt.slot_at.astimezone(SHANGHAI).date()
    total, rows = catalog_page(parent, store.read(directory.evidence.body_id), checked_on=day)
    if not rows or total != len(rows):
        return None
    latest_day = max(date.fromisoformat(row['reportSendDate']) for row in rows)
    candidates = [row for row in rows if date.fromisoformat(row['reportSendDate']) == latest_day]
    if len(candidates) != 1:
        return None
    row = candidates[0]
    request = DividendEIDRequest('document', parent, offset=row['uploadInfoId'])
    if (result.attempt.request_key != _request_key(request)
            or result.evidence.request_url != document_url(str(row['uploadInfoId']))):
        return None
    return row


def _recover_advisory_fees(store, check, write_guard, *, at):
    """Only replay a uniquely latest mixed PDF from its own complete update directory."""
    from .fund_return_models import FundReturnAttempt, FundReturnResult

    failures = FundReturnResult.objects.filter(
        attempt__request_key__startswith=PREFIX + 'document/', status='FAILED',
        reason='FUND_RETURN_DIVIDEND_FEE_IDENTITY_UNRESOLVED', completed_at__lte=at,
        evidence__body__availability='PRESENT').select_related('attempt', 'evidence__body')
    published = 0
    shares = catalog()['shares']
    for result in failures.order_by('-completed_at', '-id').iterator(chunk_size=100):
        attempt = result.attempt
        parts = attempt.request_key.split('/')
        if len(parts) != 4 or parts[2] not in catalog()['parents']:
            continue
        parent = parts[2]
        check()
        day = attempt.slot_at.astimezone(SHANGHAI).date()
        query = DividendEIDRequest('summary', parent, start=day - timedelta(days=366), end=day)
        directories = FundReturnAttempt.objects.filter(
            request_key__startswith=PREFIX + 'summary/' + parent + '/', slot_at__gte=attempt.slot_at)
        other = directories.exclude(slot_at=attempt.slot_at, request_key=_request_key(query))
        if other.exists():
            continue
        directory = FundReturnResult.objects.filter(
            attempt__in=directories, status='SUCCEEDED', reason='FUND_RETURN_DIVIDEND_FEE_CATALOG_PARSED',
            evidence__request_url=query.url.replace('https://', 'http://', 1),
            evidence__body__availability='PRESENT', completed_at__lte=attempt.claimed_at).first()
        if not directory:
            continue
        try:
            result.clean()
            directory.clean()
            row = _unique_archived_update(parent, result, directory, store)
            if row is None or title_share_code(row['reportName'], parent, shares):
                continue
            archived = archived_fee_pdf(store, result.evidence.request_url, at=at)
            if not archived or archived[0].body_id != result.evidence.body_id:
                continue
            text = fee_text(cache_root(store), archived[1], extract=extract_pdf, guard=check)
            advisory = advisory_fee_scope(text, row=row, shares=shares)
            if not advisory:
                continue
            fees = {code: parse_fee(code, text, row=row, body_sha256=result.evidence.body_id)
                    for code, currency in advisory[0] if currency == 'CNY'}
        except (OSError, *ERRORS) as exc:
            record_failure('parse', exc, item=parent)
            continue
        for code, fee in fees.items():
            if not verified_fee(fee):
                continue

            def commit(save):
                def write():
                    check()
                    latest = latest_revision('FEE', code, utc_now())
                    if other.exists() or latest and (latest.observed_at >= result.completed_at
                            or latest.payload['publication_date'] >= fee['publication_date']):
                        return 0
                    save()
                    return 1
                return run_short_write(write)

            published += publish_revision('FEE', code, fee, result.evidence, observed_at=at,
                                          write_guard=write_guard, _commit=commit)
    return published


def _live_check():
    dividend_fee_scope.recheck_config()
    dividend_fee_scope.require_live_setting()


def _request_key(request):
    return PREFIX + request.kind + '/' + request.code + '/' + sha256(
        request.url.replace('https://', 'http://', 1).encode()).hexdigest()


def _agreeing_disclosure(candidates, document_shares):
    """Same-day combined and class PDFs may independently disclose the same fee."""
    fees = [fee for fee, _ in candidates]
    if len({(fee['comprehensive_rate'], fee['reason']) for fee in fees}) != 1:
        return None
    for field in ('management_fee', 'custody_fee', 'sales_service_fee'):
        if len({fee[field] for fee in fees if fee.get(field) is not None}) > 1:
            return None
    return min(candidates, key=lambda item: (len(document_shares[item[1].body_id]) != 1,
                                             item[0]['catalog_row']['uploadInfoId']))


def _recover_first_wrapped_fees(slot, store, check, write_guard, scope, signals, totals, progress, due_codes):
    """Use the failed PDF and its original catalogue to recover missing first revisions."""
    from pam.jobs.collection_diagnostics import source_result
    from .dividend_data_models import DividendDataRevision
    from .fund_return_models import FundReturnAttempt, FundReturnResult

    recorded = set(DividendDataRevision.objects.filter(kind='FEE').values_list('key', flat=True).distinct())
    missing = {}
    for code in scope['shares'].keys() - recorded:
        parent = scope['shares'][code]['parent_code']
        if not signals[parent]['changed']:
            missing.setdefault(parent, set()).add(code)
    if not missing:
        return
    failed = FundReturnResult.objects.filter(
        attempt__request_key__startswith=PREFIX + 'document/',
        completed_at__lt=slot, status='FAILED', reason__in=(
            'FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED', 'FUND_RETURN_DIVIDEND_FEE_IDENTITY_UNRESOLVED'),
        evidence__body__availability='PRESENT',
    ).select_related('attempt', 'evidence').order_by('-completed_at', '-id')[:MAX_REQUESTS_PER_SLOT]
    for result in failed:
        attempt, evidence = result.attempt, result.evidence
        parts = attempt.request_key.split('/')
        parent = parts[2]
        if len(parts) != 4 or not missing.get(parent):
            continue
        check()
        # A newer directory check or an incomplete or ambiguous directory leaves
        # document selection to the normal collection path.
        latest = FundReturnAttempt.objects.filter(
            request_key__startswith=PREFIX + 'summary/' + parent + '/', slot_at__lte=slot,
        ).select_related('fundreturnresult__evidence__body').order_by('-slot_at', 'claimed_at', 'id').first()
        directory = getattr(latest, 'fundreturnresult', None)
        if (latest is None or latest.slot_at != attempt.slot_at or directory is None
                or directory.status != 'SUCCEEDED' or directory.reason != 'FUND_RETURN_DIVIDEND_FEE_CATALOG_PARSED'
                or directory.evidence is None or directory.evidence.body.availability != 'PRESENT'):
            continue
        try:
            row = _unique_archived_update(parent, result, directory, store)
            if row is None:
                continue
            text = fee_text(cache_root(store), store.read(evidence.body_id), extract=extract_pdf, guard=check)
            codes = {code for code, currency in summary_identities(text) if currency == 'CNY'}
            if not codes or any(scope['shares'].get(code, {}).get('parent_code') != parent for code in codes):
                continue
            fees = {code: parse_fee(code, text, row=row, body_sha256=evidence.body_id)
                    for code in sorted(codes & missing[parent])}
        except (OSError, *ERRORS):
            continue
        for code, fee in fees.items():
            if (fee.get('comprehensive_parser_version') != WRAPPED_SHARES_VERSION
                    or fee['reason'] == AMBIGUOUS_RATE):
                continue
            check()

            def commit_once(save):
                return run_short_write(lambda: save() if latest_revision('FEE', code, utc_now()) is None else None)

            try:
                revision = publish_revision('FEE', code, fee, evidence, observed_at=utc_now(),
                                            write_guard=write_guard, _commit=commit_once)
            except (DatabaseError, *ERRORS):
                source_result(code, 'publish', 'FAILED', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_PUBLISH_FAILED')
                continue
            missing[parent].remove(code)
            if revision is not None:
                totals['pending' if fee['comprehensive_rate'] is None else 'published'] += 1
                if verified_fee(fee):
                    check()
                    progress.succeed(code)
                    due_codes[parent].discard(code)
                source_result(code, 'publish', 'OK', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_REPARSED')


def _run_collection(*, slot, parents, store, guard, write_guard, transport=None, target_codes=None):
    from .fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence

    require_utc(slot)
    scope = catalog()
    if tuple(parents) != tuple(sorted(scope['parents'])) or not callable(guard) or not callable(write_guard):
        raise ValueError('DIVIDEND_FEE_JOB_SCOPE')
    local = slot.astimezone(SHANGHAI)
    if not _fee_slot_valid(slot):
        raise ValueError('DIVIDEND_FEE_SLOT')
    checked_on = local.date()
    reader = transport or EIDHTTP(scheme='http')
    totals = dict(attempted=0, published=0, pending=0, failed=0, cached=0, checked=0)
    requests = SlotRequests(MAX_REQUESTS_PER_SLOT, totals)
    progress = monthly.Progress('dividend-fees', slot, lambda: business_writing()) if monthly.active(slot) else None
    signals, due_codes, success_times = {}, {}, {}
    extension = dividend_fee_scope.catalog_extension()
    configured = set(extension['recheck_shares']) if extension else set()
    requested = configured if target_codes is None else set(target_codes)
    recheck_token = sha256(('dividend-fee-catalog-v2/' + ','.join(sorted(configured))).encode()).hexdigest()
    items = progress.read()['items'] if progress else {}
    targets = {code for code in requested if items.get(code, {}).get('recheck_token') != recheck_token}
    deferred = set()
    finished_rechecks = set()
    postponed_regular = set()
    if requested and not progress:
        raise ValueError('DIVIDEND_FEE_RECHECK_MONTHLY_POLICY_REQUIRED')
    if progress:
        from .dividend_data_models import DividendDataRevision
        totals.update(monthly_pending=0, monitor_unknown=0)
        for parent in parents:
            codes = [code for code, row in scope['shares'].items() if row['parent_code'] == parent]
            accepted = DividendDataRevision.objects.filter(kind='FEE',key__in=codes,observed_at__lte=slot)
            urls = set(accepted.values_list('payload__document_url',flat=True)) | progress.known_urls(parent)
            versions = dict(accepted.order_by('observed_at').values_list('payload__document_url','payload__publication_date'))
            versions.update(progress.known_versions(parent))
            floor = accepted.order_by('payload__publication_date').values_list('payload__publication_date',flat=True).first()
            signals[parent] = monthly.version_signal(parent,at=slot,store=store,known_urls=urls,
                known_versions=versions,publication_floor=floor,detail_fund_id=scope['parents'][parent].get('eid_fund_id'),
                include_initial=bool(extension))
            if signals[parent]['status']=='UNKNOWN':totals['monitor_unknown']+=1
            for code in codes:
                success = accepted.filter(key=code).order_by('-payload__publication_date','-observed_at').first()
                verified_at = success.observed_at if success and verified_fee(success.payload) else None
                if verified_at:
                    # Legacy unchanged parses do not publish another revision.
                    # Their exact accepted document can prove a month check;
                    # forward partial-share parses require their own progress.
                    checked = FundReturnResult.objects.filter(
                        attempt__request_key__startswith=PREFIX+'document/'+parent+'/',
                        evidence__body_id=success.payload['document_sha256'],
                        evidence__request_url=success.payload['document_url'],
                        status__in=('SUCCEEDED','UNCHANGED'),reason='FUND_RETURN_DIVIDEND_FEE_PARSED',
                        completed_at__lte=slot).select_related('attempt').order_by('-completed_at')
                    legacy = next((row.completed_at for row in checked if not monthly.calendar.active_at(row.attempt.slot_at)),None)
                    if legacy:verified_at=max(verified_at,legacy)
                success_times[code] = verified_at
            due_codes[parent] = {code for code in codes if progress.due(code,
                success_at=success_times[code],changed=signals[parent]['changed'])}
            if target_codes is not None or targets:
                if target_codes is None:
                    postponed_regular.update(due_codes[parent] - targets)
                due_codes[parent] = targets.intersection(codes)

    def check():
        guard()
        _live_check()
        if progress:
            monthly.calendar.recheck_config();monthly.calendar.require_live_setting()
        check_window()

    def check_window():
        if not slot <= utc_now() < effective_deadline('dividend-fees', slot) - timedelta(seconds=COMMIT_RESERVE):
            raise ValueError('DIVIDEND_FEE_WINDOW_EXPIRED')

    def final_totals():
        if progress:
            check()
            # The parent cap can bind even when every PDF came from the cache.
            deferred.update(code for parent in set(parents) - set(selected) for code in due_codes[parent])
            if deferred or postponed_regular:
                progress.defer(deferred | postponed_regular)
            if finished_rechecks - deferred:
                progress.finish_recheck(finished_rechecks - deferred, recheck_token)
            totals['deferred'] = len(deferred)
            if requested:
                totals['recheck_remaining'] = len(targets - (finished_rechecks - deferred))
            totals['monthly_pending'] = sum(not progress.complete(code,success_at=success_times[code]) for code in scope['shares'])
            totals['status'] = 'PENDING' if totals['monthly_pending'] else 'COMPLETED'
        return totals

    def writing():
        write_guard()
        dividend_fee_scope.require_live_setting()

    def business_writing():
        check_window()
        writing()
        if progress:
            monthly.calendar.require_live_setting()

    engine = CollectorEngine(CapturePolicy('DIVIDEND_FEE_RESPONSE_BINDING'), store=store,
                             slot=slot, clock=utc_now, claim_guard=business_writing, write_guard=writing)

    def finish(attempt, evidence, *, status, reason, code=None):
        from pam.jobs.collection_diagnostics import source_result
        business = progress is not None and status != 'FAILED'
        if business:
            check()
        else:
            _live_check()
        def save():
            (business_writing if business else writing)()
            claim = attempt
            if code is not None:
                claim = FundReturnAttempt.objects.create(request_key=attempt.request_key + '/' + code,
                    slot_at=attempt.slot_at, claimed_at=attempt.claimed_at)
            FundReturnResult.objects.create(attempt=claim, evidence=evidence,
                status=status, reason='FUND_RETURN_' + reason, completed_at=utc_now())
        run_short_write(save)
        parts = attempt.request_key.split('/')
        source_result(code or (parts[-1] if len(parts) == 5 else parts[2] if len(parts) > 2 else None), 'update',
                      'OK' if status == 'SUCCEEDED' else status, 'FUND_RETURN_' + reason)
        if status == 'FAILED':
            totals['failed'] += 1

    def get(request, *, cached=False, share_code=None, budget_deferred=()):
        if cached and request.kind == 'document':
            with fee_document_lock(store, request.url, check):
                return capture(request, cached=cached, share_code=share_code, budget_deferred=budget_deferred,
                               shared=archived_fee_pdf(store, request.url, at=utc_now()))
        return capture(request, cached=cached, share_code=share_code, budget_deferred=budget_deferred)

    def capture(request, *, cached, share_code, budget_deferred, shared=None):
        check()
        legacy_key = _request_key(request)
        key = legacy_key
        if share_code:
            key += '/' + share_code
        # A duplicate invocation consumes neither another request nor a new
        # cached parse. The unique slot claim also closes concurrent overlap.
        url = request.url.replace('https://', 'http://', 1)
        saved = []
        if cached:
            saved = list(FundReturnEvidence.objects.filter(request_url=url,
                body__availability='PRESENT').select_related('body').order_by('-captured_at', '-id')[:2])
        if shared is None and not saved and totals['attempted'] >= MAX_REQUESTS_PER_SLOT:
            deferred.update(budget_deferred)
            return None
        attempt = engine.claim(key, aliases=(legacy_key,))
        if attempt is None:
            return None
        totals['checked'] += 1
        evidence = None
        try:
            if shared is not None:
                evidence, _ = archive_shared_fee(store, url, shared, write_guard=writing)
                totals['cached'] += 1
                source_result(share_code or request.code, 'request_binding', 'UNCHANGED', 'FUND_RETURN_DIVIDEND_SHARED_PDF')
                return attempt, evidence, True
            if saved:
                if len({row.body_id for row in saved}) > 1:
                    raise ValueError('DIVIDEND_FEE_IMMUTABLE_PDF_CONFLICT')
                evidence = saved[0]
                evidence.clean()
                store.read(evidence.body_id)
                totals['cached'] += 1
                return attempt, evidence, True
            with requests.request():
                response = reader.get(request, guard=check)
            # Capture before interpretation, including unreadable PDFs and
            # malformed catalogues. Failed parsing keeps the evidence FK.
            evidence = engine.capture(response, url=url, earliest=attempt.claimed_at, before_archive=_live_check)
            return attempt, evidence, False
        except ERRORS as exc:
            record_failure('receive', exc, item=request.code)
            finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_FETCH_FAILED')
            return None

    check()
    if target_codes is None and not targets:
        totals['published'] += _recover_archived_fees(
            store, check, business_writing, progress=progress, signals=signals, due_codes=due_codes)
    if progress and target_codes is None and not targets and not extension:
        _recover_first_wrapped_fees(slot, store, check, business_writing, scope, signals, totals, progress, due_codes)
    # Persisted opportunity order, including failures and an interrupted claim.
    # Missing values win ties; successful parents cannot permanently starve
    # because opportunity time remains the primary ordering key.
    last = {}
    for key, at in FundReturnAttempt.objects.filter(request_key__startswith=PREFIX + 'summary/').values_list(
            'request_key', 'slot_at'):
        parent = key.split('/')[2]
        last[parent] = max(last.get(parent, datetime.min.replace(tzinfo=timezone.utc)), at)

    def priority(parent):
        codes = [code for code, row in scope['shares'].items() if row['parent_code'] == parent]
        missing = any(latest_revision('FEE', code, slot) is None for code in codes)
        continuing = any(items.get(code, {}).get('deferred_day') == checked_on.isoformat() for code in codes)
        return not continuing, last.get(parent, datetime.min.replace(tzinfo=timezone.utc)), not missing, parent

    selected = sorted((p for p in parents if not progress or due_codes[p]), key=priority)[:MAX_PARENTS_PER_SLOT]
    def page_for(parent, report_type, offset, needed, *, continuing, expected=None, seen=()):
        full_history = bool(extension) or report_type == 'FA010070'
        start = FEE_HISTORY_START if full_history else checked_on - timedelta(days=366)
        request = DividendEIDRequest('summary', parent, start=start, end=checked_on,
                                     offset=offset, report_type=report_type)
        # Only a budget continuation can resume a directory already archived for
        # this day's exact query. Ordinary checks always refresh the directory.
        prior = None
        if continuing:
            day_start = local.replace(hour=0).astimezone(timezone.utc)
            prior = FundReturnResult.objects.filter(
                attempt__request_key=_request_key(request), attempt__slot_at__gte=day_start,
                attempt__slot_at__lt=slot, status='SUCCEEDED',
                reason='FUND_RETURN_DIVIDEND_FEE_CATALOG_PARSED', evidence__body__availability='PRESENT',
            ).select_related('evidence').order_by('-completed_at').first()
        if prior:
            check()
            attempt, evidence = None, prior.evidence
        else:
            item = get(request, budget_deferred=needed)
            if item is None:
                return None
            attempt, evidence, _ = item
        try:
            body = store.read(evidence.body_id)
            total, rows = catalog_page(parent, body, checked_on=checked_on,
                                       report_type=report_type, full_history=full_history)
            if len(rows) != min(20, total - offset):
                raise ValueError('DIVIDEND_FEE_CATALOG_INCOMPLETE')
            if expected is not None and total != expected or any(row['uploadInfoId'] in seen for row in rows):
                raise ValueError('DIVIDEND_FEE_CATALOG_CHANGED')
        except (OSError, *ERRORS):
            if attempt:
                finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_CATALOG_INVALID')
            return None
        if attempt:
            finish(attempt, evidence, status='SUCCEEDED', reason='DIVIDEND_FEE_CATALOG_PARSED')
            if progress:
                check()
                progress.remember_versions(parent, body, include_initial=full_history)
        return total, rows

    catalogs = []
    for parent in selected:
        needed = due_codes[parent] if progress else {
            code for code, identity in scope['shares'].items() if identity['parent_code'] == parent}
        if progress:
            check()
            if weekly.weekend_active_at(slot):
                try:
                    assert_eid_host_available(utc_now())
                except BudgetUnavailable as exc:
                    record_failure('budget', exc, item=parent)
                    totals['host_deferred'] = True
                    break
            if not progress.claim(sorted(needed), changed=signals[parent]['changed'], recheck=targets):
                continue
        continuing = any(items.get(code, {}).get('deferred_day') == checked_on.isoformat()
                         and (not signals[parent]['changed'] or items[code].get('signal') == signals[parent]['changed'])
                         for code in needed)
        first = page_for(parent, 'FA010080', 0, needed, continuing=continuing)
        if first is not None:
            catalogs.append((parent, needed, continuing, first))
        else:
            finished_rechecks.update(targets & needed)
        if getattr(reader, 'blocked', False):
            if progress:
                deferred.update(code for _, codes, _, _ in catalogs for code in codes)
            return final_totals()

    for index, (parent, needed, continuing, first) in enumerate(catalogs):
        finished_rechecks.update(targets & needed)
        rows = []
        seen = set()
        complete = True
        # Only a validated empty update directory justifies looking for the
        # initial filing. A broken page or unreadable update must not fall back.
        include_initial = extension is not None or (bool(needed) and first[0] == 0)
        for report_type in (('FA010080', 'FA010070') if include_initial else ('FA010080',)):
            page = first if report_type == 'FA010080' else page_for(
                parent, report_type, 0, needed, continuing=continuing, seen=seen)
            if page is None:
                complete = False
                break
            total, batch = page
            for offset in range(0, max(total, 1), 20):
                if offset:
                    page = page_for(parent, report_type, offset, needed, continuing=continuing,
                                    expected=total, seen=seen)
                    if page is None:
                        complete = False
                        break
                    _, batch = page
                seen.update(r['uploadInfoId'] for r in batch)
                rows.extend(batch)
            if not complete:
                break
        if getattr(reader, 'blocked', False):
            deferred.update(code for _, codes, _, _ in catalogs[index + 1:] for code in codes)
            break
        if not complete:
            continue
        resolved = set()
        for _, group in groupby(sorted(rows, key=lambda row: row['reportSendDate'], reverse=True),
                                key=lambda row: row['reportSendDate']):
            candidates, documents, failures, incomplete = {}, [], set(), set()
            unbound = set()
            document_shares = {}
            remaining = needed - resolved
            group = list(group)
            for row in group:
                if progress and progress.skip_document(document_url(str(row['uploadInfoId'])), remaining):
                    continue
                share_code = title_share_code(row['reportName'], parent, scope['shares'])
                if share_code and share_code not in remaining:
                    continue
                affected = {share_code} if share_code else remaining
                if getattr(reader, 'blocked', False):
                    deferred.update(affected)
                    incomplete.update(affected)
                    continue
                item = get(DividendEIDRequest('document', parent, offset=row['uploadInfoId']),
                           cached=True, share_code=share_code, budget_deferred=affected)
                if item is None:
                    incomplete.update(affected)
                    if not share_code:
                        unbound.update(affected)
                    continue
                attempt, evidence, cached = item
                fees = {}
                try:
                    check()
                    text = fee_text(cache_root(store), store.read(evidence.body_id), extract=extract_pdf, guard=check)
                    advisory = advisory_fee_scope(text, row=row, shares=scope['shares'])
                    identities = summary_identities(text) if advisory is None else advisory[0]
                    codes = {code for code, currency in identities if currency == 'CNY'}
                    disclosed_codes = codes if advisory is None else codes | advisory[1].keys()
                    if ((not codes and advisory is None)
                            or any(code not in scope['shares'] or scope['shares'][code]['parent_code'] != parent for code in codes)
                            or share_code and disclosed_codes != {share_code}):
                        raise ValueError('DIVIDEND_FEE_DOCUMENT_IDENTITY')
                except ERRORS as exc:
                    record_failure('parse', exc, item=share_code or parent)
                    if share_code:
                        failures.add(share_code)
                    else:
                        incomplete.update(affected)
                        unbound.update(affected)
                    finish(attempt, evidence, status='FAILED', reason=(
                        'DIVIDEND_FEE_PARSE_FAILED' if share_code else 'DIVIDEND_FEE_IDENTITY_UNRESOLVED'))
                    continue
                if not codes:
                    finish(attempt, evidence, status='UNCHANGED', reason='DIVIDEND_FEE_ADVISORY_SHARE_OUT_OF_SCOPE')
                    continue
                document_shares[evidence.body_id] = disclosed_codes
                for code in sorted(codes & remaining):
                    try:
                        fee = parse_fee(code, text, row=row, body_sha256=evidence.body_id)
                    except ERRORS:
                        failures.add(code)
                    else:
                        candidates.setdefault(code, []).append((fee, evidence))
                        fees[code] = fee
                documents.append((attempt, evidence, cached, codes & remaining, fees))
            chosen = {code: _agreeing_disclosure(values, document_shares) for code, values in candidates.items()}
            ambiguous = {code for code, value in chosen.items() if value is None}
            published_failures = set()
            regressed = set()
            for code in sorted(candidates.keys() - failures - incomplete - ambiguous):
                fee, evidence = chosen[code]
                def ensure_current():
                    latest = latest_revision('FEE', code, utc_now())
                    if latest is not None and latest.payload['publication_date'] > fee['publication_date']:
                        regressed.add(code)
                        raise ValueError('DIVIDEND_FEE_CATALOG_REGRESSION')
                    return latest
                def guarded_commit(save):
                    def commit():
                        ensure_current()
                        return save()
                    return run_short_write(commit)
                try:
                    previous = ensure_current()
                    if previous is None or previous.payload != fee:
                        check()
                        publish_revision('FEE', code, fee, evidence, observed_at=utc_now(),
                                         write_guard=business_writing, _commit=guarded_commit)
                        if fee['comprehensive_rate'] is not None:
                            totals['published'] += 1
                    if fee['comprehensive_rate'] is None:
                        totals['pending'] += 1
                    if progress and verified_fee(fee):
                        check()
                        progress.succeed(code,document_url=evidence.request_url,
                            document_codes=document_shares[evidence.body_id])
                except (DatabaseError, *ERRORS):
                    published_failures.add(code)
            for attempt, evidence, cached, codes, fees in documents:
                combined = len(attempt.request_key.split('/')) == 4
                if combined:
                    finish(attempt, evidence, status='UNCHANGED', reason='DIVIDEND_FEE_DOCUMENT_CHECKED')
                for code in sorted(codes):
                    status, reason = ('UNCHANGED' if cached else 'SUCCEEDED'), 'DIVIDEND_FEE_PARSED'
                    if code in ambiguous:
                        status, reason = 'FAILED', 'DIVIDEND_FEE_AMBIGUOUS'
                    elif code in failures:
                        status, reason = 'FAILED', 'DIVIDEND_FEE_PARSE_FAILED'
                    elif code in deferred:
                        status = 'UNCHANGED'
                        reason = ('DIVIDEND_FEE_HOST_DEFERRED' if getattr(reader, 'blocked', False)
                                  else 'DIVIDEND_FEE_BUDGET_DEFERRED')
                    elif code in unbound:
                        status, reason = 'UNCHANGED', 'DIVIDEND_FEE_GROUP_INCOMPLETE'
                    elif code in incomplete:
                        status, reason = 'FAILED', 'DIVIDEND_FEE_GROUP_INCOMPLETE'
                    elif code in regressed:
                        status, reason = 'FAILED', 'DIVIDEND_FEE_CATALOG_REGRESSION'
                    elif code in published_failures:
                        status, reason = 'FAILED', 'DIVIDEND_FEE_PUBLISH_FAILED'
                    elif fees[code]['comprehensive_rate'] is None:
                        status, reason = 'UNCHANGED', 'DIVIDEND_FEE_NOT_AVAILABLE'
                    finish(attempt, evidence, status=status, reason=reason, code=code if combined else None)
            # A failed current document may supersede older evidence for its shares.
            resolved.update(candidates.keys() | failures | incomplete | published_failures)
            if needed <= resolved or getattr(reader, 'blocked', False):
                break
        if getattr(reader, 'blocked', False):
            deferred.update(needed - resolved)
            deferred.update(code for _, codes, _, _ in catalogs[index + 1:] for code in codes)
            break
    return final_totals()


def run_collection(*, slot, parents, store, guard, write_guard, transport=None, target_codes=None):
    """Claim the complete round once, including across restarts or overlap."""
    require_utc(slot)
    if (tuple(parents) != tuple(sorted(catalog()['parents']))
            or not callable(guard) or not callable(write_guard)
            or not _fee_slot_valid(slot)):
        raise ValueError('DIVIDEND_FEE_JOB_SCOPE_OR_SLOT')
    if target_codes is not None:
        extension = dividend_fee_scope.catalog_extension()
        if (not extension or not isinstance(target_codes, (tuple, list, set, frozenset)) or not target_codes
                or len(set(target_codes)) != len(target_codes)
                or not set(target_codes) <= set(extension['recheck_shares']) or not monthly.active(slot)):
            raise ValueError('DIVIDEND_FEE_RECHECK_SCOPE')
    guard()
    _live_check()
    if not slot <= utc_now() < effective_deadline('dividend-fees', slot) - timedelta(seconds=COMMIT_RESERVE):
        raise ValueError('DIVIDEND_FEE_WINDOW_EXPIRED')

    def writing():
        write_guard()
        dividend_fee_scope.require_live_setting()

    def claim_guard():
        writing()
        if not slot <= utc_now() < effective_deadline('dividend-fees', slot) - timedelta(seconds=COMMIT_RESERVE):
            raise ValueError('DIVIDEND_FEE_WINDOW_EXPIRED')

    round_engine = CollectorEngine(CapturePolicy('DIVIDEND_FEE_RESPONSE_BINDING'), store=store,
                                   slot=slot, clock=utc_now, claim_guard=claim_guard, write_guard=writing)
    attempt = round_engine.claim(PREFIX + 'round')
    if attempt is None:
        return dict(attempted=0, published=0, pending=0, failed=0, cached=0, checked=0)
    totals = None
    try:
        totals = _run_collection(slot=slot, parents=parents, store=store,
            guard=guard, write_guard=write_guard, transport=transport, target_codes=target_codes)
        return totals
    finally:
        # UNCHANGED means a completed checking opportunity, never proof that
        # every scoped share now has an available numerical fee.
        failed = totals is None or totals['failed'] > 0
        _live_check()
        round_engine.finish(attempt, None,
            status='FAILED' if failed else 'UNCHANGED',
            reason='FUND_RETURN_DIVIDEND_FEE_ROUND_FAILED' if failed else 'FUND_RETURN_DIVIDEND_FEE_ROUND_CHECKED')
