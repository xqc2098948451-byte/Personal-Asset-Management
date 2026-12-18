"""Exact anonymous routes with a pinned TCP destination and original TLS name."""
from dataclasses import dataclass, replace
from datetime import date
from ipaddress import ip_address
import re
import time

import httpx

from .eid_transport import DOCUMENT_PATH, FC_PATH, HOST, MAX_BYTES, disclosure_query
from .http import public_addresses

PROFILE_HOST = 'fundf10.eastmoney.com'
REPORT_TYPES = ('FB030', 'FB010')


def check_code(code):
    if type(code) is not str or not re.fullmatch('[0-9]{6}', code):
        raise ValueError('PORTFOLIO_CODE')


@dataclass(frozen=True, slots=True)
class SearchRequest:
    report_type: str
    start: date
    end: date
    code: str = ''
    name: str = ''
    offset: int = 0

    def __post_init__(self):
        if (type(self.report_type) is not str or self.report_type not in REPORT_TYPES
                or type(self.start) is not date or type(self.end) is not date
                or not 0 <= (self.end - self.start).days <= 366
                or type(self.offset) is not int or not 0 <= self.offset <= 180 or self.offset % 20
                or type(self.code) is not str or type(self.name) is not str
                or bool(self.code) == bool(self.name)):
            raise ValueError('PORTFOLIO_SEARCH')
        if self.code:
            check_code(self.code)
        elif not re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9()（）·&+.,\-]{2,128}', self.name):
            raise ValueError('PORTFOLIO_NAME')

    @property
    def url(self):
        columns = ('fundCode', 'fundId', 'reportName', 'organName', 'reportDesp', 'reportSendDate')
        fields = [('fundType', ''), ('reportType', self.report_type), ('reportYear', ''),
                  ('fundCompanyShortName', ''), ('fundCode', self.code), ('fundShortName', self.name),
                  ('startUploadDate', self.start.isoformat()), ('endUploadDate', self.end.isoformat())]
        return 'https://' + HOST + FC_PATH + '?' + disclosure_query(self.offset, columns, fields)


@dataclass(frozen=True, slots=True)
class DocumentRequest:
    instance_id: str

    def __post_init__(self):
        if type(self.instance_id) is not str or not re.fullmatch('[1-9][0-9]{0,8}', self.instance_id):
            raise ValueError('PORTFOLIO_DOCUMENT')

    @property
    def url(self):
        return 'https://' + HOST + DOCUMENT_PATH + '?instanceid=' + self.instance_id


@dataclass(frozen=True, slots=True)
class ProfileRequest:
    code: str

    def __post_init__(self):
        check_code(self.code)

    @property
    def url(self):
        return f'https://{PROFILE_HOST}/jbgk_{self.code}.html'


class PortfolioHTTP:
    def __init__(self, *, resolve_host=public_addresses, transport=None):
        self.resolve_host = resolve_host
        self.transport = transport

    def get(self, request):
        if type(request) not in (SearchRequest, DocumentRequest, ProfileRequest):
            raise ValueError('PORTFOLIO_REQUEST')
        spec = replace(request)
        url = httpx.URL(spec.url)
        addresses = [ip_address(a) for a in self.resolve_host(url.host)]
        if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                                or '%' in str(ip) for ip in addresses):
            raise ValueError('PORTFOLIO_DNS')
        limit = MAX_BYTES if type(spec) is DocumentRequest else 2 * 1024 * 1024
        # Never ask the HTTP stack to resolve the hostname a second time.
        pinned = url.copy_with(host=str(addresses[0]))
        deadline = time.monotonic() + 45
        with httpx.Client(transport=self.transport, follow_redirects=False, trust_env=False,
                          timeout=httpx.Timeout(10, connect=5)) as client:
            with client.stream('GET', pinned, extensions={'sni_hostname': url.host},
                               headers={'Host': url.host, 'Accept-Encoding': 'identity'}) as response:
                if response.status_code != 200:
                    raise ValueError('PORTFOLIO_HTTP_STATUS')
                length = response.headers.get('Content-Length')
                if (response.headers.get('Content-Encoding', 'identity').lower() != 'identity'
                        or length is not None and (not re.fullmatch('[0-9]{1,9}', length)
                                                   or int(length) > limit)):
                    raise ValueError('PORTFOLIO_BODY_BOUND')
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > limit or time.monotonic() > deadline:
                        raise ValueError('PORTFOLIO_BODY_BOUND')
                    body.extend(chunk)
                if not body or length is not None and len(body) != int(length):
                    raise ValueError('PORTFOLIO_BODY_LENGTH')
                return bytes(body)
