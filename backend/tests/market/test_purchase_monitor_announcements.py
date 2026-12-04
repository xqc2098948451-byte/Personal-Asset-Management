import pytest

from pam.market.purchase_monitor_parser import parse_notice


SHARES = {'123456': 'A', '123457': 'C'}


def read_notice(title, body, **kwargs):
    return parse_notice(
        f'{title}。公告送出日期：2026年12月1日。基金主代码：123456。{body}',
        title=title, parent='123456', shares=SHARES, published_on='2026-12-01', **kwargs,
    )


def assert_pending(result):
    assert result['disposition'] == 'PENDING'
    assert result['events'] == []


@pytest.mark.parametrize(('action', 'scope', 'ops'), [
    ('恢复', '机构客户', '大额申购'),
    ('暂停', '非个人投资者', '大额申购'),
    ('恢复', '机构投资者', '大额申购、大额转换转入及大额定期定额投资'),
    ('暂停', '非直销渠道机构投资者', '申购'),
])
def test_purchase_notice_excludes_institutional_changes(action, scope, ops):
    title = f'关于示例基金{action}{scope}{ops}的公告'
    body = f'本基金自2026年12月2日起，{action}办理本基金的{scope}{ops}业务。'
    assert read_notice(title, body) == dict(
        disposition='IRRELEVANT', reason='OUTSIDE_PERSONAL_INVESTOR_SCOPE', events=[])
    assert_pending(read_notice(title, body + '本基金同时暂停办理个人投资者申购业务。'))
    assert_pending(read_notice(title, body.replace('12月2日', '13月2日')))
    assert_pending(read_notice(title, body + '公告发布日期：2026年12月3日。'))
    assert_pending(read_notice(title, body + '本基金对申购业务另有金额限制。'))
    assert_pending(read_notice(title, body + '本基金另将暂停办理A类份额申购业务。'))


def test_purchase_notice_opens_each_explicitly_resumed_personal_operation():
    title = '关于示例基金恢复办理个人投资者申购、转换转入和定期定额投资业务的公告'
    body = '本基金管理人决定自2026年12月2日起恢复办理个人投资者申购、转换转入和定期定额投资业务。'
    result = read_notice(title, body)
    assert result['disposition'] == 'PARSED'
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in SHARES for operation in ('PURCHASE', 'TRANSFER_IN', 'DCA')}
    assert {(e['effect'], e['customer'], e['channel'], e['effective_date']) for e in result['events']} == {
        ('OPEN', 'PERSONAL', 'ALL', '2026-12-02')}
    assert_pending(read_notice(title, body, parser_version='PURCHASE_MONITOR_NOTICE_V4'))
    for ambiguous in (
        body + '恢复后定投单日仍有金额上限。',
        body + '直销渠道除外。',
        body + '其中A类份额暂不恢复。',
        body.replace('和定期定额投资', ''),
        body.replace('恢复办理', '恢复大额'),
    ):
        assert_pending(read_notice(title, ambiguous))


@pytest.mark.parametrize(('title_scope', 'body_scope'), [
    ('暂停办理T类份额申购', 'T类份额暂停申购'),
    ('T类份额暂停申购', '暂停办理本基金T类份额申购'),
    ('T类份额暂停申购及定投', 'T类份额暂停申购和定期定额投资'),
    ('E类份额暂停申购', 'E类份额暂停申购'),
])
def test_purchase_notice_excludes_untracked_share_class(title_scope, body_scope):
    title = f'关于示例基金{title_scope}的公告'
    body = f'本基金自2026年12月2日起{body_scope}业务。'
    assert read_notice(title, body) == dict(
        disposition='IRRELEVANT', reason='OUTSIDE_CNY_QUERY_SCOPE', events=[])
    assert_pending(read_notice(title, body.replace('份额', '份额和A类份额')))
    assert_pending(read_notice(title, body + '本基金同时暂停办理A类份额申购。'))
    assert_pending(read_notice(title, body.replace('份额', '基金份额').replace('暂停', '恢复')))
    if title_scope.startswith('T类'):
        assert_pending(read_notice(title.replace('T类', 'A、T类'), body))


def test_purchase_notice_continues_parent_suspension_from_explicit_original_date():
    title = '关于示例黄金基金暂停申购（含定期定额投资）业务的提示性公告'
    body = ('本基金自2026年2月3日起暂停办理申购（含定期定额投资）业务。'
            '本基金继续暂停办理申购（含定期定额投资）业务。'
            '恢复办理本基金的申购（含定期定额投资）业务的具体时间将另行公告。')
    result = read_notice(title, body)
    assert result['reason'] == 'EXPLICIT_CONTINUING_SUSPENSION'
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in SHARES for operation in ('PURCHASE', 'DCA')}
    assert {(e['effect'], e['effective_date']) for e in result['events']} == {('SUSPENDED', '2026-02-03')}
    for ambiguous in (
        body.replace('继续暂停办理', '曾暂停办理'),
        body.replace('2月3日', '12月3日'),
        body.replace('暂停办理申购（含定期定额投资）业务。', '暂停办理申购业务。', 1),
        body + '自2026年12月2日起恢复申购业务。',
        body + '申购业务目前仍限额100元。',
    ):
        assert_pending(read_notice(title, ambiguous))


def test_purchase_notice_confirms_continued_suspension_as_of_publication():
    title = '关于示例黄金基金暂停申购（含定期定额投资）业务的提示性公告'
    body = '本基金仍暂停办理申购（含定期定额投资）业务。恢复时间将另行公告。'
    result = read_notice(title, body)
    assert result['reason'] == 'EXPLICIT_CONTINUING_SUSPENSION'
    assert len(result['events']) == 4
    assert {(e['effect'], e['effective_date']) for e in result['events']} == {('SUSPENDED', '2026-12-01')}
    assert_pending(read_notice(title, body.replace('仍暂停', '曾暂停')))
    assert_pending(read_notice(title, '本基金预计自2026年11月30日起暂停申购。' + body))


def test_purchase_notice_applies_parent_rule_only_without_share_qualifiers():
    title = '关于示例基金暂停申购业务的公告'
    body = '本基金自2026年12月2日起暂停办理本基金申购业务。'
    assert {e['share_code'] for e in read_notice(title, body)['events']} == set(SHARES)
    for extra in ('本次调整仅涉及A类份额。', '基金份额代码123456。', '下属分级基金的基金简称：示例基金A。',
                  '基金简称：示例基金A。', '上述业务按份额另行公告。'):
        assert_pending(read_notice(title, body + extra))
    assert_pending(read_notice(title, body.replace('本基金自', '本基金并非自')))


@pytest.mark.parametrize('amount', ['100万元', '1,000,000元'])
def test_purchase_notice_adjusts_explicit_daily_account_share_cap(amount):
    title = '关于示例基金调整申购、转换转入及定期定额投资业务上限的公告'
    body = ('本基金管理人决定自2026年12月2日起，将单个基金账户对本基金单个基金份额'
            f'日累计申购、转换转入及定期定额投资业务金额上限分别调整为{amount}（含100万元）。')
    result = read_notice(title, body)
    assert result['disposition'] == 'PARSED'
    assert {(e['share_code'], e['operation']) for e in result['events']} == {
        (code, operation) for code in SHARES for operation in ('PURCHASE', 'TRANSFER_IN', 'DCA')}
    assert {(e['effect'], e['limit'], e['inclusive'], e['aggregation']) for e in result['events']} == {
        ('LIMITED', '1000000', True, 'DAILY_ACCOUNT_SHARE')}
    for ambiguous in (
        body.replace('分别', ''),
        body.replace('单个基金份额', '所有份额合计'),
        body.replace('含100万元', '含200万元'),
        body.replace('含100万元', '不含100万元'),
        body + '转换转入业务另设上限。',
        body + '各销售渠道限额不同。',
    ):
        assert_pending(read_notice(title, ambiguous))
    single = read_notice(title.replace('、转换转入及定期定额投资', ''),
                         body.replace('、转换转入及定期定额投资', '').replace('分别', ''))
    assert [(e['share_code'], e['operation']) for e in single['events']] == [(code, 'PURCHASE') for code in SHARES]


def test_purchase_notice_removes_only_an_identified_cap_for_parent_shares():
    title = '关于示例基金恢复大额申购业务的公告'
    term = '单个基金账户对本基金单个基金份额日累计金额超过10万元（不含10万元）的申购业务申请'
    body = (f'本基金管理人原决定自2026年11月20日起暂停接受{term}。'
            f'本基金管理人决定自2026年12月2日起恢复接受{term}。')
    result = read_notice(title, body)
    assert result['disposition'] == 'PARSED'
    assert {e['share_code'] for e in result['events']} == set(SHARES)
    assert {(e['effect'], e['limit'], e['previous_effective_date'], e['effective_date']) for e in result['events']} == {
        ('LIMIT_REMOVED', '100000', '2026-11-20', '2026-12-02')}
    assert_pending(read_notice(title, '本基金自2026年12月2日起恢复大额申购。'))
    assert_pending(read_notice(title, body.replace(term, term.replace('10万元', '20万元'), 1)))
