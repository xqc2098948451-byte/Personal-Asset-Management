"""Scheduled EID quarter/year report collection for same-report benchmark deviation."""
from datetime import timedelta
from hashlib import sha256
from urllib.parse import urlsplit

import httpx
from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from pam.jobs.report_collection_schedule import report_check_due, SHANGHAI
from .dividend_live_nav import DividendEIDRequest, catalog
from .eid_transport import EIDHTTP
from .fund_return_collection import target_periods
from .fund_return_contracts import period_bounds
from .fund_return_parsers import (parse_report_catalogue, parse_domestic_report,
                                  extract_report_pdf)
from .fund_return_store import archive_evidence
from .dividend_return_store import publish


def selected_period(slot):
    require_utc(slot)
    local = slot.astimezone(SHANGHAI)
    if (local.hour, local.minute, local.second, local.microsecond) != (17, 0, 0, 0):
        raise ValueError('DIVIDEND_RETURN_SLOT')
    report_at = slot + timedelta(hours=3)
    periods = target_periods(report_at)
    due = [p for p in periods if report_check_due(report_at,
        report_kind=period_bounds(p)['kind'], period_complete=False)]
    if not due:
        return None
    annual_window = (local.month == 3 and local.day >= 25) or (local.month == 4 and local.day <= 5)
    annual = next((p for p in due if p.endswith('Y')), None)
    quarter = next((p for p in due if not p.endswith('Y')), None)
    if annual_window:
        return annual or quarter
    if local.weekday() == 6 and annual and local.isocalendar().week % 2 == 0:
        return annual
    return quarter or annual


def _request_key(url):
    u = urlsplit(url)
    return 'dividend/' + u.path.rsplit('/', 1)[-1] + '/' + sha256(url.encode()).hexdigest()


def run_collection(*, slot, parents, store, guard, write_guard, transport=None):
    from .dividend_return_scope import require_live_setting, recheck_config
    from .fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence

    require_utc(slot)
    if tuple(parents) != tuple(sorted(catalog()['parents'])) or not callable(guard) or not callable(write_guard):
        raise ValueError('DIVIDEND_RETURN_JOB_SCOPE')
    period = selected_period(slot)
    if period is None:
        return dict(period=None, attempted=0, published=0, failed=0)
    require_live_setting()
    reader = transport or EIDHTTP(scheme='http')
    checked_on = slot.astimezone(SHANGHAI).date()
    share_scope = {code: dict(parent_code=row['parent_code'], share_class=row['share_class'],
                              target_index=row['index_code']) for code, row in catalog()['shares'].items()}
    totals = dict(period=period, attempted=0, published=0, failed=0)

    def check():
        guard(); recheck_config(); require_live_setting()
        if not slot <= utc_now() < slot + timedelta(minutes=15):
            raise ValueError('DIVIDEND_RETURN_WINDOW_EXPIRED')

    def writing():
        write_guard(); require_live_setting()

    def get(request, *, cached=False):
        check()
        url = request.url.replace('https://', 'http://', 1)
        if cached:
            saved = FundReturnEvidence.objects.filter(request_url=url).select_related('body').order_by(
                '-captured_at','-id').first()
            if saved is not None and saved.body.availability == 'PRESENT':
                saved.clean(); store.read(saved.body_id)
                return saved
        key = _request_key(url)
        def claim():
            writing()
            if FundReturnAttempt.objects.filter(request_key=key, slot_at=slot).exists():
                return None
            return FundReturnAttempt.objects.create(request_key=key, slot_at=slot,
                                                    claimed_at=utc_now())
        attempt = run_short_write(claim)
        if attempt is None:
            return None
        totals['attempted'] += 1
        evidence = None
        try:
            response = reader.get(request, guard=check)
            check()
            if response.url != url or not attempt.claimed_at <= response.fetched_at <= utc_now():
                raise ValueError('DIVIDEND_RETURN_RESPONSE_BINDING')
            evidence = archive_evidence(body=response.body, url=url,
                captured_at=response.fetched_at, store=store, write_guard=writing)
        except (ValueError, TypeError, KeyError, httpx.HTTPError, ValidationError):
            totals['failed'] += 1
        def finish():
            writing()
            FundReturnResult.objects.create(attempt=attempt,
                status='SUCCEEDED' if evidence else 'FAILED',
                reason='FUND_RETURN_RAW_CAPTURED' if evidence else 'FUND_RETURN_FETCH_FAILED',
                evidence=evidence, completed_at=utc_now())
        run_short_write(finish)
        return evidence

    for parent in parents:
        check()
        detail = get(DividendEIDRequest('detail', parent))
        if detail is None:
            if getattr(reader, 'blocked', False):
                break
            continue
        try:
            catalog_rows = parse_report_catalogue(parent, store.read(detail.body_id), checked_on,
                                                    allowed_parents=parents)
            versions = [row for row in catalog_rows if row['period'] == period]
            if not versions:
                continue
            selected = max(versions, key=lambda row: (row['publication_date'], int(row['instance_id'])))
            report = get(DividendEIDRequest('document', parent, offset=int(selected['instance_id'])),
                         cached=True)
            if report is None:
                if getattr(reader, 'blocked', False):
                    break
                continue
            rows = parse_domestic_report(parent, period, extract_report_pdf(store.read(report.body_id)),
                                         shares=share_scope, include_benchmark=True)
            for row in rows:
                publish(row, selected['publication_date'], report, observed_at=utc_now(),
                        write_guard=writing)
                totals['published'] += 1
        except (ValueError, TypeError, KeyError, ValidationError, UnicodeError):
            totals['failed'] += 1
        if getattr(reader, 'blocked', False):
            break
    return totals
