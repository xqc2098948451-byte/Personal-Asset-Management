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
from .dividend_live_nav import DividendEIDRequest, catalog
from .dividend_fee_parser import (
    AMBIGUOUS_RATE, COMPREHENSIVE_V2, WRAPPED_SHARES_VERSION, parse_fee, summary_identities, title_share_code,
)
from .eid_fee_document import catalog_page
from .eid_product_summaries import document_url
from .eid_transport import EIDHTTP
from .fund_announcements import extract_pdf
from .fund_return_store import archive_evidence
from pam.jobs.calendar_collection_policy import effective_deadline
from . import dividend_fee_scope, fee_monthly_policy as monthly


MAX_PARENTS_PER_SLOT = 14
MAX_REQUESTS_PER_SLOT = 32
SHANGHAI = ZoneInfo('Asia/Shanghai')
PREFIX = 'dividend-fee/'
ERRORS = (ValueError, TypeError, KeyError, UnicodeError, ArithmeticError,
          ValidationError, httpx.HTTPError)


def latest_revision(kind, key, at):
    from .dividend_data_store import latest_revision as read
    return read(kind, key, at)


def publish_revision(kind, key, payload, evidence, **kwargs):
    from .dividend_data_store import publish_revision as publish
    return publish(kind, key, payload, evidence, **kwargs)


def _recover_archived_fees(store, check, write_guard):
    from pam.jobs.collection_diagnostics import source_result
    from .dividend_data_models import DividendDataRevision
    from .dividend_data_store import current_fee_payloads

    at = utc_now()
    current = current_fee_payloads(at)
    recoverable = {(None, 'EID_COMPREHENSIVE_NOT_DISCLOSED'), (COMPREHENSIVE_V2, AMBIGUOUS_RATE)}
    shares = catalog()['shares']
    pending = [code for code, fee in current.items() if code in shares
               and (fee.get('comprehensive_parser_version'), fee['reason']) in recoverable]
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
        try:
            if evidence.body_id not in texts:
                texts[evidence.body_id] = extract_pdf(store.read(evidence.body_id))
            payload = parse_fee(row.key, texts[evidence.body_id], row=row.payload['catalog_row'], body_sha256=evidence.body_id)
        except (OSError, *ERRORS):
            source_result(row.key, 'parse', 'FAILED', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_PARSE_FAILED')
            continue
        if payload['comprehensive_rate'] is not None and payload != row.payload:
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
    return published


def _live_check():
    dividend_fee_scope.recheck_config()
    dividend_fee_scope.require_live_setting()


def _request_key(request):
    return PREFIX + request.kind + '/' + request.code + '/' + sha256(
        request.url.replace('https://', 'http://', 1).encode()).hexdigest()


def _recover_first_wrapped_fees(slot, store, check, write_guard, scope, signals, totals):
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
        completed_at__lt=slot, status='FAILED', reason='FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED',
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
            total, rows = catalog_page(parent, store.read(directory.evidence.body_id),
                                       checked_on=attempt.slot_at.astimezone(SHANGHAI).date())
            if not rows or total != len(rows):
                continue
            latest_day = max(date.fromisoformat(row['reportSendDate']) for row in rows)
            candidates = [row for row in rows if date.fromisoformat(row['reportSendDate']) == latest_day]
            if len(candidates) != 1:
                continue
            row = candidates[0]
            request = DividendEIDRequest('document', parent, offset=row['uploadInfoId'])
            if (attempt.request_key != _request_key(request)
                    or evidence.request_url != document_url(str(row['uploadInfoId']))):
                continue
            text = extract_pdf(store.read(evidence.body_id))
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
                source_result(code, 'publish', 'OK', 'FUND_RETURN_DIVIDEND_FEE_ARCHIVE_REPARSED')


def _run_collection(*, slot, parents, store, guard, write_guard, transport=None):
    from .fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence

    require_utc(slot)
    scope = catalog()
    if tuple(parents) != tuple(sorted(scope['parents'])) or not callable(guard) or not callable(write_guard):
        raise ValueError('DIVIDEND_FEE_JOB_SCOPE')
    local = slot.astimezone(SHANGHAI)
    if local.hour not in (18, 19, 20, 21, 22) or local.minute or local.second or local.microsecond:
        raise ValueError('DIVIDEND_FEE_SLOT')
    checked_on = local.date()
    reader = transport or EIDHTTP(scheme='http')
    totals = dict(attempted=0, published=0, pending=0, failed=0, cached=0, checked=0)
    progress = monthly.Progress('dividend-fees', slot, lambda: business_writing()) if monthly.active(slot) else None
    signals, due_codes, success_times = {}, {}, {}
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
                known_versions=versions,publication_floor=floor,detail_fund_id=scope['parents'][parent].get('eid_fund_id'))
            if signals[parent]['status']=='UNKNOWN':totals['monitor_unknown']+=1
            for code in codes:
                success = accepted.filter(key=code).order_by('-payload__publication_date','-observed_at').first()
                verified_at = success.observed_at if success and success.payload['comprehensive_rate'] is not None else None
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

    def check():
        guard()
        _live_check()
        if progress:
            monthly.calendar.recheck_config();monthly.calendar.require_live_setting()
        check_window()

    def check_window():
        if not slot <= utc_now() < effective_deadline('dividend-fees', slot):
            raise ValueError('DIVIDEND_FEE_WINDOW_EXPIRED')

    def final_totals():
        if progress:
            check()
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

    def finish(attempt, evidence, *, status, reason):
        from pam.jobs.collection_diagnostics import source_result
        business = progress is not None and status != 'FAILED'
        if business:
            check()
        else:
            _live_check()
        def save():
            (business_writing if business else writing)()
            FundReturnResult.objects.create(attempt=attempt, evidence=evidence,
                status=status, reason='FUND_RETURN_' + reason, completed_at=utc_now())
        run_short_write(save)
        parts = attempt.request_key.split('/')
        source_result(parts[-1] if len(parts) == 5 else parts[2] if len(parts) > 2 else None, 'update',
                      'OK' if status == 'SUCCEEDED' else status, 'FUND_RETURN_' + reason)
        if status == 'FAILED':
            totals['failed'] += 1

    def get(request, *, cached=False, share_code=None):
        check()
        legacy_key = _request_key(request)
        key = legacy_key
        if share_code:
            key += '/' + share_code
        # A duplicate invocation consumes neither another request nor a new
        # cached parse. The unique slot claim also closes concurrent overlap.
        def claim():
            business_writing()
            if FundReturnAttempt.objects.filter(request_key__in=(legacy_key, key), slot_at=slot).exists():
                return None
            return FundReturnAttempt.objects.create(request_key=key, slot_at=slot, claimed_at=utc_now())
        if totals['attempted'] >= MAX_REQUESTS_PER_SLOT:
            return None
        attempt = run_short_write(claim)
        if attempt is None:
            return None
        totals['checked'] += 1
        url = request.url.replace('https://', 'http://', 1)
        evidence = None
        try:
            if cached:
                saved = list(FundReturnEvidence.objects.filter(request_url=url,
                    body__availability='PRESENT').select_related('body').order_by('-captured_at', '-id')[:2])
                if len({row.body_id for row in saved}) > 1:
                    raise ValueError('DIVIDEND_FEE_IMMUTABLE_PDF_CONFLICT')
                if saved:
                    evidence = saved[0]
                    evidence.clean()
                    store.read(evidence.body_id)
                    totals['cached'] += 1
                    return attempt, evidence, True
            totals['attempted'] += 1
            response = reader.get(request, guard=check)
            require_utc(response.fetched_at)
            if response.url != url or not attempt.claimed_at <= response.fetched_at <= utc_now():
                raise ValueError('DIVIDEND_FEE_RESPONSE_BINDING')
            # Capture before interpretation, including unreadable PDFs and
            # malformed catalogues. Failed parsing keeps the evidence FK.
            _live_check()
            evidence = archive_evidence(body=response.body, url=url,
                captured_at=response.fetched_at, store=store, write_guard=writing)
            return attempt, evidence, False
        except ERRORS:
            finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_FETCH_FAILED')
            return None

    check()
    totals['published'] += _recover_archived_fees(store, check, business_writing)
    if progress:
        _recover_first_wrapped_fees(slot, store, check, business_writing, scope, signals, totals)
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
        return last.get(parent, datetime.min.replace(tzinfo=timezone.utc)), not missing, parent

    selected = sorted((p for p in parents if not progress or due_codes[p]), key=priority)[:MAX_PARENTS_PER_SLOT]
    catalogs = []
    # Give every selected parent its initial query before one parent can spend
    # the remaining wire budget on PDFs or catalogue pagination.
    for parent in selected:
        if FundReturnAttempt.objects.filter(request_key__startswith=PREFIX + 'summary/' + parent + '/',
                                             slot_at=slot).exists():
            continue
        if progress:
            check()
            if not progress.claim(sorted(due_codes[parent]),changed=signals[parent]['changed']):
                continue
        item = get(DividendEIDRequest('summary', parent, start=checked_on - timedelta(days=366),
                                     end=checked_on, offset=0))
        if item is not None:
            attempt, evidence, _ = item
            try:
                total, rows = catalog_page(parent, store.read(evidence.body_id), checked_on=checked_on)
                if len(rows) != min(total, 20):
                    raise ValueError('DIVIDEND_FEE_CATALOG_INCOMPLETE')
            except ERRORS:
                finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_CATALOG_INVALID')
            else:
                finish(attempt, evidence, status='SUCCEEDED', reason='DIVIDEND_FEE_CATALOG_PARSED')
                if progress:
                    check()
                    progress.remember_versions(parent,store.read(evidence.body_id))
                catalogs.append((parent, total, rows))
        if getattr(reader, 'blocked', False):
            return final_totals()

    for parent, total, rows in catalogs:
        complete = True
        for offset in range(20, total, 20):
            item = get(DividendEIDRequest('summary', parent, start=checked_on - timedelta(days=366),
                                         end=checked_on, offset=offset))
            if item is None:
                complete = False
                break
            attempt, evidence, _ = item
            try:
                count, page = catalog_page(parent, store.read(evidence.body_id), checked_on=checked_on)
                if (count != total or len(page) != min(20, total - offset)
                        or {r['uploadInfoId'] for r in rows} & {r['uploadInfoId'] for r in page}):
                    raise ValueError('DIVIDEND_FEE_CATALOG_CHANGED')
                rows.extend(page)
            except ERRORS:
                finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_CATALOG_INVALID')
                complete = False
                break
            else:
                finish(attempt, evidence, status='SUCCEEDED', reason='DIVIDEND_FEE_CATALOG_PARSED')
                if progress:
                    check()
                    progress.remember_versions(parent,store.read(evidence.body_id))
        if not complete or len(rows) != total:
            continue
        needed = due_codes[parent] if progress else {code for code, identity in scope['shares'].items() if identity['parent_code'] == parent}
        resolved = set()
        for _, group in groupby(sorted(rows, key=lambda row: row['reportSendDate'], reverse=True),
                                key=lambda row: row['reportSendDate']):
            candidates, documents, failures, incomplete = {}, [], set(), set()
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
                item = get(DividendEIDRequest('document', parent, offset=row['uploadInfoId']),
                           cached=True, share_code=share_code)
                if item is None:
                    incomplete.update(affected)
                    if not share_code:
                        break
                    continue
                attempt, evidence, cached = item
                fees = {}
                try:
                    check()
                    text = extract_pdf(store.read(evidence.body_id))
                    identities = summary_identities(text)
                    codes = {code for code, currency in identities if currency == 'CNY'}
                    if (not codes or any(code not in scope['shares'] or scope['shares'][code]['parent_code'] != parent for code in codes)
                            or share_code and codes != {share_code}):
                        raise ValueError('DIVIDEND_FEE_DOCUMENT_IDENTITY')
                    document_shares[evidence.body_id] = codes
                except ERRORS:
                    failures.update(affected)
                    finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_PARSE_FAILED')
                    if not share_code:
                        break
                    continue
                for code in sorted(codes & remaining):
                    try:
                        fee = parse_fee(code, text, row=row, body_sha256=evidence.body_id)
                    except ERRORS:
                        failures.add(code)
                    else:
                        candidates.setdefault(code, []).append((fee, evidence))
                        fees[code] = fee
                documents.append((attempt, evidence, cached, codes & remaining, fees))
            ambiguous = {code for code, values in candidates.items() if len(values) != 1}
            published_failures = set()
            for code in sorted(candidates.keys() - failures - incomplete - ambiguous):
                fee, evidence = candidates[code][0]
                try:
                    previous = latest_revision('FEE', code, utc_now())
                    if progress and previous is not None and previous.payload['publication_date'] > fee['publication_date']:
                        raise ValueError('DIVIDEND_FEE_CATALOG_REGRESSION')
                    if previous is None or previous.payload != fee:
                        if previous is None or previous.payload['publication_date'] <= fee['publication_date']:
                            check()
                            publish_revision('FEE', code, fee, evidence, observed_at=utc_now(), write_guard=business_writing)
                            if fee['comprehensive_rate'] is not None:
                                totals['published'] += 1
                    if fee['comprehensive_rate'] is None:
                        totals['pending'] += 1
                    elif progress:
                        check()
                        progress.succeed(code,document_url=evidence.request_url,
                            document_codes=document_shares[evidence.body_id])
                except (DatabaseError, *ERRORS):
                    published_failures.add(code)
            for attempt, evidence, cached, codes, fees in documents:
                if codes & ambiguous:
                    finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_AMBIGUOUS')
                    continue
                if codes & failures:
                    finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_PARSE_FAILED')
                    continue
                if codes & incomplete:
                    finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_GROUP_INCOMPLETE')
                    continue
                if codes & published_failures:
                    finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_PUBLISH_FAILED')
                    continue
                available = bool(fees) and all(fee['comprehensive_rate'] is not None for fee in fees.values())
                # A valid disclosure with no measured rate is a data gap, not
                # a transport/parser fault. Keep the unknown revision and its
                # evidence without implying numerical fee availability.
                finish(attempt, evidence, status=('UNCHANGED' if cached else 'SUCCEEDED') if available else 'UNCHANGED',
                       reason='DIVIDEND_FEE_PARSED' if available else 'DIVIDEND_FEE_NOT_AVAILABLE')
            # A failed current document may supersede older evidence for its shares.
            resolved.update(candidates.keys() | failures | incomplete | published_failures)
            if needed <= resolved or getattr(reader, 'blocked', False):
                break
        if getattr(reader, 'blocked', False):
            break
    return final_totals()


def run_collection(*, slot, parents, store, guard, write_guard, transport=None):
    """Claim the complete round once, including across restarts or overlap."""
    from .fund_return_models import FundReturnAttempt, FundReturnResult

    require_utc(slot)
    local = slot.astimezone(SHANGHAI)
    if (tuple(parents) != tuple(sorted(catalog()['parents']))
            or not callable(guard) or not callable(write_guard)
            or local.hour not in (18, 19, 20, 21, 22)
            or local.minute or local.second or local.microsecond):
        raise ValueError('DIVIDEND_FEE_JOB_SCOPE_OR_SLOT')
    guard()
    _live_check()
    if not slot <= utc_now() < effective_deadline('dividend-fees', slot):
        raise ValueError('DIVIDEND_FEE_WINDOW_EXPIRED')

    def writing():
        write_guard()
        dividend_fee_scope.require_live_setting()

    def claim():
        writing()
        if not slot <= utc_now() < effective_deadline('dividend-fees', slot):
            raise ValueError('DIVIDEND_FEE_WINDOW_EXPIRED')
        key = PREFIX + 'round'
        if FundReturnAttempt.objects.filter(request_key=key, slot_at=slot).exists():
            return None
        return FundReturnAttempt.objects.create(request_key=key, slot_at=slot, claimed_at=utc_now())

    attempt = run_short_write(claim)
    if attempt is None:
        return dict(attempted=0, published=0, pending=0, failed=0, cached=0, checked=0)
    totals = None
    try:
        totals = _run_collection(slot=slot, parents=parents, store=store,
            guard=guard, write_guard=write_guard, transport=transport)
        return totals
    finally:
        # UNCHANGED means a completed checking opportunity, never proof that
        # every scoped share now has an available numerical fee.
        failed = totals is None or totals['failed'] > 0
        _live_check()
        def save():
            writing()
            FundReturnResult.objects.create(attempt=attempt, completed_at=utc_now(),
                status='FAILED' if failed else 'UNCHANGED',
                reason='FUND_RETURN_DIVIDEND_FEE_ROUND_FAILED' if failed else
                       'FUND_RETURN_DIVIDEND_FEE_ROUND_CHECKED')
        run_short_write(save)
