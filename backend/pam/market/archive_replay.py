"""Offline repair of immutable collection evidence. No wire client or scheduled job."""
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db.models import Q

from pam.core.transactions import run_short_write
from pam.core.values import utc_now
from pam.jobs.collection_diagnostics import record_failure
from . import (dividend_fee_collection as dividend, fund_product_summary_scope as summaries,
               fund_return_collection as returns, gold_collectors as gold)
from .eid_product_collection import collect_product_summary
from .fund_product_summary_models import (
    FundProductSummaryAttempt as SummaryAttempt, FundProductSummaryEvidence as SummaryEvidence,
    FundProductSummaryResult as SummaryResult, FundProductSummarySnapshot as Snapshot,
)
from .fund_product_summary_store import OWNER, digest, latest_stored_publication_date, packaged_publication_date
from .fund_return_contracts import INDEX_TICKERS, catalog_data, period_bounds, share_scope
from .fund_return_models import FundReturnComparison, FundReturnEvidence, FundReturnInput, FundReturnResult
from .fund_return_store import accept_input, publish_comparison, source_kind
from .http import PublicResponse
from .retention import _pin_body

ERRORS = (ValueError, TypeError, KeyError, ArithmeticError, ValidationError, OSError)


def _guard(scope, guard):
    def check():
        guard()
        scope.recheck_config()
        scope.require_live_setting()
    return check


def _gold(store, check):
    from .fund_announcements import extract_pdf

    totals = dict(published=0, failed=0)
    current = {}

    def publish(kind, code, payload, evidence):
        def writing():
            check()
            latest = gold.latest_revision(kind, code, utc_now())
            if latest is None or latest.pk != current[code].pk:
                raise ValueError('GOLD_ARCHIVE_SUPERSEDED')
        return gold.publish_revision(kind, code, payload, evidence, observed_at=utc_now(), write_guard=writing)

    run = SimpleNamespace(store=store, check=check, totals=totals, publish_revision=publish)
    for codes in gold.COMBINED_FEE_SHARES.values():
        for code in codes:
            current[code] = gold.latest_revision('FEE', code, utc_now())
    gold._reparse_combined_fees(run, current, extract_pdf)
    return totals


def _unique(rows):
    rows = list(rows.select_related('body'))
    if not rows or len({row.body_id for row in rows}) != 1:
        raise ValueError('ARCHIVE_MISSING_OR_AMBIGUOUS')
    row = rows[0]
    row.clean()
    return row


class _SummaryArchive:
    def __init__(self, result, store):
        self.result = result
        self.store = store
        self.documents = {}
        self.catalogues = []

    def get(self, request, *, guard):
        guard()
        urls = (request.url, request.url.replace('https://', 'http://', 1))
        document = request.kind == 'document'
        rows = SummaryEvidence.objects.filter(request_url__in=urls, kind='document' if document else 'catalog',
            captured_at__lte=self.result.completed_at, body__availability='PRESENT')
        # The live collector can share immutable PDFs. Catalogue pages must
        # belong to this attempt and match the entire dated request.
        if not document:
            rows = rows.filter(attempt=self.result.attempt)
        row = _unique(rows.order_by('captured_at', 'pk'))
        if document:
            self.documents[(urls[1], row.body_id)] = row
        else:
            self.catalogues.append(row)
        return PublicResponse(self.store.read(row.body_id), {'content-type': row.mime_type},
                              row.request_url, row.captured_at)


def _summary(result, store, check):
    result.clean()
    code = result.attempt.code
    archive = _SummaryArchive(result, store)
    payload, _ = collect_product_summary(code, client=archive, guard=check, observed_on=result.attempt.local_date)
    document = archive.documents[payload['source_url'], payload['body_sha256']]
    floor = packaged_publication_date(code)

    def save():
        check()
        now = utc_now()
        day = result.attempt.local_date
        history = SummaryAttempt.objects.filter(code=code)
        # Use the existing non-slot publication path. Never edit a failure,
        # claim a scheduler slot or mark monthly progress as checked.
        if (history.order_by('-claimed_at', '-id').first().pk != result.attempt_id
                or history.filter(local_date=day, slot_at=None).exists()
                or history.filter(local_date=day).count() >= 5
                or SummaryAttempt.objects.filter(claimed_at__gt=now).exists()):
            return 0
        if payload['publication_date'] < max(floor or '', latest_stored_publication_date(code) or ''):
            raise ValueError('EID_SUMMARY_CATALOG_REGRESSION')
        # Historical as-of time must agree with the dated catalogue. Only
        # the new result's completion time denotes when repair took place.
        observed = result.completed_at
        snapshot = Snapshot(code=code, document=document, payload=payload, observed_at=observed,
                            payload_hash=digest(payload))
        snapshot.full_clean()
        attempt = SummaryAttempt.objects.create(
            code=code, claimed_at=min(c.captured_at for c in archive.catalogues), local_date=day)
        for original in archive.catalogues:
            reference = SummaryEvidence.objects.create(attempt=attempt, kind='catalog', body=original.body,
                request_url=original.request_url, mime_type=original.mime_type, captured_at=original.captured_at)
            _pin_body(OWNER, 'EID_SUMMARY:' + str(reference.pk), original.body_id,
                      pin_class='SOURCE_VALIDATION', reason='Archived summary catalogue replay',
                      durable=True, group=uuid4())
        snapshot.save()
        SummaryResult.objects.create(attempt=attempt, status='SUCCEEDED', reason='EID_SUMMARY_PUBLISHED',
                                     snapshot=snapshot, completed_at=utc_now())
        return 1

    return run_short_write(save, operation='fund_summary_publish')


def _domestic(parent, period, evidence, catalogue, store, check, at):
    reports = returns.parse_report_catalogue(parent, store.read(catalogue.body_id),
                                             at.astimezone(returns.SHANGHAI).date())
    versions = [row for row in reports if row['period'] == period]
    if not versions:
        return 0
    selected = max(versions, key=lambda row: (row['publication_date'], int(row['instance_id'])))
    document = _unique(FundReturnEvidence.objects.filter(request_url=selected['source_url'],
                       body__availability='PRESENT', captured_at__lte=at))
    if evidence is not None and document.pk != evidence.pk:
        raise ValueError('FUND_RETURN_ARCHIVE_VERSION')
    check()
    parsed = returns.parse_domestic_report(parent, period, returns.extract_report_pdf(store.read(document.body_id)))
    expected = {key for key, row in share_scope().items() if row['parent_code'] == parent}
    if len(parsed) != len(expected) or {row['share_code'] for row in parsed} != expected:
        raise ValueError('FUND_RETURN_ARCHIVE_SHARES')
    count = 0
    for row in parsed:
        if row['nav_return_pct'] is None:
            continue
        payload = dict(nav_return_pct=row['nav_return_pct'], publication_date=selected['publication_date'],
                       reason=row['reason'])
        count += _accept('DOMESTIC', row['share_code'], period, payload, document, check)
    return count


def _accept(kind, identity, period, payload, evidence, check):
    # A historical failure cannot override a later correction or a
    # previously validated value. Check again under the publication lock.
    inputs = FundReturnInput.objects.filter(kind=kind, identity=identity, period=period)

    def superseded():
        if kind == 'FX':
            return inputs.exists()
        return (inputs.exclude(payload__nav_return_pct=None).exists()
                or inputs.filter(evidence__captured_at__gt=evidence.captured_at).exists())

    if superseded():
        return 0

    def writing():
        check()
        if superseded():
            raise ValueError('FUND_RETURN_ARCHIVE_SUPERSEDED')

    accept_input(kind, identity, period, payload, evidence, observed_at=utc_now(), write_guard=writing)
    return 1


def _comparison_due(index, period, at):
    bounds = period_bounds(period)
    inputs = FundReturnInput.objects.filter(
        Q(kind='FX', identity__in=(bounds['base'], bounds['end']))
        | Q(kind='BENCHMARK', identity=INDEX_TICKERS[index])
        | Q(kind='DOMESTIC', identity__in=list(share_scope(index))),
        period=period, observed_at__lte=at)
    snapshots = FundReturnComparison.objects.filter(index=index, period=period, observed_at__lte=at)
    latest = snapshots.order_by('-observed_at').values_list('observed_at', flat=True).first()
    if latest is not None:
        inputs = inputs.filter(observed_at__gt=latest)
    return inputs.exists()


def _return(result, store, check):
    result.clean()
    host, _, identity, period = result.attempt.request_key.split('/')
    evidence = result.evidence
    url = evidence.request_url
    kind = source_kind(url)
    if host not in ('eid.csrc.gov.cn', urlsplit(url).hostname):
        raise ValueError('FUND_RETURN_ARCHIVE_HOST')
    at = result.completed_at
    periods = returns.target_periods(result.attempt.slot_at)
    if (kind == 'CATALOG' and period != 'catalog') or (kind != 'CATALOG' and period not in periods):
        raise ValueError('FUND_RETURN_ARCHIVE_PERIOD')
    if kind in ('DOMESTIC', 'CATALOG'):
        detail = 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=' + catalog_data()['parents'][identity]['fund_id']
        if kind == 'CATALOG':
            if url != detail:
                raise ValueError('FUND_RETURN_ARCHIVE_CATALOG')
            catalogue = evidence
            evidence = None
        else:
            catalogue = _unique(FundReturnEvidence.objects.filter(
                request_url=detail, body__availability='PRESENT', fundreturnresult__status='SUCCEEDED',
                fundreturnresult__attempt__slot_at=result.attempt.slot_at, fundreturnresult__completed_at__lte=at))
            periods = (period,)
        indexes = {row['target_index'] for row in share_scope().values() if row['parent_code'] == identity}
    else:
        periods = (period,)
        bounds = period_bounds(period)
        if (kind == 'FX' and identity in (bounds['base'], bounds['end'])
                and url == returns.fx_url(identity)):
            payload = returns.parse_fx_endpoint(store.read(evidence.body_id), identity)
            indexes = INDEX_TICKERS
        elif (kind == 'BENCHMARK' and identity in INDEX_TICKERS.values()
              and url == returns.benchmark_url(identity, period)):
            payload = returns.benchmark_payload(identity, period, url, store.read(evidence.body_id), at.date())
            if payload['nav_return_pct'] is None:
                return 0
            indexes = [index for index, ticker in INDEX_TICKERS.items() if ticker == identity]
        else:
            raise ValueError('FUND_RETURN_ARCHIVE_BINDING')
    total = 0
    for target in periods:
        count = (_domestic(identity, target, evidence, catalogue, store, check, at)
                 if kind in ('DOMESTIC', 'CATALOG') else _accept(kind, identity, target, payload, evidence, check))
        for index in indexes:
            now = utc_now()
            if count or _comparison_due(index, target, now):
                publish_comparison(index, target, at=now, write_guard=check)
        total += count
    return total


def _replay(rows, recover, store, check):
    published = failed = 0
    seen = set()
    for result in rows.select_related('attempt').order_by('-completed_at', '-id').iterator(chunk_size=100):
        key = (result.attempt.code if isinstance(result, SummaryResult)
               else result.attempt.request_key.partition('/parse/')[2])
        if key in seen:
            continue
        seen.add(key)
        if result.status != 'FAILED':
            continue
        if isinstance(result, FundReturnResult) and (
                result.evidence_id is None or result.evidence.body.availability != 'PRESENT'):
            continue
        check()
        try:
            published += recover(result, store, check)
        except ERRORS as exc:
            check()
            record_failure('parse', exc)
            failed += 1
    return dict(published=published, failed=failed)


def replay_archived_parses(*, store, guard):
    """Recheck configured scopes at entry and inside each short write."""
    guard()
    output = {}
    for name, scope in (('dividend', dividend.dividend_fee_scope), ('gold', gold.gold_scope),
                        ('summaries', summaries), ('returns', returns.scope)):
        if not scope.enabled():
            continue
        check = _guard(scope, guard)
        check()
        if name == 'dividend':
            output[name] = dict(published=dividend._recover_archived_fees(store, check, check))
        elif name == 'gold':
            output[name] = _gold(store, check)
        elif name == 'summaries':
            output[name] = _replay(SummaryResult.objects.filter(completed_at__lte=utc_now()), _summary, store, check)
        else:
            rows = FundReturnResult.objects.filter(attempt__request_key__contains='/parse/',
                completed_at__lte=utc_now()).select_related('evidence__body')
            output[name] = _replay(rows, _return, store, check)
        check()
    return output


def _monitor_document(setting, parent, identity, item, store, guard, owners):
    from pam.jobs.models import SystemSetting
    from . import purchase_monitor_store as notices
    from .evidence import archive
    from .purchase_monitor_collection import _retained, _saved_notices
    from .purchase_monitor_scope import validate_catalogue

    reader = SimpleNamespace(store=store)
    body, evidence = _retained(reader, item.get('document'))
    raw, catalog = _retained(reader, item.get('catalogue'))
    if evidence is None or catalog is None:
        raise ValueError('PURCHASE_MONITOR_ARCHIVE_MISSING')
    day = notices._check_evidence(parent, evidence, catalog)
    rows = validate_catalogue(parent, notices._catalogue_page(raw, catalog), observed_on=day)
    row = next((r for r in rows if str(r['uploadInfoId']) == identity), None)
    if (not row or row['reportSendDate'] != item['published']
            or item.get('catalog_row_sha256', digest(row)) != digest(row)):
        raise ValueError('PURCHASE_MONITOR_ARCHIVE_MISMATCH')

    # A prior offline pass may already have published a still-pending V11
    # disclosure. Keep the original retry entry and avoid another observation.
    previous = _saved_notices(parent, [identity]).get(identity)
    if (previous and previous.payload['parser_version'] == notices.PARSER_VERSION
            and previous.payload['disposition'] == 'PENDING' and previous.evidence.body_id == evidence.body_id
            and previous.payload['catalog_row_sha256'] == digest(row)):
        return previous

    def reobserve():
        guard()
        return body, archive(evidence.source, store, body, fetched_at=utc_now(),
            mime_type=evidence.mime_type, request_path=evidence.request_path,
            parser_version=notices.RAW_PARSER, write_guard=guard)

    def commit(save):
        def write():
            guard()
            if not SystemSetting.objects.filter(pk=setting.pk, version=setting.version).exists():
                raise ValueError('PURCHASE_MONITOR_CHECK_CHANGED')
            current = _saved_notices(parent, [identity]).get(identity)
            if current and (current.evidence.body_id != evidence.body_id
                            or current.payload['catalog_row_sha256'] != digest(row)):
                raise ValueError('PURCHASE_MONITOR_ARCHIVE_SUPERSEDED')
            return save()
        return run_short_write(write)

    return notices.publish_notice(parent, body, row, evidence=evidence, catalog_evidence=catalog,
                                  owners=owners, reobserve=reobserve, commit=commit)


def replay_purchase_monitor_pending(*, store, guard):
    """Upgrade completed catalogue checks without moving their review timestamps."""
    from pam.jobs.models import SystemSetting
    from .purchase_monitor_collection import CHECK_PREFIX, PARSER_VERSION, _catalogue_outcome
    from .purchase_monitor_scope import universe
    from .purchase_monitor_store import UnrelatedUmbrella
    from .retention import OwnerRegistry

    guard()
    owners = OwnerRegistry()
    totals = dict(updated=0, resolved=0, pending=0, failed=0)
    for setting in SystemSetting.objects.filter(key__startswith=CHECK_PREFIX).order_by('key'):
        guard()
        parent = setting.key.removeprefix(CHECK_PREFIX)
        check = setting.value
        if (parent not in universe() or not isinstance(check, dict) or check.get('cursor')
                or check.get('status') not in ('CHECKED', 'CHECKED_WITH_PENDING_DOCUMENTS')):
            continue
        documents = check.get('pending_documents', {})
        if (not isinstance(documents, dict) or not documents and (
                check.get('pending_from') or check['status'] != 'CHECKED')
                or any(not isinstance(i, dict) or not isinstance(i.get('published'), str)
                       for i in documents.values())):
            totals['failed'] += 1
            continue
        if not documents:
            continue
        remaining = documents.copy()
        for identity, item in documents.items():
            guard()
            if item.get('parser_version') == PARSER_VERSION:
                continue
            try:
                saved = _monitor_document(setting, parent, identity, item, store, guard, owners)
            except UnrelatedUmbrella:
                remaining.pop(identity)
            except ERRORS:
                guard()
                totals['failed'] += 1
            else:
                if saved.payload['disposition'] in ('PARSED', 'IRRELEVANT'):
                    remaining.pop(identity)
        totals['pending'] += len(remaining)
        if remaining == documents:
            continue
        updated = _catalogue_outcome(check, remaining)
        # Every failed or unresolved document stays in remaining.
        if not remaining:
            updated['parser_version'] = PARSER_VERSION

        def sync():
            guard()
            return SystemSetting.objects.filter(pk=setting.pk, version=setting.version).update(
                value=updated, version=setting.version + 1, updated_at=utc_now())

        if run_short_write(sync):
            totals['updated'] += 1
            totals['resolved'] += len(documents) - len(remaining)
        else:
            totals['failed'] += 1
    guard()
    return totals
