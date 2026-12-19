import pytest

from pam.market.purchase_monitor_parser import NOTICE_V5, PARSER_VERSION, parse_notice
from tests.market.test_purchase_monitor_announcements import SHARES, assert_pending, read_notice


ADJUST_TITLE = '关于示例基金调整大额申购（含定期定额投资）业务的公告'
ADJUST_RULE = (
    '本基金管理人决定自2026年12月2日起，将单个基金账户对本基金单个基金份额日累计'
    '申购（含定期定额投资）业务金额上限调整为50,000元（含50,000元）。'
)


@pytest.mark.parametrize(('scope', 'reason'), [
    ('机构投资者', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'),
    ('机构客户', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'),
    ('非个人投资者', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'),
    ('T类份额', 'OUTSIDE_CNY_QUERY_SCOPE'),
    ('T类基金份额', 'OUTSIDE_CNY_QUERY_SCOPE'),
    ('美元份额', 'OUTSIDE_CNY_QUERY_SCOPE'),
    ('A类美元份额', 'OUTSIDE_CNY_QUERY_SCOPE'),
    ('A类美元现汇份额', 'OUTSIDE_CNY_QUERY_SCOPE'),
])
def test_excludes_verified_whole_notice_scope(scope, reason):
    body = f'本次业务调整仅适用于{scope}。{ADJUST_RULE}'
    assert read_notice(ADJUST_TITLE, body) == dict(disposition='IRRELEVANT', reason=reason, events=[])
    assert_pending(read_notice(ADJUST_TITLE, body, parser_version=NOTICE_V5))
    assert_pending(read_notice(ADJUST_TITLE, body + '个人投资者暂停申购业务。'))
    assert_pending(read_notice(ADJUST_TITLE, body + '本次调整仅适用于人民币份额。'))
    assert_pending(read_notice(ADJUST_TITLE, body + '公告发布日期：2026年12月2日。'))


@pytest.mark.parametrize('scope', ['机构客户', 'T类基金份额', '美元份额'])
def test_excludes_matching_targeted_title_and_operative_scope(scope):
    title = f'关于示例基金仅针对{scope}暂停申购业务的公告'
    body = f'本基金自2026年12月2日起对{scope}暂停申购业务。'
    assert read_notice(title, body)['disposition'] == 'IRRELEVANT'
    assert_pending(read_notice(title, body.replace('12月2日', '13月2日')))
    assert_pending(read_notice(title, body + '此次暂停申购同时适用于人民币份额。'))
    assert_pending(read_notice(title, body + f'本次调整并非仅限{scope}。'))


def test_resumes_only_named_cny_share_classes():
    shares = {**SHARES, '123458': 'F', '123459': 'E'}
    title = '示例基金A类、C类及F类人民币份额恢复申购（含定期定额投资）业务的公告'
    body = ('本公告适用于个人投资者。'
            '本基金管理人决定自2026年12月2日起，恢复办理本基金A类、C类及F类人民币份额的'
            '申购（含定期定额投资）业务。')

    def parse(text, *, parent='123456', notice_shares=shares, parser_version=PARSER_VERSION):
        return parse_notice(f'{title}。公告送出日期：2026年12月1日。基金主代码：{parent}。{text}',
                            title=title, parent='123456', shares=notice_shares, published_on='2026-12-01',
                            parser_version=parser_version)

    result = parse(body)
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in ('123456', '123457', '123458') for operation in ('PURCHASE', 'DCA')}
    assert {(e['effect'], e['customer'], e['effective_date']) for e in result['events']} == {
        ('OPEN', 'PERSONAL', '2026-12-02')}
    assert_pending(parse(body, parser_version=NOTICE_V5))
    assert_pending(parse(body, parent='123450'))
    assert_pending(parse(body, notice_shares={**shares, '123460': 'A'}))
    for ambiguous in (body.replace('F类', 'E类'), body.replace('人民币', '美元'), body.replace('12月2日', '13月2日'),
                      body + '恢复后限额100元。', body + '同时暂停办理机构客户申购业务。'):
        assert_pending(parse(ambiguous))


def test_adjusts_included_dca_cap_with_exact_daily_share_unit():
    body = '本公告适用于个人投资者。' + ADJUST_RULE
    result = read_notice(ADJUST_TITLE, body)
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in SHARES for operation in ('PURCHASE', 'DCA')}
    assert {(e['effect'], e['customer'], e['limit'], e['inclusive'], e['effective_date']) for e in result['events']} == {
        ('LIMITED', 'PERSONAL', '50000', True, '2026-12-02')}
    assert_pending(read_notice(ADJUST_TITLE, body, parser_version=NOTICE_V5))
    assert_pending(read_notice(ADJUST_TITLE, body.replace('含50,000元', '含50,001元')))
    assert_pending(read_notice(ADJUST_TITLE, body.replace('单个基金份额', '全部基金份额')))
    assert_pending(read_notice(ADJUST_TITLE, body.replace('申购（含定期定额投资）业务金额', '申购、定期定额投资业务金额')))
    assert read_notice(ADJUST_TITLE, body.replace('业务金额上限', '业务金额限制')) == result
    assert_pending(read_notice(ADJUST_TITLE, body + 'A、C份额合并计算。'))


def test_continuing_suspension_resolves_explicit_personal_scope():
    title = '关于示例黄金基金继续暂停申购（含定期定额投资）业务的提示性公告'
    body = ('本公告适用于个人投资者。'
            '本基金自2026年2月3日起暂停办理申购（含定期定额投资）业务。'
            '本基金管理人将继续暂停申购（含定期定额投资）业务。具体恢复日期将另行公告。')
    result = read_notice(title, body)
    assert result['reason'] == 'EXPLICIT_CONTINUING_SUSPENSION'
    assert len(result['events']) == 4
    assert {(e['effect'], e['customer'], e['effective_date']) for e in result['events']} == {
        ('SUSPENDED', 'PERSONAL', '2026-02-03')}
    assert_pending(read_notice(title, body, parser_version=NOTICE_V5))
    assert_pending(read_notice(title, body + '本基金自2026年12月3日起恢复申购业务。'))
    assert read_notice(title, body.replace('业务。具体恢复日期', '业务，恢复上述业务的具体时间')) == result
    assert read_notice(title, body.replace('本基金管理人将', f'\f{title}\n本基金管理人将')) == result
    assert_pending(read_notice(title, body.replace('本基金管理人将', f'\f{title.replace("暂停", "恢复")}\n本基金管理人将')))


def test_latest_parser_makes_same_day_v5_pending_notices_due_for_replay():
    from datetime import date

    from pam.market.purchase_monitor_collection import _parser_upgrade, _pending_due

    day = date(2026, 12, 1)
    entry = dict(reason='UNRESOLVED_CUSTOMER_SCOPE', parser_version=NOTICE_V5, day=day.isoformat())
    assert _parser_upgrade(entry)
    assert _pending_due(entry, day)
    current = {**entry, 'parser_version': PARSER_VERSION}
    assert not _parser_upgrade(current)
    assert not _pending_due(current, day)


def test_bosera_nasdaq_calendar_is_bound_to_class_currency_and_year():
    from tests.collector.test_fund_announcements import NASDAQ_BODY, NASDAQ_TITLE

    def read(body, version=PARSER_VERSION):
        return parse_notice(body, title=NASDAQ_TITLE, parent='016055',
                            shares={'016055': 'A', '016057': 'C', '024237': 'I'},
                            published_on='2026-12-09', parser_version=version)

    assert read(NASDAQ_BODY) == dict(disposition='IRRELEVANT', reason='FOREIGN_HOLIDAY_CALENDAR_ONLY', events=[])
    assert read(NASDAQ_BODY, NOTICE_V5)['disposition'] == 'PENDING'
    for old, new in [('030171', '031837'), ('024237', '024238'), ('美元现汇', '人民币'),
                     ('12 25', '12 26'), ('2026年境外', '2027年境外')]:
        assert read(NASDAQ_BODY.replace(old, new))['disposition'] == 'PENDING'
