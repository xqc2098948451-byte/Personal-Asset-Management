"""Fixed anonymous official calendar requests and pure parser dispatch."""
from dataclasses import dataclass,field
from datetime import datetime,timezone
import ipaddress,json,time
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx
from .calendar_contracts import (validate_source_url, digest, MAX_DOCUMENT_BYTES,
    NASDAQ_HEADLINES_PAGE, NASDAQ_HEADLINES_RPC, NASDAQ_HEADLINES_REQUEST)
from .http import public_addresses

POST_URL='https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents'


@dataclass(frozen=True)
class CalendarRequest:
    source_key:str
    url:str
    kind:str='LIST'
    method:str='GET'
    data:dict=field(default_factory=dict)

    def __post_init__(self):
        validate_source_url(self.source_key,self.url)
        if self.kind not in('LIST','ANNUAL','NOTICE')or self.method not in('GET','POST'):
            raise ValueError('CALENDAR_REQUEST_KIND')
        if self.source_key == 'nasdaq' and self.url == NASDAQ_HEADLINES_RPC:
            if self.kind != 'LIST' or self.method != 'POST' or self.data != NASDAQ_HEADLINES_REQUEST:
                raise ValueError('CALENDAR_REQUEST_POST')
            return
        path=urlsplit(self.url).path
        prefixes={'chinamoney':('/chinese/','/ags/ms/cm-s-notice-query/contents'),
            'sse':('/disclosure/',),'sge':('/jjsnotice',),
            'nyse':('/trade/hours-calendars','/markets/hours-calendars','/api/notifications/public/'),
            'nasdaq':('/Trader.aspx','/TraderNews.aspx','/rss.aspx'),
            'cifm':('/fund/017641/announce/','/fund/019172/announce/')}
        admitted=prefixes[self.source_key]
        if self.source_key=='nasdaq':path=path.lower();admitted=tuple(p.lower()for p in admitted)
        if not any(path.startswith(p)for p in admitted):raise ValueError('CALENDAR_REQUEST_PATH')
        if self.method=='POST':
            if (self.source_key!='chinamoney'or self.url!=POST_URL or set(self.data)!={'channelId','pageSize','pageNo'}
                    or self.data['channelId']not in('2860','2497','2839')
                    or self.data['pageSize']!='100'or self.data['pageNo']!='1'):
                raise ValueError('CALENDAR_REQUEST_POST')
        elif self.data:raise ValueError('CALENDAR_GET_BODY')

    @property
    def identity(self):return dict(method=self.method,data=dict(self.data))

    @property
    def request_key(self):return digest(self.identity)


@dataclass(frozen=True)
class CalendarResponse:
    body:bytes
    headers:dict
    url:str
    fetched_at:datetime
    status:int


def source_specs():
    values=[CalendarRequest('chinamoney',POST_URL,method='POST',data=dict(channelId=c,pageSize='100',pageNo='1'))
        for c in('2860','2497','2839')]
    values.extend(CalendarRequest(key,url,kind)for key,url,kind in(
        ('sse','https://www.sse.com.cn/disclosure/dealinstruc/closed/list/','LIST'),
        ('sse','https://www.sse.com.cn/disclosure/announcement/general/','LIST'),
        ('sge','https://www.sge.com.cn/jjsnotice?cflag=1&p=1','LIST'),
        ('nyse','https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=100&pageNumber=0&sortKey=publishedDate&sortOrder=desc','LIST'),
        ('nyse','https://www.nyse.com/api/notifications/public/system/2/summaries/filter?pageSize=100&pageNumber=0&sortKey=publishedDate&sortOrder=desc','LIST'),
        ('cifm','https://www.cifm.com/fund/017641/announce/data_2723.xml','LIST'),
        ('cifm','https://www.cifm.com/fund/019172/announce/data_2723.xml','LIST'),
        ('chinamoney','https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254572.html','ANNUAL'),
        ('sse','https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml','ANNUAL'),
        ('sge','https://www.sge.com.cn/jjsnotice/10007108','ANNUAL'),
        ('nyse','https://www.nyse.com/trade/hours-calendars','ANNUAL'),
        ('nasdaq','https://www.nasdaqtrader.com/Trader.aspx?id=Calendar','ANNUAL')))
    values.append(CalendarRequest('nasdaq', NASDAQ_HEADLINES_RPC, method='POST',
                                  data=dict(NASDAQ_HEADLINES_REQUEST)))
    return tuple(values)


def parse_document(source_key,url,body,*,at,request=None):
    request=request or {'method':'GET','data':{}}
    CalendarRequest(source_key,url,method=request['method'],data=request['data'])
    path=urlsplit(url).path
    listing=(url==POST_URL or source_key=='sse'and path.endswith('/')
        or source_key=='sge'and path=='/jjsnotice'
        or source_key=='nyse'and path.endswith('/summaries/filter')
        or source_key=='nasdaq'and (path.lower()=='/rss.aspx' or url==NASDAQ_HEADLINES_RPC)
        or source_key=='cifm'and path.endswith('.xml'))
    if listing:
        validate_listing(source_key,body,url=url,at=at)
        return []
    if source_key in('chinamoney','sse','sge'):
        from .calendar_cn import parse_cn
        return parse_cn(source_key,url,body,at)
    from .calendar_us import parse_us
    return parse_us(source_key,url,body,at)


def validate_listing(source_key,body,*,url=None,at=None):
    if type(body)is not bytes or not body or len(body)>MAX_DOCUMENT_BYTES:
        raise ValueError('CALENDAR_LIST_SIZE')
    if source_key in('chinamoney','nyse'):
        value=json.loads(body)
        key='records'if source_key=='chinamoney'else'data'
        if (type(value)is not dict or type(value.get(key))is not list
                or any(type(row)is not dict for row in value[key])
                or source_key=='chinamoney'and value.get('head',{}).get('rep_code')!='200'):
            raise ValueError('CALENDAR_LIST_SHAPE')
    elif source_key == 'nasdaq' and url == NASDAQ_HEADLINES_RPC:
        from .calendar_us import nasdaq_headline_rows
        nasdaq_headline_rows(body, at)
    elif source_key in('nasdaq','cifm'):
        if b'<!DOCTYPE'in body.upper()or b'<!ENTITY'in body.upper():raise ValueError('CALENDAR_LIST_XML')
        try:root=ElementTree.fromstring(body)
        except ElementTree.ParseError as exc:raise ValueError('CALENDAR_LIST_XML')from exc
        if root.tag!=('rss'if source_key=='nasdaq'else'comment')or root.find('channel'if source_key=='nasdaq'else'items')is None:
            raise ValueError('CALENDAR_LIST_SHAPE')
    else:
        from .calendar_cn import _HTML
        root=_HTML(body.decode('utf-8-sig')).root
        # A challenge/login body cannot silently become a clean empty listing.
        if not any(node.attrs.get('href')for node in root.all(tag='a')):
            raise ValueError('CALENDAR_LIST_SHAPE')


def discover_documents(request,body,at):
    if request.source_key in('chinamoney','sse','sge'):
        from .calendar_cn import discover_cn
        rows=discover_cn(request.source_key,request.url,body,at)
    else:
        from .calendar_us import discover_us
        rows=discover_us(request.source_key,request.url,body,at)
    result=[]
    for row in rows[:64]:
        try:result.append(CalendarRequest(request.source_key,row['url'],row.get('kind','NOTICE')))
        except ValueError:continue
    return tuple(result)


class CalendarTransport:
    def __init__(self,*,transport=None,resolver=public_addresses,sleep=time.sleep,clock=time.monotonic):
        self.transport=transport;self.resolver=resolver;self.sleep=sleep;self.clock=clock
        self.next={};self.blocked=set()

    def fetch(self,request,*,headers,guard):
        from pam.jobs.collection_diagnostics import request as diagnostic_request, stage
        with diagnostic_request(getattr(request, 'source_key', None)), stage('wire'):
            return self._fetch(request, headers=headers, guard=guard)

    def _fetch(self,request,*,headers,guard):
        if type(request)is not CalendarRequest:raise ValueError('CALENDAR_TYPED_REQUEST')
        from pam.jobs import weekly_fund_policy as weekly
        if weekly.active_at(datetime.now(timezone.utc)) and request.source_key not in weekly.CALENDAR_SOURCES:
            raise ValueError('CALENDAR_SOURCE_RETIRED')
        host=urlsplit(request.url).hostname
        if host in self.blocked:raise ValueError('CALENDAR_HOST_BACKOFF')
        guard()
        try:addresses=self.resolver(host)
        except OSError as exc:raise ValueError('CALENDAR_SOURCE_DNS_FAILURE')from exc
        if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
            raise ValueError('CALENDAR_PUBLIC_DNS_REQUIRED')
        if not set(headers)<={'If-None-Match','If-Modified-Since'}or any(
                type(v)is not str or '\n'in v or '\r'in v or len(v)>1024 for v in headers.values()):
            raise ValueError('CALENDAR_CONDITIONAL_HEADERS')
        with httpx.Client(transport=self.transport,trust_env=False,auth=None,cookies={},follow_redirects=False,
                timeout=httpx.Timeout(25,connect=10),limits=httpx.Limits(max_connections=1,max_keepalive_connections=0),
                headers={'User-Agent':'Mozilla/5.0 (PAM calendar public monitoring)'}) as client:
            if request.url == NASDAQ_HEADLINES_RPC:
                # The official public page initializes a same-origin session for its listing.
                if request.data != NASDAQ_HEADLINES_REQUEST:
                    raise ValueError('CALENDAR_REQUEST_POST')
                landing = self._request(client, host, 'GET', NASDAQ_HEADLINES_PAGE, guard)
                if landing.status != 200 or b'id="curHeadlinesDiv"' not in landing.body:
                    raise ValueError('CALENDAR_NASDAQ_PUBLIC_PAGE')
                result = self._request(client, host, request.method, request.url, guard,
                    headers={'Referer': NASDAQ_HEADLINES_PAGE, 'Origin': 'https://www.nasdaqtrader.com'},
                    json={**request.data, 'id': int(request.data['id'])})
                if result.status != 200:
                    raise ValueError('CALENDAR_NASDAQ_LIST_STATUS')
                return result
            return self._request(client, host, request.method, request.url, guard, headers=headers,
                                 data=request.data if request.method == 'POST' else None)

    def _request(self, client, host, method, url, guard, **kwargs):
        from pam.jobs.collection_context import wait_for_host
        from pam.jobs.collection_diagnostics import record, response_status

        delay = max(0, self.next.get(host, 0) - self.clock())
        if delay:
            self.sleep(delay)
        guard()
        wait_for_host(host, guard)
        self.next[host] = self.clock() + 5
        record('send', 'START')
        guard()
        with client.stream(method, url, **kwargs) as response:
            response_status(response.status_code)
            if response.status_code in (429, 503):
                self.blocked.add(host)
                raise ValueError('CALENDAR_RETRY_AFTER_NEXT_SLOT')
            if response.is_redirect and response.status_code != 304:
                raise ValueError('CALENDAR_REDIRECT_REQUIRES_REVIEW')
            if response.status_code != 304:
                response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes():
                guard()
                body.extend(chunk)
                if len(body) > MAX_DOCUMENT_BYTES:
                    raise ValueError('CALENDAR_RESPONSE_SIZE')
            record('receive', 'OK')
            return CalendarResponse(bytes(body), {k: response.headers[k] for k in ('etag', 'last-modified', 'content-type')
                if k in response.headers}, str(response.url), datetime.now(timezone.utc), response.status_code)
