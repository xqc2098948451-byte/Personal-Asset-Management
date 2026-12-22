"""Offline coverage of the bounded monitor scan and exact umbrella admission."""
from datetime import date, datetime, timezone, timedelta
import json
from types import SimpleNamespace

import pytest

from pam.market import purchase_monitor_collection as monitor
from pam.market.purchase_monitor_parser import parse_notice
from pam.market.purchase_monitor_scope import MonitorEIDRequest, universe, validate_catalogue
from pam.market.purchase_notices.us_equity import umbrella_identity


@pytest.mark.parametrize('parent,published', [('000218', '2025-03-06'), ('000216', '2024-11-19')])
@pytest.mark.parametrize('upgrading', [False, True])
def test_historical_windows_are_resumable(monkeypatch, parent, published, upgrading):
    day = date(2026, 11, 18)
    calls, documents = [], []
    previous = dict(parser_version='old', checked_on=day.isoformat()) if upgrading else {}
    monkeypatch.setattr(monitor, '_saved_notices', lambda *_: {})
    monkeypatch.setattr(monitor, '_retained', lambda *_: (None, None))
    monkeypatch.setattr(monitor, '_publish_document', lambda *a, **kw: documents.append(a[3]))
    collector = SimpleNamespace(clock=lambda: datetime.now(timezone.utc))

    def read(request, kind):
        assert kind == 'CATALOG' and (request.end - request.start).days < 366
        calls.append(request)
        rows = []
        if request.start <= date.fromisoformat(published) <= request.end:
            rows.append(dict(fundCode=parent, fundId=universe()[parent]['fund_id'], uploadInfoId=123,
                             reportName='暂停大额申购业务的公告', tableName='PDF', reportSendDate=published))
        return json.dumps(dict(aaData=rows, iTotalRecords=len(rows), iTotalDisplayRecords=len(rows))).encode(), SimpleNamespace(pk=len(calls))

    step = lambda state, capacity: monitor._collect_page(collector, None, parent, state, day, read, lambda: capacity)
    state = step(previous, True)
    assert state['status'] == 'IN_PROGRESS'
    assert step(state, False) == state and len(calls) == 1
    result = step(state, True)
    assert calls[1].end + timedelta(days=1) == calls[0].start
    assert calls[1].start == day - timedelta(days=730)
    assert result['checked_on'] == day.isoformat() and len(result['pages']) == 2
    assert [doc['reportSendDate'] for doc in documents] == [published]
    assert monitor.review_window(day, result)[0] == day - timedelta(days=7)


@pytest.mark.parametrize('parent,manager,code,name', [
    ('160719', '嘉实', '160719', '嘉实黄金证券投资基金（LOF）'),
    ('161116', '易方达', '007976', '易方达黄金主题证券投资基金（LOF）'),
    ('164701', '汇添富', '018543', '汇添富黄金及贵金属证券投资基金（LOF）'),
    ('020602', '易方达', '020602', '易方达中证红利低波动交易型开放式指数证券投资基金发起式联接基金'),
])
def test_exact_manager_and_body(parent, manager, code, name):
    day = date(2025, 3, 6)
    request = MonitorEIDRequest.umbrella(parent, day, day)
    from urllib.parse import parse_qs
    params = {v['name']: v['value'] for v in json.loads(parse_qs(request.query)['aoData'][0])}
    assert params['fundCompanyShortName'] == manager and params['fundCode'] == ''
    title = manager + '基金关于暂停旗下部分基金申购和定期定额投资的公告'
    row = dict(fundCode=None, fundId=None, organName=manager, reportSendDate=str(day),
               uploadInfoId=123, tableName='PDF', reportName=title)
    assert validate_catalogue(parent, [row], observed_on=day) == [row]
    with pytest.raises(ValueError):
        validate_catalogue(parent, [dict(row, organName=manager + '其他')], observed_on=day)
    assert umbrella_identity(parent, code)
    assert umbrella_identity(parent, name)
    assert not umbrella_identity(parent, '007977 9' + code + '8 其他黄金证券投资基金')
    body = title + '公告送出日期:2025年3月6日自2025年3月7日起暂停旗下部分基金申购及定期定额投资。' + name
    result = parse_notice(body, title=title, parent=parent, shares=universe()[parent]['shares'], published_on=str(day))
    assert {e['share_code'] for e in result['events']} == set(universe()[parent]['shares'])
    single = parse_notice(body.replace(name, code), title=title, parent=parent,
                          shares=universe()[parent]['shares'], published_on=str(day))
    assert {e['share_code'] for e in single['events']} == {code}


def test_only_the_printed_e_share_gets_the_persistent_cap():
    title = '国泰黄金ETF联接基金E类份额暂停大额申购及定期定额投资业务的公告'
    text = (title + '公告送出日期:2025年3月6日基金主代码000218暂停大额申购起始日2025年3月7日'
            '限制申购金额2000000.00限制定期定额投资金额2000000.00'
            '本基金E类份额（基金代码022502）单个开放日每个基金账户的累计申购（含定期定额投资）金额不得超过200万元。')
    def parse(body):
        return parse_notice(body, title=title, parent='000218', shares=universe()['000218']['shares'],
                            published_on='2025-03-06')['events']
    assert {(e['share_code'], e['limit'], e['operation']) for e in parse(text)} == {
        ('022502', '2000000', 'PURCHASE'), ('022502', '2000000', 'DCA')}
    assert not parse(text.replace('200万元', '300万元'))
    assert not parse(text.replace('022502', '004253'))


def test_manager_pagination_skips_siblings_and_recovers_from_oversize(monkeypatch):
    parent = '161116'
    day = date(2026, 11, 18)
    collector = SimpleNamespace(clock=lambda: datetime.now(timezone.utc))
    monkeypatch.setattr(monitor, '_saved_notices', lambda *_: {})
    monkeypatch.setattr(monitor, '_retained', lambda *_: (None, None))
    accepted, requests = [], []
    monkeypatch.setattr(monitor, '_publish_document', lambda *a, **kw: accepted.append(a[3]['uploadInfoId']))

    def read(request, kind):
        requests.append(request)
        assert kind == 'CATALOG'
        rows = []
        if request.manager and len(requests) == 4:
            for doc, code, manager in ((1, None, '易方达'), (2, '999999', '易方达'), (3, None, '其他')):
                rows.append(dict(fundCode=code, fundId=None, organName=manager, reportSendDate=str(day),
                                 uploadInfoId=doc, tableName='PDF', reportName='暂停申购业务公告'))
        total = 401 if len(requests) == 3 else len(rows)
        return (json.dumps(dict(iTotalRecords=total, iTotalDisplayRecords=total, aaData=rows)).encode(),
                SimpleNamespace(pk=len(requests)))

    state = {}
    for _ in range(12):
        state = monitor._collect_page(collector, None, parent, state, day, read, lambda: True)
        if state['status'] == 'CHECKED':
            break
        assert not state.get('reviewed_on')
    assert state['reviewed_on'] == str(day)
    assert [r.manager for r in requests[:4]] == [False, False, True, True]
    assert requests[3].start > requests[2].start and requests[3].end == requests[2].end
    assert requests[-1].start == day - timedelta(days=730)
    assert accepted == [1]


def test_umbrella_title_alone_does_not_bind_unrelated_body(monkeypatch):
    from hashlib import sha256
    from pam.market import purchase_monitor_store as store

    day = date(2025, 3, 6)
    title = '易方达黄金主题证券投资基金（LOF）暂停申购的公告'
    row = dict(fundCode=None, fundId=None, organName='易方达', reportSendDate=str(day),
               uploadInfoId=1, tableName='PDF', reportName=title)
    monkeypatch.setattr(store, '_check_evidence', lambda *_: day)
    monkeypatch.setattr(store, 'extract_pdf', lambda _: title + '公告送出日期:2025年3月6日其他基金007977')
    raw = b'pdf'
    evidence = SimpleNamespace(body_id=sha256(raw).hexdigest(), mime_type='application/pdf')
    with pytest.raises(store.UnrelatedUmbrella):
        store._build_payload('161116', raw, row, evidence=evidence, catalog_evidence=None)
