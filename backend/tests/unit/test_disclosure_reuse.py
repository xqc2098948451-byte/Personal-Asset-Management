from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
from types import SimpleNamespace

import pytest

from pam.market.disclosure_reuse import fee_text, slot_detail


def test_fee_text_shared_by_independent_consumers(tmp_path):
    calls = []
    body = b'%PDF-example'

    def extract(value):
        calls.append(value)
        return '同一份产品资料概要'

    assert fee_text(tmp_path, body, extract=extract) == '同一份产品资料概要'
    assert fee_text(tmp_path, body, extract=extract) == '同一份产品资料概要'
    assert calls == [body]


def test_detail_reuses_exact_slot_and_preserves_wire_time(tmp_path):
    store = SimpleNamespace(root=tmp_path / 'bodies')
    slot = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
    now = slot + timedelta(seconds=1)
    url = 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=123'
    sent = []

    def fetch():
        sent.append(now)
        return SimpleNamespace(url=url, body=b'<html>detail</html>', fetched_at=now,
                               headers={'content-type': 'text/html'})

    first = slot_detail(store, slot, url, fetch=fetch, guard=lambda: None, clock=lambda: now)
    second = slot_detail(store, slot, url, fetch=fetch, guard=lambda: None, clock=lambda: now)
    assert first.fetched_at == second.fetched_at == now
    assert first.body == second.body
    assert sent == [now]

    slot += timedelta(minutes=15)
    now = slot + timedelta(seconds=2)
    third = slot_detail(store, slot, url, fetch=fetch, guard=lambda: None, clock=lambda: now)
    assert third.fetched_at == now
    assert sent == [first.fetched_at, now]


def test_detail_does_not_repeat_an_already_attempted_request(tmp_path):
    store = SimpleNamespace(root=tmp_path / 'bodies')
    slot = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
    url = 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=123'
    sent = []

    def fail():
        sent.append(url)
        raise ValueError('upstream failed')

    with pytest.raises(ValueError, match='upstream failed'):
        slot_detail(store, slot, url, fetch=fail, guard=lambda: None, clock=lambda: slot)
    with pytest.raises(ValueError, match='FUND_RETURN_DETAIL_FETCH_FAILED'):
        slot_detail(store, slot, url, fetch=fail, guard=lambda: None, clock=lambda: slot)
    assert sent == [url]


def test_concurrent_detail_consumers_receive_one_exact_capture(tmp_path):
    store = SimpleNamespace(root=tmp_path / 'bodies')
    slot = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
    url = 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=123'
    request_started = Event()
    second_ready = Event()

    def nav_fetch():
        request_started.set()
        assert second_ready.wait(timeout=10)
        return SimpleNamespace(url=url, fetched_at=slot, body=b'one official response',
                               headers={'content-type': 'text/plain'})

    def report_fetch():
        pytest.fail('Report sent a duplicate detail request')

    def get(fetch, guard):
        return slot_detail(store, slot, url, fetch=fetch, guard=guard, clock=lambda: slot)

    with ThreadPoolExecutor(max_workers=2) as pool:
        nav = pool.submit(get, nav_fetch, lambda: None)
        assert request_started.wait(timeout=10)
        report = pool.submit(get, report_fetch, second_ready.set)
        assert nav.result(timeout=10).body == report.result(timeout=10).body
