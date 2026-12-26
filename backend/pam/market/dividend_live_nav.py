"""Exact OTC dividend share identities and bounded official EID detail NAVs."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from urllib.parse import parse_qs, urlencode, urlsplit
import re

from .contracts import NAV
from .dividend_catalog import identity_scope
from .eid_transport import (_HTML, detail_nav_rows, detail_share_links, detail_signature,
                            HOST, DETAIL_PATH, DOCUMENT_PATH, MAX_BYTES, FC_PATH, DisclosureRequest)
from .funds import NAVContract
from .registry import SourceSpec

VERSION = 'DIVIDEND_OTC_EID_NAV_V1'
PARSER = 'DIVIDEND_EID_DETAIL_NAV_V1'
OVERLAP = frozenset(('020602', '021707'))
FEE_HISTORY_START = date(1970, 1, 1)


@lru_cache(maxsize=1)
def catalog():
    value = identity_scope()
    return {key: value[key] for key in ('parents', 'shares', 'scope_sha256')}


def new_codes():
    return tuple(sorted(catalog()['shares'].keys() - OVERLAP))


def resolve_contract(code):
    data = catalog()
    if code not in new_codes():
        raise ValueError('DIVIDEND_NEW_SHARE_REQUIRED')
    row = data['shares'][code]
    parent = row['parent_code']
    spec = SourceSpec('official-dividend-nav-' + code, VERSION, HOST, (DETAIL_PATH,),
                      ('text/html', 'text/plain'), MAX_BYTES, 'EID_PUBLIC_DIVIDEND_20261106',
                      5.1, 'fund-' + parent + '-disclosure-unknown', 'Asia/Shanghai')
    return NAVContract(code, row['share_class'], 'CNY', PARSER, spec,
                       dict(parent_code=parent, eid_fund_id=data['parents'][parent]['eid_fund_id'],
                            classification=row['classification'], share_name=row['share_name'],
                            index_code=row['index_code'], scope_sha256=data['scope_sha256']))


@dataclass(frozen=True)
class DividendEIDRequest(DisclosureRequest):
    report_type: str = 'FA010080'

    def __post_init__(self):
        if self.kind == 'summary':
            if (self.code not in catalog()['parents'] or type(self.end) is not date or type(self.start) is not date
                    or self.report_type not in ('FA010070', 'FA010080')
                    or self.start > self.end or self.start != FEE_HISTORY_START and (self.end-self.start).days > 366
                    or type(self.offset) is not int
                    or not 0 <= self.offset <= 380 or self.offset % 20):
                raise ValueError('DIVIDEND_SUMMARY_REQUEST_SCOPE')
            return
        if (self.kind not in ('detail', 'document') or self.code not in catalog()['parents'] or self.report_type != 'FA010080'
                or self.start is not None or self.end is not None
                or self.kind == 'detail' and self.offset != 0
                or self.kind == 'document' and (type(self.offset) is not int or not 1 <= self.offset <= 999999999)):
            raise ValueError('DIVIDEND_EID_REQUEST_SCOPE')

    @property
    def path(self):
        return FC_PATH if self.kind == 'summary' else DOCUMENT_PATH if self.kind == 'document' else DETAIL_PATH

    @property
    def query(self):
        if self.kind == 'summary':
            from .eid_product_transport import ProductSummaryRequest
            return ProductSummaryRequest.query.fget(self)
        return (urlencode({'instanceid': self.offset}) if self.kind == 'document' else
                urlencode({'fundId': catalog()['parents'][self.code]['eid_fund_id']}))

def parse_detail(body: bytes, *, parent: str, fund_id: str, observed_on: date, nav_codes=None) -> dict:
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES or type(observed_on) is not date:
        raise ValueError('DIVIDEND_DETAIL_BODY')
    signature = detail_signature(body)
    if signature['fields'].get('sp_fundCode') != parent:
        raise ValueError('DIVIDEND_DETAIL_PARENT_MISMATCH')
    name = signature['fields'].get('sp_fundName')
    if not name or not any(word in name for word in ('红利', '股息', '分红')):
        raise ValueError('DIVIDEND_DETAIL_NAME_MISMATCH')
    rows = {}
    for section, links in detail_share_links(_HTML(body).root):
        if len(links) != 1:
            continue
        title = links[0].parent.parent.text()
        matches = re.findall(r'[（(]([0-9]{6})[)）]', title)
        if len(matches) != 1:
            continue
        code = matches[0]
        if code in rows:
            raise ValueError('DIVIDEND_DETAIL_DUPLICATE_SHARE')
        query = parse_qs(urlsplit(links[0].attrs['href']).query)
        if query.get('fundCode') != [parent] or len(query.get('classification', [])) != 1:
            raise ValueError('DIVIDEND_DETAIL_CLASSIFICATION_MISMATCH')
        share_name = title.rsplit('(', 1)[0].rsplit('（', 1)[0].removeprefix('净值日报').strip()
        if not share_name:
            raise ValueError('DIVIDEND_DETAIL_SHARE_NAME_MISSING')
        navs = {}
        if nav_codes is None or code in nav_codes:
            for raw_day, unit_text, cumulative_text in detail_nav_rows(
                    section, labels_error='DIVIDEND_DETAIL_NAV_LABELS', columns_error='DIVIDEND_DETAIL_NAV_COLUMNS'):
                try:
                    day = date.fromisoformat(raw_day)
                    unit = Decimal(unit_text)
                    cumulative = Decimal(cumulative_text) if cumulative_text else None
                except (ValueError, InvalidOperation):
                    raise ValueError('DIVIDEND_DETAIL_NAV_VALUE') from None
                if (day > observed_on or not unit.is_finite() or unit <= 0
                        or cumulative is not None and (not cumulative.is_finite() or cumulative <= 0)):
                    raise ValueError('DIVIDEND_DETAIL_NAV_RANGE')
                if day in navs and navs[day] != (unit, cumulative):
                    raise ValueError('DIVIDEND_DETAIL_NAV_CONFLICT')
                navs[day] = unit, cumulative
        latest = None
        if navs:
            day = max(navs)
            unit, cumulative = navs[day]
            latest = dict(as_of_date=day.isoformat(), unit_nav=str(unit),
                          cumulative_nav=str(cumulative) if cumulative is not None else None)
        rows[code] = dict(code=code, share_name=share_name, classification=query['classification'][0],
                          nav=latest)
    return dict(parent_code=parent, eid_fund_id=fund_id, fund_name=name,
                shares=[rows[code] for code in sorted(rows)])


def verified_detail(parent, body, *, observed_on, nav_codes=None):
    data = catalog()
    if parent not in data['parents']:
        raise ValueError('DIVIDEND_PARENT_SCOPE')
    identity = data['parents'][parent]
    result = parse_detail(body, parent=parent, fund_id=identity['eid_fund_id'],
                          observed_on=observed_on, nav_codes=nav_codes)
    found = {row['code']: row for row in result['shares']}
    expected = {code: row for code, row in data['shares'].items() if row['parent_code'] == parent}
    if not set(expected) <= set(found):
        raise ValueError('DIVIDEND_SHARE_SET_CHANGED')
    shifted = []
    for code, row in expected.items():
        actual = found[code]
        if (not actual['share_name'].endswith(row['share_class'])
                or any(token in actual['share_name'] for token in ('美元', '港币', 'USD', 'HKD'))
                or actual['classification'] < row['classification']):
            raise ValueError('DIVIDEND_SHARE_IDENTITY_CHANGED')
        if actual['classification'] != row['classification']:
            shifted.append(actual['classification'])
    if shifted:
        # EID can insert an unadmitted class before existing shares. The
        # ordinals may advance, but the relative order of admitted codes cannot.
        positions = {code: row['classification'] for code, row in found.items()}
        extras = found.keys() - data['shares'].keys()
        if (not all(re.fullmatch(r'2030-[0-9]{4}', value) for value in positions.values())
                or len(set(positions.values())) != len(found)
                or not any(positions[code] < min(shifted) for code in extras)
                or sorted(expected, key=lambda code: expected[code]['classification'])
                != sorted(expected, key=positions.__getitem__)):
            raise ValueError('DIVIDEND_SHARE_IDENTITY_CHANGED')
    return result


def recover_archived_profiles(store, guard, write_guard, *, at):
    """Recheck failed metadata details without replaying NAVs or changing receipts."""
    from zoneinfo import ZoneInfo
    from django.core.exceptions import ValidationError
    from django.db.models import Exists, OuterRef, Q
    from pam.core.transactions import run_short_write
    from pam.jobs.collection_diagnostics import record_failure
    from . import dividend_live_scope
    from .dividend_data_models import DividendDataRevision
    from .dividend_data_store import profile_from_detail, publish_revision, revision_hash
    from .fund_return_models import FundReturnAttempt, FundReturnResult

    if not dividend_live_scope.enabled():
        return 0

    def check():
        guard()
        dividend_live_scope.recheck_config()
        dividend_live_scope.require_live_setting()

    check()
    newer = FundReturnAttempt.objects.filter(request_key=OuterRef('attempt__request_key'),
                                            slot_at__gt=OuterRef('attempt__slot_at'))
    failures = FundReturnResult.objects.filter(
        ~Exists(newer), attempt__request_key__startswith='dividend-metadata/',
        status='FAILED', reason='FUND_RETURN_DIVIDEND_PARSE_FAILED', completed_at__lte=at,
        evidence__body__availability='PRESENT').select_related('attempt', 'evidence__body')
    published = 0
    for result in failures:
        check()
        attempt = result.attempt
        parent = attempt.request_key.removeprefix('dividend-metadata/')
        if parent not in catalog()['parents']:
            continue
        url = DividendEIDRequest('detail', parent).url
        if result.evidence.request_url not in (url, url.replace('https://', 'http://', 1)):
            continue
        try:
            result.clean()
            payload = profile_from_detail(parent, store.read(result.evidence.body_id),
                                          observed_on=attempt.slot_at.astimezone(ZoneInfo('Asia/Shanghai')).date())
        except (OSError, ValueError, TypeError, KeyError, ValidationError) as exc:
            record_failure('parse', exc, item=parent)
            continue

        # Other historical parse failures require separate review.
        shares = catalog()['shares']
        if not any(row['classification'] != shares[row['code']]['classification'] for row in payload['shares']):
            continue
        digest = revision_hash('PROFILE', parent, payload, result.evidence)

        def commit(save):
            def write():
                check()
                if (FundReturnAttempt.objects.filter(request_key=attempt.request_key,
                                                      slot_at__gt=attempt.slot_at).exists()
                        or DividendDataRevision.objects.filter(
                            Q(observed_at__gte=result.completed_at) | Q(payload_hash=digest),
                            kind='PROFILE', key=parent).exists()):
                    return 0
                save()
                return 1
            return run_short_write(write)

        published += publish_revision('PROFILE', parent, payload, result.evidence,
                                      observed_at=at, write_guard=write_guard, _commit=commit)
    return published


def exact_navs(parent, body, *, observed_on, nav_codes=None):
    detail = verified_detail(parent, body, observed_on=observed_on, nav_codes=nav_codes)
    shares = catalog()['shares']
    output = {}
    for actual in detail['shares']:
        code, raw = actual['code'], actual['nav']
        row = shares.get(code)
        if row is None or row['parent_code'] != parent or raw is None:
            continue
        nav = NAV(code, row['share_class'], 'CNY', date.fromisoformat(raw['as_of_date']),
                  Decimal(raw['unit_nav']), Decimal(raw['cumulative_nav']) if raw['cumulative_nav'] else None)
        nav.validate(observed_on)
        output[code] = nav
    return output
