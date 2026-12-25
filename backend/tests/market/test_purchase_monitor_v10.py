"""Synthetic layouts and optional local replay of extracted PDFs."""
import os
import re
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from pam.market import purchase_monitor_collection as collection
from pam.market import purchase_monitor_store as store
from pam.market.purchase_notices.contracts import NOTICE_V11
from pam.market.purchase_monitor_parser import NOTICE_V9, NOTICE_V10, parse_notice
from pam.market.purchase_monitor_scope import universe
from pam.market.purchase_notices.projection import active_events, dca_notices
from pam.market.purchase_rules import resolve_purchase
from tests.market.test_purchase_monitor_v6_2 import DAY, OPEN, STARTS
from tests.market.test_purchase_monitor_v8 import FAMILIES, joint_case, printed_ac

STAMP = '2026-01-05'


def read(parent, title, body, published=STAMP):
    shares = universe()[parent]['shares']
    text = f'{title}公告送出日期:{DAY}1.公告基本信息基金主代码{parent}{body}'
    result = parse_notice(text, title=title, parent=parent, shares=shares, published_on=published)
    for event in result['events']:
        store._validate_event(event, shares, NOTICE_V10)
    for channel in {e['channel'] for e in result['events']}:
        store._validate_combined([e for e in result['events'] if e['channel'] == channel])
    return result


def columns(parent, flags, action, extra=''):
    shares = dict(sorted(universe()[parent]['shares'].items(), key=lambda pair: pair[1]))
    if extra:
        shares[extra] = 'T'
    names = ''.join('示例联接' + k for k in shares.values())
    return (f'下属基金份额的基金简称{names}下属基金份额的交易代码' + '-'.join(shares)
            + f'该基金份额是否{action}申购{flags}注:')


@pytest.mark.parametrize('parent,who', [
    ('008114', '机构投资人'), ('008163', '机构客户'), ('012643', '非个人投资者'),
    ('021399', '非个人客户'), ('021561', '非自然人'), ('023321', '机构投资者'), ('025682', '非个人投资人'),
])
def test_institutional_scope(parent, who):
    title = f'红利基金调整{who}大额申购限制的公告'
    body = f'自{DAY}起限制{who}单日大额申购。'
    assert read(parent, title, body)['disposition'] == 'IRRELEVANT'
    assert read(parent, title, body + '个人投资者暂停申购。')['disposition'] == 'PENDING'


@pytest.mark.parametrize('parent', ['028257', '029088'])
def test_opening(parent):
    body = STARTS + columns(parent, '是是', '开放')
    if parent == '028257':
        body += '本基金C类基金份额暂不通过直销机构销售。'
    result = read(parent, '红利基金' + OPEN, body)
    rows = {(e['share_code'], e['channel'], e['effect']) for e in result['events'] if e['operation'] == 'PURCHASE'}
    if parent == '028257':
        assert rows == {('028257', 'ALL', 'OPEN'), ('028258', 'MANAGER_OWN_DIRECT', 'SUSPENDED'),
                        ('028258', 'OTHER', 'OPEN')}
    else:
        assert rows == {(code, 'ALL', 'OPEN') for code in ('029088', '029089')}
    assert read(parent, '红利基金' + OPEN, body.replace('是是', '是否'))['disposition'] == 'PENDING'


@pytest.mark.parametrize('index', [5, 6, 7, 8])
def test_uppercase_amount(index):
    parent, title, body = joint_case(FAMILIES[index])
    wan = FAMILIES[index][2]
    body = body.replace(f'{wan}万元', '壹佰万元' if wan == 100 else '伍佰万元')
    result = read(parent, title, body)
    assert {e['limit'] for e in result['events']} == {str(wan * 10000)}
    assert all(e['aggregation_codes'] == sorted(universe()[parent]['shares']) for e in result['events'])
    assert read(parent, title, body.replace('佰万', '拾万'))['disposition'] == 'PENDING'


@pytest.mark.parametrize('parent,extra,kind', [
    ('021482', '030912', '联接T'), ('022097', '031999', 'T类份额'), ('023321', '032123', '联接T'),
    ('161907', '030123', 'T类基金份额'), ('021561', '031567', '联接T'), ('025682', '032999', 'T类份额'),
    ('021399', '030999', '联接T'),
])
def test_external_t_column(parent, extra, kind):
    title = f'红利基金{kind}暂停申购业务的公告'
    body = f'暂停申购起始日{DAY}' + columns(parent, '——是', '暂停', extra)
    assert read(parent, title, body)['disposition'] == 'IRRELEVANT'
    assert read(parent, title, body.replace('——是', '是—是'))['disposition'] == 'PENDING'
    assert extra not in universe()[parent]['shares']


def test_harvest_five_and_reminder():
    title = '嘉实黄金(LOF)调整大额申购(含定期定额投资)业务的公告'
    body = (f'暂停大额申购起始日{DAY}限制申购金额5.00限制定期定额投资金额5.00'
            '本基金单个开放日每个基金账户的累计申购(含定期定额投资)金额不得超过5元。')
    assert {e['limit'] for e in read('160719', title, body)['events']} == {'5'}
    title = '嘉实黄金(LOF)暂停申购(含定期定额投资)业务的提示性公告'
    body = '自2025年12月1日起暂停申购(含定期定额投资)。本基金仍暂停申购(含定期定额投资)。恢复时间另行公告。'
    rows = read('160719', title, body)['events']
    assert {(e['operation'], e['effective_date'], e['effect']) for e in rows} == {
        (op, '2025-12-01', 'SUSPENDED') for op in ('PURCHASE', 'DCA')}


@pytest.mark.parametrize('published', ['2026-01-04', '2026-01-06'])
def test_efund_drift(published):
    title = '易方达黄金主题证券投资基金(LOF)A类人民币份额暂停申购及定期定额投资业务的公告'
    body = (f'暂停申购起始日{DAY}' + columns('161116', '是—', '暂停')
            + f'自{DAY}起暂停本基金A类人民币份额的申购及定期定额投资业务。')
    rows = read('161116', title, body, published)['events']
    assert {(e['share_code'], e['effect']) for e in rows} == {('161116', 'SUSPENDED')}
    assert read('161116', title, body, '2026-01-03')['disposition'] == 'PENDING'
    assert read('161116', title, body.replace('007976', '007977'), published)['disposition'] == 'PENDING'


def test_htf_mixed_columns():
    title = '汇添富黄金(LOF)暂停申购、定期定额投资业务的公告'
    body = f'暂停申购起始日{DAY}暂停定期定额投资起始日{DAY}' + columns('164701', '是是—', '暂停', '030566')
    rows = read('164701', title, body)['events']
    assert {(e['share_code'], e['effect']) for e in rows} == {('164701', 'SUSPENDED'), ('018543', 'SUSPENDED')}


@pytest.mark.parametrize('pool', ['US_EQUITY', 'DIVIDEND', 'GOLD'])
@pytest.mark.parametrize('disposition', ['PENDING', 'IRRELEVANT', 'EXCLUDED'])
def test_upgrade_old_original(monkeypatch, pool, disposition):
    parent = next(p for p, row in universe().items() if row['pool'] == pool)
    day = date.fromisoformat(STAMP)
    row = dict(reportName='示例申购公告', uploadInfoId=1, reportSendDate='2025-06-01')
    catalogue = SimpleNamespace(pk=2)
    entry = collection._pending_entry(catalogue, row, day, 'UNRESOLVED_SHARE_SCOPE')
    payload = dict(parser_version=NOTICE_V9, disposition=disposition, catalog_row_sha256=entry['catalog_row_sha256'])
    record = SimpleNamespace(payload=payload, evidence_id=3, catalog_evidence=catalogue)
    monkeypatch.setattr(collection, '_saved_notices', lambda *_: {'1': record})
    monkeypatch.setattr(collection, '_retained', lambda *_: (None, None))
    monkeypatch.setattr(collection, 'catalogue_page', lambda *args, **kw: (1, [row]))
    calls = []
    monkeypatch.setattr(collection, '_publish_document', lambda *args, **kwargs: calls.append(kwargs))
    previous = dict(checked_on='2026-01-04', pending_documents={})

    def read_page(request, kind):
        assert kind == 'CATALOG' and request.start <= date.fromisoformat(row['reportSendDate'])
        return b'page', catalogue

    result = collection._collect_page(SimpleNamespace(clock=lambda: datetime.now(timezone.utc)), None,
                                      parent, previous, day, read_page, lambda: True)
    assert calls == [dict(retained='3', reparse=True)]
    assert result['parser_version'] == NOTICE_V11 and not result['pending_documents']


def cap(code):
    return dict(share_code=code, operation='PURCHASE', customer='ALL', channel='ALL',
                aggregation='DAILY_ACCOUNT_COMBINED', aggregation_codes=sorted(universe()[code]['shares']),
                effect='LIMITED', limit='5', inclusive=True, effective_date=STAMP, published_on=STAMP,
                document_id='1', end_date=None)


@pytest.mark.parametrize('code', ['021482', '022097', '023321', '161907', '320013'])
@pytest.mark.parametrize('effect', ['OPEN', 'SUSPENDED'])
def test_supersede(code, effect):
    old = cap(code)
    new = dict(old, document_id='2', effect=effect, effective_date='2026-01-06', customer='PERSONAL',
               limit=None, inclusive=None, aggregation=None)
    del new['aggregation_codes']
    assert active_events([old, new], '2026-01-06') == [new]
    new['channel'] = 'OTHER'
    assert active_events([old, new], '2026-01-06') == [dict(old, channel='MANAGER_OWN_DIRECT'), new]


def test_distinct_groups_and_removal():
    old = cap('012643')
    second = dict(old, aggregation_codes=old['aggregation_codes'][:2], document_id='2')
    removal = dict(second, effect='LIMIT_REMOVED', document_id='3', previous_effective_date=STAMP,
                   effective_date='2026-01-06')
    assert active_events([old, second, removal], '2026-01-06') == [old, removal]


@pytest.mark.parametrize('status', ['CHECK_STALE', 'CHECK_FAILED', 'CHECKED_WITH_PENDING_DOCUMENTS',
                                    'CHECKED', 'PENDING'])
def test_untracked_gate(monkeypatch, status):
    code = '021482'
    check = dict(status=status, checked_on='2026-01-04')
    payload = dict(disposition='PENDING', source_date=STAMP, events=[])
    monkeypatch.setattr(store, 'latest_notices', lambda *a, **kw: [(code, '1', payload, None)] if status == 'PENDING' else [])
    monkeypatch.setattr(store, 'latest_overrides', lambda *a, **kw: {})
    monkeypatch.setattr(collection, 'checks_state', lambda **kw: {} if status == 'PENDING' else {code: check})
    day = date.fromisoformat(STAMP)
    notices = dca_notices(code, 'OTHER', day, datetime.now(timezone.utc))
    result = resolve_purchase(code, 'OTHER', day, [], notices, {}, allow_untracked=True)
    assert result['reason'] == 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'


def test_explicit_channel_pause_requires_matching_operations():
    title = '平安红利基金C类份额直销渠道暂停申购及定投业务的公告'
    body = f'自{DAY}起直销渠道暂停办理本基金C类份额申购及定投业务。代销机构正常办理本基金C类份额申购及定投业务。'
    rows = read('028257', title, body)['events']
    assert {(e['share_code'], e['operation'], e['channel'], e['effect']) for e in rows} == {
        ('028258', op, channel, effect) for op in ('PURCHASE', 'DCA')
        for channel, effect in [('MANAGER_OWN_DIRECT', 'SUSPENDED'), ('OTHER', 'OPEN')]}
    assert read('028257', title, body.split('代销')[0])['disposition'] == 'PENDING'


def test_t_only_inline_code_and_unrelated_date():
    title = '红利联接T暂停申购业务的公告'
    body = f'自{DAY}起本基金T类份额(基金代码:031111)暂停申购。'
    assert read('021482', title, body)['disposition'] == 'IRRELEVANT'
    assert read('021482', title, body.replace('031111', '021483'))['disposition'] == 'PENDING'
    assert read('021482', title, body, '2026-01-06')['disposition'] == 'PENDING'


def test_legacy_replay_and_conflict():
    parent, title, body = joint_case(FAMILIES[5])
    body = body.replace('500万元', '伍佰万元')
    text = f'{title}公告送出日期:{DAY}1.公告基本信息基金主代码{parent}{body}'
    assert parse_notice(text, title=title, parent=parent, shares=universe()[parent]['shares'],
                        published_on=STAMP, parser_version=NOTICE_V9)['disposition'] == 'PENDING'
    old = cap('021482')
    conflict = active_events([old, dict(old, limit='1', document_id='2')], STAMP)
    assert len(conflict) == 1 and conflict[0]['effect'] == 'CONFLICT'

@pytest.mark.parametrize('parent,external', [('007466', '032123'), ('012761', '032061'), ('020466', '031894')])
def test_t_only_ipo_with_blank_tracked_columns(parent, external):
    title = '华泰柏瑞示例联接基金T类份额' + OPEN
    flags = '-' * len(universe()[parent]['shares']) + '是'
    body = (STARTS + '下属分级基金的基金简称华泰柏瑞示例ETF联接T下属分级基金的交易代码' + external
            + '该分级基金是否开放申购、赎回(定期定额投资)' + flags
            + f'本基金T类基金份额自{DAY}起开放日常申购、赎回等业务。')
    assert read(parent, title, body)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    assert read(parent, title, body.replace(external, parent))['disposition'] == 'PENDING'
    assert read(parent, title, body.replace(flags, '是' + flags[1:]))['disposition'] == 'PENDING'


def test_gold_printed_units_and_undated_future_reopening():
    title = '嘉实黄金证券投资基金(LOF)调整大额申购(含定期定额投资)业务的公告'
    body = (f'暂停大额申购起始日{DAY}暂停大额定期定额投资起始日{DAY}'
            '限制申购金额(单位:人民币元)5限制定期定额投资金额(单位:人民币元)5'
            '本基金单个开放日每个基金账户的累计申购(含定期定额投资)金额不得超过5元,如超过5元,将拒绝。'
            '恢复办理本基金的正常申购(含定期定额投资)的具体时间将另行公告。')
    assert {(e['operation'], e['limit']) for e in read('160719', title, body)['events']} == {
        ('PURCHASE', '5'), ('DCA', '5')}
    for bad in (body.replace('元)5', '元)6', 1), body.replace('另行公告', '于2026年2月3日恢复')):
        assert read('160719', title, bad)['disposition'] == 'PENDING'


def test_cmf_printed_dca_note_and_temporary_limit():
    name = '招商中证红利交易型开放式指数证券投资基金联接基金'
    ops = '大额申购(含定期定额投资)和转换转入业务'
    title = f'关于暂停{name}{ops}的公告'
    prices = ['限制' + op + '金额(单位:人民币元)' for op in ('申购', '转换转入')]
    body = (f'基金名称{name}基金简称示例暂停大额申购起始日{DAY}暂停大额转换转入起始日{DAY}'
            + ''.join(key + '100,000.00' for key in prices)
            + columns('012643', '是是是', '暂停/恢复(大额)').removesuffix('注:')
            + ''.join('下属分级基金的' + key + '100,000.00' * 3 for key in prices)
            + f'注:暂停大额定期定额投资起始日:{DAY}限制定期定额投资金额:100,000.00元2、其他需要提示的事项'
            + f'招商基金管理有限公司决定自{DAY}起暂停{name}(以下简称“本基金”)的{ops},'
            + f'如单日单个基金账户单笔或累计申请金额超过10万元,本基金有权部分或全部拒绝。2026年1月9日起恢复本基金的{ops},届时将不再另行公告。')
    events = read('012643', title, body)['events']
    assert len(events) == 9 and all((e['limit'], e['end_date']) == ('100000', '2026-01-08') for e in events)
    for before, after in [('100,000.00元', '200,000.00元'), ('10万元', '11万元'), ('是是是', '是否是'),
                          ('2026年1月9日', '2026年1月4日')]:
        assert read('012643', title, body.replace(before, after))['disposition'] == 'PENDING'


# Optional local replay. Keep regulator text and machine-specific paths out of the repository.
@pytest.fixture(scope='module')
def extracted_notices():
    return _load_notices('PAM_NOTICE_V10_TEXT')


def _load_notices(variable):
    path = os.environ.get(variable)
    if not path:
        pytest.skip(f'Set {variable} to the extracted notice bundle for offline replay')
    raw = Path(path).read_text(encoding='utf-8-sig')
    rows = re.findall(r'=== (\d+) doc=(\d+) pub=([\d-]+) ===\nTITLE: ([^\n]+)\n(.*?)---END---', raw, re.S)
    assert len(rows) == raw.count('doc=') == len({row[1] for row in rows})
    return {doc: (parent, stamp, title, body) for parent, doc, stamp, title, body in rows}


def _replay(record):
    parent, stamp, title, body = record
    shares = universe()[parent]['shares']
    result = parse_notice(body, title=title, parent=parent, published_on=stamp, shares=shares)
    events = result['events']
    for event in events:
        store._validate_event(event, shares, NOTICE_V10)
    for channel in {e['channel'] for e in events}:
        store._validate_combined([e for e in events if e['channel'] == channel])
    return result


@pytest.mark.parametrize('doc,reason', [
    ('1644299', 'OUTSIDE_CNY_QUERY_SCOPE'), ('1644555', 'OUTSIDE_CNY_QUERY_SCOPE'),
    ('1643105', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'), ('1640438', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'),
    ('1549093', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'),
])
def test_extracted_exclusions(extracted_notices, doc, reason):
    assert _replay(extracted_notices[doc]) == dict(disposition='IRRELEVANT', reason=reason, events=[])


@pytest.mark.parametrize('doc,start,end,amount,combined', [
    ('1432007', '2026-02-02', None, '5', False),
    ('1641605', '2026-12-03', '2026-12-08', '10000000', True),
    ('1463172', '2026-04-02', '2026-04-08', '100000', False),
    ('1440096', '2026-03-04', '2026-03-09', '5000000', True),
    ('1639933', '2026-12-02', '2026-12-07', '1000000', False),
    ('1616283', '2026-11-03', None, '10000000', True),
    ('1642625', '2026-12-08', None, '1000000', True),
    ('1645870', '2026-12-15', None, None, False),
    ('1617152', '2026-11-09', None, None, False),
    ('1596518', '2026-10-23', None, None, False),
])
def test_extracted_rules(extracted_notices, doc, start, end, amount, combined):
    record = extracted_notices[doc]
    result = _replay(record)
    assert result['disposition'] == 'PARSED'
    shares = universe()[record[0]]['shares']
    operations = ['PURCHASE', 'DCA'] if doc == '1432007' else ['PURCHASE', 'DCA', 'TRANSFER_IN']
    expected = set()
    for code in shares:
        for op in operations:
            if code == '028258':
                expected.add((code, op, 'MANAGER_OWN_DIRECT', 'SUSPENDED'))
                expected.add((code, op, 'OTHER', 'OPEN'))
            else:
                expected.add((code, op, 'ALL', 'LIMITED' if amount else 'OPEN'))
    assert {(e['share_code'], e['operation'], e['channel'], e['effect']) for e in result['events']} == expected
    assert len(result['events']) == len(expected)
    for e in result['events']:
        assert (e['effective_date'], e['end_date'], e['limit']) == (start, end, amount)
        assert e['inclusive'] == (doc != '1642625' if amount else None)
        assert e.get('aggregation_codes') == (sorted(shares) if combined else None)

def test_huatai_linear_act_cap():
    name = '华泰柏瑞中证中央企业红利交易型开放式指数证券投资基金发起式联接基金'
    ops = '申购(含转换转入、定期定额投资)'
    title = name + '暂停大额' + ops + '业务的公告'
    notes = (f'本基金于{DAY}起暂停单日单个基金账户单笔或累计超过1000万元(不含1000万元)的{ops}申请(A、C、T类份额合并计算):'
             '如单个基金账户日累计申请金额超过1000万元,按申请金额从大到小进行排序,若存在单笔金额超过1000万的申请,'
             '则对该笔申请不超过1000万元(含1000万元)的部分予以确认,其余申请(若有)不予确认;'
             '若单笔金额均未超过1000万元,则逐笔累加至符合不超过1000万元限额的申请给予确认,其余不予确认。'
             f'在本基金暂停大额{ops}期间,本基金的赎回、转换转出等业务正常办理。'
             f'本基金将于2026年1月9日起恢复办理正常{ops}业务,届时将不再另行公告,敬请投资者留意。')
    amounts = ''.join('下属分级基金的限制' + op + '金额(单位:人民币元)' + '10,000,000.00' * 3
                      for op in ('申购', '转换转入', '定期定额投资'))
    body = printed_ac('020466', name, 10000000, ops, notes).replace('示例A示例C', '示例联接A示例联接C示例联接T')
    body = body.replace('020466020467', '020466020467031894').replace('是是2、', '是是是' + amounts + '2、')
    result = _replay(('020466', STAMP, title, title + body))
    assert len(result['events']) == 6
    for e in result['events']:
        assert e['aggregation_codes'] == ['020466', '020467']
        assert e['limit'] == '10000000' and e['end_date'] == '2026-01-08'


@pytest.mark.parametrize('doc,old,new', [
    ('1641605', '是是是-是', '是是是是是'),
    ('1641605', '032123', '032124'),
    ('1640438', '031971', '031972'),
    ('1643105', '非个人投资者', '个人投资者'),
    ('1463172', '100,000.00元', '110,000.00元'),
    ('1440096', '5,000,000.00', '5,000,001.00'),
    ('1639933', '2026年12月8日', '2026年12月1日'),
    ('1616283', '1,000万元', '100万元'),
    ('1596518', 'C类基金份额暂不开通', 'A类基金份额暂不开通'),
    ('1617152', '029088029089', '029088029090'),
    ('1645870', '031607', '031608'),
    ('1642625', '是是否', '是是是'),
])
def test_inconsistent_extracted_evidence(extracted_notices, doc, old, new):
    parent, stamp, title, body = extracted_notices[doc]
    body = re.sub(r'\s+', '', body)
    assert old in body
    assert _replay((parent, stamp, title, body.replace(old, new, 1)))['disposition'] == 'PENDING'

@pytest.fixture(scope='module')
def full_notices():
    # The earlier bundle ends in the middle of both IPO notices. Verify every
    # extracted page is present before using it to assert channel restrictions.
    records = _load_notices('PAM_NOTICE_V10_FULL')
    digests = {
        '1400248': '198a814536bb86e2abc5a24a8141cdef24652c75827f14c2526c34db42ad5b7a',
        '1437763': '18a8ea73d1f5c672c2409973fbc2a303c14c93c2815a1fe2c3a0bf5e4d268a46',
        '1488099': 'a08e8f4aea0e0d68dc8b244eb890b7280da44234ba684c164d197f6612ee1e01',
        '1617152': '922bddc1095b8f847731c762eef4c66394cb0b00974daf9e6a5680c7f572519d',
        '1596518': '18794a0d89d7f9d736bd9aedfe3e06381dfd3511bb43d6e64c33fdbef99df215',
    }
    assert {doc: sha256(row[3].encode()).hexdigest() for doc, row in records.items()} == digests
    return records


@pytest.mark.parametrize('doc,start,limit,inclusive', [
    ('1400248', '2025-12-09', '10000000', True),
    ('1437763', '2026-02-25', '10000000', True),
    ('1488099', '2026-05-12', '1000000', False),
])
def test_full_continuing_caps(full_notices, doc, start, limit, inclusive):
    record = full_notices[doc]
    result = _replay(record)
    assert result['disposition'] == 'PARSED'
    codes = sorted(universe()[record[0]]['shares'])
    events = result['events']
    assert len(events) == 6
    assert {(e['share_code'], e['operation']) for e in events} == {
        (c, op) for c in codes for op in ('PURCHASE', 'DCA', 'TRANSFER_IN')}
    for event in events:
        assert event['aggregation_codes'] == codes and event['aggregation'] == 'DAILY_ACCOUNT_COMBINED'
        assert (event['effect'], event['channel'], event['limit'], event['inclusive']) == ('LIMITED', 'ALL', limit, inclusive)
        assert event['effective_date'] == start and event['end_date'] is None


@pytest.mark.parametrize('doc,a,c,start', [
    ('1617152', '029088', '029089', '2026-11-09'),
    ('1596518', '028257', '028258', '2026-10-23'),
])
def test_full_ipo_outlets(full_notices, doc, a, c, start):
    result = _replay(full_notices[doc])
    assert result['disposition'] == 'PARSED'
    events = result['events']
    assert len(events) == 9
    assert all(e['effective_date'] == start and e['end_date'] is None and e['limit'] is None for e in events)
    for op in ('PURCHASE', 'DCA', 'TRANSFER_IN'):
        assert {(e['share_code'], e['channel'], e['effect']) for e in events if e['operation'] == op} == {
            (a, 'ALL', 'OPEN'), (c, 'OTHER', 'OPEN'), (c, 'MANAGER_OWN_DIRECT', 'SUSPENDED')}


@pytest.mark.parametrize('doc,old,new', [
    ('1400248', '2025年12月12日起限制', '2025年12月8日起限制'),
    ('1400248', '日起限制单日单个基金账户单笔或累计超过1000万元', '日起限制单日单个基金账户单笔或累计超过100万元'),
    ('1400248', '第3页共3页', '第2页共3页'),
    ('1437763', '由10万元调整为1000万元', '由10万元调整为500万元'),
    ('1437763', '限制大额申购起始日2026年2月25日', '限制大额申购起始日2026年2月26日'),
    ('1488099', '100万元100万元-2-', '100万元200万元-2-'),
    ('1488099', '不含100万元', '含100万元'),
    ('1596518', '基金主代码028257', '基金主代码028258'),
    ('1596518', '基金代码004825', '基金主代码004825'),
    ('1596518', '5.2.2办理机构', '基金代码004825。5.2.2办理机构'),
    ('1596518', '4.日常赎回业务', '4.日常赎回业务本基金暂停申购。'),
    ('1596518', '9.其他需要提示的事项', '9.其他需要提示的事项代销暂停定投。'),
    ('1617152', 'C类基金份额暂不通过直销机构发售', 'A类基金份额暂不通过直销机构发售'),
    ('1617152', '2026年11月9日起开通转换', '2026年11月10日起开通转换'),
    ('1617152', '特此公告。', '本基金仅向机构投资者开放申购。特此公告。'),
])
def test_full_conflicting_evidence(full_notices, doc, old, new):
    parent, stamp, title, body = full_notices[doc]
    body = re.sub(r'\s+', '', body)
    assert old in body
    result = _replay((parent, stamp, title, body.replace(old, new, 1)))
    assert (result['disposition'], result['events']) == ('PENDING', [])
