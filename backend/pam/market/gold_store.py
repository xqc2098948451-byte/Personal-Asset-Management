"""Immutable public revisions and ORM-only bounded gold pool projections."""
from dataclasses import asdict
from datetime import date
from decimal import Decimal, localcontext
from urllib.parse import parse_qs, urlsplit
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from pam.core.values import require_utc, utc_now
from .fund_metadata_fields import MANAGER_PARSER_VERSION
from .fund_return_contracts import period_bounds, decimal, number_text
from .fund_return_store import digest, source_kind
from .gold_catalog import catalog, GROUPS, COMBINED_FEE_SHARES, COMBINED_FEE_VERSIONS

_archive_evidence=ContextVar('gold_archive_evidence',default=None)

@contextmanager
def archive_evidence_context(evidence):
    token=_archive_evidence.set(evidence)
    try:yield
    finally:_archive_evidence.reset(token)

def _base_evidence(identity):
    archive=_archive_evidence.get()
    if archive is not None:
        row=archive.get(UUID(identity).hex)
        if row is None:raise ValueError('GOLD_BENCHMARK_BASE_EVIDENCE')
        return row
    from .fund_return_models import FundReturnEvidence
    return FundReturnEvidence.objects.select_related('body').filter(pk=identity).first()


def profile_from_detail(parent, body, *, observed_on, legacy_manager=False):
    from .gold_nav import parse_detail
    result = parse_detail(parent, body, observed_on=observed_on, legacy_manager=legacy_manager, nav_codes=())
    if not legacy_manager:
        result['manager_parser_version'] = MANAGER_PARSER_VERSION
    result['shares'] = [{k: s[k] for k in ('code', 'share_name', 'classification')} for s in result['shares']]
    return result


def identity_from_summary(code, text, *, row):
    from .gold_collectors import summary_identities
    from .eid_fee_document import publication_date
    identity = catalog()['shares'].get(code)
    if (identity is None or (code, 'CNY') not in summary_identities(text)
            or row['fundCode'] != identity['parent_code'] or row['reportSendDate'] != publication_date(text)):
        raise ValueError('GOLD_CURRENCY_IDENTITY')
    return dict(profile_type='SHARE_IDENTITY', code=code, parent_code=identity['parent_code'],
                share_class=identity['share_class'], currency='CNY', source_type='SUMMARY',
                publication_date=row['reportSendDate'], catalog_row=row)


def identity_from_report(payload, text):
    import re
    from .fund_return_parsers import compact
    from .gold_returns import normalize_report_layout, unclassified_annual_report
    code = payload['share_code']
    identity = catalog()['shares'][code]
    normalized = compact(normalize_report_layout(text))
    if (payload['parent_code'], payload['share_class'], payload['currency']) != (
            identity['parent_code'], identity['share_class'], 'CNY'):
        return None
    base = identity['share_class'] == 'BASE'
    historical_single = (code in ('160719', '320013') and code == identity['parent_code']
                         and unclassified_annual_report(code, payload['period'], normalized))
    if base and not historical_single:
        # A single unclassified QDII share has no letter-class declaration.
        # Bind both labelled codes and explicit denomination, rather than
        # inferring CNY from the absence of a USD heading.
        parents = re.findall(r'基金主代码[:：]?([0-9]{6})(?![0-9])', normalized)
        shares = re.findall(r'基金交易代码[:：]?([0-9]{6})(?![0-9])', normalized)
        if (code != '160719' or parents != [identity['parent_code']] or shares != [code]
                or not re.search(r'本基金(?:份额以人民币计价|的?记账本位币为人民币)', normalized)):
            return None
    elif not historical_single and identity['group'] == 'gold_qdii':
        exact = set(re.findall(r'([ACDEFI])类人民币份额\(份额代码[:：]?([0-9]{6})\)', normalized))
        expected = (identity['share_class'], code)
        if expected not in exact or any(pair != expected and (pair[0] == expected[0] or pair[1] == code) for pair in exact):
            if exact or identity['parent_code'] != '164701' or payload['period'] != '2025Y':
                return None
            accounting = re.search(r'3\.1主要会计数据和财务指标金额单位:人民币元(.{0,18000}?)3\.2基金净值表现', normalized)
            if (accounting is None or compact(identity['share_name']) not in accounting[1]
                    or '期末基金份额净值' not in accounting[1] or not report_matches_summary_share(payload, text)):
                return None
    elif not historical_single and '单位:人民币元' not in normalized:
        return None
    if not _matches_report_performance(payload, normalized, identity, unclassified=historical_single):
        return None
    return dict(profile_type='SHARE_IDENTITY', code=code, parent_code=identity['parent_code'],
        share_class=identity['share_class'], currency='CNY', source_type='REPORT',
        publication_date=payload['publication_date'], report_period=payload['period'])


def _matches_report_performance(payload, normalized, identity, *, named_only=False, unclassified=False):
    import re
    from .fund_return_parsers import compact
    # A CNY identity note cannot authorize values under an unknown currency
    # heading. Bind the actual six-column row to a reviewed class heading.
    start = re.search(r'([23]\.2)\.1(?:本报告期)?(?:基金)?份额净值增长率', normalized)
    if start is None:
        return False
    end = normalized.find(start[1] + '.2', start.end())
    section = normalized[start.start():end] if end >= 0 else ''
    stages = list(re.finditer('阶段', section))
    period_stage = '过去一年' if payload['period'].endswith('Y') else '过去三个月'
    percent = r'([+\-]?[0-9]+(?:\.[0-9]+)?)%'
    page_header = None
    if payload['period'].endswith('Y') and identity['group'] != 'gold_qdii':
        fund_name = compact(catalog()['parents'][identity['parent_code']]['name'])
        title = re.escape(f"{fund_name}{payload['period'][:4]}年年度报告")
        share_name = re.escape(compact(identity['share_name']))
        page_header = re.compile(rf'({share_name}:?){title}第[1-9][0-9]{{0,2}}页共[1-9][0-9]{{0,2}}页$')
    for index, stage in enumerate(stages):
        heading = section[max(0, stage.start() - 180):stage.start()]
        if page_header is not None:
            # A continued table can place the next page's running header between the share label and 阶段.
            heading = page_header.sub(r'\1', heading)
        if named_only and re.search(r'美元|美钞|美汇|港币|港元|欧元|英镑|日元|外币|外汇|USD|HKD|EUR|GBP|JPY|CAD|AUD|SGD|CHF|NZD',
                                    heading, re.I):
            continue
        if identity['share_class'] == 'BASE' or unclassified:
            if (len(stages) != 1 or re.fullmatch(
                    r'[23]\.2\.1(?:本报告期)?(?:基金)?份额净值增长率'
                    r'(?:及其与同期业绩比较基准收益率的比较)?(?:人民币|CNY|RMB|[():：/、-])*',
                    section[:stage.start()]) is None):
                continue
        elif named_only:
            if not heading.endswith(compact(identity['share_name'])):
                continue
        else:
            labels = list(re.finditer(r'(?<![A-Za-z])([ACDEFI])(?![A-Za-z])', heading))
            if not labels or labels[-1][1] != identity['share_class']:
                continue
            suffix = heading[labels[-1].end():]
            domestic_heading = (identity['group'] != 'gold_qdii' and
                                heading.endswith(compact(identity['share_name']) + '净值表现'))
            if not domestic_heading and re.fullmatch(r'(?:类|份额|人民币|CNY|RMB|[():：/、-])*', suffix) is None:
                continue
        segment = section[stage.end():stages[index + 1].start() if index + 1 < len(stages) else len(section)]
        if payload['status'] != 'AVAILABLE' or any(
                Decimal(m[1]) == Decimal(payload['nav_return_pct']) and
                Decimal(m[3]) == Decimal(payload['benchmark_return_pct'])
                for m in re.finditer(period_stage + percent * 6, segment)):
            return True
    return False


def report_matches_summary_share(payload, text):
    """Match the report's codes and performance row before checking currency separately."""
    import re
    from .fund_return_parsers import compact
    from .gold_returns import normalize_report_layout
    shares = catalog()['shares']
    identity = shares[payload['share_code']]
    parent = identity['parent_code']
    if (identity['group'] != 'gold_qdii' or payload['status'] != 'AVAILABLE'
            or (payload['parent_code'], payload['share_class'], payload['currency']) != (parent, identity['share_class'], 'CNY')):
        return False
    normalized = compact(normalize_report_layout(text))
    # The opening product table establishes code order independently of the return table.
    header = normalized.split('份额净值增长率', 1)[0][:8000]
    if parent == '164701' and payload['period'] == '2025Y':
        # The contents page mentions the performance heading before the actual roster.
        roster = re.search(r'2\.1基金基本情况(?=基金(?:名称|简称))(.{1,2600}?)2\.2基金产品说明', normalized)
        if roster is not None:
            header = roster[1]
    if re.findall(r'基金主代码:?([0-9]{6})(?![0-9])', header) != [parent]:
        return False
    if identity['share_class'] == 'BASE':
        if '下属分级基金' in header or '下属基金的交易代码' in header:
            return False
        trade_codes = re.findall(r'基金交易代码:?([0-9]{6})(?![0-9])', header)
        if trade_codes not in ([], [parent]) or re.search(r'(?:美元|港币|USD|HKD)计价', header, re.I):
            return False
    else:
        classes = sorted((s['share_class'], c, compact(s['share_name'])) for c, s in shares.items() if s['parent_code'] == parent)
        if [label for label, _, _ in classes] != ['A', 'C']:
            return False
        names = ''.join(re.escape(name) for _, _, name in classes)
        codes = ''.join(code for _, code, _ in classes)
        pattern = (r'下属分级基金的基金简称:?' + names + r'(?:下属分级基金(?:的)?场内简称黄金LOF-)?'
                   r'下属分级基金的交易代码:?' + codes + r'报告期末下属分级基金的份额总额')
        if header.count('下属分级基金的交易代码') != 1 or re.search(pattern, header) is None:
            return False
    return _matches_report_performance(payload, normalized, identity, named_only=True)


def verified_summary_for_report(payload, text, read_body, *, at, texts=None):
    """Corroborate a report's unlabelled currency with an exact earlier official summary."""
    from django.core.exceptions import ValidationError
    if not report_matches_summary_share(payload, text):
        return None
    summary = summary_revision_for_report(payload, at)
    if summary is None:
        return None
    try:
        replay_revision(summary, read_body, texts=texts)
    except (ValidationError, ValueError, KeyError, TypeError, OSError):
        return None
    return summary


def summary_revision_for_report(payload, at):
    from .gold_data_models import GoldFundDataRevision
    candidates = GoldFundDataRevision.objects.filter(kind='PROFILE', key='share:' + payload['share_code'],
        payload__source_type='SUMMARY', payload__publication_date__lte=payload['publication_date'], observed_at__lte=at)
    current = candidates.select_related('evidence__body').order_by('-payload__publication_date', '-observed_at', '-id').first()
    if (current is None or current.evidence.body.availability != 'PRESENT' or candidates.filter(
            payload__publication_date=current.payload['publication_date']).exclude(payload=current.payload).exists()):
        return None
    return current


def currency_verified(code, *, at):
    return latest_revision('PROFILE', 'share:' + code, at) is not None


def revision_hash(kind, key, payload, evidence):
    """Original v1 raw-bound digest, retained for immutable historical rows."""
    return digest(dict(kind=kind, key=key, payload=payload, body=evidence.body_id, url=evidence.request_url))


def business_hash(kind, key, payload):
    return digest(dict(kind=kind, key=key, payload=payload))


def _event_hash(row):
    # A -> B -> A is a new business transition even if its original bytes are
    # identical to the first A. No prior hash, evidence FK or payload is edited.
    return digest(dict(schema='gold-revision-event-v2', id=str(row.pk),
        observed_at=row.observed_at.isoformat(), kind=row.kind, key=row.key,
        payload=row.payload, body=row.evidence.body_id, url=row.evidence.request_url))


def validate_revision(row):
    require_utc(row.observed_at)
    row.evidence.clean()
    if row.observed_at < row.evidence.captured_at:
        raise ValueError('GOLD_REVISION_TIME')
    scope, p = catalog(), row.payload
    source = source_kind(row.evidence.request_url)
    if row.kind == 'PROFILE' and p.get('profile_type') == 'SHARE_IDENTITY':
        identity = scope['shares'].get(p['code'])
        fields = {'profile_type', 'code', 'parent_code', 'share_class', 'currency', 'source_type', 'publication_date'}
        if (identity is None or row.key != 'share:' + p['code'] or source != 'DOMESTIC'
                or (p['parent_code'], p['share_class'], p['currency']) != (identity['parent_code'], identity['share_class'], 'CNY')
                or date.fromisoformat(p['publication_date']) > row.observed_at.date()):
            raise ValueError('GOLD_SHARE_CURRENCY_PROFILE')
        if p['source_type'] == 'SUMMARY':
            entry = p['catalog_row']
            if (set(p) != fields | {'catalog_row'} or entry['fundCode'] != identity['parent_code']
                    or entry['reportSendDate'] != p['publication_date']
                    or row.evidence.request_url != 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=' + str(entry['uploadInfoId'])):
                raise ValueError('GOLD_SUMMARY_IDENTITY_PROFILE')
        elif p['source_type'] == 'REPORT':
            if set(p) != fields | {'report_period'} or period_bounds(p['report_period'])['end'] > p['publication_date']:
                raise ValueError('GOLD_REPORT_IDENTITY_PROFILE')
        else:
            raise ValueError('GOLD_IDENTITY_SOURCE_TYPE')
    elif row.kind == 'PROFILE':
        fields = {'parent_code', 'eid_fund_id', 'fund_name', 'manager_name', 'shares'}
        if (row.key not in scope['parents'] or source != 'CATALOG'
                or set(p) not in (fields, fields | {'manager_parser_version'})
                or ('manager_parser_version' in p and p['manager_parser_version'] != MANAGER_PARSER_VERSION)
                or p['parent_code'] != row.key or p['eid_fund_id'] != scope['parents'][row.key]['eid_fund_id']
                or parse_qs(urlsplit(row.evidence.request_url).query) != {'fundId': [p['eid_fund_id']]}
                or type(p['fund_name']) is not str or not 0 < len(p['fund_name']) <= 512
                or p['manager_name'] is not None and (type(p['manager_name']) is not str or not 0 < len(p['manager_name']) <= 256)):
            raise ValueError('GOLD_PROFILE_IDENTITY')
        expected = {c: s for c, s in scope['shares'].items() if s['parent_code'] == row.key}
        if {s['code'] for s in p['shares']} != set(expected) or len(p['shares']) != len(expected):
            raise ValueError('GOLD_PROFILE_SHARES')
        for share in p['shares']:
            identity = expected[share['code']]
            if (set(share) != {'code', 'share_name', 'classification'}
                    or share['classification'] != identity['classification']
                    or type(share['share_name']) is not str or not share['share_name']
                    or any(v in share['share_name'] for v in ('美元', 'USD', '港币', 'HKD'))
                    or identity['share_class'] != 'BASE' and not share['share_name'].endswith(identity['share_class'])):
                raise ValueError('GOLD_PROFILE_SHARE')
    elif row.kind == 'FEE':
        allowed = {'comprehensive_rate', 'reason', 'publication_date', 'document_url', 'document_sha256',
                   'legal_fee_excerpt', 'catalog_row', 'management_fee', 'custody_fee', 'sales_service_fee'}
        required = allowed - {'management_fee', 'custody_fee', 'sales_service_fee'}
        allowed.add('comprehensive_parser_version')
        if (row.key not in scope['shares'] or source != 'DOMESTIC' or not required <= set(p) <= allowed
                or ('comprehensive_parser_version' in p and (
                    p['comprehensive_parser_version'] not in COMBINED_FEE_VERSIONS or
                    row.key not in COMBINED_FEE_SHARES.get(scope['shares'][row.key]['parent_code'], ())))
                or p['catalog_row']['fundCode'] != scope['shares'][row.key]['parent_code']
                or p['document_sha256'] != row.evidence.body_id or p['document_url'] != row.evidence.request_url
                or date.fromisoformat(p['publication_date']) > row.observed_at.date()
                or p['publication_date'] != p['catalog_row']['reportSendDate']
                or p['document_url'] != 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=' + str(p['catalog_row']['uploadInfoId'])
                or (p['comprehensive_rate'] is None) != (p['reason'] is not None)
                or p['legal_fee_excerpt'] is not None and (type(p['legal_fee_excerpt']) is not str or len(p['legal_fee_excerpt']) > 20000)):
            raise ValueError('GOLD_FEE_IDENTITY')
        for field in ('comprehensive_rate', 'management_fee', 'custody_fee', 'sales_service_fee'):
            if p.get(field) is not None:
                decimal(p[field], lower=Decimal(0), upper=Decimal(100))
    elif row.kind == 'RETURN':
        from .gold_returns import make_return_payload
        metadata = {k: p[k] for k in ('benchmark_name', 'benchmark_version', 'benchmark_changed', 'benchmark_change_note')}
        expected = make_return_payload(p, p['publication_date'], metadata)
        if (source != 'DOMESTIC' or p != expected or row.key != p['share_code'] + ':' + p['period']
                or date.fromisoformat(p['publication_date']) > row.observed_at.date()):
            raise ValueError('GOLD_RETURN_PAYLOAD')
    elif row.kind == 'BENCHMARK':
        from .gold_returns import benchmark_payload, history_url
        from .fund_return_models import FundReturnEvidence
        payload = benchmark_payload(p['period'], **{k: p[k] for k in ('base_date', 'base_value', 'end_date', 'end_value')})
        bounds = period_bounds(p['period'])
        end = date.fromisoformat(bounds['end'])
        start = date.fromisoformat(bounds['start'])
        from datetime import timedelta
        base = _base_evidence(p['base_evidence_id'])
        if base is None:
            raise ValueError('GOLD_BENCHMARK_BASE_EVIDENCE')
        base.clean()
        if (set(p) != set(payload) | {'base_evidence_id'} or {k: p[k] for k in payload} != payload
                or row.key != 'Au99.99:' + p['period'] or source != 'GOLD_BENCHMARK'
                or row.evidence.request_url != history_url(end - timedelta(days=14), end)
                or base.request_url != history_url(start - timedelta(days=14), start - timedelta(days=1))
                or base.captured_at > row.observed_at or end > row.observed_at.date()):
            raise ValueError('GOLD_BENCHMARK_IDENTITY')
    else:
        raise ValueError('GOLD_REVISION_KIND')
    if row.payload_hash not in (revision_hash(row.kind, row.key, p, row.evidence), _event_hash(row)):
        raise ValueError('GOLD_REVISION_HASH')


def prepare_revision(kind, key, payload, evidence, *, observed_at):
    from .gold_data_models import GoldFundDataRevision
    row = GoldFundDataRevision(kind=kind, key=key, payload=payload, evidence=evidence, observed_at=observed_at)
    row.payload_hash = _event_hash(row)
    row.clean()
    return row


def publish_revision(kind, key, payload, evidence, *, observed_at, write_guard=lambda: None):
    from pam.core.transactions import run_short_write
    row = prepare_revision(kind, key, payload, evidence, observed_at=observed_at)
    def save():
        write_guard()
        existing = latest_revision(kind, key, observed_at)
        if existing is not None and business_hash(kind, key, existing.payload) == business_hash(kind, key, payload):
            return existing
        row.save()
        return row
    return run_short_write(save)


def latest_revision(kind, key, at):
    from .gold_data_models import GoldFundDataRevision
    require_utc(at)
    rows = GoldFundDataRevision.objects.filter(kind=kind, key=key, observed_at__lte=at).select_related('evidence__body')
    ordering = ('-payload__publication_date', '-observed_at', '-id') if kind in ('FEE', 'RETURN') else ('-observed_at', '-id')
    row = rows.order_by(*ordering).first()
    if row:
        row.clean()
    return row


def fee_check_timestamp(row):
    # Reinterpreting archived bytes can correct a fee without checking the source today.
    if row.payload.get('comprehensive_parser_version') in COMBINED_FEE_VERSIONS:
        return row.evidence.captured_at
    return row.observed_at


def replay_revision(row, read_body, *, texts=None):
    """Gold-only original verification, also reusable by archive-local restore."""
    from hashlib import sha256
    from zoneinfo import ZoneInfo
    from .fund_return_parsers import extract_report_pdf
    from .fund_announcements import extract_pdf
    from .gold_collectors import parse_fee
    from .gold_returns import parse_report, benchmark_payload, parse_history_endpoint
    row.clean()
    texts = {} if texts is None else texts
    evidence = row.evidence
    body = read_body(evidence.body_id)
    if sha256(body).hexdigest() != evidence.body_id:
        raise ValueError('GOLD_ORIGINAL_HASH')
    observed_on = evidence.captured_at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    def text(report=False):
        key = (evidence.body_id, report)
        if key not in texts:
            texts[key] = (extract_report_pdf if report else extract_pdf)(body)
        return texts[key]
    p = row.payload
    if row.kind == 'PROFILE' and p.get('profile_type') == 'SHARE_IDENTITY':
        if p['source_type'] == 'SUMMARY':
            expected = identity_from_summary(p['code'], text(), row=p['catalog_row'])
        else:
            report_text = text(True)
            values = parse_report(p['parent_code'], p['report_period'], report_text, publication_date=p['publication_date'])
            expected = identity_from_report(next(v for v in values if v['share_code'] == p['code']), report_text)
    elif row.kind == 'PROFILE':
        expected = profile_from_detail(row.key, body, observed_on=observed_on,
            legacy_manager='manager_parser_version' not in p)
    elif row.kind == 'FEE':
        expected = parse_fee(row.key, text(), row=p['catalog_row'], body_sha256=evidence.body_id,
                             legacy_combined_rate='comprehensive_parser_version' not in p,
                             parser_version=p.get('comprehensive_parser_version'))
    elif row.kind == 'RETURN':
        # Old immutable rows used the missing-period reason for unmatched
        # tables. Replay that exact historical encoding while still checking
        # all original fields and distinguishing truly ambiguous tables.
        values = parse_report(p['parent_code'], p['period'], text(True), publication_date=p['publication_date'],
            _legacy_missing_reason=p['status'] == 'PENDING' and p['reason'] == 'FULL_PERIOD_RETURN_MISSING')
        expected = next(v for v in values if v['share_code'] == p['share_code'])
    elif row.kind == 'BENCHMARK':
        from .fund_return_models import FundReturnEvidence
        base = _base_evidence(p['base_evidence_id'])
        base_body = read_body(base.body_id)
        if sha256(base_body).hexdigest() != base.body_id:
            raise ValueError('GOLD_ORIGINAL_BASE_HASH')
        bounds = period_bounds(p['period'])
        first = parse_history_endpoint(base_body, target=date.fromisoformat(bounds['start']), before=True, captured_at=base.captured_at)
        last = parse_history_endpoint(body, target=date.fromisoformat(bounds['end']), captured_at=evidence.captured_at)
        expected = benchmark_payload(p['period'], base_date=first['date'], base_value=first['value'], end_date=last['date'], end_value=last['value'])
        expected['base_evidence_id'] = str(base.pk)
    else:
        raise ValueError('GOLD_ORIGINAL_KIND')
    if expected != p:
        raise ValueError('GOLD_ORIGINAL_PAYLOAD_DIFFERS')
    return expected


def _source(row):
    return dict(url=row.evidence.request_url, captured_at=row.evidence.captured_at.isoformat(),
                observed_at=row.observed_at.isoformat(), revision_id=str(row.pk), body_sha256=row.evidence.body_id) if row else None


def benchmark_requests(period):
    from datetime import timedelta
    from hashlib import sha256
    from .gold_returns import history_url

    bounds = period_bounds(period)
    for field in ('start', 'end'):
        target = date.fromisoformat(bounds[field])
        before = field == 'start'
        last = target - timedelta(days=1) if before else target
        url = history_url(target - timedelta(days=14), last)
        yield target, before, url, 'gold-benchmark/history/Au99.99/' + sha256(url.encode()).hexdigest()


def pool(kind: str, *, at=None, include_fee_checks=False, owner_id=None) -> dict:
    """Read-only pool with the daily NAV scope for the requesting book."""
    from .gold_data_models import GoldFundDataRevision
    from .models import MarketSource, Observation
    from .fund_return_models import FundReturnAttempt, FundReturnResult
    from .daily_reference_store import SHANGHAI
    from .gold_nav import resolve_contract
    at = utc_now() if at is None else at
    require_utc(at)
    if kind not in ('quarter', 'annual'):
        raise ValueError('GOLD_POOL_KIND')
    scope = catalog()
    from .nav_collection_scope import read_nav_codes, nav_mode
    active = read_nav_codes(at=at, owner_id=owner_id)
    records = list(GoldFundDataRevision.objects.filter(observed_at__lte=at).select_related('evidence__body').order_by('-observed_at', '-id'))
    periods = dict(quarter=None, annual=None)
    for row in records:
        row.clean()
        if row.kind == 'RETURN' and row.payload['status'] == 'AVAILABLE':
            period = row.payload['period']
            target = 'annual' if period.endswith('Y') else 'quarter'
            if periods[target] is None or period_bounds(period)['end'] > periods[target]['end']:
                periods[target] = dict(period=period, **period_bounds(period))
    selected = periods[kind]['period'] if periods[kind] else None
    profiles, fees, benchmarks, returns = {}, {}, {}, {}
    for row in records:
        if row.kind == 'PROFILE':
            profiles.setdefault(row.key, row)
        elif row.kind == 'FEE':
            previous = fees.get(row.key)
            if previous is None or row.payload['publication_date'] > previous.payload['publication_date']:
                fees[row.key] = row
        elif row.kind == 'BENCHMARK':
            benchmarks.setdefault(row.key, row)
        elif row.kind == 'RETURN' and row.payload['period'] == selected:
            returns.setdefault(row.payload['share_code'], []).append(row)
    contracts = {code: resolve_contract(code) for code in scope['shares']}
    sources = {(s.identifier, s.version): s for s in MarketSource.objects.filter(identifier__in=[c.spec.identifier for c in contracts.values()])}
    fee_failures, fee_checks, report_checks = {}, {}, {}
    benchmark_checks = {}
    benchmark_keys = {key for _, _, _, key in benchmark_requests(selected)} if selected else set()
    share_failures = {}
    for terminal in FundReturnResult.objects.filter(attempt__request_key__startswith='gold-',
            completed_at__lte=at).select_related('attempt', 'evidence').order_by('-completed_at', '-id'):
        key = terminal.attempt.request_key
        if key.startswith('gold-fee/'):
            parts = key.split('/')
            parent = parts[2]
            if terminal.status == 'FAILED':
                if (parts[1] in ('share', 'document') and len(parts) >= 4
                        and scope['shares'].get(parts[-1], {}).get('parent_code') == parent):
                    share_failures.setdefault(parts[-1], terminal.completed_at)
                elif parts[1] == 'summary':
                    fee_failures.setdefault(parent, terminal.completed_at)
            elif terminal.evidence_id and terminal.reason == 'FUND_RETURN_GOLD_FEE_PARSED':
                fee_checks.setdefault(terminal.evidence_id, terminal.completed_at)
        elif key.startswith('gold-report/report/'):
            report_checks.setdefault(key.split('/')[2], terminal)
        elif key in benchmark_keys and terminal.reason != 'FUND_RETURN_GOLD_BENCHMARK_BUDGET_PENDING':
            benchmark_checks.setdefault(key, terminal.status)
    period_checks = {}
    for attempt in FundReturnAttempt.objects.filter(request_key__startswith='gold-report/period/',
            claimed_at__lte=at).select_related('fundreturnresult').order_by('-claimed_at', '-id'):
        parts = attempt.request_key.split('/')
        check_key = (parts[2], parts[3])
        if check_key in period_checks:
            continue
        terminal = getattr(attempt, 'fundreturnresult', None)
        # A claim with an instance ID proves discovery; absence of a terminal
        # means pending work, never proof that no report was disclosed.
        reason = (terminal.reason.removeprefix('FUND_RETURN_GOLD_') if terminal and terminal.completed_at <= at else
                  'REPORT_DOCUMENT_PENDING' if parts[4] != 'none' else 'OFFICIAL_REPORT_NOT_COLLECTED')
        period_checks[check_key] = (attempt.claimed_at, reason)
    rows = []
    for code, identity in sorted(scope['shares'].items()):
        profile = profiles.get(identity['parent_code'])
        identity_profile = profiles.get('share:' + code)
        names = {s['code']: s['share_name'] for s in profile.payload['shares']} if profile else {}
        candidates = returns.get(code, [])
        published = max((r.payload['publication_date'] for r in candidates), default=None)
        latest = [r for r in candidates if r.payload['publication_date'] == published]
        # Immutable corrections supersede earlier observations. Simultaneous
        # contradictory observations cannot be ordered by a random UUID.
        if latest:
            latest = [r for r in latest if r.observed_at == latest[0].observed_at]
        conflict = len({digest(r.payload) for r in latest}) > 1
        report = latest[0] if latest and not conflict else None
        payload = report.payload if report else None
        checked = report_checks.get(identity['parent_code'])
        period_check = period_checks.get((identity['parent_code'], selected))
        if period_check and (checked is None or period_check[0] >= checked.completed_at):
            missing_reason = period_check[1]
            if missing_reason in ('REPORT_PARSED', 'REPORT_INCOMPLETE'):
                missing_reason = 'FULL_PERIOD_RETURN_MISSING'
        else:
            missing_reason = 'LATEST_REPORT_CHECK_FAILED' if checked and checked.status == 'FAILED' else 'OFFICIAL_REPORT_NOT_COLLECTED'
        reason = ('REPORT_CONFLICT' if conflict else payload['reason'] if payload else
                  'NO_COMPLETE_PERIOD_REPORT' if selected is None else missing_reason)
        report_column = dict(status='AVAILABLE' if payload and payload['status'] == 'AVAILABLE' else 'PENDING',
            deviation_pp=payload['deviation_pp'] if payload else None,
            benchmark_return_pct=payload['benchmark_return_pct'] if payload else None,
            benchmark_name=payload['benchmark_name'] if payload else None,
            benchmark_version=payload['benchmark_version'] if payload else None,
            benchmark_changed=payload['benchmark_changed'] if payload else None,
            benchmark_change_note=payload['benchmark_change_note'] if payload else None,
            reason=reason, source=_source(report))
        benchmark = benchmarks.get('Au99.99:' + selected) if selected else None
        common_reason = reason if reason else ('AU9999_HISTORY_CHECK_FAILED' if 'FAILED' in benchmark_checks.values() else
            'AU9999_HISTORY_NOT_COLLECTED') if benchmark is None else None
        relative = None
        if common_reason is None:
            with localcontext() as ctx:
                ctx.prec = 40
                relative = number_text(Decimal(payload['nav_return_pct']) - Decimal(benchmark.payload['return_pct']))
        common = dict(status='AVAILABLE' if common_reason is None else 'PENDING', deviation_pp=relative,
            benchmark_return_pct=benchmark.payload['return_pct'] if benchmark else None,
            benchmark_name='上金所Au99.99人民币收盘', reason=common_reason,
            endpoints=benchmark.payload if benchmark else None, source=_source(benchmark))
        contract = contracts[code]
        source = sources.get((contract.spec.identifier, contract.spec.version))
        nav, nav_reason = None, 'OFFICIAL_NAV_NOT_COLLECTED'
        if source:
            expected = asdict(contract.spec)
            expected['paths'], expected['mime_types'] = list(expected['paths']), list(expected['mime_types'])
            candidates = list(Observation.objects.filter(source=source, semantic_key=contract.key,
                evidence__fetched_at__lte=at).select_related('evidence').order_by('-as_of_date', '-id')) if source.spec == expected else []
            if candidates:
                newest = [o for o in candidates if o.as_of_date == candidates[0].as_of_date]
                superseded = {o.previous_identity for o in newest if o.previous_identity}
                current = [o for o in newest if o.pk not in superseded]
                if len({o.payload_hash for o in current}) == 1:
                    o = current[0]
                    o.clean()
                    nav = dict(unit_nav=o.payload['unit_nav'], cumulative_nav=o.payload.get('cumulative_nav'),
                        as_of_date=o.as_of_date.isoformat(), currency='CNY', source_url='https://' + contract.spec.host + o.evidence.request_path,
                        observed_at=o.evidence.fetched_at.isoformat(), observation_id=str(o.pk))
                    nav_reason = None
                else:
                    nav_reason = 'NAV_CONFLICT'
        nav_status = 'ACCEPTED' if nav else 'CONFLICT' if nav_reason == 'NAV_CONFLICT' else 'MISSING'
        if nav_status == 'MISSING' and code not in active:
            nav_reason = 'ON_DEMAND_NOT_HELD'
        fee = fees.get(code)
        # An unbound catalogue/transport failure cannot revoke a verified sibling.
        failed_at = share_failures.get(code)
        if not fee and not failed_at:
            failed_at = fee_failures.get(identity['parent_code'])
        checked_at = max(fee_check_timestamp(fee), fee_checks.get(fee.evidence_id, fee_check_timestamp(fee))) if fee else None
        fee_failed = failed_at is not None and (checked_at is None or failed_at > checked_at)
        fee_payload = dict(fee.payload, source=_source(fee)) if fee else None
        if fee_failed and fee_payload:
            fee_payload.update(comprehensive_rate=None, reason='LATEST_SUMMARY_CHECK_FAILED')
            for field in ('management_fee', 'custody_fee', 'sales_service_fee'):
                fee_payload[field] = None
        rows.append(dict(code=code, name=names.get(code, identity['share_name']),
            manager=profile.payload['manager_name'] if profile else None, parent_code=identity['parent_code'],
            share_class=identity['share_class'], currency='CNY', group=identity['group'],
            profile_status='ACCEPTED' if profile and identity_profile else 'PENDING_CURRENCY' if profile else 'MISSING', profile_source=_source(profile),
            identity_status='VERIFIED' if identity_profile else 'PENDING', identity_source=_source(identity_profile),
            identity_reason=None if identity_profile else 'CURRENCY_EVIDENCE_NOT_COLLECTED',
            nav=nav, nav_reason=nav_reason, nav_status=nav_status,
            nav_collection_mode=nav_mode(code, active), fees=fee_payload,
            **({'verified_fee_month':checked_at.astimezone(SHANGHAI).strftime('%Y-%m') if checked_at else None}
               if include_fee_checks else {}),
            fee_reason='LATEST_SUMMARY_CHECK_FAILED' if fee_failed else fee.payload['reason'] if fee else 'OFFICIAL_FEE_NOT_COLLECTED',
            comparison=dict(period=selected, publication_date=published,
                nav_return_pct=payload['nav_return_pct'] if payload else None, unit='PERCENTAGE_POINT',
                report=report_column, common=common)))
    return dict(schema_version='gold-fund-pool-v1', groups=[dict(key=k, name=v) for k, v in GROUPS.items()],
                periods=periods, selected_kind=kind, rows=rows)
