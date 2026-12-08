"""Process intercepted requests while waiting for a CDP command response.

The navigation response can depend on Fetch.continueRequest. Merely queuing
that event until Page.navigate returns deadlocks the initial document load.
"""
import json
import os
import re
import time


def progress(runner,phase,**values):
    runner.diagnostic_phase=phase
    hook=getattr(runner,'diagnostic_hook',None)
    if hook:hook(phase,**values)


def empty_query_matches(state,raw,day):
    from .quote_capture import OFFICIAL_UI_URL
    return (type(state)is dict and type(raw)is dict and raw.get('cashBondList')==[]
            and state.get('url')==OFFICIAL_UI_URL and state.get('bank_selected')is True
            and state.get('date_value')==day.isoformat() and state.get('rows')==[])


def visible_control_point(self, selector):
    # A styled radio can be hidden while its associated label is the UI control.
    return self.evaluate('''(()=>{const n=document.querySelector('''+json.dumps(selector)+''');
      if(!n)return null;const targets=[n];
      if(n.id==='''+json.dumps('Banks'+self.profile.trader_code)+'''&&n.type==='radio'&&n.name==='Banks'){
        const names='''+json.dumps(self.profile.bank_names)+''';
        const labels=[...n.labels].filter(l=>names.includes(l.textContent.trim()));
        if(labels.length===1)targets.push(labels[0]);
      }
      for(const t of targets){const r=t.getBoundingClientRect();
        if(r.width&&r.height)return{x:r.x+r.width/2,y:r.y+r.height/2};
      }return null})()''')


def calendar_control_point(self):
    return self.evaluate('''(()=>{for(const f of document.querySelectorAll('iframe')){
      const fr=f.getBoundingClientRect();if(!fr.width||!fr.height)continue;
      let d;try{d=f.contentDocument}catch(e){continue}if(!d)continue;
      // The observed My97 header has month/year first, followed by clock
      // inputs. A minute/second must never supply a missing month match.
      const vals=[...d.querySelectorAll('input')].slice(0,2).map(n=>String(n.value).trim());
      const named={'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,
        '七':7,'八':8,'九':9,'十':10,'十一':11,'十二':12};
      const month=v=>named[v.replace(/月$/,'')]||(/^\\d{1,2}月?$/.test(v)?Number(v.replace(/月$/,'')):NaN);
      if(vals.length!==2||vals.filter(v=>v==='''+json.dumps(str(self.day.year))+'''||v==='''+json.dumps(str(self.day.year)+'年')+''').length!==1||
         vals.filter(v=>month(v)==='''+str(self.day.month)+''').length!==1)continue;
      const cells=[...d.querySelectorAll('td.Wday,td.Wwday,td.Wtoday,td.Wselday')]
        .filter(n=>n.textContent.trim()==='''+json.dumps(str(self.day.day))+'''&&
          !/other|invalid|disabled/i.test(n.className));
      if(cells.length!==1)continue;const r=cells[0].getBoundingClientRect();
      if(r.width&&r.height)return{x:fr.x+r.x+r.width/2,y:fr.y+r.y+r.height/2};
    }return null})()''')


def pumping_command(self, method, params=None, *, session=None, timeout=10):
    from .quote_capture import QuoteCaptureRejected
    stack = getattr(self, '_command_deadlines', None)
    if stack is None:
        self._command_deadlines = stack = []
    deadline = min(time.monotonic() + timeout, *stack) if stack else time.monotonic() + timeout
    stack.append(deadline)
    try:
        self.last_command_method = method
        self._next_id += 1
        identity = self._next_id
        message = dict(id=identity, method=method, params=params or {})
        if session:
            message['sessionId'] = session
        raw = json.dumps(message, separators=(',', ':')).encode() + b'\0'
        while raw:
            if time.monotonic() >= deadline:
                raise QuoteCaptureRejected('CDP_TIMEOUT')
            sent = os.write(self._write, raw)
            if sent <= 0:
                raise QuoteCaptureRejected('CDP_CLOSED')
            raw = raw[sent:]
        while identity not in self._pending:
            if time.monotonic() >= deadline:
                raise QuoteCaptureRejected('CDP_TIMEOUT')
            handler = getattr(self, 'event_handler', None)
            if self.events and handler is not None:
                handler(self.events.pop(0))
            else:
                self._receive(deadline)
        result = self._pending.pop(identity)
        if 'error' in result:
            raise QuoteCaptureRejected('CDP_COMMAND_REJECTED')
        return result.get('result', {})
    finally:
        stack.pop()


def capture_browser(self, day, before_send):
    # Lazy imports retain the exact frozen candidate/response class identities.
    from .quote_capture import _BrowserCapture, QuoteCaptureRejected, CapturedQuoteResponse
    progress(self,'DNS')
    self.last_failure=None
    try:
        client = self.cdp_factory(self.binary, temporary_root=self._profile_parent())
    except Exception as error:
        from .quote_diagnostics import SAFE_CODES
        self.last_failure=dict(reason=str(error)if str(error)in SAFE_CODES else'SETUP_UNKNOWN')
        raise
    def actual_send():
        before_send()
        self.attempted = True
    def received():
        self.received = True
    class NavigationBrowserCapture(_BrowserCapture):
        point = visible_control_point
        calendar_point = calendar_control_point
        run = capture_run
    runner = NavigationBrowserCapture(client, day, actual_send, on_response=received,
        on_progress=getattr(self,'diagnostic_hook',None), profile_id=self.profile.profile_id)
    client.event_handler = runner.handle
    self.last_failure = None
    try:
        try:
            return runner.run()
        except QuoteCaptureRejected as error:
            self.last_failure = dict(reason=str(error) if re.fullmatch('[A-Z][A-Z0-9_]{0,95}', str(error)) else 'CAPTURE_REJECTED',
                                     last_cdp_method=getattr(client, 'last_command_method', None))
            status=getattr(getattr(error,'http_failure',None),'response',None)
            status=getattr(status,'status',None)
            if type(status)is int:self.last_failure['http_status']=status
            if runner.response is not None:
                error.completed_capture = CapturedQuoteResponse(runner.response, None, runner.feedback)
            raise
    finally:
        try:
            client.close()
        except Exception:
            from .official_network import TransportRejected
            self.last_failure = dict(reason='CLOSE_UNKNOWN', last_cdp_method=getattr(client, 'last_command_method', None))
            raise TransportRejected('CLOSE_UNKNOWN') from None


def make_navigation_capture(store, *, binary, transport=None, profile_id=None, source_id=None):
    """Explicit provider for an independently manifested fix over a sealed base."""
    from .quote_capture import CDPPipeClient, SandboxedQuoteCapture
    class NavigationCDP(CDPPipeClient):
        command = pumping_command
    class NavigationCapture(SandboxedQuoteCapture):
        _browser = capture_browser
    return NavigationCapture(store, binary=binary, transport=transport, cdp_factory=NavigationCDP,
        profile_id=profile_id, source_id=source_id)


def capture_run(self):
    from .quote_capture import (
        OFFICIAL_UI_URL, QuoteCaptureRejected, QuoteUIEvidence, CapturedQuoteResponse, _json, quote_title_pattern,
    )
    progress(self,'CDP_SETUP')
    agent=self.client.command('Browser.getVersion').get('userAgent')
    if not isinstance(agent,str) or not 0<len(agent)<=1024:
        raise QuoteCaptureRejected('BROWSER_AGENT_UNAVAILABLE')
    context=self.client.command('Target.createBrowserContext',{'disposeOnDetach':True})['browserContextId']
    self.client.command('Browser.setDownloadBehavior',dict(behavior='deny',browserContextId=context))
    target=self.client.command('Target.createTarget',dict(url='about:blank',browserContextId=context))['targetId']
    self.session=self.client.command('Target.attachToTarget',dict(targetId=target,flatten=True))['sessionId']
    for method,params in [('Page.enable',{}),('Runtime.enable',{}),('Network.enable',{'maxTotalBufferSize':3*1024*1024}),
            ('Network.setUserAgentOverride',{'userAgent':agent,'acceptLanguage':'zh-CN,zh;q=0.9'}),
            ('Network.setCacheDisabled',{'cacheDisabled':True}),('Network.setBypassServiceWorker',{'bypass':True}),
            ('Emulation.setTimezoneOverride',{'timezoneId':'Asia/Shanghai'}),
            ('Fetch.enable',dict(patterns=[{'urlPattern':'*','requestStage':stage} for stage in ('Request','Response')],handleAuthRequests=True))]:
        self.command(method,params)
    progress(self,'NAVIGATE');self.command('Page.navigate',{'url':OFFICIAL_UI_URL})
    profile = self.profile
    bank_selector = '#Banks' + profile.trader_code
    title_pattern = json.dumps('^' + quote_title_pattern(profile) + '$')
    deadline=time.monotonic()+60
    stage='bank';last_poll=0
    progress(self,'BANK_SELECT')
    while time.monotonic()<deadline:
        if self.wire_deadline is not None and time.monotonic()>self.wire_deadline:
            raise QuoteCaptureRejected('QUOTE_WIRE_TIMEOUT')
        event=self.client.next_event(timeout=.05)
        if event:self.handle(event)
        if self.client.events:continue
        if time.monotonic()-last_poll<.1:continue
        last_poll=time.monotonic()
        if stage=='bank':
            point=self.point(bank_selector)
            if point:self.click(point);stage='calendar';progress(self,'DATE_SELECT')
        elif stage=='calendar':
            point=self.point('#dateselect')
            if point:self.click(point);stage='day';progress(self,'DATE_PICK')
        elif stage=='day':
            point=self.calendar_point()
            if point:self.selected=True;self.click(point);stage='response';progress(self,'WAIT_RESPONSE')
        elif self.response is not None and self.completed:
            state=self.evaluate(r'''(()=>{const titlePattern=new RegExp('''+title_pattern+r''');
              const titles=[...document.querySelectorAll('body b')]
              .map(n=>n.textContent.replace(/\s+/g,''))
              .filter(s=>titlePattern.test(s));
              const rows=[...document.querySelectorAll('#xqmmbody > tr')].map(n=>[...n.cells].map(c=>c.textContent.trim()))
                .filter(r=>r.length>=10);return{url:location.href,titles,rows,
                  bank_selected:document.querySelector('''+json.dumps(bank_selector)+r''')?.checked===true,
                  date_value:document.querySelector('#dateselect')?.value}})()''')
            raw=_json(self.response.body)
            rows=state['rows']
            if empty_query_matches(state,raw,self.day):
                from .quote_capture import EmptyQuoteUIEvidence
                progress(self,'UI_BINDING',query_verified=True)
                ui=EmptyQuoteUIEvidence(self.query_identity,self.query_identity,state['url'],self.day.isoformat(),
                    profile.trader_code,self.response.sha256,self.response.captured_at,0,self.network_id,self.request_id,True)
                return CapturedQuoteResponse(self.response,ui,self.feedback)
            if (len(state['titles'])!=1 or state['url']!=OFFICIAL_UI_URL
                    or [r[1] for r in rows]!=[r['bondCode'] for r in raw['cashBondList']]
                    or any(r[0] not in profile.bank_names for r in rows)):
                continue
            ui=QuoteUIEvidence(self.query_identity,self.query_identity,state['url'],state['titles'][0],
                self.day.isoformat(),profile.trader_code,self.response.sha256,self.response.captured_at,len(rows),
                network_request_id=self.network_id,fetch_request_id=self.request_id)
            progress(self,'UI_BINDING',query_verified=True)
            # The typed candidate/evidence binding is created only after
            # strict validation and durable archive of this exact response.
            return CapturedQuoteResponse(self.response,ui,self.feedback)
    raise QuoteCaptureRejected('UI_CAPTURE_TIMEOUT')
