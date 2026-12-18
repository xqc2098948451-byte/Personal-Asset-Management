from dataclasses import FrozenInstanceError
from datetime import date
import json
from urllib.parse import parse_qs

import httpx
import pytest

from pam.market.fund_portfolio_collection import collect_portfolio
from pam.market.fund_portfolio_parsers import parse_layout
from pam.market.fund_portfolio_resolver import discover_reports
from pam.market.fund_portfolio_transport import (
    DocumentRequest, PortfolioHTTP, ProfileRequest, SearchRequest,
)
from tests.market.test_fund_portfolio_parsers import TITLE, cover, feeder, stock, stocks

DAY = date(2026, 11, 15)
START = date(2026, 1, 1)
PUBLIC = '93.184.216.34'


def test_exact_requests_and_pinning(monkeypatch):
    monkeypatch.setenv('HTTPS_PROXY', 'http://localhost:1')
    calls = []
    def resolve(host):
        calls.append(host)
        return [PUBLIC] if len(calls) == 1 else ['127.0.0.1']

    def send(request):
        assert request.url.host == PUBLIC and request.url.scheme == 'https'
        assert request.headers['host'] == request.extensions['sni_hostname'] == 'eid.csrc.gov.cn'
        assert request.url.path == '/fund/disclose/advanced_search_report.do'
        params = json.loads(parse_qs(request.url.query.decode())['aoData'][0])
        fields = {row['name']: row['value'] for row in params}
        assert fields['reportType'] == 'FB030' and fields['fundCode'] == '016453'
        return httpx.Response(200, content=b'{}')

    client = PortfolioHTTP(resolve_host=resolve, transport=httpx.MockTransport(send))
    spec = SearchRequest('FB030', START, DAY, code='016453')
    assert client.get(spec) == b'{}'
    with pytest.raises(FrozenInstanceError):
        spec.code = '000001'
    with pytest.raises(ValueError, match='DNS'):
        client.get(spec)
    assert ProfileRequest('016453').url == 'https://fundf10.eastmoney.com/jbgk_016453.html'
    assert DocumentRequest('42').url == 'https://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=42'


@pytest.mark.parametrize('code', ['12345', '１２３４５６', '../foo', '016453?x=1', 'https://localhost', None])
def test_no_freeform_routes(code):
    with pytest.raises(ValueError):
        ProfileRequest(code)
    with pytest.raises(ValueError):
        SearchRequest('FB010', START, DAY, code=code)
    with pytest.raises(ValueError):
        PortfolioHTTP().get(code)


@pytest.mark.parametrize('spec', [
    lambda: SearchRequest('FC', START, DAY, code='000001'),
    lambda: SearchRequest('FB030', DAY, START, code='000001'),
    lambda: SearchRequest('FB030', START, DAY, name='foo&x=1'),
    lambda: SearchRequest('FB030', START, DAY, name='基金', code='000001'),
    lambda: SearchRequest('FB030', START, DAY, name='基金', offset=200),
    lambda: DocumentRequest('1&url=http://localhost'),
    lambda: DocumentRequest('0'),
])
def test_invalid_specs(spec):
    with pytest.raises(ValueError):
        spec()


@pytest.mark.parametrize('ip', ['127.0.0.1', '169.254.169.254', '10.1.2.3', '::1', '::ffff:127.0.0.1', 'ff02::1'])
def test_mixed_dns(ip):
    client = PortfolioHTTP(resolve_host=lambda h: [PUBLIC, ip],
                           transport=httpx.MockTransport(lambda r: pytest.fail('unexpected wire')))
    with pytest.raises(ValueError, match='DNS'):
        client.get(ProfileRequest('016453'))


@pytest.mark.parametrize('status,headers', [(302, {'Location': 'http://localhost'}),
    (429, {}), (500, {}), (200, {'Content-Length': '99999999'}), (200, {'Content-Encoding': 'br'})])
def test_redirects_and_bounds(status, headers):
    def send(request):
        return httpx.Response(status, headers=headers, stream=httpx.ByteStream(b'data'))
    with pytest.raises(ValueError, match='PORTFOLIO_'):
        PortfolioHTTP(resolve_host=lambda h: [PUBLIC], transport=httpx.MockTransport(send)).get(DocumentRequest('1'))


def test_stream_limit():
    client = PortfolioHTTP(resolve_host=lambda h: [PUBLIC], transport=httpx.MockTransport(
        lambda r: httpx.Response(200, stream=httpx.ByteStream(b'x' * (2**21 + 1)))))
    with pytest.raises(ValueError, match='BOUND'):
        client.get(ProfileRequest('016453'))


def catalog(*codes):
    rows = [dict(fundCode=code, reportName='测试' + TITLE, reportSendDate='2026-10-20',
                 reportCode='FB030', tableName='PDF', uploadInfoId=i+1) for i, code in enumerate(codes)]
    return json.dumps(dict(iTotalRecords=len(rows), aaData=rows)).encode()


class Offline:
    def __init__(self, parent):
        self.parent = parent
        self.calls = []

    def get(self, spec):
        self.calls.append(spec)
        if isinstance(spec, ProfileRequest):
            return '<table><tr><th>基金全称</th><td>示例指数基金（QDII）C类</td></tr></table>'.encode('gb18030')
        if isinstance(spec, DocumentRequest):
            return b'%PDF-test'
        if spec.report_type == 'FB010':
            return catalog()
        if spec.name:
            assert spec.name == '示例指数基金(QDII)'
            return catalog(self.parent)
        return catalog(spec.code) if spec.code in (self.parent, '159525') else catalog()


@pytest.mark.parametrize('parent,share', [('016452', '016453'), ('020602', '020603')])
def test_resolution_and_archive(parent, share):
    client = Offline(parent)
    saved = []
    def parse(body, **kw):
        return parse_layout([cover(parent, share) + stocks() + [stock(1, 'NVDA')]], **kw)
    result, = collect_portfolio(share, client=client, observed_on=DAY,
        archive=lambda item, raw: saved.append((item, raw)), parser=parse)
    assert saved == [(result, b'%PDF-test')] and result.report.parent_code == parent
    assert [s.report_type for s in client.calls[:2]] == ['FB030', 'FB010']
    assert client.calls[2] == ProfileRequest(share)
    client.calls.clear()
    discover_reports(client, share, observed_on=DAY, verified_parent=parent)
    assert all(s.code == parent for s in client.calls)


@pytest.mark.parametrize('bad', [b'{}', b'not-json', b'{"iTotalRecords":0,"aaData":[{}]}', None])
def test_failure_is_not_empty(bad):
    class Failure:
        def get(self, spec):
            assert isinstance(spec, SearchRequest) and spec.code
            if spec.report_type == 'FB030':
                return catalog()
            if bad is None:
                raise httpx.ReadTimeout('offline')
            return bad
    with pytest.raises((ValueError, httpx.ReadTimeout)):
        discover_reports(Failure(), '016453', observed_on=DAY)


def test_ambiguous_name_and_wrong_pdf():
    class Ambiguous(Offline):
        def get(self, spec):
            if isinstance(spec, SearchRequest) and spec.name and spec.report_type == 'FB030':
                return catalog('016452', '016454')
            return super().get(spec)
    with pytest.raises(ValueError, match='AMBIGUOUS_PARENT'):
        discover_reports(Ambiguous('016452'), '016453', observed_on=DAY)
    with pytest.raises(ValueError, match='SHARE'):
        collect_portfolio('016453', observed_on=DAY, client=Offline('016452'),
            archive=lambda *args: pytest.fail('unverified archive'),
            parser=lambda body, **kw: parse_layout([cover('016452') + stocks() + [stock(1, 'NVDA')]], **kw))


@pytest.mark.parametrize('follow', [True, False])
def test_target_follow_up(follow):
    saved = []
    def parse(body, **kw):
        rows = feeder() if kw['parent_code'] == '021707' else cover('159525') + stocks() + [stock(1, '600000')]
        return parse_layout([rows], **kw)
    collect_portfolio('021707', observed_on=DAY, client=Offline('021707'), parser=parse,
        follow_target=follow, archive=lambda item, raw: saved.append(item.share_code))
    assert saved == (['021707', '159525'] if follow else ['021707'])
