"""Deterministic CDP request interception; no browser, DNS or live source."""
from datetime import date
import json

import pytest

from pam.market import quote_capture as capture


def test_capture_selects_chinese_locale_without_changing_stock_user_agent():
    calls=[]
    class ReachedNavigation(Exception):pass
    class Client:
        def command(self,method,params=None):
            if method=='Browser.getVersion':return {'userAgent':'original-stock-agent'}
            return {'browserContextId':'context','targetId':'target','sessionId':'session'}
    class Runner:
        client=Client()
        def command(self,method,params):
            calls.append((method,params))
            if method=='Page.navigate':raise ReachedNavigation()
    with pytest.raises(ReachedNavigation):capture.capture_run(Runner())
    override=next(params for method,params in calls if method=='Network.setUserAgentOverride')
    assert override=={'userAgent':'original-stock-agent','acceptLanguage':'zh-CN,zh;q=0.9'}
    assert calls[-1][0]=='Page.navigate'


def test_capture_does_not_navigate_without_the_actual_stock_agent():
    class Client:
        def command(self,*args,**kwargs):return {}
    class Runner:
        client=Client()
        def command(self,*args,**kwargs):pytest.fail('No navigation before stock agent verification')
    with pytest.raises(capture.QuoteCaptureRejected,match='BROWSER_AGENT_UNAVAILABLE'):
        capture.capture_run(Runner())


def test_navigation_pumps_paused_document_before_awaiting_navigation_reply(monkeypatch):
    client = object.__new__(capture.CDPPipeClient)
    client._write, client._next_id, client._pending, client.events = 987654, 0, {}, []
    state = dict(nav=None, paused=False, released=False)
    writes = []
    original_write = capture.os.write
    def write(fd, raw):
        if fd != 987654:
            return original_write(fd, raw)
        message = json.loads(raw.rstrip(b'\0')); writes.append(message)
        if message['method'] == 'Page.navigate':
            state['nav'] = message['id']
        elif message['method'] == 'Fetch.continueRequest':
            state['released'] = True
            client._pending[message['id']] = {'result': {}}
            client._pending[state['nav']] = {'result': {'frameId': 'frame-1'}}
        return len(raw)
    monkeypatch.setattr(capture.os, 'write', write)
    def receive(deadline):
        if not state['paused']:
            state['paused'] = True
            client.events.append(dict(sessionId='session-1', method='Fetch.requestPaused', params=dict(
                requestId='document-1', resourceType='Document', request={'url': capture.OFFICIAL_UI_URL, 'method': 'GET', 'headers': {}})))
        else:
            raise capture.QuoteCaptureRejected('CDP_TIMEOUT')
    client._receive = receive
    browser = capture._BrowserCapture(client, date(2026, 10, 30), lambda: pytest.fail('Document GET must not send quote POST'))
    browser.session = 'session-1'
    client.event_handler = browser.handle
    assert browser.command('Page.navigate', {'url': capture.OFFICIAL_UI_URL}) == {'frameId': 'frame-1'}
    assert state['released'] and [item['method'] for item in writes] == ['Page.navigate', 'Fetch.continueRequest']
    assert not client.events and not client._pending
    assert client._command_deadlines == []


def test_pump_preserves_rejections_and_does_not_release_disallowed_request(monkeypatch):
    client = object.__new__(capture.CDPPipeClient)
    client._write, client._next_id, client._pending, client.events = 987654, 0, {}, []
    original_write = capture.os.write
    monkeypatch.setattr(capture.os, 'write', lambda fd, raw: len(raw) if fd == 987654 else original_write(fd, raw))
    def reject(event):
        raise capture.QuoteCaptureRejected('ANONYMOUS_AUTH_REQUIRED')
    client.event_handler = reject
    received = []
    def receive(deadline):
        if received:
            raise capture.QuoteCaptureRejected('CDP_TIMEOUT')
        received.append(True)
        client.events.append({'method': 'Fetch.authRequired'})
    client._receive = receive
    with pytest.raises(capture.QuoteCaptureRejected, match='ANONYMOUS_AUTH_REQUIRED'):
        client.command('Page.navigate', {'url': capture.OFFICIAL_UI_URL})
    assert client._command_deadlines == []


def test_nested_commands_share_the_navigation_deadline(monkeypatch):
    from pam.market import quote_navigation as navigation
    client = object.__new__(capture.CDPPipeClient)
    client._write, client._next_id, client._pending, client.events = 987654, 0, {}, []
    original_write = capture.os.write
    monkeypatch.setattr(capture.os, 'write', lambda fd, raw: len(raw) if fd == 987654 else original_write(fd, raw))
    monkeypatch.setattr(navigation.time, 'monotonic', lambda: 100.0)
    deadlines = []
    def receive(deadline):
        deadlines.append(deadline)
        if len(deadlines) == 1:
            client.events.append({'method': 'Fetch.requestPaused'})
        else:
            raise capture.QuoteCaptureRejected('CDP_TIMEOUT')
    client._receive = receive
    client.event_handler = lambda event: client.command('Fetch.continueRequest', timeout=30)
    with pytest.raises(capture.QuoteCaptureRejected, match='CDP_TIMEOUT'):
        client.command('Page.navigate', timeout=1)
    assert deadlines == [101.0, 101.0] and client._command_deadlines == []


def test_expired_parent_deadline_never_releases_nested_quote_command(monkeypatch):
    from pam.market import quote_navigation as navigation
    client = object.__new__(capture.CDPPipeClient)
    client._write, client._next_id, client._pending, client.events = 987654, 0, {}, []
    clock, methods = [100.0], []
    original_write = capture.os.write
    def write(fd, raw):
        if fd != 987654:
            return original_write(fd, raw)
        methods.append(json.loads(raw.rstrip(b'\0'))['method'])
        return len(raw)
    monkeypatch.setattr(capture.os, 'write', write)
    monkeypatch.setattr(navigation.time, 'monotonic', lambda: clock[0])
    client._receive = lambda deadline: client.events.append({'method': 'Fetch.requestPaused'})
    def handler(event):
        clock[0] = 102.0
        client.command('Fetch.continueRequest', timeout=30)
    client.event_handler = handler
    with pytest.raises(capture.QuoteCaptureRejected, match='CDP_TIMEOUT'):
        client.command('Page.navigate', timeout=1)
    assert methods == ['Page.navigate'] and client._command_deadlines == []
