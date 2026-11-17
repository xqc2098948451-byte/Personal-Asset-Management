"""Source-bound revisions with no fallback to a dated research snapshot."""
from datetime import date, timedelta
from decimal import Decimal, localcontext
from urllib.parse import parse_qs, urlsplit

from pam.core.values import require_utc
from .dividend_catalog import identity_scope
from .fund_metadata_fields import MANAGER_PARSER_VERSION, manager_name
from .fund_return_store import digest, source_kind


def profile_from_detail(parent, body, *, observed_on, legacy_manager=False):
    from .dividend_live_nav import catalog, parse_detail, exact_navs
    identity = catalog()['parents'][parent]
    # Verify exact approved share identities; display names may change.
    exact_navs(parent, body, observed_on=observed_on)
    value = parse_detail(body, parent=parent, fund_id=identity['eid_fund_id'], observed_on=observed_on)
    value['manager_name'] = manager_name(body, legacy=legacy_manager)
    if not legacy_manager:
        value['manager_parser_version'] = MANAGER_PARSER_VERSION
    expected = {code for code, row in catalog()['shares'].items() if row['parent_code'] == parent}
    value['unadmitted_share_codes'] = sorted(s['code'] for s in value['shares'] if s['code'] not in expected)
    value['shares'] = [{k: s[k] for k in ('code', 'share_name', 'classification')}
                       for s in value['shares'] if s['code'] in expected]
    return value


def revision_hash(kind, key, payload, evidence):
    return digest(dict(kind=kind, key=key, payload=payload,
                       body=evidence.body_id, url=evidence.request_url))


def validate_revision(row):
    require_utc(row.observed_at)
    row.evidence.clean()
    if row.observed_at < row.evidence.captured_at:
        raise ValueError('DIVIDEND_DATA_TIME')
    data = identity_scope()
    p = row.payload
    kind = source_kind(row.evidence.request_url)
    if row.kind == 'PROFILE':
        fields = {'parent_code', 'eid_fund_id', 'fund_name', 'shares', 'unadmitted_share_codes'}
        manager_fields = fields | {'manager_name'}
        if (kind != 'CATALOG' or row.key not in data['parents']
                or p['parent_code'] != row.key
                or p['eid_fund_id'] != data['parents'][row.key]['eid_fund_id']
                or parse_qs(urlsplit(row.evidence.request_url).query) != {'fundId': [p['eid_fund_id']]}
                or set(p) not in (fields, manager_fields, manager_fields | {'manager_parser_version'})
                or ('manager_parser_version' in p and p['manager_parser_version'] != MANAGER_PARSER_VERSION)
                or p.get('manager_name') is not None and
                    (type(p['manager_name']) is not str or not p['manager_name'].strip() or len(p['manager_name'])>256)
                or not p['fund_name']):
            raise ValueError('DIVIDEND_PROFILE_IDENTITY')
        expected = {code for code, s in data['shares'].items() if s['parent_code'] == row.key}
        if {s['code'] for s in p['shares']} != expected or len(p['shares']) != len(expected):
            raise ValueError('DIVIDEND_PROFILE_SCOPE')
        for s in p['shares']:
            if set(s) != {'code', 'share_name', 'classification'} or not s['share_name'].endswith(data['shares'][s['code']]['share_class']):
                raise ValueError('DIVIDEND_PROFILE_SHARE')
    elif row.kind == 'FEE':
        from .dividend_fee_parser import COMPREHENSIVE_PARSER_VERSIONS
        if (kind != 'DOMESTIC' or row.key not in data['shares']
                or p['catalog_row']['fundCode'] != data['shares'][row.key]['parent_code']
                or p['document_sha256'] != row.evidence.body_id
                or p['document_url'] != row.evidence.request_url
                or date.fromisoformat(p['publication_date']) > row.observed_at.date()
                or 'comprehensive_parser_version' in p and p['comprehensive_parser_version'] not in COMPREHENSIVE_PARSER_VERSIONS):
            raise ValueError('DIVIDEND_FEE_EVIDENCE')
        for field in ('comprehensive_rate', 'management_fee', 'custody_fee', 'sales_service_fee'):
            value = p.get(field)
            if value is not None and (type(value) is not str or not Decimal(value).is_finite()
                                      or not Decimal(0) <= Decimal(value) <= Decimal(100)):
                raise ValueError('DIVIDEND_FEE_RANGE')
        if (p['comprehensive_rate'] is None) != (p['reason'] is not None):
            raise ValueError('DIVIDEND_FEE_REASON')
    elif row.kind == 'BENCHMARK':
        from .dividend_benchmarks import approved_codes, history_url
        from .fund_return_contracts import period_bounds, decimal, number_text
        bounds = period_bounds(p['period'])
        if (kind != 'DIVIDEND_BENCHMARK' or p['code'] not in approved_codes()
                or row.key != p['code'] + ':' + p['period']
                or p['currency'] != 'CNY' or p['return_type'] != 'GROSS_TOTAL_RETURN'
                or row.evidence.request_url != history_url(p['code'], p['period'])):
            raise ValueError('DIVIDEND_BENCHMARK_IDENTITY')
        for actual, limit in ((p['base_date'], bounds['base']), (p['end_date'], bounds['end'])):
            days = (date.fromisoformat(limit) - date.fromisoformat(actual)).days
            if not 0 <= days <= 14 or date.fromisoformat(limit) > row.observed_at.date():
                raise ValueError('DIVIDEND_BENCHMARK_ENDPOINT')
        first = decimal(p['base_value'], lower=Decimal('0.0000000001'), upper=Decimal('1e12'))
        last = decimal(p['end_value'], lower=Decimal('0.0000000001'), upper=Decimal('1e12'))
        with localcontext() as context:
            context.prec = 40
            expected = (last / first - 1) * 100
        if Decimal(p['return_pct']) != expected:
            raise ValueError('DIVIDEND_BENCHMARK_CALCULATION')
    else:
        raise ValueError('DIVIDEND_DATA_KIND')
    if row.payload_hash != revision_hash(row.kind, row.key, p, row.evidence):
        raise ValueError('DIVIDEND_DATA_HASH')


def publish_revision(kind, key, payload, evidence, *, observed_at, write_guard=lambda: None, _commit=None):
    from pam.core.transactions import run_short_write
    from .dividend_data_models import DividendDataRevision
    fields = dict(kind=kind, key=key, payload=payload, evidence=evidence,
        payload_hash=revision_hash(kind, key, payload, evidence), observed_at=observed_at)
    DividendDataRevision(**fields).clean()
    def save():
        write_guard()
        existing = DividendDataRevision.objects.filter(payload_hash=fields['payload_hash']).first()
        if existing is not None:
            return existing
        # A rolled-back save can leave a model instance marked as persisted.
        return DividendDataRevision.objects.create(**fields)
    return (_commit or run_short_write)(save)


def latest_revision(kind, key, at):
    from .dividend_data_models import DividendDataRevision
    require_utc(at)
    rows = DividendDataRevision.objects.filter(kind=kind, key=key, observed_at__lte=at).select_related('evidence__body')
    # Product summaries use publication order, not arrival order.
    ordering = ('-payload__publication_date', '-observed_at', '-id') if kind == 'FEE' else ('-observed_at', '-id')
    row = rows.order_by(*ordering).first()
    if row is not None:
        row.clean()
    return row


def current_fee_payloads(at, *, reasons=None):
    """Last good evidence remains history; a later failed summary is not current verification."""
    from .dividend_data_models import DividendDataRevision
    from .fund_return_models import FundReturnResult
    require_utc(at)
    scope = identity_scope()['shares']
    selected, failures, confirmed = {}, {}, {}
    for row in DividendDataRevision.objects.filter(kind='FEE', observed_at__lte=at).select_related(
            'evidence__body').order_by('-payload__publication_date', '-observed_at', '-id'):
        if row.key not in selected:
            row.clean(); selected[row.key] = row
    for result in FundReturnResult.objects.filter(
            attempt__request_key__startswith='dividend-fee/document/', completed_at__lte=at).select_related(
                'attempt', 'evidence').order_by('-completed_at', '-id'):
        parts = result.attempt.request_key.split('/')
        if len(parts) not in (4, 5):
            continue
        parent = parts[2]
        target = parts[4:]
        if result.status == 'FAILED':
            share = target[0] if len(target) == 1 and target[0] in scope and scope[target[0]]['parent_code'] == parent else None
            failures.setdefault((parent, share), result)
        elif result.evidence is not None:
            confirmed.setdefault(result.evidence.request_url, result.completed_at)
    output = {}
    for code, identity in scope.items():
        row = selected.get(code)
        parent = identity['parent_code']
        failed = [failures[key] for key in ((parent, None), (parent, code)) if key in failures]
        if row is None:
            if reasons is not None and failed:
                reasons[code] = max(failed, key=lambda item: item.completed_at).reason
            continue
        payload = dict(row.payload)
        checked = max(row.observed_at, confirmed.get(row.evidence.request_url, row.observed_at))
        relevant = [item for item in failed if item.completed_at > checked and not (
            item.reason in ('FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED', 'FUND_RETURN_DIVIDEND_FEE_PUBLISH_FAILED',
                            'FUND_RETURN_DIVIDEND_FEE_GROUP_INCOMPLETE', 'FUND_RETURN_DIVIDEND_FEE_AMBIGUOUS')
            and item.evidence_id == row.evidence_id and row.observed_at >= item.attempt.claimed_at)]
        if relevant:
            payload.update(comprehensive_rate=None, reason='LATEST_SUMMARY_CHECK_FAILED')
            for field in ('management_fee', 'custody_fee', 'sales_service_fee'):
                payload[field] = None
        if reasons is not None:
            reasons[code] = max(relevant, key=lambda item: item.completed_at).reason if relevant else payload['reason']
        output[code] = payload
    return output
