"""Typed anonymous EID GETs. The public HTTP exception is EID-only and explicit."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import ipaddress
import json
import math
import re
import threading
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from pam.core.values import require_utc
from .http import PublicResponse, public_addresses

HOST = 'eid.csrc.gov.cn'
PREFIX = '/fund/disclose/'
NAV_PATH = PREFIX + 'getPublicFundJZInfoMore.do'
DETAIL_PATH = PREFIX + 'fund_detail.do'
FC_PATH = PREFIX + 'advanced_search_report.do'
DOCUMENT_PATH = PREFIX + 'instance_show_pdf_id.do'
MAX_BYTES = 16 * 1024 * 1024
_GATE_LOCK = threading.Lock()
_HOST_GATES = {}


def disclosure_query(offset, columns, fields):
    values = [('sEcho', 1), ('iColumns', len(columns)), ('sColumns', ''),
              ('iDisplayStart', offset), ('iDisplayLength', 20)]
    values.extend(('mDataProp_' + str(index), value) for index, value in enumerate(columns))
    values.extend(fields)
    return urlencode({'aoData': json.dumps([{'name': key, 'value': value} for key, value in values],
                                           ensure_ascii=False, separators=(',', ':'))})


@dataclass(frozen=True)
class DisclosureRequest:
    kind: str
    code: str
    start: date | None = None
    end: date | None = None
    offset: int = 0

    @property
    def url(self):
        return 'https://' + HOST + self.path + '?' + self.query

    @property
    def digest(self):
        return sha256((self.path + '?' + self.query).encode()).hexdigest()


@dataclass(frozen=True)
class EIDRequest(DisclosureRequest):
    def __post_init__(self):
        from .confirmed_funds import catalog
        from .funds import NAV_CONTRACTS
        data = catalog()
        scope = set(data['required_cny_nav_codes']) - set(NAV_CONTRACTS) if self.kind == 'nav' else data['parents']
        if self.kind not in ('nav', 'detail', 'fc') or self.code not in scope:
            raise ValueError('EID exact scope required.')
        if self.kind == 'detail':
            if self.start is not None or self.end is not None or self.offset != 0:
                raise ValueError('EID detail parameters rejected.')
        elif (type(self.start) is not date or type(self.end) is not date or self.start > self.end
              or (self.end - self.start).days > (31 if self.kind == 'nav' else 366)
              or type(self.offset) is not int or not 0 <= self.offset <= 380 or self.offset % 20):
            raise ValueError('EID bounded date/pagination required.')

    @classmethod
    def nav(cls, code, start, end): return cls('nav', code, start, end)

    @classmethod
    def detail(cls, code): return cls('detail', code)

    @classmethod
    def fc(cls, code, start, end, offset=0): return cls('fc', code, start, end, offset)

    @property
    def path(self):
        return {'nav': NAV_PATH, 'detail': DETAIL_PATH, 'fc': FC_PATH}[self.kind]

    @property
    def query(self):
        from .confirmed_funds import catalog
        if self.kind == 'detail':
            return urlencode({'fundId': catalog()['parents'][self.code]['fund_id']})
        columns = ('fund', 'fund', 'fund', 'fund', 'valuationDate') if self.kind == 'nav' else (
            'fundCode', 'fundId', 'reportName', 'organName', 'reportDesp', 'reportSendDate')
        fields = ([('fundType', 'all'), ('fundCompanyShortName', ''), ('fundCode', self.code), ('fundName', ''),
                  ('startDate', self.start.isoformat()), ('endDate', self.end.isoformat())] if self.kind == 'nav' else
                 [('fundType', ''), ('reportType', 'FC'), ('reportYear', ''), ('fundCompanyShortName', ''),
                  ('fundCode', self.code), ('fundShortName', ''), ('startUploadDate', self.start.isoformat()),
                  ('endUploadDate', self.end.isoformat())])
        return disclosure_query(self.offset, columns, fields)


UMBRELLA_MANAGERS = {
    '017641': '摩根', '019172': '摩根',
    '161125': '易方达', '161130': '易方达',
    '017028': '国泰', '160213': '国泰',
    '160719': '嘉实', '161116': '易方达', '164701': '汇添富', '320013': '诺安',
    '008163': '南方', '501029': '华宝', '029088': '景顺长城',
    '020602': '易方达', '021707': '富国', '009051': '易方达',
}


@dataclass(frozen=True)
class LiveEIDRequest(EIDRequest):
    """Parent-bound manager searches retain the same evidence and pagination bounds."""
    manager: bool = False

    @classmethod
    def umbrella(cls, parent, start, end, offset=0):
        return cls('fc', parent, start, end, offset, manager=True)

    def __post_init__(self):
        from .confirmed_funds import catalog
        data = catalog()
        if type(self.manager) is not bool or self.manager and (
                self.kind != 'fc' or self.code not in UMBRELLA_MANAGERS):
            raise ValueError('Unapproved manager catalogue.')
        if self.kind == 'document':
            if (self.code not in data['parents'] or self.start is not None or self.end is not None
                    or type(self.offset) is not int or not 1 <= self.offset <= 999999999):
                raise ValueError('Exact official parent/document identity required.')
            return
        scope = {code for code, row in data['shares'].items() if row['currency'] == 'CNY'} if self.kind == 'nav' else data['parents']
        if self.kind not in ('nav', 'detail', 'fc') or self.code not in scope:
            raise ValueError('Exact CNY live fund scope required.')
        if self.kind == 'detail':
            if self.start is not None or self.end is not None or self.offset != 0:
                raise ValueError('Live detail parameters rejected.')
        elif (type(self.start) is not date or type(self.end) is not date or self.start > self.end
              or (self.end - self.start).days > (31 if self.kind == 'nav' else 366)
              or type(self.offset) is not int or not 0 <= self.offset <= 380 or self.offset % 20):
            raise ValueError('Bounded live fund request parameters required.')

    @classmethod
    def document(cls, parent, instance_id):
        if type(instance_id) is not str or re.fullmatch('[1-9][0-9]{0,8}', instance_id) is None:
            raise ValueError('Exact public document ID required.')
        return cls('document', parent, offset=int(instance_id))

    @property
    def path(self):
        return PREFIX + 'instance_show_pdf_id.do' if self.kind == 'document' else super().path

    @property
    def query(self):
        if self.manager:
            return manager_query(self)
        return 'instanceid=' + str(self.offset) if self.kind == 'document' else super().query


def manager_query(request):
    return disclosure_query(request.offset,
        ('fundCode', 'fundId', 'reportName', 'organName', 'reportDesp', 'reportSendDate'),
        [('fundType', ''), ('reportType', 'FC'), ('reportYear', ''),
         ('fundCompanyShortName', UMBRELLA_MANAGERS[request.code]), ('fundCode', ''),
         ('fundShortName', ''), ('startUploadDate', request.start.isoformat()),
         ('endUploadDate', request.end.isoformat())])


class EIDHTTP:
    def __init__(self, *, transport=None, resolve_host=public_addresses, sleep=time.sleep,
                 monotonic=time.monotonic, clock=lambda: datetime.now(timezone.utc), scheme='https'):
        if scheme not in ('https', 'http'):
            raise ValueError('Only reviewed public EID schemes are accepted.')
        self.transport, self.resolve_host, self.sleep = transport, resolve_host, sleep
        self.monotonic, self.clock, self.scheme = monotonic, clock, scheme
        # Production instances all share time.monotonic and therefore one host
        # gate; deterministic injected clocks get the same gate when shared.
        with _GATE_LOCK:
            self._gate = _HOST_GATES.setdefault(monotonic, {'lock': threading.Lock(), 'next': 0.})
        self.lock, self.blocked = self._gate['lock'], False

    def get(self, request, *, guard):
        from pam.jobs.collection_diagnostics import request as diagnostic_request, stage
        with diagnostic_request(getattr(request, 'code', None)), stage('wire'):
            return self._get(request, guard=guard)

    def _get(self, request, *, guard):
        from pam.jobs.collection_context import check, remaining_seconds, wait_for_host
        from pam.jobs.collection_diagnostics import record, response_status, source_result, stage
        check()
        from .eid_product_transport import ProductSummaryRequest
        from .dividend_live_nav import DividendEIDRequest
        from .gold_nav import GoldEIDRequest
        from .purchase_monitor_scope import MonitorEIDRequest
        if type(request) not in (EIDRequest, LiveEIDRequest, ProductSummaryRequest, DividendEIDRequest,
                                 GoldEIDRequest, MonitorEIDRequest) or not callable(guard) or self.blocked:
            raise ValueError('EID request rejected or source backoff active.')
        # Revalidate the frozen typed object before deriving the only permitted URL.
        request.__post_init__()
        guard()
        from .collection_reports import assert_eid_host_available, defer_eid_host
        now = self.clock(); require_utc(now)
        assert_eid_host_available(now)
        if request.end is not None and request.end > now.astimezone(ZoneInfo('Asia/Shanghai')).date():
            raise ValueError('EID future request date rejected.')
        with stage('dns', default_error='DNS'):
            addresses = self.resolve_host(HOST)
            if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
                raise ValueError('EID DNS must be wholly public.')
        with self.lock:
            check()
            delay = max(0., self._gate['next'] - self.monotonic())
            if delay > 30:
                raise ValueError('EID host budget unavailable.')
            if delay:
                remaining = remaining_seconds()
                self.sleep(delay if remaining is None else min(delay, remaining))
                check()
            guard()
            wait_for_host(HOST,guard)
            assert_eid_host_available(self.clock())
            remaining = remaining_seconds()
            timeout = httpx.Timeout(30, connect=10) if remaining is None else httpx.Timeout(
                min(30, remaining), connect=min(10, remaining))
            self._gate['next'] = self.monotonic() + 5.1
            url = request.url.replace('https://', self.scheme + '://', 1)
            with httpx.Client(transport=self.transport, auth=None, cookies={}, trust_env=False,
                              follow_redirects=False, timeout=timeout,
                              limits=httpx.Limits(max_connections=1, max_keepalive_connections=0)) as client:
                accept = ('application/pdf, text/html' if request.kind == 'document'
                          else 'text/html, application/json')
                record('send', 'START')
                if request.path == DETAIL_PATH:
                    source_result(request.code, 'request_binding', 'START', 'FUND_RETURN_EID_DETAIL_REQUEST')
                elif request.kind == 'document':
                    source_result(str(request.offset), 'request_binding', 'START', 'FUND_RETURN_EID_DOCUMENT_REQUEST')
                with client.stream('GET', url, headers={'Accept': accept}) as response:
                    response_status(response.status_code)
                    check()
                    if response.is_redirect:
                        self.blocked = True
                        defer_eid_host(self.clock(), self.clock()+timedelta(hours=1))
                        raise ValueError('EID redirect rejected.')
                    if response.status_code in (401, 403, 405, 412, 429) or response.status_code >= 500:
                        self.blocked = True
                        current = self.clock(); until = current+timedelta(hours=1)
                        retry = response.headers.get('retry-after', '')
                        if retry:
                            try: seconds = float(retry)
                            except ValueError:
                                try:
                                    proposed = parsedate_to_datetime(retry)
                                    if proposed.tzinfo is None: raise ValueError('Naive Retry-After.')
                                    proposed = proposed.astimezone(timezone.utc)
                                    until = max(until, proposed)
                                except (ValueError, TypeError, OverflowError): pass
                            else:
                                if seconds > 0:
                                    try:
                                        proposed = current+timedelta(seconds=seconds) if math.isfinite(seconds) else datetime.max.replace(tzinfo=timezone.utc)
                                    except OverflowError: proposed = datetime.max.replace(tzinfo=timezone.utc)
                                    until = max(until, proposed)
                        defer_eid_host(current, until)
                    response.raise_for_status()
                    mime = response.headers.get('content-type', '').partition(';')[0].strip().lower()
                    allowed_mimes = ('application/pdf', 'text/html', 'text/plain') if request.kind == 'document' else ('application/json', 'text/html', 'text/plain')
                    if mime not in allowed_mimes:
                        raise ValueError('EID MIME rejected.')
                    body = bytearray()
                    chunks = response.iter_bytes(65536)
                    while True:
                        check()
                        try: chunk = next(chunks)
                        except StopIteration: break
                        check()
                        if type(request) is GoldEIDRequest:
                            from .gold_initial import current as initial_activity
                            initial=initial_activity()
                            if initial:initial.body(chunk)
                        body.extend(chunk)
                        if len(body) > MAX_BYTES: raise ValueError('EID size exceeded.')
                    if any(token in body.lower() for token in (b'<title>waf', b'access denied', b'web application firewall')):
                        self.blocked = True
                        defer_eid_host(self.clock(), self.clock()+timedelta(hours=1))
                        raise ValueError('EID security response rejected.')
                    if request.kind == 'fc' and catalogue_requests_backoff(body):
                        self.blocked = True
                        current = self.clock()
                        defer_eid_host(current, current + timedelta(hours=1))
                        raise ValueError('EID_CATALOGUE_BACKOFF')
                    captured = self.clock(); require_utc(captured)
                    check(); guard()
                    record('receive', 'OK')
                    return PublicResponse(bytes(body), {'content-type': mime}, url, captured)


def catalogue_requests_backoff(body):
    try:
        response = json.loads(body)
    except (ValueError, UnicodeError):
        return False
    return isinstance(response, dict) and response.get('success') is False


class _Node:
    def __init__(self, tag='', attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def text(self):
        return ' '.join(' '.join(c if isinstance(c, str) else c.text() for c in self.children).split())

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, _Node): yield from child.walk()


class _HTML(HTMLParser):
    def __init__(self, body):
        super().__init__(convert_charrefs=True)
        self.root = self.current = _Node()
        self.feed(body.decode('utf-8', errors='strict'))

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs, self.current); self.current.children.append(node)
        if tag not in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'):
            self.current = node

    def handle_endtag(self, tag):
        node = self.current
        while node.parent:
            if node.tag == tag:
                self.current = node.parent; break
            node = node.parent

    def handle_data(self, data): self.current.children.append(data)


def detail_share_links(root, *, section_pattern=r'isShowClassification[0-9]+',
                       paths=('list_net_classification.do',)):
    for section in root.walk():
        if re.fullmatch(section_pattern, section.attrs.get('id', '')) is not None:
            links = [node for node in section.walk() if node.tag == 'a'
                     and any(path in node.attrs.get('href', '') for path in paths)]
            yield section, links


def detail_nav_rows(section, *, labels_error, columns_error):
    """Read labelled official NAV columns, leaving value admission to each source."""
    headers = None
    for node in section.walk():
        if node.tag != 'tr':
            continue
        cells = [child.text() for child in node.children
                 if not isinstance(child, str) and child.tag in ('td', 'th')]
        if cells and cells[0] == '估值日期':
            if cells.count('单位净值') != 1 or cells.count('累计净值') != 1:
                raise ValueError(labels_error)
            headers = cells
        elif cells and re.fullmatch(r'\d{4}-\d{2}-\d{2}', cells[0]):
            if headers is None or len(headers) != len(cells):
                raise ValueError(columns_error)
            yield cells[0], cells[headers.index('单位净值')], cells[headers.index('累计净值')]


def detail_signature(body):
    root = _HTML(body).root
    fields, titles, documents = {}, [], []
    for node in root.walk():
        identity = node.attrs.get('id', '')
        if identity.startswith('sp_'):
            if identity in fields: raise ValueError('Ambiguous EID detail field.')
            fields[identity] = node.text()
        if node.tag == 'div' and identity.startswith('isShowClassification'):
            links = [n for n in node.walk() if n.tag == 'a' and 'list_net_classification.do' in n.attrs.get('href', '')]
            if links: titles.append(links[0].parent.parent.text())
        if node.tag == 'a' and 'instance_show_pdf_id.do' in node.attrs.get('href', ''):
            documents.append([node.attrs['href'], node.text()])
    return {'fields': fields, 'titles': sorted(titles), 'documents': sorted(map(list, set(map(tuple, documents))))}
