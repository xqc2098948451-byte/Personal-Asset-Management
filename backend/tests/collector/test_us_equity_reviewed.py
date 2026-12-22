"""Replay the tracked EID PDF originals, including documents stored as .body."""
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from pam.market.adapters.purchase_constraints_reviewed import load_reviewed
from pam.market.confirmed_funds import catalog
from pam.market.eid_transport import LiveEIDRequest
from pam.market.fund_announcements import CURRENT_PARSER_VERSION, extract_pdf, parse_announcement
from pam.market.fund_disclosure_store import select_current_channels
from pam.market.purchase_monitor_parser import NOTICE_V9, parse_notice
from pam.market.purchase_monitor_store import _validate_event
from pam.market.purchase_rules import resolve_purchase

ROOT = Path(__file__).resolve().parents[3] / 'docs/work-units'
SOURCE = 'SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018'
with (ROOT / (SOURCE + '-disclosures.csv')).open(encoding='utf-8-sig') as stream:
    ROWS = {r[3]: r for r in csv.reader(stream) if len(r) > 5}
GOLDEN = {
    '1500819': ('100', '10'), '1553296': ('50', '10'), '1586711': ('5', '5'),
    '1521869': ('10', '10'), '1530893': ('200', '200'), '1543694': ('10', '10'),
    '1543695': ('10', '10'), '1586689': ('100', '10'), '1585867': ('5', '5'),
    '1587707': ('10', '10'), '1573957': ('100', '100'), '1573958': ('100', '100'),
}
SUSPENDED = '1487831 1593287 1580422 1444273 1444269 1548362 1391840 1432279 1366381 1580423 1548363 1553145 1587379 1593178 1585966'.split()
ONLINE = ['1546135', '1546137']
HOLIDAYS = ['1413003', '1411046', '1408553', '1408555']


@pytest.mark.parametrize('doc', [*GOLDEN, *SUSPENDED, *ONLINE, *HOLIDAYS])
def test_golden(doc):
    parent, _, _, _, title, stamp = ROWS[doc][:6]
    digest = load_reviewed()['documents'][doc]['body_sha256']
    pdf = (ROOT / 'evidence' / SOURCE / 'raw' / (digest + '.body')).read_bytes()
    assert sha256(pdf).hexdigest() == digest
    text = extract_pdf(pdf)
    shares = {c: entry['share_class'] for c, entry in catalog()['shares'].items()
              if entry['parent_code'] == parent and entry['currency'] == 'CNY'}
    report = parse_announcement(parent, title=title, text=text, source_date=stamp, instance_id=doc,
        observed_on=date.fromisoformat(stamp), body_sha256=digest, parser_version=CURRENT_PARSER_VERSION)
    monitor = parse_notice(text, title=title, parent=parent, shares=shares, published_on=stamp,
                           parser_version=NOTICE_V9)
    assert parse_notice(text, title=title, parent=parent, shares=shares, published_on=stamp) == monitor
    assert report['parse_status'] == monitor['disposition'] == ('IRRELEVANT' if doc in HOLIDAYS else 'PARSED')
    if doc in HOLIDAYS:
        assert report['events'] == monitor['events'] == []
        return
    for item in monitor['events']:
        _validate_event(item, shares, NOTICE_V9)
    if doc in ('1548362', '1548363'):
        assert {e['channel'] for e in monitor['events'] if e['operation'] == 'PURCHASE'} == {
            'DIRECT_ONLINE', 'DIRECT_COUNTER', 'OTHER'}
        assert {e['channel'] for e in monitor['events'] if e['operation'] == 'DCA'} == {
            'MANAGER_OWN_DIRECT', 'OTHER'}
        assert all(e['effect'] == 'SUSPENDED' for e in monitor['events'])
    if doc in ONLINE:
        assert {e['channel'] for e in monitor['events'] if e['operation'] == 'PURCHASE'} == {
            'DIRECT_ONLINE', 'DIRECT_COUNTER', 'OTHER'}
        assert {e['channel'] for e in monitor['events'] if e['operation'] == 'DCA'} == {
            'MANAGER_OWN_DIRECT', 'OTHER'}
        for item in monitor['events']:
            opened = item['operation'] == 'PURCHASE' and item['channel'] == 'DIRECT_ONLINE'
            assert item['effect'] == ('LIMITED' if opened else 'SUSPENDED')
        return
    expected = {r['share_code'] for r in load_reviewed()['facts'] if r['notes']['document_id'] == doc}
    if doc in ('1573957', '1573958'):
        expected = set(shares)
    assert {e['share_code'] for e in report['events']} == expected
    for code in expected:
        for i, channel in enumerate(('MANAGER_OWN_DIRECT', 'OTHER')):
            row, = [e for e in report['events'] if e['share_code'] == code and e['channel'] in (channel, 'ALL_CHANNELS')]
            cap = '10' if code == '023422' else GOLDEN.get(doc, (None, None))[i]
            assert row['limit'] == cap
            assert row['status'] == ('LIMITED' if cap else 'SUSPENDED')
            assert row['threshold_inclusive'] == (doc not in ('1573957','1573958','1586689') if cap else None)
            assert set(row['aggregation_codes']) == (expected if doc in ('1585867','1586689') else {code})
            scopes = {channel, 'ALL'}
            if channel == 'MANAGER_OWN_DIRECT':
                scopes.update(('DIRECT_ONLINE', 'DIRECT_COUNTER'))
            matches = [e for e in monitor['events'] if e['share_code'] == code and e['channel'] in scopes]
            assert {e['operation'] for e in matches} >= {'PURCHASE', 'DCA'}
            assert all(e['effect'] == row['status'] and e['limit'] == cap for e in matches)


def test_reviewed_baselines():
    from pam.market.adapters.purchase_constraints import load_packaged
    facts = [f for f in load_packaged().facts if f.currency == 'CNY']
    assert len(facts) == 55
    for fact in facts:
        baseline = dict(data=dict(payload=fact.payload()), identity='baseline')
        rules = select_current_channels(fact.share_code, baseline=baseline, on_date=date(2026, 12, 1))
        for row in rules.values():
            assert row['supersedes'] == [fact.revision]
            assert row['status'] == fact.status
    for code in ('022523', '022525'):
        f = next(f for f in facts if f.share_code == code)
        for amount in (9999, 10000):
            decision = resolve_purchase(code, 'OTHER', date(2026, 12, 1), [f.payload()], [], {}, amount_minor=amount)
            assert bool(decision['reason']) == (amount == 10000)


def test_assessment_preserves_both_plan_channels():
    from pam.calculation.assessment import _execution_accounts
    account = {'entity': {'fund_code': '000834'}, 'data': {}}
    channels = {'MANAGER_OWN_DIRECT': [], 'OTHER': [{'effect': 'SUSPENDED'}]}
    result = list(_execution_accounts([('holding', account)], {'000834': channels}))
    assert [(channel, events) for _, _, channel, events, _ in result] == list(channels.items())
    assert all(multiple for _, _, _, _, multiple in result)


def test_unknown_and_channel_isolation():
    day = date(2026, 12, 1)
    direct = 'MANAGER_OWN_DIRECT'
    unrelated = dict(channel='OTHER', effect='SUSPENDED')
    assert resolve_purchase('000834', direct, day, [], [unrelated], {})['reason'] == (
        'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW')
    event = dict(share_code='000834', channel=direct, currency='CNY', status='OPEN',
                 revision='test', effective_date=str(day), source_date=str(day))
    assert not resolve_purchase('000834', direct, day, [event], [unrelated], {})['reason']
    assert resolve_purchase('000834', 'OTHER', day, [event], [], {})['reason'] == (
        'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW')


def test_dacheng_dual_monitor():
    from tests.collector.test_fund_announcements import DACHENG
    notice = parse_notice(DACHENG, title='大成纳斯达克100指数基金调整大额申购业务的公告',
                          parent='000834', shares={'000834': 'A', '008971': 'C'}, published_on='2026-11-27')
    assert notice['disposition'] == 'PARSED'
    assert {(item['channel'], item['limit']) for item in notice['events']} == {
        ('OTHER', '5'), ('MANAGER_OWN_DIRECT', '50')}
    assert {item['operation'] for item in notice['events']} == {'PURCHASE', 'DCA'}


def test_umbrella_query():
    day = date(2026, 12, 1)
    for code, manager in [('017641', '摩根'), ('161130', '易方达'), ('160213', '国泰')]:
        req = LiveEIDRequest.umbrella(code, day, day)
        values = {v['name']: v['value'] for v in json.loads(parse_qs(req.query)['aoData'][0])}
        assert values['fundCode'] == '' and values['fundCompanyShortName'] == manager
    with pytest.raises(ValueError):
        LiveEIDRequest.umbrella('000834', day, day)


def fixture_text(doc):
    return (Path(__file__).parents[1] / 'fixtures' / 'us_equity_notices' / f'eid_{doc}.txt').read_text(encoding='utf-8-sig')


@pytest.mark.parametrize('doc,parent,stamp,title', [
    ('1648219', code, '2026-12-18', '摩根基金管理（中国）有限公司关于旗下部分基金调整申购、定期定额投资及转换转入业务限制规则的公告')
    for code in ('017641', '019172')
] + [
    ('1649293', code, '2026-12-22', '关于旗下部分基金2026年12月25日暂停申购、赎回、转换、定期定额投资业务的提示性公告')
    for code in ('161125', '161130')
] + [
    ('1648874', code, '2026-12-21', '关于旗下部分基金2026年12月24日至12月25日期间因港股通非交易日及境外主要投资市场节假日暂停申购、赎回、转换、定期定额投资业务的公告')
    for code in ('017028', '160213')
] + [
    ('1626195', '000834', '2026-11-27', '大成纳斯达克100指数基金调整大额申购业务的公告'),
    ('1642403', '019524', '2026-12-04', '华泰柏瑞纳斯达克100ETF发起式联接(QDII)T类份额开放日常申购(赎回、定期定额投资)及限制大额申购公告'),
])
def test_eid_channels(doc, parent, stamp, title):
    from pam.market.adapters.purchase_constraints import load_packaged
    text = fixture_text(doc)
    day = date(2026, 12, 22)
    shares = {f.share_code: f for f in load_packaged().facts if f.currency == 'CNY'
              and catalog()['shares'][f.share_code]['parent_code'] == parent}
    live = parse_announcement(parent, title=title, text=text, source_date=stamp, instance_id=doc,
        observed_on=day, body_sha256=sha256(text.encode()).hexdigest(), parser_version=CURRENT_PARSER_VERSION)
    monitor = parse_notice(text, title=title, parent=parent, shares={k: f.share_class for k, f in shares.items()},
                           published_on=stamp, parser_version=NOTICE_V9)
    holiday = doc in ('1649293', '1648874')
    assert live['parse_status'] == monitor['disposition'] == ('IRRELEVANT' if holiday else 'PARSED')
    if holiday:
        assert live['reason'] == monitor['reason'] == 'FOREIGN_HOLIDAY_CALENDAR_ONLY'
        assert live['events'] == monitor['events'] == []
    disclosure = dict(identity=doc, data=dict(payload=live, observed_at=stamp + 'T12:00:00+08:00'))
    for code, fact in shares.items():
        baseline = dict(identity='baseline', data=dict(payload=fact.payload()))
        rules = select_current_channels(code, on_date=day, baseline=baseline, disclosures=[disclosure])
        if holiday:
            assert rules == select_current_channels(code, on_date=day, baseline=baseline)
            continue
        for key, channel in [('direct', 'MANAGER_OWN_DIRECT'), ('agent', 'OTHER')]:
            if doc == '1648219':
                limit = '1' if code == parent and key == 'agent' else None
                scope = channel if code == parent else 'ALL_CHANNELS'
                effective = '2026-12-18'
            elif doc == '1626195':
                limit, scope, effective = ('50' if key == 'direct' else '5'), channel, '2026-11-30'
            else:
                limit, scope, effective = '5', 'ALL_CHANNELS', '2026-12-07'
            row = rules[key]
            assert row['disclosure_identity'] == doc
            assert (row['channel'], row['limit'], row['effective_date']) == (scope, limit, effective)
            assert row['threshold_inclusive'] is (doc != '1642403' if limit else None)
            assert row['status'] == ('LIMITED' if limit else 'SUSPENDED')
            assert sorted(row['aggregation_codes']) == (sorted(shares) if doc == '1642403' else [code])
            if doc == '1642403':
                assert row['notes']['out_of_pool_aggregation_codes'] == ['032048']
            items = [e for e in monitor['events'] if e['share_code'] == code and
                     e['channel'] == ('ALL' if scope == 'ALL_CHANNELS' else scope)]
            assert {e['operation'] for e in items} >= {'PURCHASE', 'DCA'}
            for event in items:
                _validate_event(event, shares, NOTICE_V9)
                assert (event['effect'], event['limit'], event['inclusive']) == (
                    row['status'], limit, row['threshold_inclusive'])
                assert event.get('aggregation_codes', [code]) == sorted(row['aggregation_codes'])



@pytest.mark.parametrize('doc,parent', [('1649293', '161125'), ('1648874', '160213')])
def test_calendar_with_additional_limit_is_not_ignored(doc, parent):
    from pam.market.purchase_monitor_scope import universe
    text = fixture_text(doc) + '本次恢复后另行调整申购限额为10元。'
    title = '旗下部分基金境外节假日暂停申购及恢复业务公告'
    day = date(2026, 12, 22)
    live = parse_announcement(parent, title=title, text=text, source_date=str(day), instance_id=doc,
        observed_on=day, body_sha256=sha256(text.encode()).hexdigest(), parser_version=CURRENT_PARSER_VERSION)
    monitor = parse_notice(text, title=title, parent=parent, shares=universe()[parent]['shares'],
                           published_on=str(day), parser_version=NOTICE_V9)
    assert live['parse_status'] == monitor['disposition'] == 'PENDING'


def test_morgan_does_not_borrow_another_funds_agent_cap():
    from pam.market.fund_announcements import compact
    text = compact(fixture_text('1648219')).replace('代销机构:限额1元017641', '017641')
    for parent, expected in [('017641', 'PENDING'), ('019172', 'PARSED')]:
        result = parse_announcement(parent, title='摩根旗下部分基金调整申购业务限制规则的公告', text=text,
            source_date='2026-12-18', instance_id='1648219', observed_on=date(2026, 12, 22),
            body_sha256=sha256(text.encode()).hexdigest(), parser_version=CURRENT_PARSER_VERSION)
        assert result['parse_status'] == expected
