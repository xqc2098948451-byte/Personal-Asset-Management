"""Process intercepted requests while waiting for a CDP command response.

The navigation response can depend on Fetch.continueRequest. Merely queuing
that event until Page.navigate returns deadlocks the initial document load.
"""
import json
import os
import re
import time


def visible_control_point(self, selector):
    # A styled radio can be hidden while its associated label is the UI control.
    return self.evaluate('''(()=>{const n=document.querySelector('''+json.dumps(selector)+''');
      if(!n)return null;const targets=[n];
      if(n.id==='Banks0002'&&n.type==='radio'&&n.name==='Banks'){
        const labels=[...n.labels].filter(l=>l.textContent.trim()==='农业银行');
        if(labels.length===1)targets.push(labels[0]);
      }
      for(const t of targets){const r=t.getBoundingClientRect();
        if(r.width&&r.height)return{x:r.x+r.width/2,y:r.y+r.height/2};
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
    client = self.cdp_factory(self.binary, temporary_root=self._profile_parent())
    def actual_send():
        before_send()
        self.attempted = True
    def received():
        self.received = True
    class NavigationBrowserCapture(_BrowserCapture):
        point = visible_control_point
    runner = NavigationBrowserCapture(client, day, actual_send, on_response=received)
    client.event_handler = runner.handle
    self.last_failure = None
    try:
        try:
            return runner.run()
        except QuoteCaptureRejected as error:
            self.last_failure = dict(reason=str(error) if re.fullmatch('[A-Z][A-Z0-9_]{0,95}', str(error)) else 'CAPTURE_REJECTED',
                                     last_cdp_method=getattr(client, 'last_command_method', None))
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


def make_navigation_capture(store, *, binary, transport=None):
    """Explicit provider for an independently manifested fix over a sealed base."""
    from .quote_capture import CDPPipeClient, SandboxedQuoteCapture
    class NavigationCDP(CDPPipeClient):
        command = pumping_command
    class NavigationCapture(SandboxedQuoteCapture):
        _browser = capture_browser
    return NavigationCapture(store, binary=binary, transport=transport, cdp_factory=NavigationCDP)
