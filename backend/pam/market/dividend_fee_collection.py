"""Durable, fair and bounded EID summary checks for admitted dividend shares.

The shared EID transport owns its anonymous host gate and backoff. A checked
catalogue is refreshed each round; a PDF URL is immutable and reuses archived
bytes. A fetched body is not a parsed fee success.
"""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from itertools import groupby
import json
from zoneinfo import ZoneInfo

import httpx
from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from .dividend_live_nav import DividendEIDRequest, catalog
from .dividend_fee_parser import parse_fee
from .eid_product_summaries import document_url, summary_identities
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


def _live_check():
    dividend_fee_scope.recheck_config()
    dividend_fee_scope.require_live_setting()


def _request_key(request):
    return PREFIX + request.kind + '/' + request.code + '/' + sha256(
        request.url.replace('https://', 'http://', 1).encode()).hexdigest()


def _catalog_page(parent, body, *, checked_on):
    if type(body) is not bytes or not 0 < len(body) <= 2 * 1024 * 1024:
        raise ValueError('DIVIDEND_FEE_CATALOG_BOUND')
    payload = json.loads(body)
    total, rows = payload.get('iTotalRecords'), payload.get('aaData')
    if type(total) is not int or not 0 <= total <= 400 or type(rows) is not list or len(rows) > 20:
        raise ValueError('DIVIDEND_FEE_CATALOG_SHAPE')
    seen = set()
    for row in rows:
        if (type(row) is not dict or row.get('fundCode') != parent
                or row.get('reportCode') != 'FA010080' or row.get('tableName') != 'PDF'
                or type(row.get('reportName')) is not str or '产品资料概要' not in row['reportName']
                or type(row.get('uploadInfoId')) is not int):
            raise ValueError('DIVIDEND_FEE_CATALOG_IDENTITY')
        document_url(str(row['uploadInfoId']))
        published = date.fromisoformat(row['reportSendDate'])
        if not checked_on - timedelta(days=366) <= published <= checked_on or row['uploadInfoId'] in seen:
            raise ValueError('DIVIDEND_FEE_CATALOG_DATE_OR_DUPLICATE')
        seen.add(row['uploadInfoId'])
    return total, rows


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
                known_versions=versions,publication_floor=floor)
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
        source_result(parts[2] if len(parts) > 2 else None, 'update',
                      'OK' if status == 'SUCCEEDED' else status, 'FUND_RETURN_' + reason)
        if status == 'FAILED':
            totals['failed'] += 1

    def get(request, *, cached=False):
        check()
        key = _request_key(request)
        # A duplicate invocation consumes neither another request nor a new
        # cached parse. The unique slot claim also closes concurrent overlap.
        def claim():
            business_writing()
            if FundReturnAttempt.objects.filter(request_key=key, slot_at=slot).exists():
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
                total, rows = _catalog_page(parent, store.read(evidence.body_id), checked_on=checked_on)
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
                count, page = _catalog_page(parent, store.read(evidence.body_id), checked_on=checked_on)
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
            candidates, documents, valid = {}, [], True
            document_shares = {}
            failure_reason = 'DIVIDEND_FEE_PARSE_FAILED'
            group = list(group)
            for row in group:
                if progress and progress.skip_document(document_url(str(row['uploadInfoId'])),needed - resolved):
                    continue
                item = get(DividendEIDRequest('document', parent, offset=row['uploadInfoId']), cached=True)
                if item is None:
                    valid = False
                    failure_reason = 'DIVIDEND_FEE_GROUP_INCOMPLETE'
                    break
                attempt, evidence, cached = item
                documents.append((attempt, evidence, cached, []))
                try:
                    check()
                    text = extract_pdf(store.read(evidence.body_id))
                    identities = summary_identities(text)
                    document_shares[evidence.body_id] = {code for code, currency in identities if currency == 'CNY'} & set(scope['shares'])
                    codes = {code for code, currency in identities if currency == 'CNY'} & needed - resolved
                    for code in sorted(codes):
                        fee = parse_fee(code, text, row=row, body_sha256=evidence.body_id)
                        candidates.setdefault(code, []).append((fee, evidence))
                        documents[-1][3].append(fee)
                except ERRORS:
                    valid = False
                    break
            ambiguous = any(len(values) != 1 for values in candidates.values())
            if not valid or ambiguous:
                for attempt, evidence, _, _ in documents:
                    finish(attempt, evidence, status='FAILED', reason=(
                        'DIVIDEND_FEE_AMBIGUOUS' if ambiguous else failure_reason))
                # A newer unparseable document must never expose an older fee.
                break
            try:
                for code, values in candidates.items():
                    fee, evidence = values[0]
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
                    resolved.add(code)
            except ERRORS:
                for attempt, evidence, _, _ in documents:
                    finish(attempt, evidence, status='FAILED', reason='DIVIDEND_FEE_PUBLISH_FAILED')
                break
            for attempt, evidence, cached, fees in documents:
                available = bool(fees) and all(fee['comprehensive_rate'] is not None for fee in fees)
                # A valid disclosure with no measured rate is a data gap, not
                # a transport/parser fault. Keep the unknown revision and its
                # evidence without implying numerical fee availability.
                finish(attempt, evidence, status=('UNCHANGED' if cached else 'SUCCEEDED') if available else 'UNCHANGED',
                       reason='DIVIDEND_FEE_PARSED' if available else 'DIVIDEND_FEE_NOT_AVAILABLE')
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
