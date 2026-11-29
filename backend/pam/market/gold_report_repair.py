"""Review and append missing gold returns from retained official documents only."""
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError

from pam.core.transactions import read_transaction, run_short_write
from pam.core.values import require_utc, utc_now

from .fund_return_contracts import period_bounds
from .fund_return_models import FundReturnAttempt, FundReturnResult
from .fund_return_parsers import extract_report_pdf
from .gold_catalog import catalog
from .gold_data_models import GoldFundDataRevision
from .gold_returns import is_historical_report_exclusion, parse_report, parse_report_catalogue
from .gold_store import identity_from_report, prepare_revision, summary_revision_for_report, verified_summary_for_report
from .models import RawBody


SHANGHAI = ZoneInfo('Asia/Shanghai')
REPAIRABLE = {
    'FUND_RETURN_GOLD_REPORT_PARSE_UNVERIFIED',
    'FUND_RETURN_GOLD_REPORT_SHARE_IDENTITY_UNVERIFIED',
}


def _period_result(parent, period, at):
    latest = FundReturnAttempt.objects.filter(request_key__startswith=f'gold-report/period/{parent}/{period}/',
        claimed_at__lte=at).select_related('fundreturnresult__evidence__body').order_by('-claimed_at', '-id').first()
    result = getattr(latest, 'fundreturnresult', None)
    return result if result is not None and result.completed_at <= at else None


def _archive(parent, period, at, store):
    result = _period_result(parent, period, at)
    if result is None or result.status != 'FAILED' or result.reason not in REPAIRABLE or result.evidence is None:
        return None
    catalogue = FundReturnResult.objects.filter(attempt__request_key__startswith=f'gold-report/report/{parent}/',
        attempt__slot_at=result.attempt.slot_at, reason='FUND_RETURN_GOLD_REPORT_CATALOG_PARSED',
        status__in=('SUCCEEDED', 'UNCHANGED'), completed_at__lte=at).select_related('evidence__body').first()
    if catalogue is None or catalogue.evidence is None:
        return None
    for row in (result.evidence, catalogue.evidence):
        row.clean()
        if row.body.availability != 'PRESENT':
            return None
    entries = parse_report_catalogue(parent, store.read(catalogue.evidence.body_id),
        result.attempt.slot_at.astimezone(SHANGHAI).date(), allowed_parents=(parent,))
    selected = max((entry for entry in entries if entry['period'] == period),
        key=lambda entry: (entry['publication_date'], int(entry['instance_id'])), default=None)
    if (selected is None or result.attempt.request_key.rsplit('/', 1)[-1] != selected['instance_id']
            or result.evidence.request_url != selected['source_url']):
        return None
    text = extract_report_pdf(store.read(result.evidence.body_id))
    payloads = parse_report(parent, period, text, publication_date=selected['publication_date'])
    return result, catalogue, text, {payload['share_code']: payload for payload in payloads}


def repair_archived_reports(period, codes, *, store, observed_at, write_guard=None, expected_preview=None):
    """Use an exact requested cohort. Preview makes no changes and apply appends atomically."""
    require_utc(observed_at)
    period_bounds(period)
    if write_guard is not None and not callable(write_guard):
        raise ValueError('GOLD_REPAIR_WRITE_GUARD')
    shares = catalog()['shares']
    if not codes or len(codes) != len(set(codes)) or any(code not in shares for code in codes):
        raise ValueError('GOLD_REPAIR_SHARE_SCOPE')
    keys = {code: f'{code}:{period}' for code in codes}
    findings, prepared, archives, texts = [], [], {}, {}

    with read_transaction():
        existing_rows = GoldFundDataRevision.objects.filter(kind='RETURN', key__in=keys.values(),
                                                           observed_at__lte=observed_at)
        existing = set(existing_rows.filter(payload__status='AVAILABLE').values_list('key', flat=True))
        for code in sorted(codes):
            finding = {'code': code, 'state': 'PENDING', 'reason': 'REPORT_ARCHIVE_NOT_VERIFIED', 'source': None}
            findings.append(finding)
            if keys[code] in existing:
                finding.update(state='ALREADY_AVAILABLE', reason=None)
                continue
            parent = shares[code]['parent_code']
            if parent not in archives:
                try:
                    archives[parent] = _archive(parent, period, observed_at, store)
                except (OSError, ValueError, ValidationError, KeyError, TypeError, ArithmeticError):
                    archives[parent] = None
            archive = archives[parent]
            if archive is None:
                continue
            receipt, catalogue, text, payloads = archive
            finding.update(source=receipt.evidence.request_url, report_sha256=receipt.evidence.body_id,
                           catalog_sha256=catalogue.evidence.body_id)
            payload = payloads.get(code)
            if payload is not None and is_historical_report_exclusion(payload, text):
                finding.update(reason=payload['reason'], publication_date=payload['publication_date'])
                if not existing_rows.filter(key=keys[code], payload=payload).exists():
                    row = prepare_revision('RETURN', keys[code], payload, receipt.evidence, observed_at=observed_at)
                    prepared.append((row, parent, receipt, catalogue.evidence.body_id, None))
                continue
            if payload is None or payload['status'] != 'AVAILABLE':
                finding['reason'] = (payload or {}).get('reason') or 'REPORT_RETURN_NOT_VERIFIED'
                continue
            summary = None
            if identity_from_report(payload, text) is None:
                summary = verified_summary_for_report(payload, text, store.read, at=observed_at, texts=texts)
                if summary is None:
                    finding['reason'] = 'REPORT_SHARE_IDENTITY_UNVERIFIED'
                    continue
                finding.update(summary_source=summary.evidence.request_url, summary_sha256=summary.evidence.body_id)
            finding.update(state='VERIFIED', reason=None, publication_date=payload['publication_date'],
                           nav_return_pct=payload['nav_return_pct'], benchmark_return_pct=payload['benchmark_return_pct'],
                           report_deviation_pp=payload['deviation_pp'])
            row = prepare_revision('RETURN', keys[code], payload, receipt.evidence, observed_at=observed_at)
            prepared.append((row, parent, receipt, catalogue.evidence.body_id, summary))

    def append():
        write_guard()
        now = utc_now()
        for row, parent, receipt, catalog_body, summary in prepared:
            if _period_result(parent, period, now) != receipt or GoldFundDataRevision.objects.filter(
                    kind='RETURN', key=row.key, payload__publication_date__gte=row.payload['publication_date']).exists():
                raise ValueError('GOLD_REPAIR_DATA_CHANGED')
            bodies = {receipt.evidence.body_id, catalog_body}
            if summary is not None:
                if summary_revision_for_report(row.payload, now) != summary:
                    raise ValueError('GOLD_REPAIR_SUMMARY_CHANGED')
                bodies.add(summary.evidence.body_id)
            if RawBody.objects.filter(pk__in=bodies, availability='PRESENT').count() != len(bodies):
                raise ValueError('GOLD_REPAIR_ARCHIVE_CHANGED')
            row.save()
        return len(prepared)

    result = {'period': period, 'shares': findings, 'published': 0}
    if write_guard is not None:
        if result != expected_preview:
            raise ValueError('GOLD_REPAIR_PREVIEW_CHANGED')
        if prepared:
            result['published'] = run_short_write(append, operation='gold_report_repair')
    return result
