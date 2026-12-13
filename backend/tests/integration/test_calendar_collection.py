from datetime import date,datetime,timedelta,timezone
import importlib.util,json
import pytest
from tests.collector.test_retention_foundation import env,market_template
from tests.market.test_calendar_store import metadata

SLOT=datetime(2026,11,7,7,15,tzinfo=timezone.utc)
URL='https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml'


@pytest.mark.parametrize('directory', ['', 'jjzssgg/'])
def test_sse_general_listing_channel(directory):
    from pam.market.calendar_cn import discover_cn, has_listing_anchor

    base = 'https://www.sse.com.cn/disclosure/announcement/general/'
    path = f'/disclosure/announcement/general/{directory}c/c_20261211_10840609.shtml'
    body = f'<a href="{path}">关于临时休市的通知</a>'.encode()
    assert has_listing_anchor('sse', base, body)
    assert discover_cn('sse', base, body, SLOT) == [dict(url='https://www.sse.com.cn' + path, kind='NOTICE')]
    unrelated = f'<a href="{path}">关于指数调整的公告</a>'.encode()
    assert discover_cn('sse', base, unrelated, SLOT) == []
    for invalid in ('https://example.org' + path, path.replace('general/', 'general/a/b/'),
                    path + '?extra=1', path + '.pdf'):
        assert not has_listing_anchor('sse', base, f'<a href="{invalid}">休市</a>'.encode())


def test_calendar_collector_exists():
    assert importlib.util.find_spec('pam.market.calendar_collection')is not None


def arrange(env,monkeypatch,*,fail=False):
    from pam.market import calendar_collection as collector,calendar_sources
    from pam.market.calendar_sources import CalendarRequest,CalendarResponse
    request=CalendarRequest('sse',URL,kind='ANNUAL')
    monkeypatch.setattr(collector,'source_specs',lambda:[request])
    monkeypatch.setattr(collector,'_live_check',lambda:None)
    monkeypatch.setattr(collector,'utc_now',lambda:SLOT+timedelta(seconds=30))
    monkeypatch.setattr(collector,'discover_documents',lambda *a,**k:[])
    monkeypatch.setattr(calendar_sources,'parse_document',lambda key,url,body,**kw:json.loads(body))
    monkeypatch.setattr(collector,'parse_document',calendar_sources.parse_document)
    class Reader:
        calls=0
        def fetch(self,request,*,headers,guard):
            guard();self.calls+=1
            if fail:raise ValueError('DIAGNOSTIC_PUBLIC_SOURCE_FAILURE')
            return CalendarResponse(json.dumps([metadata()]).encode(),{'etag':'calendar-1'},
                request.url,SLOT+timedelta(seconds=20),200)
    return collector,Reader()


def test_real_archive_publication_and_same_slot_claim_prevent_double_fetch(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch)
    args=dict(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    first=collector.run_collection(**args);second=collector.run_collection(**args)
    from pam.market.calendar_models import CalendarRevision,CalendarDocument,CalendarCheck
    assert first['published']==1 and reader.calls==1
    assert CalendarRevision.objects.count()==1
    assert CalendarDocument.objects.count()==2
    assert len(set(CalendarDocument.objects.values_list('body_id',flat=True)))==1
    assert CalendarCheck.objects.filter(status='ATTEMPT').count()==1
    assert second['attempted']==0


def test_failed_opportunity_is_recorded_and_not_retried_in_same_slot(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch,fail=True)
    args=dict(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert collector.run_collection(**args)['failed']==1
    assert collector.run_collection(**args)['attempted']==0 and reader.calls==1
    from pam.market.calendar_models import CalendarRevision,CalendarCheck
    assert CalendarRevision.objects.count()==0
    assert CalendarCheck.objects.filter(status='FAILED').count()==1


def test_wire_contract_rejects_foreign_host_and_nonreviewed_post():
    from pam.market.calendar_sources import CalendarRequest
    with pytest.raises(ValueError):CalendarRequest('sse','https://example.com/calendar')
    with pytest.raises(ValueError):CalendarRequest('sse',URL,method='POST',data={'command':'x'})


def test_nasdaq_official_captured_path_case_alias_has_the_same_fixed_boundary():
    from pam.market.calendar_sources import CalendarRequest
    request=CalendarRequest('nasdaq','https://www.nasdaqtrader.com/trader.aspx?id=Calendar',kind='ANNUAL')
    assert request.source_key=='nasdaq'


def test_listing_is_not_parsed_as_an_annual_document_and_invalid_listing_is_rejected():
    from pam.market.calendar_sources import parse_document,POST_URL
    request={'method':'POST','data':{'channelId':'2860','pageSize':'100','pageNo':'1'}}
    assert parse_document('chinamoney',POST_URL,b'{"head":{"rep_code":"200"},"records":[]}',
        at=SLOT,request=request)==[]
    with pytest.raises(ValueError):
        parse_document('chinamoney',POST_URL,b'<html>verification required</html>',at=SLOT,request=request)


def _nasdaq_headlines_response():
    rows = '''<table><tbody><tr><th>Date</th><th>Headline</th></tr>
        <tr><tr><td><strong>Nov 06, 2026</strong></td><td><a href="TraderNews.aspx?id=ETA2026-61">U.S. Market Holiday</a></td></tr>
        <tr><td><strong>Nov 05, 2026</strong></td><td><a href="TraderNews.aspx?id=ETA2026-60">Market Operations Update</a></td></tr>
        </tbody></table>'''
    return json.dumps(dict(result=rows, id='2', version='1.1')).encode()


def test_nasdaq_headlines_replacement_only_warms_the_public_same_origin_session():
    import httpx
    from pam.market import calendar_sources as sources

    request = next(r for r in sources.source_specs() if r.source_key == 'nasdaq' and r.kind == 'LIST')
    origin = 'https://www.nasdaqtrader.com'
    landing = origin + '/Trader.aspx?id=currentheadlines'
    calls = []

    def wire(outgoing):
        calls.append((outgoing.method, str(outgoing.url)))
        assert 'authorization' not in outgoing.headers
        if outgoing.method == 'GET':
            assert 'cookie' not in outgoing.headers
            if str(outgoing.url) == landing:
                return httpx.Response(200, text='<div id="curHeadlinesDiv"></div>',
                                      headers={'Set-Cookie': 'public_session=abc; Path=/; Secure'})
            return httpx.Response(200, text='Official article')
        assert outgoing.headers['cookie'] == 'public_session=abc'
        assert outgoing.headers['referer'] == landing
        assert json.loads(outgoing.content) == dict(id=2, version='1.1', params='["2,6,7"]',
                                                   method='BL_NewsListing.GetCurrentHeadlinesPageDataByCategory')
        return httpx.Response(200, content=_nasdaq_headlines_response())

    transport = sources.CalendarTransport(transport=httpx.MockTransport(wire), resolver=lambda _: ['1.1.1.1'],
                                           sleep=lambda _: None)
    with pytest.raises(ValueError):
        sources.CalendarRequest('nasdaq', request.url, method='POST', data={**request.data, 'params': '[]'})
    result = transport.fetch(request, headers={}, guard=lambda: None)
    assert sources.parse_document('nasdaq', request.url, result.body, at=SLOT, request=request.identity) == []
    with pytest.raises(ValueError):
        sources.parse_document('nasdaq', request.url, b'<html>Verification required</html>',
                               at=SLOT, request=request.identity)
    primary, supplemental = sources.discover_documents(request, result.body, SLOT)
    assert primary.url == origin + '/TraderNews.aspx?id=ETA2026-61'
    assert supplemental.url == origin + '/TraderNews.aspx?id=ETA2026-60'
    transport.fetch(primary, headers={}, guard=lambda: None)
    assert calls == [('GET', landing), ('POST', origin + '/RPCHandler.axd'), ('GET', primary.url)]
    with pytest.raises(ValueError, match='CALENDAR_NASDAQ_LIST_DATES'):
        sources.parse_document('nasdaq', request.url, result.body.replace(b'2026</strong>', b'2099</strong>'),
                               at=SLOT, request=request.identity)


@pytest.mark.parametrize('valid_listing', [True, False])
def test_nasdaq_failed_rss_is_replaced_at_the_next_hourly_slot_only_after_valid_evidence(env, monkeypatch, valid_listing):
    from pam.market import calendar_collection as collector, calendar_sources as sources
    from pam.market.calendar_models import CalendarCheck
    from pam.market.calendar_store import archive_document, read_status, record_check, validate_document
    from pam.api.collection_lane_health import _unresolved_calendar_check

    listing = next(r for r in sources.source_specs() if r.source_key == 'nasdaq' and r.kind == 'LIST')
    with pytest.raises(ValueError, match='CALENDAR_REQUEST_METADATA'):
        archive_document('nasdaq', listing.url, _nasdaq_headlines_response(), SLOT,
                         env['store'], lambda: None, {})
    rss_url = 'https://www.nasdaqtrader.com/rss.aspx?feed=currentheadlines&categorylist=2,6,7'
    prior = SLOT - timedelta(hours=1)
    record_check(slot_at=prior, source_key='nasdaq', url=rss_url, status='FAILED', checked_at=prior,
                 reason='CALENDAR_SOURCE_CHECK_FAILED', write_guard=lambda: None)
    now = SLOT + timedelta(seconds=30)
    calls = []

    class Reader:
        def fetch(self, request, *, headers, guard):
            calls.append(request.kind)
            body = _nasdaq_headlines_response() if request.kind == 'LIST' and valid_listing else b'<unknown/>'
            if request.url.endswith('ETA2026-60'):
                body = b'''<div id="HTA2"><div id="NewsHeader">November 5, 2026
                    <h2>Equity Trader Alert #2026 - 60 Market Operations Update</h2></div>
                    <div id="MainContainer">Updates to the report export are available.</div></div>'''
            return sources.CalendarResponse(body, {}, request.url, now, 200)

    monkeypatch.setattr(collector, 'source_specs', lambda: (listing,))
    monkeypatch.setattr(collector, '_live_check', lambda: None)
    monkeypatch.setattr(collector, 'utc_now', lambda: now)
    args = dict(store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader(), scheduled=True)
    assert any(check['url'] == rss_url for check in read_status(prior)['checks'])
    result = collector.run_collection(slot=SLOT, **args)
    current = read_status(now)['checks']
    if valid_listing:
        assert result['attempted'] == 3 and calls == ['LIST', 'NOTICE', 'NOTICE']
        accepted = CalendarCheck.objects.get(request_url=listing.url, status='SUCCESS')
        validate_document(accepted.document)
        assert env['store'].read(accepted.document.body_id) == _nasdaq_headlines_response()
        assert all(check['url'] != rss_url for check in current)
        assert _unresolved_calendar_check(now)['reason'] == 'CALENDAR_NOTICE_UNRESOLVED'
        assert any(check['url'].endswith('ETA2026-60') and check['reason'] == 'CALENDAR_SOURCE_IRRELEVANT'
                   for check in current)
    else:
        assert result['attempted'] == 1 and calls == ['LIST'] and result['failed'] == 1
        assert any(check['url'] == rss_url for check in current)
        assert _unresolved_calendar_check(now)['checked_at'] == prior
    assert CalendarCheck.objects.filter(request_url=rss_url, status='FAILED').exists()
    now += timedelta(hours=1)
    assert collector.run_collection(slot=SLOT + timedelta(hours=1), **args)['attempted'] == 0


def test_dns_failure_is_a_bounded_source_error_not_an_unfinished_batch():
    import socket
    from pam.market.calendar_sources import CalendarRequest,CalendarTransport
    def unavailable(host):raise socket.gaierror('temporary DNS')
    with pytest.raises(ValueError,match='CALENDAR_SOURCE_DNS_FAILURE'):
        CalendarTransport(resolver=unavailable).fetch(CalendarRequest('sse',URL),headers={},guard=lambda:None)


def test_real_httpx_304_reaches_conditional_cache_path_without_following_a_redirect():
    import httpx
    from pam.market.calendar_sources import CalendarRequest,CalendarTransport
    request=CalendarRequest('nyse','https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=100&pageNumber=0&sortKey=publishedDate&sortOrder=desc')
    called=[]
    def wire(outgoing):
        called.append(outgoing)
        assert str(outgoing.url)==request.url and outgoing.headers['If-None-Match']=='"official-etag"'
        assert 'authorization'not in outgoing.headers and 'cookie'not in outgoing.headers
        return httpx.Response(304,headers={'etag':'"official-etag"'})
    transport=CalendarTransport(transport=httpx.MockTransport(wire),resolver=lambda host:['1.1.1.1'])
    response=transport.fetch(request,headers={'If-None-Match':'"official-etag"'},guard=lambda:None)
    assert response.status==304 and response.body==b''and response.url==request.url
    assert response.headers=={'etag':'"official-etag"'}and len(called)==1


@pytest.mark.parametrize('status',[300,301,302,303,305,307,308])
def test_real_httpx_other_3xx_still_require_review_and_never_follow_location(status):
    import httpx
    from pam.market.calendar_sources import CalendarRequest,CalendarTransport
    request=CalendarRequest('cifm','https://www.cifm.com/fund/017641/announce/data_2723.xml')
    called=[]
    def wire(outgoing):
        called.append(outgoing)
        return httpx.Response(status,headers={'Location':'https://unreviewed.invalid/calendar'})
    transport=CalendarTransport(transport=httpx.MockTransport(wire),resolver=lambda host:['1.1.1.1'])
    with pytest.raises(ValueError,match='CALENDAR_REDIRECT_REQUIRES_REVIEW'):
        transport.fetch(request,headers={},guard=lambda:None)
    assert len(called)==1 and str(called[0].url)==request.url


def test_304_reparses_a_previously_unresolved_original_into_a_publishable_document(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch)
    from pam.market import calendar_sources
    from pam.market.calendar_sources import CalendarResponse
    from pam.market.calendar_models import CalendarCheck,CalendarDocument
    def unsupported(*args,**kwargs):raise ValueError('UNSUPPORTED_FORMAT')
    monkeypatch.setattr(collector,'parse_document',unsupported)
    args=dict(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert collector.run_collection(**args)['failed']==1
    assert CalendarDocument.objects.count()==1
    later=SLOT+timedelta(hours=1)
    monkeypatch.setattr(collector,'utc_now',lambda:later+timedelta(seconds=30))
    monkeypatch.setattr(collector,'parse_document',calendar_sources.parse_document)
    def not_modified(request,*,headers,guard):
        assert headers=={'If-None-Match':'calendar-1'}
        return CalendarResponse(b'',{},request.url,later+timedelta(seconds=20),304)
    reader.fetch=not_modified
    assert collector.run_collection(**{**args,'slot':later})['published']==1
    assert CalendarDocument.objects.exclude(metadata=[]).count()==1
    assert CalendarCheck.objects.filter(status='FAILED').count()==1


def test_us_last_business_day_is_not_dropped_at_shanghai_new_year(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch)
    from pam.market import calendar_sources
    from pam.market.calendar_sources import CalendarRequest,CalendarResponse
    instant=datetime(2026,12,31,16,15,tzinfo=timezone.utc)
    url='https://www.nyse.com/trade/hours-calendars'
    monkeypatch.setattr(collector,'source_specs',lambda:[CalendarRequest('nyse',url,kind='ANNUAL')])
    monkeypatch.setattr(collector,'utc_now',lambda:instant+timedelta(seconds=30))
    value={**metadata(),'calendar_id':'us_nyse','timezone':'America/New_York'}
    def fetch(request,*,headers,guard):
        return CalendarResponse(json.dumps([value]).encode(),{},url,instant+timedelta(seconds=20),200)
    reader.fetch=fetch
    result=collector.run_collection(slot=instant,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert result['published']==1


@pytest.mark.parametrize('source,identifiers,url',[('sse',('cn_sse',),URL),
    ('chinamoney',('abc_counter_bond','cn_interbank_bond'),'https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254572.html')])
def test_conflicting_notices_leave_a_failed_check_and_forward_unknown(env,monkeypatch,source,identifiers,url):
    collector,reader=arrange(env,monkeypatch)
    from pam.market.calendar_sources import CalendarRequest,CalendarResponse
    from pam.market.calendar_models import CalendarCheck
    from pam.market import calendar_runtime
    rows=[CalendarRequest(source,url,kind='ANNUAL')]
    values={url:[metadata(calendar_id=identifier)for identifier in identifiers]}
    for i,field in enumerate(('closed_dates','open_dates')):
        detail=url.replace('10802507',str(10802508+i))if source=='sse'else url.replace('3254572',str(3254573+i))
        rows.append(CalendarRequest(source,detail,kind='NOTICE'))
        values[detail]=[]
        for identifier in identifiers:
            value={**metadata(calendar_id=identifier),'kind':'NOTICE','complete':False,'coverage_start':None,'coverage_end':None,
                'published_on':'2026-11-07','closed_dates':[],'open_dates':[]}
            value[field]=['2026-11-09'];values[detail].append(value)
    monkeypatch.setattr(collector,'source_specs',lambda:rows)
    def fetch(request,*,headers,guard):
        return CalendarResponse(json.dumps(values[request.url]).encode(),{},request.url,SLOT+timedelta(seconds=20),200)
    reader.fetch=fetch
    result=collector.run_collection(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert result['pending']==len(identifiers)
    reason='CALENDAR_REVISION_UNRESOLVED:'+','.join(f'{identifier}@2026'for identifier in sorted(identifiers))
    assert CalendarCheck.objects.filter(status='FAILED',reason=reason).exists()
    snapshot=calendar_runtime.read_revisions(SLOT+timedelta(seconds=31))
    unresolved=calendar_runtime._select(snapshot,SLOT+timedelta(seconds=31)).unresolved
    assert all(unresolved[identifier].isoformat()=='2026-11-07'for identifier in identifiers)


def test_verified_expired_annual_seed_is_not_requested_again_after_new_year(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch)
    from pam.market.calendar_store import archive_document
    from pam.market.calendar_sources import CalendarRequest
    archive_document('sse',URL,json.dumps([metadata()]).encode(),SLOT,env['store'],lambda:None,
        {'calendar':[metadata()],'request':CalendarRequest('sse',URL).identity})
    instant=datetime(2027,1,1,1,15,tzinfo=timezone.utc)
    monkeypatch.setattr(collector,'utc_now',lambda:instant+timedelta(seconds=30))
    result=collector.run_collection(slot=instant,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert result['attempted']==0 and reader.calls==0


@pytest.mark.parametrize('mixed',[False,True])
def test_lending_only_capture_is_explicitly_irrelevant_while_mixed_scope_stays_unknown(env,monkeypatch,mixed):
    from pam.market import calendar_collection as collector
    from pam.market.calendar_sources import CalendarRequest,CalendarResponse
    from pam.market.calendar_models import CalendarCheck,CalendarRevision
    from tests.market.test_calendar_cn import document
    url='https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254577.html'
    paragraphs=['全国银行间拆借市场2026年11月9日休市，11月10日起照常开市。']
    if mixed:paragraphs.append('银行间债券市场2026年11月11日休市。')
    body=document('chinamoney','关于2026年全国银行间拆借市场节假日休市安排的通知',paragraphs,'2026-11-07').encode()
    request=CalendarRequest('chinamoney',url,'NOTICE')
    monkeypatch.setattr(collector,'source_specs',lambda:(request,))
    monkeypatch.setattr(collector,'_live_check',lambda:None)
    monkeypatch.setattr(collector,'utc_now',lambda:SLOT+timedelta(seconds=30))
    class Reader:
        def fetch(self,request,*,headers,guard):return CalendarResponse(body,{},url,SLOT+timedelta(seconds=20),200)
    result=collector.run_collection(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert result['published']==0 and CalendarRevision.objects.count()==0
    terminal=CalendarCheck.objects.exclude(status='ATTEMPT').get()
    assert terminal.status==('FAILED'if mixed else'SUCCESS')
    assert terminal.reason==('CALENDAR_NOTICE_UNRESOLVED'if mixed else'CALENDAR_SOURCE_IRRELEVANT')


@pytest.mark.parametrize('number,published,title,message', [
    (72, date(2026, 11, 20), 'The Nasdaq Stock Market: Global Trading Hours Schedule',
     'Beginning on December 6th, The Nasdaq Stock Market will offer new trading hours from 9 p.m. ET to 3:55 a.m. ET.'),
    (73, date(2026, 11, 23), 'Nasdaq Pricing Updates Operative December 6, 2026',
     'The Nasdaq Stock Market will use the same pre-market liquidity codes for the Night session.'),
])
@pytest.mark.parametrize('additional_text', ['', 'Nasdaq U.S. equities and options markets will be closed on Thursday, November 26, 2026.'])
@pytest.mark.parametrize('archived', [False, True])
def test_nasdaq_review_resolves_only_the_verified_original(env, monkeypatch, number, published, title, message, archived, additional_text):
    from hashlib import sha256
    from pam.market import calendar_collection as collector, calendar_us
    from pam.market.calendar_models import CalendarCheck, CalendarRevision
    from pam.market.calendar_sources import CalendarRequest, CalendarResponse
    from pam.market.calendar_store import archive_document, record_check

    slot = datetime(2026, 11, 25, 3, 15, tzinfo=timezone.utc)
    query = f'id=ETA2026-{number}'
    url = f'https://www.nasdaqtrader.com/TraderNews.aspx?{query}'
    heading = f'Equity Trader Alert #2026 - {number} {title}'
    verified_body = f'''<div id="HTA2"><div id="NewsHeader"><p>{published.strftime('%A, %B %d, %Y')}</p>
    <h2>{heading}</h2></div><div id="MainContainer"><div class="newscontentbox2"><p>{message}</p><p><!-- update --></p></div></div></div>'''.encode()
    monkeypatch.setitem(calendar_us._NASDAQ_REVIEWED_NOTICES, query.casefold(),
                        (heading, published, sha256(message.encode()).hexdigest()))
    body = verified_body.replace(b'<!-- update -->', additional_text.encode())
    if additional_text:
        for alias in (url.replace('ETA', 'eta'), url.replace('ETA', '%45TA')):
            assert not calendar_us.is_nasdaq_irrelevant_notice(alias, body, slot)
            assert calendar_us.parse_us('nasdaq', alias, body, slot) == []
    request = CalendarRequest('nasdaq', url, 'NOTICE')
    clock = [slot + timedelta(seconds=30)]
    monkeypatch.setattr(collector, 'source_specs', lambda: () if archived else (request,))
    monkeypatch.setattr(collector, '_live_check', lambda: None)
    monkeypatch.setattr(collector, 'utc_now', lambda: clock[0])
    if archived:
        previous = slot - timedelta(days=1)
        document = archive_document('nasdaq', url, body, previous, env['store'], lambda: None,
                                    {'request': request.identity})
        record_check(slot_at=previous, source_key='nasdaq', url=url, request_key=request.request_key,
                     status='FAILED', reason='CALENDAR_NOTICE_UNRESOLVED', checked_at=previous,
                     document=document, write_guard=lambda: None)

    class Reader:
        allow_fetch = not archived

        def fetch(self, request, *, headers, guard):
            assert self.allow_fetch, 'An archive-only check must not fetch the source.'
            return CalendarResponse(body, {}, url, clock[0], 200)

    reader = Reader()
    args = dict(store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=reader, scheduled=archived)
    collector.run_collection(slot=slot, **args)
    latest = CalendarCheck.objects.exclude(status='ATTEMPT').order_by('-checked_at').first()
    assert latest.status == ('FAILED' if additional_text else 'SUCCESS')
    expected_reason = collector.ARCHIVED_NOTICE_REVIEW if archived else 'CALENDAR_SOURCE_IRRELEVANT'
    assert latest.reason == ('CALENDAR_NOTICE_UNRESOLVED' if additional_text else expected_reason)
    if archived and not additional_text:
        assert latest.document_id == document.pk and latest.checked_at > previous
        assert CalendarCheck.objects.filter(status='FAILED').count() == 1
        clock[0] += timedelta(hours=1)
        collector.run_collection(slot=slot + timedelta(hours=1), **args)
        assert CalendarCheck.objects.filter(status='SUCCESS').count() == 1
        regular_slot = slot + timedelta(hours=10)
        clock[0] = regular_slot + timedelta(seconds=30)
        reader.allow_fetch = True
        monkeypatch.setattr(collector, 'source_specs', lambda: (request,))
        assert collector.run_collection(slot=regular_slot, **args)['attempted'] == 1
        assert CalendarCheck.objects.filter(status='SUCCESS', reason='CALENDAR_SOURCE_IRRELEVANT').count() == 1
    assert not CalendarRevision.objects.exists()


def test_current_annual_remains_in_daily_checks_after_its_listing_page_moves(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch)
    from pam.market.calendar_store import archive_document
    from pam.market.calendar_sources import CalendarRequest,CalendarResponse
    value=metadata(year=2027,coverage_start='2027-01-01',coverage_end='2027-12-31',closed_dates=['2027-01-01'])
    body=json.dumps([value]).encode()
    archive_document('sse',URL,body,SLOT,env['store'],lambda:None,
        {'calendar':[value],'request':CalendarRequest('sse',URL).identity})
    monkeypatch.setattr(collector,'source_specs',lambda:[])
    instant=datetime(2027,1,4,1,15,tzinfo=timezone.utc)
    monkeypatch.setattr(collector,'utc_now',lambda:instant+timedelta(seconds=30))
    def fetch(request,*,headers,guard):
        reader.calls+=1
        return CalendarResponse(body,{},request.url,instant+timedelta(seconds=20),200)
    reader.fetch=fetch
    result=collector.run_collection(slot=instant,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert reader.calls==1 and result['published']==1


def test_rolling_us_annual_page_is_rechecked_after_known_year_expires(env,monkeypatch):
    collector,reader=arrange(env,monkeypatch)
    from pam.market.calendar_store import archive_document
    from pam.market.calendar_sources import CalendarRequest,CalendarResponse
    url='https://www.nasdaqtrader.com/Trader.aspx?id=Calendar'
    old=metadata(calendar_id='us_nasdaq',timezone='America/New_York')
    archive_document('nasdaq',url,json.dumps([old]).encode(),SLOT,env['store'],lambda:None,
        {'calendar':[old],'request':CalendarRequest('nasdaq',url).identity})
    monkeypatch.setattr(collector,'source_specs',lambda:[CalendarRequest('nasdaq',url,'ANNUAL')])
    instant=datetime(2027,1,4,15,15,tzinfo=timezone.utc)
    monkeypatch.setattr(collector,'utc_now',lambda:instant+timedelta(seconds=30))
    value={**old,'year':2027,'coverage_start':'2027-01-01','coverage_end':'2027-12-31','closed_dates':['2027-01-01']}
    def fetch(request,*,headers,guard):
        reader.calls+=1
        return CalendarResponse(json.dumps([value]).encode(),{},url,instant+timedelta(seconds=20),200)
    reader.fetch=fetch
    result=collector.run_collection(slot=instant,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert reader.calls==1 and result['published']==1

def test_scheduled_calendar_separates_listing_and_annual_cadence(env, monkeypatch):
    collector, reader = arrange(env, monkeypatch)
    from pam.market.calendar_sources import CalendarRequest, CalendarResponse

    listing = CalendarRequest('sse', 'https://www.sse.com.cn/disclosure/announcement/general/')
    annual = CalendarRequest('sse', URL, kind='ANNUAL')
    current = datetime(2026, 11, 7, 0, 15, tzinfo=timezone.utc)
    requests = []

    monkeypatch.setattr(collector, 'source_specs', lambda: (listing, annual))
    monkeypatch.setattr(collector, 'utc_now', lambda: current + timedelta(seconds=30))
    from pam.market import calendar_store

    def parse(source_key, url, body, *args, **kwargs):
        return json.loads(body)

    monkeypatch.setattr(collector, 'parse_document', parse)
    monkeypatch.setattr(calendar_store, '_parse_document', parse)

    def fetch(request, *, headers, guard):
        guard()
        requests.append(request.kind)
        body = json.dumps([metadata()] if request.kind == 'ANNUAL' else []).encode()
        return CalendarResponse(body, {}, request.url, current + timedelta(seconds=20), 200)

    reader.fetch = fetch
    args = dict(store=env['store'], guard=lambda: None, write_guard=lambda: None,
                transport=reader, scheduled=True)
    assert collector.run_collection(slot=current, **args)['published'] == 1
    current += timedelta(hours=1)
    assert collector.run_collection(slot=current, **args)['attempted'] == 0
    current += timedelta(hours=8)
    assert collector.run_collection(slot=current, **args)['attempted'] == 1
    assert requests == ['LIST', 'ANNUAL', 'LIST']


def test_scheduled_calendar_follows_up_failed_regular_window_once(env, monkeypatch):
    collector, reader = arrange(env, monkeypatch)
    from pam.market.calendar_sources import CalendarRequest

    listing = CalendarRequest('sse', 'https://www.sse.com.cn/disclosure/announcement/general/')
    current = datetime(2026, 11, 7, 0, 15, tzinfo=timezone.utc)
    monkeypatch.setattr(collector, 'source_specs', lambda: (listing,))
    monkeypatch.setattr(collector, 'utc_now', lambda: current + timedelta(seconds=30))

    def fetch(request, *, headers, guard):
        raise ValueError('temporarily unavailable')

    reader.fetch = fetch
    args = dict(store=env['store'], guard=lambda: None, write_guard=lambda: None,
                transport=reader, scheduled=True)
    assert collector.run_collection(slot=current, **args)['failed'] == 1
    current += timedelta(hours=1)
    assert collector.run_collection(slot=current, **args)['failed'] == 1
    current += timedelta(hours=1)
    assert collector.run_collection(slot=current, **args)['attempted'] == 0


def test_failed_discovered_notice_is_retried_without_refetching_listing(env, monkeypatch):
    collector, reader = arrange(env, monkeypatch)
    from pam.market.calendar_sources import CalendarRequest, CalendarResponse

    listing = CalendarRequest('sse', 'https://www.sse.com.cn/disclosure/announcement/general/')
    notice = CalendarRequest('sse', URL, kind='NOTICE')
    current = datetime(2026, 11, 7, 0, 15, tzinfo=timezone.utc)
    requests = []
    monkeypatch.setattr(collector, 'source_specs', lambda: (listing,))
    monkeypatch.setattr(collector, 'discover_documents', lambda *_: (notice,))
    monkeypatch.setattr(collector, 'parse_document', lambda *_, **__: [])
    monkeypatch.setattr(collector, 'utc_now', lambda: current + timedelta(seconds=30))

    def fetch(request, *, headers, guard):
        requests.append(request.kind)
        if request.kind == 'NOTICE':
            raise ValueError('temporarily unavailable')
        return CalendarResponse(b'[]', {}, request.url, current + timedelta(seconds=20), 200)

    reader.fetch = fetch
    args = dict(store=env['store'], guard=lambda: None, write_guard=lambda: None,
                transport=reader, scheduled=True)
    assert collector.run_collection(slot=current, **args)['failed'] == 1
    current += timedelta(hours=1)
    assert collector.run_collection(slot=current, **args)['failed'] == 1
    assert requests == ['LIST', 'NOTICE', 'NOTICE']


def test_forward_calendar_excludes_retired_roots_and_archived_discovery(env,monkeypatch):
    from pam.market import calendar_collection as collector, calendar_sources
    from pam.jobs import weekly_fund_policy as weekly
    from pam.market.calendar_models import CalendarCheck
    slot = datetime(2026,11,23,9,15,tzinfo=timezone.utc)
    monkeypatch.setattr(weekly,'_value',weekly.expected_manifest(slot.isoformat()))
    monkeypatch.setattr(collector,'utc_now',lambda:slot)
    monkeypatch.setattr(collector,'_live_check',lambda:None)
    seen=set()
    class Reader:
        def fetch(self,request,*,headers,guard):
            seen.add(request.source_key)
            raise ValueError('SYNTHETIC_STOP')
    collector.run_collection(slot=slot,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert seen == set(weekly.CALENDAR_SOURCES)
    assert not CalendarCheck.objects.filter(source_key='cifm').exists()
    request = next(r for r in calendar_sources.source_specs() if r.source_key=='cifm')
    monkeypatch.setattr(weekly,'active_at',lambda at:True)
    with pytest.raises(ValueError,match='RETIRED'):
        calendar_sources.CalendarTransport().fetch(request,headers={},guard=lambda:None)
