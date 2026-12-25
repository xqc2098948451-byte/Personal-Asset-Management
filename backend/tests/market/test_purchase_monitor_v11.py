from pathlib import Path

import pytest

from pam.market import purchase_monitor_store as store
from pam.market.fund_announcements import compact, extract_pdf
from pam.market.purchase_monitor_parser import NOTICE_V10, NOTICE_V11, parse_notice
from pam.market.purchase_monitor_scope import universe
from tests.market.test_purchase_monitor_v10 import _load_notices


SOUTH = '南方纳斯达克100指数发起式证券投资基金(QDII)'
TITLE = '关于调整' + SOUTH + '申购、定投及转换转入业务金额限制的公告'
STAMP = '2026-01-05'
START = ('公告送出日期:2026年1月5日基金主代码016452下属基金代码016452016453021000'
         '暂停大额申购起始日2026年1月6日暂停大额定投起始日2026年1月6日'
         '自2026年1月6日起各类基金份额的申请金额每类单独计算。')


def read(parent, title, body, stamp=STAMP, version=NOTICE_V11):
    shares = universe()[parent]['shares']
    result = parse_notice(body, parent=parent, title=title, shares=shares,
                          published_on=stamp, parser_version=version)
    for event in result['events']:
        store._validate_event(event, shares, version)
    return result


@pytest.mark.parametrize('conversion', [
    '调整大额转换转入业务',
    ',本基金将对大额转换转入业务实施限额',
    ',本基金将对大额转换转入业务实施限额,针对大额转换转入业务的具体金额限制与大额申购和定投业务保持一致',
    '将调整本基金下属各类基金份额的大额转换转入金额限制',
])
def test_1208065_conversion_open_and_cap_have_separate_dates(conversion):
    body = (TITLE + '公告送出日期:2025年1月8日基金主代码016452下属基金代码016452016453021000'
            '暂停大额申购起始日2025年1月8日暂停大额定投起始日2025年1月8日'
            '暂停大额转换转入起始日2025年1月10日'
            '注:本基金自2025年1月9日起开通转换转入业务。'
            f'本公司自2025年1月8日起调整大额申购、定投业务,自2025年1月10日起{conversion}。'
            '调整后非个人投资者和本公司直销渠道以外个人投资者限额100元,本公司直销渠道个人投资者限额1万元。'
            '单日单个基金账户单笔申购超过100元(不含100元,申购、定投和转换转入的申请金额合并\n'
            '计算,各类基金份额的申请金额每类单独计算)。')
    result = read('016452', TITLE, body, '2025-01-08')
    assert result['disposition'] == 'PARSED'
    assert result['reason'] == 'EXPLICIT_CODE_CHANNEL_DATE_RULE'
    assert len(result['events']) == 12
    assert {(e['share_code'], e['operation'], e['channel'], e['limit'], e['inclusive'], e['effective_date'])
            for e in result['events']} == {
        (code, op, channel, cap, False, '2025-01-08')
        for code in ('016452', '016453', '021000') for op in ('PURCHASE', 'DCA')
        for channel, cap in [('OTHER', '100'), ('MANAGER_OWN_DIRECT', '10000')]}
    assert read('016452', TITLE, body, '2025-01-08', NOTICE_V10)['disposition'] == 'PENDING'
    conflict = body.replace('开通转换转入业务', '开通定投业务')
    assert read('016452', TITLE, conflict, '2025-01-08')['disposition'] == 'PENDING'


@pytest.mark.parametrize('year', [2025, 2026])
def test_southern_calendar(year):
    title = f'关于{SOUTH}{year}年境外主要市场节假日申购赎回安排的公告'
    body = title + '休市日暂停办理申购赎回。南方基金管理股份有限公司2026年1月5日'
    assert read('016452', title, body) == dict(disposition='IRRELEVANT',
        reason='FOREIGN_HOLIDAY_CALENDAR_ONLY', events=[])
    for bad in (body.replace('5日', '6日'), body.replace('休市日', '调整直销限额')):
        assert read('016452', title, bad)['disposition'] == 'PENDING'


@pytest.mark.parametrize('clause,expected', [
    ('调整后非个人投资者和本公司直销渠道以外个人投资者限额1,000元,本公司直销渠道个人投资者限额2万元。'
     '注:大额转换转入业务自2026年1月8日起实施。',
     {'OTHER': ['1000'] * 3, 'MANAGER_OWN_DIRECT': ['20000'] * 3}),
    ('本基金此次调整仅针对本公司直销渠道个人投资者,调整后限额1万元。',
     {'MANAGER_OWN_DIRECT': ['10000'] * 3}),
    ('调整后本基金A类、C类基金份额限额1万元,I类基金份额限额100,000.00元。',
     {'ALL': ['10000', '10000', '100000']}),
])
def test_southern_exclusive(clause, expected):
    body = TITLE + START + clause + '以上限额均不含本数。'
    events = read('016452', TITLE, body)['events']
    assert len(events) == len(expected) * 6
    for channel, limits in expected.items():
        for op in ('PURCHASE', 'DCA'):
            assert {e['share_code']: e['limit'] for e in events if e['channel'] == channel
                    and e['operation'] == op} == dict(zip(('016452', '016453', '021000'), limits))
    assert all(e['inclusive'] is False and e['effective_date'] == '2026-01-06' for e in events)
    assert read('016452', TITLE, body, version=NOTICE_V10)['disposition'] == 'PENDING'
    assert read('016452', TITLE, body.replace('定投起始日2026年1月6日',
                                             '定投起始日2026年1月7日'))['disposition'] == 'PENDING'


@pytest.mark.parametrize('parent', ['017641', '019172'])
@pytest.mark.parametrize('amount', ['1,000.00', '100,000.00'])
def test_morgan_cny_only(parent, amount):
    title = '摩根指数基金调整大额申购、定期定额投资及转换转入业务的公告'
    body = (title + '基金主代码' + parent + '下属分级基金的交易代码' + ''.join(universe()[parent]['shares'])
            + f'限制申购金额{amount}30.00注:美元份额的限制金额单位为美元。自2026年1月6日起'
            f'单个基金账户单个人民币份额类别的单日申购、定期定额投资及转换转入金额累计限额为{amount}元(含{amount}元),'
            '单个基金账户单个美元份额类别的单日申购及定期定额投资金额累计限额为30美元(含30美元)')
    events = read(parent, title, body)['events']
    assert len(events) == 4
    assert all(e['limit'] == amount.replace(',', '').split('.')[0] and e['channel'] == 'ALL'
               and e['inclusive'] for e in events)


@pytest.mark.parametrize('parent,sha', [('017641', '0becdf0ca5b59af5'), ('019172', '6a6537c6ac2e0428')])
def test_morgan_direct_originals(parent, sha):
    raw = Path(__file__).resolve().parents[3] / 'docs/work-units/evidence/SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018/raw'
    body = extract_pdf(next(raw.glob(sha + '*.body')).read_bytes())
    title = compact(body).split('公告送出日期')[0]
    events = read(parent, title, body, '2026-07-10')['events']
    assert len(events) == 4
    assert all(e['channel'] == 'MANAGER_OWN_DIRECT' and e['limit'] == '300' and e['inclusive'] for e in events)
    assert read(parent, title, body, '2026-07-10', NOTICE_V10)['disposition'] == 'PENDING'


def test_southern_direct_original():
    raw = Path(__file__).resolve().parents[3] / 'docs/work-units/evidence/SOURCE02-CURRENT-USE-ADMISSION-20261018'
    body = extract_pdf(next(raw.glob('4a42cf22e5b2ad0d*.body')).read_bytes())
    events = read('016452', TITLE, body, '2025-01-13')['events']
    assert len(events) == 6
    assert all(e['channel'] == 'MANAGER_OWN_DIRECT' and e['limit'] == '1000'
               and e['inclusive'] is False for e in events)
    assert read('016452', TITLE, body, '2025-01-13', NOTICE_V10)['disposition'] == 'PENDING'


def test_local_wave3_bundle():
    records = _load_notices('PAM_NOTICE_V11_TEXT')
    for parent, ids in {
        '016452': '1203700 1411564 1206499 1208065 1209346 1279974 1298945 1335289 1362199',
        '017641': '1335474 1400255 1400574 1522734',
        '019172': '1335473 1400258 1400568 1522736',
    }.items():
        for doc in ids.split():
            code, stamp, title, text = records[doc]
            assert parent == code
            expected = 'IRRELEVANT' if doc in ('1203700', '1411564') else 'PARSED'
            assert read(code, title, text, stamp)['disposition'] == expected, doc


@pytest.mark.parametrize('contradiction', [
    '自2026年1月7日起暂停转换转入、申购及定投业务。',
    '本次限额不适用于定投业务。',
    '本次限额不适用于基金定投业务。',
    '各类基金份额的申请金额合并计算。',
    'A类、C类、I类基金份额合并计算。',
    '暂停大额定期定额起始日2026年1月7日。',
])
def test_v11_ambiguous_operation_or_class_scope(contradiction):
    body = TITLE + START + '调整后本基金A类、C类基金份额限额100元,I类基金份额限额200元。以上限额均不含本数。'
    result = read('016452', TITLE, body + contradiction)
    assert result['disposition'] == 'PENDING' and not result['events']


@pytest.mark.parametrize('title', [TITLE, TITLE.replace('申购、定投', '大额申购、定投')])
def test_v11_heading_alone_does_not_bind_dca(title):
    body = title + START.replace('暂停大额定投起始日2026年1月6日', '') + (
        '本基金此次调整仅针对本公司直销渠道个人投资者,调整后限额1万元。以上限额均不含本数。')
    assert read('016452', title, body)['disposition'] == 'PENDING'
