"""Scheduled EID quarter/year report collection for same-report benchmark deviation."""
from datetime import timedelta
from hashlib import sha256
from urllib.parse import urlsplit

import httpx
from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.report_collection_schedule import report_check_due, SHANGHAI
from pam.jobs.calendar_collection_policy import effective_deadline
from .dividend_live_nav import DividendEIDRequest, catalog
from .eid_transport import EIDHTTP
from .formal_collection_window import is_supplemental_slot
from .fund_return_collection import target_periods
from .fund_return_contracts import period_bounds
from .fund_return_parsers import (parse_report_catalogue, parse_domestic_report,
                                  extract_report_pdf)
from .fund_return_store import archive_evidence
from .dividend_return_store import publish, report_version


def selected_periods(slot):
    from pam.jobs.weekly_fund_policy import staggered_active_at
    from pam.jobs.report_collection_schedule import staggered_report_times

    require_utc(slot)
    local = slot.astimezone(SHANGHAI)
    if is_supplemental_slot('dividend-returns', slot):
        return target_periods(slot)
    if staggered_active_at(slot):
        if local.time() not in staggered_report_times('dividend-returns', local.date()):
            raise ValueError('DIVIDEND_RETURN_SLOT')
        return tuple(period for period in target_periods(slot) if report_check_due(
            slot, report_kind=period_bounds(period)['kind'], period_complete=False, lane='dividend-returns'))
    if local.hour not in range(18, 23) or (local.minute, local.second, local.microsecond) != (0, 0, 0):
        raise ValueError('DIVIDEND_RETURN_SLOT')
    periods = target_periods(slot)
    from pam.jobs.collection_schedule import dividend_report_due
    due = list(periods) if dividend_report_due(local.date(),at=slot) else []
    return tuple(due)


def selected_period(slot):
    """Compatibility helper; execution always checks all due periods."""
    return next(iter(selected_periods(slot)), None)


def _request_key(url):
    u = urlsplit(url)
    return 'dividend/' + u.path.rsplit('/', 1)[-1] + '/' + sha256(url.encode()).hexdigest()


def _report_complete(row):
    return row['status'] == 'AVAILABLE' or row['reason'] == 'REPORT_PERIOD_NOT_COVERED'


def run_collection(*, slot, parents, store, guard, write_guard, transport=None, request_budget=None):
    from pam.jobs.report_collection_schedule import report_gap_slot
    from .dividend_return_scope import require_live_setting, recheck_config
    from .fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence
    from .disclosure_reuse import slot_detail

    require_utc(slot)
    if tuple(parents) != tuple(sorted(catalog()['parents'])) or not callable(guard) or not callable(write_guard):
        raise ValueError('DIVIDEND_RETURN_JOB_SCOPE')
    periods = selected_periods(slot)
    if not periods:
        return dict(periods=[], attempted=0, published=0, failed=0)
    require_live_setting()
    reader = transport or EIDHTTP(scheme='http')
    checked_on = slot.astimezone(SHANGHAI).date()
    share_scope = {code: dict(parent_code=row['parent_code'], share_class=row['share_class'],
                              target_index=row['index_code']) for code, row in catalog()['shares'].items()}
    missing = dict.fromkeys(parents, periods)
    if report_gap_slot(slot):
        from .dividend_return_models import DividendReturnObservation

        latest = {}
        for period, code, payload in DividendReturnObservation.objects.filter(
                period__in=periods, share_code__in=share_scope, observed_at__lte=slot
        ).order_by('-observed_at', '-id').values_list('period', 'share_code', 'payload'):
            latest.setdefault((period, code), payload)
        for parent in parents:
            codes = [code for code, row in share_scope.items() if row['parent_code'] == parent]
            missing[parent] = tuple(period for period in periods if any(
                not _report_complete(latest.get((period, code), {'status': None, 'reason': None})) for code in codes))
    totals = dict(periods=list(periods), attempted=0, published=0, failed=0)
    until = effective_deadline('dividend-returns', slot)

    def check_window():
        if not slot <= utc_now() < until:
            raise ValueError('DIVIDEND_RETURN_WINDOW_EXPIRED')

    def check():
        guard(); recheck_config(); require_live_setting()
        check_window()

    def writing():
        write_guard(); require_live_setting()

    def business_writing():
        writing()
        check_window()

    def latest_detail(url, now):
        # A repeated body retains its original capture date. Accepted detail
        # receipts identify the most recent slot even when the HTML is A→B→A.
        receipt = FundReturnResult.objects.filter(evidence__request_url=url,
            evidence__body__availability='PRESENT', completed_at__lte=now, status='SUCCEEDED',
            reason__in=('FUND_RETURN_DIVIDEND_NAV_ACCEPTED', 'FUND_RETURN_DIVIDEND_METADATA_CHECKED',
                        'FUND_RETURN_DIVIDEND_DETAIL_CAPTURED', 'FUND_RETURN_DIVIDEND_DETAIL_REUSED')
        ).select_related('evidence__body', 'attempt').order_by('-attempt__slot_at', '-completed_at', '-id').first()
        evidence = FundReturnEvidence.objects.filter(request_url=url, captured_at__lte=now,
            body__availability='PRESENT').select_related('body').order_by('-captured_at', '-id').first()
        if receipt is not None and (evidence is None or evidence.captured_at <= receipt.completed_at):
            return receipt.evidence, receipt.attempt.slot_at
        return (evidence, evidence.captured_at) if evidence is not None else (None, None)

    detail_days = {}

    def get(request, *, cached=False, archive_only=False):
        check()
        url = request.url.replace('https://', 'http://', 1)
        detail = request.kind == 'detail'
        if detail and archive_only:
            saved, captured = latest_detail(url, utc_now())
            if saved is not None:
                saved.clean()
                store.read(saved.body_id)
                detail_days[url] = captured.astimezone(SHANGHAI).date()
            return saved
        if cached or detail and not isinstance(reader, EIDHTTP):
            saved_rows = FundReturnEvidence.objects.filter(request_url=url, captured_at__lte=utc_now())
            if not cached and not archive_only:
                saved_rows = saved_rows.filter(captured_at__gte=slot)
            saved = saved_rows.select_related('body').order_by(
                '-captured_at','-id').first()
            if saved is not None and saved.body.availability == 'PRESENT':
                saved.clean(); store.read(saved.body_id)
                return saved
        if archive_only or request_budget is not None and totals['attempted'] >= request_budget:
            return None
        key = 'dividend-report/' + request.code + '/' + request.kind + '/' + sha256(url.encode()).hexdigest()
        def claim():
            business_writing()
            if FundReturnAttempt.objects.filter(request_key=key, slot_at=slot).exists():
                return None
            return FundReturnAttempt.objects.create(request_key=key, slot_at=slot,
                                                    claimed_at=utc_now())
        attempt = run_short_write(claim)
        if attempt is None:
            return None
        evidence = None
        sent = False

        def fetch():
            nonlocal sent
            sent = True
            totals['attempted'] += 1
            return reader.get(request, guard=check)

        try:
            response = slot_detail(store, slot, url, fetch=fetch, guard=check, clock=utc_now) if detail else fetch()
            check()
            if response.url != url or not (attempt.claimed_at if sent else slot) <= response.fetched_at <= utc_now():
                raise ValueError('DIVIDEND_RETURN_RESPONSE_BINDING')
            evidence = archive_evidence(body=response.body, url=url,
                captured_at=response.fetched_at, store=store, write_guard=writing)
            if detail:
                detail_days[url] = response.fetched_at.astimezone(SHANGHAI).date()
        except (ValueError, TypeError, KeyError, httpx.HTTPError, ValidationError):
            totals['failed'] += 1
        reason = 'FUND_RETURN_FETCH_FAILED'
        if evidence is not None:
            reason = ('FUND_RETURN_DIVIDEND_DETAIL_CAPTURED' if sent else 'FUND_RETURN_DIVIDEND_DETAIL_REUSED'
                      ) if detail else 'FUND_RETURN_RAW_CAPTURED'
        def finish():
            writing()
            FundReturnResult.objects.create(attempt=attempt,
                status='SUCCEEDED' if evidence else 'FAILED',
                reason=reason, evidence=evidence, completed_at=utc_now())
        run_short_write(finish)
        from pam.jobs.collection_diagnostics import source_result
        source_result(request.code, 'request_binding' if detail and evidence else 'receive',
                      ('OK' if sent else 'UNCHANGED') if evidence else 'FAILED', reason)
        return evidence

    def process_parent(parent, *, archive_only):
        try:
            detail = get(DividendEIDRequest('detail', parent), archive_only=archive_only)
            if detail is None:
                return
            catalog_day = min(checked_on, detail_days.get(detail.request_url,
                                                          detail.captured_at.astimezone(SHANGHAI).date()))
            catalog_rows = parse_report_catalogue(parent, store.read(detail.body_id), catalog_day,
                                                    allowed_parents=parents)
            for period in missing[parent]:
                versions = [row for row in catalog_rows if row['period'] == period]
                if not versions:
                    continue
                selected = max(versions, key=lambda row: (row['publication_date'], int(row['instance_id'])))
                report = get(DividendEIDRequest('document', parent, offset=int(selected['instance_id'])),
                             cached=True, archive_only=archive_only)
                if report is None:
                    continue
                if report.captured_at.astimezone(SHANGHAI).date().isoformat() < selected['publication_date']:
                    totals['failed'] += 1
                    continue
                from .dividend_return_models import DividendReturnObservation
                expected_codes = {code for code, identity in share_scope.items() if identity['parent_code'] == parent}
                version = (selected['publication_date'], int(selected['instance_id']))

                def current_source():
                    now = utc_now()
                    current_catalogue, _ = latest_detail(detail.request_url, now)
                    if current_catalogue is None or current_catalogue.body_id != detail.body_id:
                        return False
                    candidates = DividendReturnObservation.objects.filter(period=period, share_code__in=expected_codes,
                        payload__publication_date__gte=version[0], observed_at__lte=now).values_list(
                        'payload__publication_date', 'evidence__request_url')
                    return not any(report_version(day, url) > version for day, url in candidates)

                if not current_source():
                    continue

                def save_current(save):
                    def append():
                        business_writing()
                        if current_source():
                            return save()
                    return run_short_write(append)

                history = DividendReturnObservation.objects.filter(
                    period=period, evidence=report, payload__publication_date=selected['publication_date'],
                    observed_at__lte=utc_now()).select_related('evidence__body').order_by('-observed_at', '-id')
                saved = {}
                for existing in history:
                    saved.setdefault(existing.share_code, existing)
                for existing in saved.values():
                    existing.clean()
                complete = {code for code, existing in saved.items() if _report_complete(existing.payload)}
                if expected_codes <= complete:
                    continue
                parse_key = 'dividend-parse/' + parent + '/' + period + '/' + report.body_id
                check()
                def claim_parse():
                    business_writing()
                    if FundReturnAttempt.objects.filter(request_key=parse_key, slot_at=slot).exists():
                        return None
                    return FundReturnAttempt.objects.create(request_key=parse_key, slot_at=slot, claimed_at=utc_now())
                parsing = run_short_write(claim_parse)
                if parsing is None:
                    continue
                ok = False
                try:
                    rows = parse_domestic_report(parent, period, extract_report_pdf(store.read(report.body_id)),
                                                 shares=share_scope, include_benchmark=True,
                                                 verify_annual_coverage=True)
                    for row in rows:
                        code = row['share_code']
                        previous = saved.get(code)
                        if code in complete or (previous is not None and previous.payload['reason'] == row['reason']):
                            continue
                        check()
                        revision = publish(row, selected['publication_date'], report, observed_at=utc_now(), _commit=save_current)
                        if revision is None:
                            continue
                        totals['published'] += 1
                        if _report_complete(row):
                            complete.add(code)
                    ok = expected_codes <= complete
                    if not ok:
                        totals['failed'] += 1
                except (ValueError, TypeError, KeyError, ValidationError, UnicodeError):
                    totals['failed'] += 1
                def parse_finish():
                    writing()
                    FundReturnResult.objects.create(attempt=parsing, status='SUCCEEDED' if ok else 'FAILED',
                        reason='FUND_RETURN_DIVIDEND_REPORT_PARSED' if ok else 'FUND_RETURN_DIVIDEND_PARSE_FAILED',
                        evidence=report, completed_at=utc_now())
                run_short_write(parse_finish)
        except (OSError, ValueError, TypeError, KeyError, ValidationError, UnicodeError):
            totals['failed'] += 1

    last = {}
    for attempt in FundReturnAttempt.objects.filter(request_key__startswith='dividend-report/').order_by('slot_at'):
        last[attempt.request_key.split('/')[1]] = attempt.slot_at
    ordered = sorted((p for p in parents if missing[p]), key=lambda p: (last.get(p, slot-timedelta(days=36500)), p))
    for parent in ordered:
        check()
        process_parent(parent, archive_only=True)
    for parent in ordered:
        if getattr(reader, 'blocked', False):
            break
        check()
        process_parent(parent, archive_only=False)
    return totals
