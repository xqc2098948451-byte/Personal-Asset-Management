"""One bounded anonymous official UI/XHR capture over sandboxed CDP pipes.

No replay POST, arbitrary browser URL, persisted browser profile or debugging TCP
listener. The browser callback closes before the official opportunity completes.
"""
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from hashlib import sha256
import base64
import json
import os
from pathlib import Path
import re
import select
import stat
import subprocess
import tempfile
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from .official_profiles import registered_profile
from .official_transport import GenericOfficialSourceTransport, WireResponse

OFFICIAL_UI_URL = 'https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/'
QUOTE_URL = 'https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation'
BEIJING = ZoneInfo('Asia/Shanghai')


class QuoteCaptureRejected(ValueError):
    """A bounded local reason; never an upstream exception or response body."""
    def __init__(self, reason, *, completed_capture=None, http_failure=None):
        super().__init__(reason)
        self.completed_capture=completed_capture
        self.http_failure=http_failure


def _json(raw):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result: raise QuoteCaptureRejected('DUPLICATE_QUERY_FIELD')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def checked_quote_request(request, day):
    if (type(day) is not date or type(request) is not dict or request.get('url') != QUOTE_URL
            or request.get('method') != 'POST' or type(request.get('postData')) is not str
            or len(request['postData']) > 1024):
        raise QuoteCaptureRejected('QUOTE_REQUEST_SCOPE')
    exact = registered_profile('CHINABOND_ABC_0002').request_body(day.isoformat())
    try:
        actual = _json(request['postData'])
        if actual != json.loads(exact) or any(type(value) is not str for value in actual.values()):
            raise ValueError()
    except (ValueError, TypeError):
        raise QuoteCaptureRejected('QUOTE_REQUEST_SCOPE') from None
    return exact


def anonymous_headers(headers):
    # Browser cookie state never grants request authority. Strip browser-added
    # credentials and disable content encoding so CDP UTF-8 bodies are exact.
    allowed = {'accept','accept-language','user-agent','content-type'}
    return [dict(name=key, value=value) for key,value in headers.items()
        if key.lower() in allowed and type(value) is str and len(value)<=1024]


@dataclass(frozen=True, slots=True)
class QuoteUIEvidence:
    query_identity: str
    response_identity: str
    page_url: str
    title: str
    selected_date: str
    trader_code: str
    raw_sha256: str
    captured_at: datetime
    row_count: int
    network_request_id: str = ''
    fetch_request_id: str = ''

    def payload(self):
        from .contracts import canonical
        value=dict(schema_version=1,**asdict(self))
        value['captured_at']=self.captured_at.isoformat()
        return dict(value,sha256=sha256(canonical(value).encode()).hexdigest())

    def validate(self, candidate, binding):
        title = re.fullmatch(r'农业银行(\d{4})年(\d{1,2})月(\d{1,2})日柜台流通式债券报价（现券买卖）', self.title)
        if (title is None or self.page_url != OFFICIAL_UI_URL or self.trader_code != '0002'
                or self.query_identity != binding.query_identity or self.response_identity != self.query_identity
                or self.raw_sha256 != candidate.raw_sha256 or self.captured_at != candidate.captured_at
                or self.selected_date != candidate.request_context_date
                or date(*map(int,title.groups())).isoformat() != self.selected_date
                or type(self.row_count) is not int or self.row_count != len(candidate.rows)):
            raise QuoteCaptureRejected('UI_XHR_BINDING')
        if any(type(value) is not str or re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',value) is None
                for value in (self.network_request_id,self.fetch_request_id)):
            raise QuoteCaptureRejected('UI_XHR_IDENTITY')


@dataclass(frozen=True, slots=True)
class MatchedQuoteCapture:
    candidate: object
    date_binding: object
    ui_evidence: QuoteUIEvidence

    def validate(self, observed_on):
        from .adapters.chinabond_abc import ChinaBondQuoteCandidate
        from .bond_quotes import DateBindingEvidence
        from pam.core.values import require_utc
        if (type(self.candidate) is not ChinaBondQuoteCandidate or type(self.date_binding) is not DateBindingEvidence
                or type(self.ui_evidence) is not QuoteUIEvidence or type(self.candidate.rows) is not tuple
                or (self.candidate.source_id,self.candidate.profile_id,self.candidate.profile_version,self.candidate.validator_version)!=
                   ('SOURCE05','CHINABOND_ABC_0002','1','S05-REAL-OBSERVED-STRICT-v2')):
            raise QuoteCaptureRejected('TYPED_CAPTURE_REQUIRED')
        require_utc(self.candidate.captured_at)
        day = self.date_binding.validate(self.candidate, observed_on)
        if day > self.candidate.captured_at.astimezone(BEIJING).date():
            raise QuoteCaptureRejected('FUTURE_QUOTE_DATE')
        self.ui_evidence.validate(self.candidate, self.date_binding)
        return day


@dataclass(frozen=True, slots=True)
class CapturedQuoteResponse:
    response: WireResponse
    ui_evidence: QuoteUIEvidence
    feedback: tuple = ()


@dataclass(frozen=True, slots=True)
class CapturedQuoteHTTPFailure:
    """Complete bounded error entity, never a publishable quote candidate."""
    response: WireResponse
    feedback: tuple
    headers: tuple = field(repr=False)


def browser_arguments(binary, profile, *, selected_ip=None):
    args=[str(binary), '--remote-debugging-pipe', '--headless', '--no-first-run',
        '--no-default-browser-check', '--disable-background-networking', '--disable-component-update',
        '--disable-default-apps', '--disable-sync', '--disable-breakpad', '--no-proxy-server',
        '--disable-extensions', '--disable-dev-shm-usage', '--window-size=1365,1024',
        '--lang=zh-CN', '--disable-quic', '--user-data-dir='+str(profile)]
    if selected_ip is not None:
        from .official_network import _public_ip
        peer=_public_ip(selected_ip)
        address='['+str(peer)+']' if peer.version==6 else str(peer)
        args.append('--host-resolver-rules=MAP www.chinabond.com.cn '+address+',MAP * ~NOTFOUND')
    return args+['about:blank']


class CDPPipeClient:
    """Linux-only, NUL-delimited CDP; no third-party browser runtime required."""
    def __init__(self, binary, *, temporary_root):
        if os.name != 'posix': raise QuoteCaptureRejected('BROWSER_LINUX_REQUIRED')
        from .official_network import _resolve_public
        from .source_policy import system_clock
        profile=registered_profile('CHINABOND_ABC_0002')
        selected=_resolve_public(profile,system_clock().mono+profile.dns_timeout,system_clock)
        self._temporary = tempfile.TemporaryDirectory(prefix='source05-cdp-', dir=temporary_root)
        self._read, child_write = os.pipe()
        child_read, self._write = os.pipe()
        self._next_id, self._pending, self._buffer = 0, {}, bytearray()
        self.events = []
        # Popen's preexec_fn is unsafe in scheduler threads. A tiny isolated
        # Python exec helper performs dup2 in its own fresh process instead.
        import sys
        helper = ('import os,sys; r=int(sys.argv[1]); w=int(sys.argv[2]); '
            'rr=os.dup(r); ww=os.dup(w); os.dup2(rr,3,inheritable=True); '
            'os.dup2(ww,4,inheritable=True); os.set_inheritable(3,True); '
            'os.set_inheritable(4,True); os.closerange(5,1024); '
            'os.execv(sys.argv[3],sys.argv[3:])')
        env = {key:value for key,value in os.environ.items() if key in
            {'PATH','HOME','LANG','LC_ALL','TZ','XDG_RUNTIME_DIR','TMPDIR','LD_LIBRARY_PATH'}}
        try:
            self.process = subprocess.Popen([sys.executable,'-I','-B','-c',helper,str(child_read),str(child_write),
                *browser_arguments(binary, self._temporary.name,selected_ip=selected)], pass_fds=(child_read,child_write),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=env, start_new_session=True)
        except Exception:
            os.close(self._read); os.close(self._write); self._temporary.cleanup()
            raise QuoteCaptureRejected('BROWSER_LAUNCH_FAILED') from None
        finally:
            os.close(child_read); os.close(child_write)

    def _receive(self, deadline):
        while b'\0' not in self._buffer:
            remaining = deadline-time.monotonic()
            if remaining <= 0 or not select.select([self._read],[],[],remaining)[0]:
                raise QuoteCaptureRejected('CDP_TIMEOUT')
            chunk = os.read(self._read,65536)
            if not chunk: raise QuoteCaptureRejected('CDP_CLOSED')
            self._buffer.extend(chunk)
            if len(self._buffer)>6*1024*1024: raise QuoteCaptureRejected('CDP_SIZE')
        raw,_,tail = self._buffer.partition(b'\0')
        self._buffer = bytearray(tail)
        message = _json(raw)
        if 'id' in message: self._pending[message['id']] = message
        else:
            if len(self.events)>=2048: raise QuoteCaptureRejected('CDP_EVENT_LIMIT')
            self.events.append(message)

    def command(self, method, params=None, *, session=None, timeout=10):
        self._next_id += 1
        identity = self._next_id
        message = dict(id=identity, method=method, params=params or {})
        if session: message['sessionId']=session
        raw = json.dumps(message,separators=(',',':')).encode()+b'\0'
        while raw:
            sent=os.write(self._write,raw)
            if sent<=0: raise QuoteCaptureRejected('CDP_CLOSED')
            raw=raw[sent:]
        deadline=time.monotonic()+timeout
        while identity not in self._pending: self._receive(deadline)
        result=self._pending.pop(identity)
        if 'error' in result: raise QuoteCaptureRejected('CDP_COMMAND_REJECTED')
        return result.get('result',{})

    def next_event(self, *, timeout=.1):
        if not self.events:
            try: self._receive(time.monotonic()+timeout)
            except QuoteCaptureRejected as exc:
                if str(exc)!='CDP_TIMEOUT': raise
        return self.events.pop(0) if self.events else None

    def close(self):
        import signal
        # Kill the dedicated process group before deleting its ephemeral state.
        try:
            os.killpg(self.process.pid,signal.SIGTERM)
            try: self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid,signal.SIGKILL); self.process.wait(timeout=3)
        except ProcessLookupError: self.process.wait(timeout=3)
        finally:
            os.close(self._read); os.close(self._write); self._temporary.cleanup()


class SandboxedQuoteCapture:
    def __init__(self, store, *, transport=None, binary=None, cdp_factory=None):
        from .source_policy import SourceCoordinator
        self.store = store
        self.transport = transport or GenericOfficialSourceTransport(SourceCoordinator())
        root=Path(store.root).parent if store is not None else Path('.')
        self.binary=Path(binary) if binary is not None else root/'runtime/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell'
        self.cdp_factory=cdp_factory or CDPPipeClient
        self.attempted=False
        self.received=False

    def capture(self, *, quotation_date, request_guard):
        self.attempted=False;self.received=False
        if type(quotation_date) is not date or not callable(request_guard):
            raise QuoteCaptureRejected('CAPTURE_CONTEXT')
        if not self.binary.is_file(): raise QuoteCaptureRejected('BROWSER_UNAVAILABLE')
        request_guard()
        captured=self.transport.request_captured('CHINABOND_ABC_0002', quotation_date=quotation_date.isoformat(),
            capture=lambda before_send:self._browser(quotation_date,before_send), request_guard=request_guard)
        from .adapters.chinabond_abc import ChinaBondABCAdapter
        from .bond_quotes import DateBindingEvidence
        # This adapter call archives THIS response; it never invokes fetch().
        request_guard()
        candidate=ChinaBondABCAdapter(self.transport,self.store).accept_captured(
            captured.response,quotation_date=quotation_date.isoformat())
        ui=captured.ui_evidence
        binding=DateBindingEvidence(quotation_date,quotation_date,ui.query_identity,ui.query_identity,
            ui.response_identity,candidate.raw_evidence_id,candidate.raw_sha256,candidate.validator_version,
            True,'CONFLICT_FREE')
        result=MatchedQuoteCapture(candidate,binding,ui)
        result.validate(quotation_date)
        return result

    def _profile_parent(self):
        if self.store is None:raise QuoteCaptureRejected('BROWSER_PRIVATE_ROOT')
        body=Path(self.store.root)
        if not body.is_absolute() or body.parent==body:raise QuoteCaptureRejected('BROWSER_PRIVATE_ROOT')
        self.store._check_components(body)
        if not body.is_dir() or body.resolve(strict=True)!=body:raise QuoteCaptureRejected('BROWSER_PRIVATE_ROOT')
        parent=body.parent
        if os.name=='posix':
            self.store.require_private_root()
            info=parent.stat()
            if info.st_uid!=os.geteuid() or info.st_mode & 0o022:raise QuoteCaptureRejected('BROWSER_PRIVATE_ROOT')
        target=parent/'source05-browser'
        if target==body:raise QuoteCaptureRejected('BROWSER_PRIVATE_ROOT')
        self.store._check_components(target)
        target.mkdir(mode=0o700,exist_ok=True)
        self.store._check_components(target)
        info=target.lstat()
        if (not stat.S_ISDIR(info.st_mode) or target.resolve(strict=True).parent!=parent.resolve(strict=True)
                or os.name=='posix' and (info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700)):
            raise QuoteCaptureRejected('BROWSER_PRIVATE_ROOT')
        return target

    def _browser(self, day, before_send):
        client=self.cdp_factory(self.binary,temporary_root=self._profile_parent())
        def actual_send():
            before_send()
            self.attempted=True
        def received():self.received=True
        runner=_BrowserCapture(client,day,actual_send,on_response=received)
        try:
            try:return runner.run()
            except QuoteCaptureRejected as error:
                if runner.response is not None:
                    error.completed_capture=CapturedQuoteResponse(runner.response,None,runner.feedback)
                raise
        finally:
            try:client.close()
            except Exception:
                from .official_network import TransportRejected
                raise TransportRejected('CLOSE_UNKNOWN') from None


class _BrowserCapture:
    """Finite UI actions and event handling; fake CDP is injectable in pure tests."""
    def __init__(self, client, day, before_send, *, on_response=None):
        self.client,self.day,self.before_send=client,day,before_send
        self.session=None
        self.selected=False
        self.request_id=self.network_id=None
        self.response=None
        self.total_requests=self.total_bytes=0
        self.query_identity='cdp-'+uuid4().hex
        self.completed=False
        self.feedback=()
        self.on_response=on_response
        self.wire_deadline=None

    def command(self, method, params=None):
        timeout=10
        if self.wire_deadline is not None:
            timeout=min(timeout,self.wire_deadline-time.monotonic())
            if timeout<=0:raise QuoteCaptureRejected('QUOTE_WIRE_TIMEOUT')
        return self.client.command(method,params,session=self.session,timeout=timeout)

    def evaluate(self, expression):
        result=self.command('Runtime.evaluate',dict(expression=expression,returnByValue=True))
        if result.get('exceptionDetails'): raise QuoteCaptureRejected('UI_OBSERVATION_FAILED')
        return result.get('result',{}).get('value')

    def click(self, point):
        if (type(point) is not dict or any(type(point.get(k)) not in (float,int) for k in ('x','y'))
                or not 0<point['x']<1365 or not 0<point['y']<1024):
            raise QuoteCaptureRejected('UI_CONTROL_UNAVAILABLE')
        self.command('Input.dispatchMouseEvent',dict(type='mousePressed',button='left',clickCount=1,**point))
        self.command('Input.dispatchMouseEvent',dict(type='mouseReleased',button='left',clickCount=1,**point))

    def point(self, selector):
        # Read-only DOM; selection happens through trusted input events.
        return self.evaluate('''(()=>{const n=document.querySelector('''+json.dumps(selector)+''');
          if(!n)return null;const r=n.getBoundingClientRect();
          return r.width&&r.height?{x:r.x+r.width/2,y:r.y+r.height/2}:null})()''')

    def calendar_point(self):
        return self.evaluate('''(()=>{for(const f of document.querySelectorAll('iframe')){
          const fr=f.getBoundingClientRect();if(!fr.width||!fr.height)continue;
          let d;try{d=f.contentDocument}catch(e){continue}if(!d)continue;
          const vals=[...d.querySelectorAll('input')].map(n=>String(n.value));
          if(!vals.includes('''+json.dumps(str(self.day.year))+''')||
             !vals.some(v=>Number(v)==='''+str(self.day.month)+'''))continue;
          const cells=[...d.querySelectorAll('td.Wday,td.Wwday,td.Wtoday,td.Wselday')]
            .filter(n=>n.textContent.trim()==='''+json.dumps(str(self.day.day))+'''&&
              !/other|invalid|disabled/i.test(n.className));
          if(cells.length!==1)continue;const r=cells[0].getBoundingClientRect();
          if(r.width&&r.height)return{x:fr.x+r.x+r.width/2,y:fr.y+r.y+r.height/2};
        }return null})()''')

    def handle(self, event):
        if event.get('sessionId')!=self.session:return
        method,p=event.get('method'),event.get('params',{})
        if method=='Network.dataReceived':
            self.total_bytes+=p.get('dataLength',0)
            if self.total_bytes>12*1024*1024: raise QuoteCaptureRejected('PAGE_BYTE_BUDGET')
        elif method=='Network.loadingFinished':
            if p.get('requestId')==self.network_id:self.completed=True
        elif method=='Fetch.authRequired':
            self.command('Fetch.continueWithAuth',dict(requestId=p['requestId'],authChallengeResponse={'response':'CancelAuth'}))
            raise QuoteCaptureRejected('ANONYMOUS_AUTH_REQUIRED')
        elif method=='Fetch.requestPaused':
            self.paused(p)

    def response_bytes(self, identity):
        handle=self.command('Fetch.takeResponseBodyAsStream',{'requestId':identity})['stream']
        value=bytearray()
        try:
            while True:
                size=min(65536,2097153-len(value))
                chunk=self.command('IO.read',dict(handle=handle,size=size))
                raw=base64.b64decode(chunk['data'],validate=True) if chunk.get('base64Encoded') else chunk['data'].encode('utf-8')
                if len(raw)>size:raise QuoteCaptureRejected('QUOTE_STREAM_SIZE')
                value.extend(raw)
                if len(value)>2097152:raise QuoteCaptureRejected('QUOTE_SIZE')
                if chunk.get('eof') is True:return bytes(value)
                if not raw:raise QuoteCaptureRejected('QUOTE_STREAM_EMPTY')
        finally:
            self.command('IO.close',dict(handle=handle))

    def paused(self, p):
        identity=p['requestId'];request=p['request']
        status=p.get('responseStatusCode')
        if p.get('responseErrorReason'):
            raise QuoteCaptureRejected('BROWSER_RESPONSE_FAILED')
        if status is not None:
            forward_body=None
            if 300<=status<400:
                self.command('Fetch.failRequest',dict(requestId=identity,errorReason='BlockedByClient'))
                raise QuoteCaptureRejected('BROWSER_REDIRECT_DENIED')
            headers=p.get('responseHeaders',[])
            if request.get('url')==QUOTE_URL and identity==self.request_id:
                if (type(status) is not int or not 200<=status<600 or len(headers)>100
                        or sum(len(h['name'])+len(h['value']) for h in headers)>16384):
                    raise QuoteCaptureRejected('QUOTE_RESPONSE_HEADERS')
                enc=[h['value'].lower() for h in headers if h['name'].lower()=='content-encoding']
                if enc and enc!=['identity']: raise QuoteCaptureRejected('QUOTE_ENCODING')
                mime=[h['value'] for h in headers if h['name'].lower()=='content-type']
                if len(mime)>1 or 200<=status<300 and len(mime)!=1:raise QuoteCaptureRejected('QUOTE_MIME')
                self.feedback=tuple(h['value'] for h in headers if h['name'].lower()=='retry-after')
                lengths=[h['value'] for h in headers if h['name'].lower()=='content-length']
                if lengths and (len(lengths)!=1 or not lengths[0].isdigit() or int(lengths[0])>2097152):
                    raise QuoteCaptureRejected('QUOTE_SIZE')
                transfer=[h['value'].lower() for h in headers if h['name'].lower()=='transfer-encoding']
                if transfer and (transfer!=['chunked'] or lengths):raise QuoteCaptureRejected('QUOTE_FRAMING')
                if self.on_response:self.on_response()
                raw=self.response_bytes(identity)
                if lengths and len(raw)!=int(lengths[0]):raise QuoteCaptureRejected('QUOTE_TRUNCATED')
                profile=registered_profile('CHINABOND_ABC_0002')
                if not 200<=status<300:
                    response=WireResponse(profile.profile_id,profile.version,profile.validator_binding,status,
                        raw,mime[0] if mime else '',sha256(raw).hexdigest(),datetime.now(timezone.utc))
                    safe_headers=tuple((h['name'].lower(),h['value']) for h in headers if h['name'].lower() in
                        {'content-type','content-length','content-encoding','transfer-encoding','retry-after'})
                    raise QuoteCaptureRejected('QUOTE_HTTP_STATUS',
                        http_failure=CapturedQuoteHTTPFailure(response,self.feedback,safe_headers))
                from .source05_security import validate_source05_response
                verdict=validate_source05_response(raw,endpoint=QUOTE_URL,method='POST',
                    request=json.loads(profile.request_body(self.day.isoformat())),mime=mime[0],schema_version=profile.validator_binding)
                if not verdict.accepted: raise QuoteCaptureRejected('QUOTE_SCHEMA_SECURITY')
                self.response=WireResponse(profile.profile_id,profile.version,profile.validator_binding,status,
                    raw,mime[0],sha256(raw).hexdigest(),datetime.now(timezone.utc))
                forward_body=raw
            # No upstream cookie survives even within the disposable context.
            clean=[h for h in headers if h['name'].lower() not in {'set-cookie','set-cookie2'}]
            if p.get('resourceType')=='Document':
                clean.append(dict(name='Content-Security-Policy',value='connect-src '+QUOTE_URL+"; worker-src 'none'; object-src 'none'; form-action 'none'"))
            if forward_body is not None:
                # Streaming transfers ownership from Chromium. Forward only
                # the exact validated entity bytes from THIS intercepted XHR;
                # this is not a synthetic response or a replay HTTP request.
                clean=[h for h in clean if h['name'].lower() not in {'content-length','transfer-encoding','connection','keep-alive'}]
                clean.append(dict(name='Content-Length',value=str(len(forward_body))))
                self.command('Fetch.fulfillRequest',dict(requestId=identity,responseCode=status,responseHeaders=clean,
                    body=base64.b64encode(forward_body).decode()))
            else:
                self.command('Fetch.continueResponse',dict(requestId=identity,responseCode=status,responseHeaders=clean))
            return
        self.total_requests+=1
        if self.total_requests>96:raise QuoteCaptureRejected('PAGE_REQUEST_BUDGET')
        if request.get('method')=='POST':
            try:
                exact=checked_quote_request(request,self.day)
                allowed=self.selected and self.request_id is None
            except ValueError: allowed=False
            if not allowed:
                self.command('Fetch.failRequest',dict(requestId=identity,errorReason='BlockedByClient'))
                return
            self.request_id,self.network_id=identity,p.get('networkId')
            if type(self.network_id) is not str:raise QuoteCaptureRejected('XHR_IDENTITY_UNAVAILABLE')
            self.query_identity='cdp-'+sha256((self.query_identity+':'+self.session+':'+self.network_id).encode()).hexdigest()
            headers=anonymous_headers(request.get('headers',{}))+[{'name':'Accept-Encoding','value':'identity'}]
            params=dict(requestId=identity,postData=base64.b64encode(exact).decode(),headers=headers)
            # Persisted reservation/claim already exist. Fresh scope/time check
            # is adjacent to the sole command that releases this actual POST.
            self.before_send()
            self.wire_deadline=time.monotonic()+registered_profile('CHINABOND_ABC_0002').total_timeout
            self.command('Fetch.continueRequest',params)
            return
        from urllib.parse import urlsplit
        url=urlsplit(request.get('url',''))
        static=p.get('resourceType') in {'Script','Stylesheet','Image','Font'}
        document=(request.get('url')==OFFICIAL_UI_URL or
            p.get('resourceType')=='Document' and 'My97DatePicker' in url.path and url.path.endswith(('.htm','.html')))
        safe=(request.get('method')=='GET' and url.scheme=='https' and url.hostname=='www.chinabond.com.cn'
            and url.port in (None,443) and url.username is None and url.password is None
            and len(request['url'])<=2048 and (static or document))
        if not safe:
            self.command('Fetch.failRequest',dict(requestId=identity,errorReason='BlockedByClient'))
            return
        headers=anonymous_headers(request.get('headers',{}))+[{'name':'Accept-Encoding','value':'identity'}]
        self.command('Fetch.continueRequest',dict(requestId=identity,headers=headers))

    def run(self):
        context=self.client.command('Target.createBrowserContext',{'disposeOnDetach':True})['browserContextId']
        self.client.command('Browser.setDownloadBehavior',dict(behavior='deny',browserContextId=context))
        target=self.client.command('Target.createTarget',dict(url='about:blank',browserContextId=context))['targetId']
        self.session=self.client.command('Target.attachToTarget',dict(targetId=target,flatten=True))['sessionId']
        for method,params in [('Page.enable',{}),('Runtime.enable',{}),('Network.enable',{'maxTotalBufferSize':3*1024*1024}),
                ('Network.setCacheDisabled',{'cacheDisabled':True}),('Network.setBypassServiceWorker',{'bypass':True}),
                ('Emulation.setTimezoneOverride',{'timezoneId':'Asia/Shanghai'}),
                ('Fetch.enable',dict(patterns=[{'urlPattern':'*','requestStage':stage} for stage in ('Request','Response')],handleAuthRequests=True))]:
            self.command(method,params)
        self.command('Page.navigate',{'url':OFFICIAL_UI_URL})
        deadline=time.monotonic()+60
        stage='bank';last_poll=0
        while time.monotonic()<deadline:
            if self.wire_deadline is not None and time.monotonic()>self.wire_deadline:
                raise QuoteCaptureRejected('QUOTE_WIRE_TIMEOUT')
            event=self.client.next_event(timeout=.05)
            if event:self.handle(event)
            if self.client.events:continue
            if time.monotonic()-last_poll<.1:continue
            last_poll=time.monotonic()
            if stage=='bank':
                point=self.point('#Banks0002')
                if point:self.click(point);stage='calendar'
            elif stage=='calendar':
                point=self.point('#dateselect')
                if point:self.click(point);stage='day'
            elif stage=='day':
                point=self.calendar_point()
                if point:self.selected=True;self.click(point);stage='response'
            elif self.response is not None and self.completed:
                state=self.evaluate(r'''(()=>{const titles=[...document.querySelectorAll('body *')]
                  .filter(n=>n.children.length===0).map(n=>n.textContent.trim())
                  .filter(s=>/^农业银行\d{4}年\d{1,2}月\d{1,2}日柜台流通式债券报价（现券买卖）$/.test(s));
                  const rows=[...document.querySelectorAll('#xqmmbody > tr')].map(n=>[...n.cells].map(c=>c.textContent.trim()))
                    .filter(r=>r.length>=10);return{url:location.href,titles,rows}})()''')
                raw=_json(self.response.body)
                rows=state['rows']
                if (len(state['titles'])!=1 or state['url']!=OFFICIAL_UI_URL
                        or [r[1] for r in rows]!=[r['bondCode'] for r in raw['cashBondList']]
                        or any(r[0]!='农业银行' for r in rows)):
                    continue
                ui=QuoteUIEvidence(self.query_identity,self.query_identity,state['url'],state['titles'][0],
                    self.day.isoformat(),'0002',self.response.sha256,self.response.captured_at,len(rows),
                    network_request_id=self.network_id,fetch_request_id=self.request_id)
                # The typed candidate/evidence binding is created only after
                # strict validation and durable archive of this exact response.
                return CapturedQuoteResponse(self.response,ui,self.feedback)
        raise QuoteCaptureRejected('UI_CAPTURE_TIMEOUT')
