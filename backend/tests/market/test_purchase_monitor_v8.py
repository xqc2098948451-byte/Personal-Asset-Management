"""Synthetic layout and mutation tests. No production documents or account data."""
from datetime import date

import pytest

from pam.accounts.purchase_notices import active_events
from pam.market.purchase_monitor_parser import NOTICE_V6_1, NOTICE_V6_2, NOTICE_V7, NOTICE_V8, parse_notice
from pam.market.purchase_monitor_scope import universe
from pam.market.purchase_monitor_store import _validate_combined, _validate_event
from pam.market.purchase_rules import DIRECT, resolve_purchase
from tests.market.test_purchase_monitor_v6_2 import DAY, FULL, NEXT, OPEN, STARTS, money, pending, table

STAMP = '2026-01-05'
TEMP = '2026-01-07'
FAMILIES = [
    ('007466', '华泰柏瑞中证红利低波动', 1000, '-', '合并计算'),
    ('012761', '华泰柏瑞上证红利', 1000, '-', '合并计算'),
    ('012761', '华泰柏瑞上证红利', 1000, '', '合并计算'),
    ('020466', '华泰柏瑞央企红利', 1000, 'T', '合并计算'),
    ('020466', '华泰柏瑞央企红利', 1000, '', '合并计算'),
    ('019853', '博时红利低波动', 500, '', '予以合计'),
    ('021550', '博时红利低波动联接', 500, '', '予以合计'),
    ('020156', '交银施罗德红利', 100, '_', '合并计算'),
    ('020456', '平安红利', 500, '', '合并计算'),
    ('021701', '国泰红利', 1000, '', '多笔合计'),
    ('022342', '长盛红利', 50, '', '合并计算'),
    ('023321', '华宝红利', 1000, '', '合并计算'),
    ('023321', '华宝红利', 500, '', '合并计算'),
    ('161907', '万家红利', 100, '-', '合并计算'),
]


def shares(parent):
    return dict(sorted(universe()[parent]['shares'].items(), key=lambda p: p[1]))


def read(parent, title, body, *, version=NOTICE_V8, published=STAMP, pdf=None, header=True):
    codes = shares(parent)
    prefix = f'公告送出日期:{DAY}1.公告基本信息基金主代码{parent}' if header else ''
    result = parse_notice((pdf or title) + prefix + body, title=title, parent=parent,
                          shares=codes, published_on=published, parser_version=version)
    for row in result['events']:
        _validate_event(row, codes, version)
    _validate_combined(result['events'])
    return result


def joint_case(case):
    code, name, wan, t, phrase = case
    who = '机构投资者' if code == '023321' and wan == 500 else ''
    title = name + '基金暂停' + who + FULL
    columns = shares(code)
    kinds = list(columns.values())
    flags = '是' * len(columns)
    if t:
        columns['030912'] = 'T'
        if t == 'T':
            flags += '是'
            kinds.append('T')
        else:
            flags += '否'
    cells = money(wan * 10000, 3, len(kinds), t if t in ('-', '_') else '')
    body = (table(columns, flags=flags, cells=cells) + '2.其他需要提示的事项'
            f'自{DAY}起,限制{who}单日单个基金账户单笔或累计超过{wan}万元(不含{wan}万元)'
            '的申购、转换转入及定期定额投资申请(' + '、'.join(kinds) + '类份额' + phrase + ')。'
            f'自{NEXT}起,本基金将恢复办理大额申购、转换转入及定期定额投资业务,届时不再另行公告。')
    return code, title, body


@pytest.mark.parametrize('case', FAMILIES)
def test_verified_joint_cap_and_mutations(case):
    code, title, body = joint_case(case)
    result = read(code, title, body)
    if '机构投资者' in title:
        assert result == dict(disposition='IRRELEVANT', reason='OUTSIDE_PERSONAL_INVESTOR_SCOPE', events=[])
        pending(read(code, title, body.replace('机构投资者', '')))
    else:
        assert result['reason'] == 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP'
        codes = sorted(shares(code))
        assert {(e['share_code'], e['operation']) for e in result['events']} == {
            (c, op) for c in codes for op in ('PURCHASE', 'DCA', 'TRANSFER_IN')}
        for event in result['events']:
            assert event['aggregation_codes'] == codes
            assert (event['limit'], event['inclusive'], event['end_date']) == (str(case[2] * 10000), True, TEMP)
    for version in (NOTICE_V6_1, NOTICE_V6_2, NOTICE_V7):
        pending(read(code, title, body, version=version))
    pending(read(code, title, body, pdf='其他' + title))
    pending(read(code, title, body, published='2026-01-06'))
    for old, new in [(DAY, NEXT), (NEXT, DAY), (case[-1], '分别计算'), (case[-1], ''), ('是是', '是否'),
                     ('A、C', 'C、A'), ('不含', '含'), (code, '999999'), ('.00', '.01'),
                     (str(case[2]) + '万元', '8万元'), ('单个基金账户', '单笔申请')]:
        assert old in body
        pending(read(code, title, body.replace(old, new, 1)))
    for extra in ('另设定投上限。', '仅限个人投资者。', 'C类恢复申购。', '直销渠道除外。', '自2026年1月9日起调整。',
                  '暂停办理申购。', '代销机构维持原限额。', '基金主代码999999', '公告日期2026年1月4日'):
        pending(read(code, title, body + extra))
    if case[3] in ('-', '_'):
        pending(read(code, title, body.replace('.00' + case[3], '.00', 1)))
        pending(read(code, title, body.replace('是否', '是是', 1)))


def test_combined_pd_expiry_and_thresholds():
    code, title, body = joint_case(FAMILIES[2])
    title = title.replace('、转换转入及', '及')
    body = body.split('自' + NEXT)[0].replace('、转换转入及', '及').replace('及转换转入', '')
    body = body.replace(money(10000000, 3), money(10000000, 2))
    for threshold, inclusive in [('高于1000万元', True), ('不应超过1000万元(含1000万元)', True),
                                 ('1000万元以上(含1000万元)', False)]:
        result = read(code, title, body.replace('超过1000万元(不含1000万元)', threshold))
        assert len(result['events']) == 4
        assert all(e['inclusive'] is inclusive and e['end_date'] is None for e in result['events'])


def test_joint_storage_dca_and_matching_removal():
    code, title, body = joint_case(FAMILIES[3])
    events = read(code, title, body)['events']
    row = next(e for e in events if e['share_code'] == code and e['operation'] == 'DCA')
    members = row['aggregation_codes']
    for bad in (members[::-1], members[:1], members * 2, [code, '999999']):
        with pytest.raises(ValueError):
            _validate_event(dict(row, aggregation_codes=bad), shares(code), NOTICE_V8)
    for version in (NOTICE_V6_2, NOTICE_V7):
        with pytest.raises(ValueError):
            _validate_event(row, shares(code), version)
    for bad in (events[:-1], [dict(events[0], inclusive=False), *events[1:]],
                [dict(events[0], end_date=None), *events[1:]]):
        with pytest.raises(ValueError):
            _validate_combined(bad)
    day = '2026-01-06'
    cap = dict(row, document_id='1', published_on=STAMP)
    opened = dict(cap, document_id='2', effective_date=day, effect='OPEN', aggregation=None, limit=None, inclusive=None)
    opened.pop('aggregation_codes')
    removed = dict(cap, document_id='3', effective_date=day, effect='LIMIT_REMOVED', previous_effective_date=STAMP)
    # Resolution supports exact removals, but no V8 grammar proves a joint
    # removal yet. Do not let a forged record clear an overlapping group.
    with pytest.raises(ValueError, match='joint limit scope'):
        _validate_event(dict(row, effect='LIMIT_REMOVED', effective_date=day, previous_effective_date=STAMP),
                        shares(code), NOTICE_V8)
    assert active_events([cap, removed], day) == [removed]
    assert cap in active_events([cap, opened, dict(removed, limit='1')], day)
    assert not active_events([cap], '2026-01-08')
    spent = {DIRECT: {members[1]: 999_999_998}, 'OTHER': {code: 1, '030912': 400}}
    for inclusive, amount, ok in ((True, 1, True), (True, 2, False), (False, 1, False)):
        result = resolve_purchase(code, 'OTHER', date.fromisoformat(day), [], [dict(cap, inclusive=inclusive)],
                                  spent, amount_minor=amount)
        assert result['codes'] == members and result['boundaries'][0]['spent_minor'] == 999_999_999
        assert result['reason'] == ('' if ok else 'DCA_PURCHASE_LIMIT_EXCEEDED')


@pytest.mark.parametrize('code,wan,term', [
    ('021415', 10, '单日单个基金账户的累计申购(含转换转入及定投)本基金A类或C类基金份额总金额均应不高于10万元'
                   '(本基金A类、C类基金份额申请金额分别计算)'),
    ('023182', 50, '单日单个基金账户单笔或多笔累计申购、转换转入、定期定额投资金额应不超过50万元'),
])
def test_pauses(code, wan, term):
    title = '示例基金暂停' + FULL
    body = table(shares(code), cells=money(wan * 10000, 3)) + f'2其他需要提示的事项自{DAY}起,{term}。恢复时间另行公告。'
    result = read(code, title, body)
    assert len(result['events']) == 6
    assert all(e['limit'] == str(wan * 10000) and e['aggregation'] == 'DAILY_ACCOUNT_SHARE' for e in result['events'])
    for bad in (body.replace(DAY, NEXT, 1), body.replace('.00', '.01'), body.replace('是是', '是否'),
                body.replace(term, term.replace('分别计算', '合并计算').replace('不超过', '超过')),
                body + '直销渠道除外。', body + '恢复申购。'):
        pending(read(code, title, bad))


def test_taiping_heading_and_prior_limit():
    title = '太平中证红利指数型证券投资基金恢复' + FULL
    pdf = title.replace('及定期定额投资', '、定期定额投资')
    body = (table(shares('023182'), '恢复') + '2其他需要提示的事项自2026年1月2日起'
            f'单日单个基金账户单笔或多笔累计申购、转换转入、定期定额投资金额应不超过50万元。自{DAY}起取消上述限制,'
            '恢复办理本基金的正常大额申购、转换转入及定期定额投资业务。')
    result = read('023182', title, body, pdf=pdf)
    assert len(result['events']) == 6
    assert all(e['effect'] == 'LIMIT_REMOVED' and e['previous_effective_date'] == '2026-01-02' for e in result['events'])
    pending(read('023182', title, body, pdf=pdf.replace('太平', '其他')))
    pending(read('023182', title, body + '另设申购限额。', pdf=pdf))


def test_pengyang_operations_only():
    title = '鹏扬基金暂停及恢复' + FULL
    body = (table(shares('020115'), cells=money(5000000, 3)) + f'2.其他需要提示的事项自{DAY}(含)起,'
            '申购、定期定额投资和转换转入的申请金额合并计算,单个投资人单日累计申购(含转换转入、定期定额投资)'
            '本基金A类和C类基金份额的合计申请金额各类别均不应超过500万元。'
            f'自{NEXT}(含)起,本基金恢复大额申购(含转换转入、定期定额投资)业务,届时本公司将不再另行公告。')
    result = read('020115', title, body)
    assert len(result['events']) == 6
    assert all(e['end_date'] == TEMP and e['aggregation'] == 'DAILY_ACCOUNT_SHARE' for e in result['events'])
    pending(read('020115', title, body, version=NOTICE_V6_2))
    for bad in (body.replace('各类别均', ''), body.replace('合并计算', ''), body + 'A类和C类合并计算。'):
        pending(read('020115', title, bad))


def test_great_wall_without_parent_cell():
    title = '长城基金暂停及恢复' + FULL
    body = ('公告送出日期2026年1月30日1.公告基本信息'
            + table(shares('022097'), cells=money(5000000, 2)).replace(DAY, '2026年1月31日')
            + '2其他需要提示的事项单日每个基金账户对本基金A类、C类单一基金份额的累计申购(含转换转入、定期定额投资)金额均不得超过500万元。'
            '自2026年2月5日起,本基金将恢复办理大额申购、转换转入和定期定额投资业务。')
    def parse(text):
        return read('022097', title, text, header=False, published='2026-01-30')
    events = parse(body)['events']
    assert len(events) == 6
    assert all((e['effective_date'], e['end_date'], e['limit']) == ('2026-01-31', '2026-02-04', '5000000') for e in events)
    for bad in (body.replace('022098', '999999'), body.replace('.00', '.01'), body + '基金主代码999999',
                body.replace('单一', '全部'), body.replace('2月5日', '1月30日')):
        pending(parse(bad))


@pytest.mark.parametrize('code,who', [('023321', ''), ('023321', '机构投资者'), ('501029', '机构投资者')])
def test_huabao_resume(code, who):
    title = '华宝基金恢复' + who + '大额申购(含定投及转换)业务的公告'
    body = ('公告送出日期2026年11月28日1.公告基本信息基金主代码' + code +
            table(shares(code), '恢复').replace(DAY, '2026年11月30日') +
            '2其他需要提示的事项决定自2026年11月30日起取消本基金的申购(含定投及转换转入)金额上限,'
            '恢复办理本基金的大额申购(含定投及转换转入)业务。华宝基金管理有限公司12026年11月28日2')
    def parse(text):
        return read(code, title, text, header=False, published='2026-11-28')
    result = parse(body)
    if who:
        assert result == dict(disposition='IRRELEVANT', reason='OUTSIDE_PERSONAL_INVESTOR_SCOPE', events=[])
    else:
        assert len(result['events']) == 6 and all(e['effect'] == 'OPEN' for e in result['events'])
    for bad in (body.replace('28日2', '29日2'), body.replace('30日', '29日', 1),
                body.replace('取消', '仅对个人取消'), body + '暂停申购。', body.replace('是是', '是否')):
        pending(parse(bad))


@pytest.mark.parametrize('code,note', [
    ('026671', '本基金C类基金份额暂不通过本公司直销机构销售。'),
    ('027137', '本公司网上交易系统目前仅对个人投资者开放。'),
    ('027137', '本公司目前仅对个人投资者开通网上交易业务。'),
])
def test_opening_outlet_note(code, note):
    title = '示例基金' + OPEN
    body = STARTS + table(shares(code), '开放').removeprefix('开放申购起始日' + DAY) + note
    events = read(code, title, body)['events']
    assert len(events) == 6 and all(e['effect'] == 'OPEN' for e in events)
    for bad in (body.replace('是是', '是否'), body.replace(DAY, NEXT, 1), body + '直销渠道除外。',
                body + 'C类基金份额暂停申购。', body + '仅限机构投资者。'):
        pending(read(code, title, bad))


def test_gold_minima_require_footer_and_both_units():
    title = '汇添富黄金及贵金属基金调整场内最低申购金额、场内最低赎回份额的公告'
    body = '基金代码:164701。本基金场内最低申购金额调整为1元,场内最低赎回份额调整为1份。汇添富基金管理股份有限公司' + DAY
    def parse(text):
        return read('164701', title, text, header=False)
    assert parse(body) == dict(disposition='IRRELEVANT', reason='NO_PERSONAL_PURCHASE_RULE_CHANGE', events=[])
    for bad in (body.replace('1份', '2份'), body.replace('1元', '10元'), body.replace('164701', '164702'),
                body.replace(DAY, NEXT), body.replace(DAY, ''), body.replace('汇添富', '暂停申购。汇添富'),
                body.replace('汇添富', '申购限额为1元。汇添富')):
        pending(parse(bad))


def test_ambiguous_fund_amount():
    title = '招商基金暂停' + FULL
    body = table(shares('012643'), flags='是是是', cells=money(5000000, 3, 3))
    pending(read('012643', title, body + f'注:自{DAY}起单日单个基金账户累计申购本基金不得超过500万元。'))


def test_huatai_published_table_totals_and_repeat_rejection_clauses():
    code, title, body = joint_case(FAMILIES[1])
    restriction = '限制申购金额(单位:人民币元)10,000,000.00'
    body = body.replace('下属分级基金的基金简称', restriction + '下属分级基金的基金简称')
    body = body.replace('2.其他', '本次限额和恢复相关业务安排仅涉及A类、C类份额,T类份额暂不涉及。2.其他')
    ops = '申购(含转换转入、定期定额投资)'
    body = body.replace('合并计算)。', f'合并计算):如单日单个基金账户单笔{ops}本基金的金额超过1000万元(不含1000万元),'
                        f'对于该笔{ops}申请,本公司有权拒绝;如单日单个基金账户多笔累计{ops}本基金的金额超过1000万元,'
                        f'对超过限额的该笔或多笔{ops}申请,本公司有权拒绝。在本基金限制大额{ops}期间,本基金的赎回等业务正常办理。')
    assert len(read(code, title, body)['events']) == 6
    for old, new in [('10,000,000', '1,000,000'), ('金额超过1000万元', '金额超过500万元'),
                     ('仅涉及A类、C类', '仅涉及A类'), ('有权拒绝', '全部接受'),
                     ('限制单日', '限制部分客户单日'), ('是是否', '是是是')]:
        pending(read(code, title, body.replace(old, new, 1)))


def test_bosera_separate_joint_sentence_and_positive_ceiling():
    code, title, body = joint_case(FAMILIES[5])
    old = '限制单日单个基金账户单笔或累计超过500万元(不含500万元)的申购、转换转入及定期定额投资申请(A、C类份额予以合计)'
    new = '单日单个基金账户累计申购、转换转入及定期定额投资金额不应超过人民币500万元(含500万元)。本基金A类、C类基金份额的申请金额予以合计'
    body = body.replace(old, new)
    assert new in body
    assert len(read(code, title, body)['events']) == 6
    for old, new in [('含500', '不含500'), ('予以合计', '不予合计'), ('A类、C类', 'A类、E类'),
                     ('不应超过', '高于'), ('不应超过', '不低于'), ('累计申购', '某销售网点累计申购')]:
        pending(read(code, title, body.replace(old, new)))


def test_exact_scope_in_storage_and_resolution():
    code, title, body = joint_case(FAMILIES[0])
    rows = read(code, title, body)['events']
    # Later addition of a tracked share must not expand the original cap.
    catalog = {**shares(code), '039999': 'Z'}
    for row in rows:
        _validate_event(row, catalog, NOTICE_V8)
    for field, value in [('aggregation_codes', [code, '039999']), ('customer', 'PERSONAL'),
                         ('channel', DIRECT), ('previous_effective_date', STAMP), ('end_date', '2025-01-01')]:
        with pytest.raises(ValueError):
            bad = dict(rows[0], **{field: value})
            _validate_event(bad, catalog, NOTICE_V8)
            _validate_combined([bad, *rows[1:]])
    cap = dict(rows[0], document_id='1', published_on=STAMP)
    other = dict(cap, document_id='2', limit='1')
    assert active_events([cap, other], STAMP)[0]['effect'] == 'CONFLICT'
    per_share = dict(cap, aggregation='DAILY_ACCOUNT_SHARE', document_id='3')
    per_share.pop('aggregation_codes')
    removed = dict(per_share, document_id='4', effective_date=TEMP, effect='LIMIT_REMOVED',
                   previous_effective_date=STAMP)
    assert active_events([cap, per_share, removed], TEMP) == [cap, removed]


@pytest.mark.parametrize('case', [FAMILIES[2], FAMILIES[7]])
def test_printed_integer_amounts_and_column_integrity(case):
    code, title, body = joint_case(case)
    body = body.replace('.00', '')
    assert len(read(code, title, body)['events']) == 6
    cell = f'{case[2] * 10000:,}'
    for bad in (body.replace(cell, '', 1), body.replace(cell, cell + '0', 1),
                body.replace('限制申购金额', '参考金额', 1), body.replace('单位:元', '单位:万元', 1),
                body.replace('购、定期定额投资及转换转入', '购、定期定额投资', 1)):
        pending(read(code, title, bad))


def test_huaan_currency_labels_are_v8_only():
    from pam.market.purchase_notices.v62 import _identity
    body = ('公告送出日期2026年1月5日基金主代码040046。A类人民币份额(基金代码:040046)、'
            'A类美元现钞份额(基金代码:040047)、C类人民币份额(基金代码:014978)、'
            'A类美元现汇份额(基金代码:040048)、T类份额(基金代码:030911)')
    def check_identity(value, *, v8=True):
        _identity(value, value, '关于华安纳斯达克100基金暂停申购业务的公告',
                  '040046', shares('040046'), STAMP, v8=v8)
    check_identity(body)
    with pytest.raises(ValueError):
        check_identity(body, v8=False)
    for invalid in (body.replace('040047', '040048'), body.replace('C类人民币', 'A类人民币'),
                    body.replace('030911', '030912'), body.replace('基金主代码040046', '基金主代码040047')):
        with pytest.raises(ValueError):
            check_identity(invalid)

def test_nonpersonal_exclusion_precedes_ambiguous_share_scope():
    code = '012643'
    title = '关于暂停招商示例基金非个人投资者大额申购(含定期定额投资)和转换转入业务的公告'
    body = (table(shares(code), flags='是是是') + '2、其他需要提示的事项'
            f'自{DAY}起暂停本基金非个人投资者的大额申购、定期定额投资和转换转入业务。'
            f'{NEXT}起恢复本基金非个人投资者的大额申购、定期定额投资和转换转入业务。客户服务热线。')
    assert read(code, title, body) == dict(disposition='IRRELEVANT', reason='OUTSIDE_PERSONAL_INVESTOR_SCOPE', events=[])
    pending(read(code, title, body.replace('非个人投资者', '个人投资者', 1)))
    assert read(code, title.replace('非个人投资者', ''), body)['reason'] == 'UNRESOLVED_SHARE_SCOPE'


def test_repeat_title_and_service_number_are_not_restrictions():
    code, title, body = joint_case(FAMILIES[2])
    repeated = title.replace('业务的公告', '业务金额限制的公告')
    for heading in (title, repeated):
        text = (f'公告送出日期:{DAY}{heading}1、公告基本信息基金主代码{code}'
                + body.replace('合并计算', '合并第2页共3页' + heading + '计算')
                + '客户服务电话及客户服务热线。第3页共3页')
        assert len(read(code, title, text, header=False)['events']) == 6
        for old, new in [('共3页', '共4页'), ('客户服务电话', '客户专享'), ('合并第', '分别第'),
                         ('日' + heading, '日其他' + heading)]:
            assert old in text
            pending(read(code, title, text.replace(old, new, 1), header=False))


def test_pengyang_cross_class_total_with_two_printed_amount_rows():
    code = '020115'
    ops = '申购(含转换转入、定期定额投资)'
    fund = '鹏扬示例基金'
    title = f'{fund}暂停及恢复大额{ops}业务的公告'
    start, resume = '2026年6月29日', '2026年7月3日'
    price = '100,000.00'
    rows = ''.join(f'下属分类基金的限制{op}金额(单位:人民币元){price}{price}' for op in ('申购', '转换转入'))
    body = (f'1.公告基本信息基金名称{fund}基金简称示例基金主代码{code}'
            f'暂停申购起始日-暂停大额申购起始日{start}暂停转换转入起始日-暂停大额转换转入起始日{start}'
            f'暂停相关暂停赎回起始日-业务的起暂停转换转出起始日-始日、金额暂停大额定期定额投资起始{start}及原因说日明'
            f'限制申购金额(单位:人民币元){price}限制转换转入金额(单位:人民币元){price}暂停大额申购原因说明'
            f'下属分类基金的基金简称示例A示例C下属分类基金的交易代码020115020116该分类基金是否暂停/恢复大额{ops}是是{rows}'
            f'2.其他需要提示的事项(1)本基金暂停大额{ops}业务期间,除大额{ops}外的其他业务仍照常办理;'
            f'(2)自{start}(含)起,单个投资人单日累计{ops}本基金A类和C类基金份额的申请金额合计不应超过10万元'
            '(申购、转换转入和定期定额投资的申请合并计算),如申请金额超过上述限制,本公司有权部分或全部拒绝;'
            f'(3)自{resume}(含)起,本基金恢复大额{ops}业务,届时本公司将不再另行公告;示例有限公司2026年6月26日')

    def parse(text):
        return read(code, title, text, published='2026-06-26', header=False)

    result = parse(body)
    assert result['reason'] == 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP'
    assert len(result['events']) == 6
    for event in result['events']:
        assert event['aggregation_codes'] == ['020115', '020116']
        assert (event['effective_date'], event['end_date'], event['inclusive'], event['limit']) == (
            '2026-06-29', '2026-07-02', True, '100000')
    for old, new in [('金额合计', '金额各类别均'), ('A类和C类', 'A类或C类'), ('合并计算', '分别计算'),
                     (price, '10,000.00'), (price + price, price), (start, resume), (resume, start),
                     ('是是', '是否'), ('020116', '020119')]:
        pending(parse(body.replace(old, new, 1)))


def printed_ac(code, name, cap, ops, notes, *, day=DAY):
    dates = ''.join(f'暂停大额{op}起{day}始日' for op in ('申购', '转换转入', '定期定额投资'))
    if code in ('020466', '023182'):
        dates = dates.replace('大额定期', '定期')
    amounts = ''.join(f'限制{op}金额(单{cap:,.2f}位:元)' for op in ('申购', '转换转入', '定期定额投资'))
    return (f'公告送出日期:{DAY}1、公告基本信息基金名称{name}基金简称示例基金主代码{code}'
            f'{dates}暂停相关业务的起始日、金额及原因说明{amounts}暂停大额申购原因说明'
            f'下属基金份额的基金简称示例A示例C下属基金份额的交易代码{"".join(shares(code))}'
            f'该类基金份额是否暂停大额{ops}是是2、其他需要提示的事项{notes}客户服务电话。')


@pytest.mark.parametrize('code', ['019853', '021550'])
def test_bosera_top_only_reconciles_range_cutoff_and_reopening(code):
    name = '博时示例基金'
    ops = '申购、转换转入、定期定额投资'
    title = name + '暂停大额' + ops + '业务公告'
    daily = f'单日每个基金账户的{ops}累计金额'
    notes = (f'(1){DAY}至2026年1月7日,本基金{daily}应不超过500万元(本基金A,C两类基金份额申请金额予以合计)。'
             f'如{daily}超过500万元,本基金管理人有权拒绝。如投资者于2026年1月4日15点之后申购、转换转入或定期定额投资上述基金,'
             f'将适用上述限制安排,敬请投资者注意。(2)在本基金暂停大额{ops}业务期间,其它业务正常办理。'
             f'本基金将于{NEXT}恢复办理大额{ops}业务。')
    body = printed_ac(code, name, 5000000, ops, notes)
    result = read(code, title, body, header=False)
    assert result['reason'] == 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP'
    assert len(result['events']) == 6
    assert all(e['limit'] == '5000000' and e['end_date'] == TEMP for e in result['events'])
    for old, new in [('15点', '14点'), ('1月7日', '1月8日'), ('1月4日', '1月6日'), ('予以合计', '分别计算'),
                     ('5,000,000.00', ''), ('.00', '.01'), ('是是', '否是'), ('位:元', '位:万元'),
                     ('大额申购起', '申购起'), ('大额转换转入起', '转换转入起'), ('客户服务电话', '部分客户例外')]:
        pending(read(code, title, body.replace(old, new, 1), header=False))


@pytest.mark.parametrize('single', ['', '单个'])
def test_taiping_parenthesized_cap_is_per_share(single):
    code = '023182'
    name = '太平中证红利指数型证券投资基金'
    title = name + '暂停(大额)申购(转换转入、定期定额投资)公告'
    ops = '大额申购、大额转换转入、定期定额投资'
    daily = f'单日{single}基金账户单笔或多笔累计'
    notes = (f'(1)为保护基金份额持有人利益,自{DAY}起,本基金管理人对{name}的{daily}高于50万元的{ops}业务进行限制;'
             f'如{daily}申请金额高于50万元的,本基金管理人有权拒绝。(2)在暂停{ops}业务期间,本基金赎回等其他业务仍照常办理。'
             f'(3)恢复办理本基金的{ops}业务的日期,本基金管理人届时将另行公告。')
    body = printed_ac(code, name, 500000, ops[2:], notes)
    result = read(code, title, body, header=False)
    assert result['reason'] == 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP'
    assert len(result['events']) == 6
    assert all(e['limit'] == '500000' and e['inclusive'] and e['end_date'] is None for e in result['events'])
    for old, new in [('高于', '达到'), ('单日', '单笔'), ('50万元', '5万元'), ('有权拒绝', '全部接受')]:
        pending(read(code, title, body.replace(old, new, 1), header=False))


@pytest.mark.parametrize('code,note', [
    ('026671', '本基金C类基金份额暂不在基金管理人直销渠道发售。'),
    ('027137', '本公司网上直销系统(仅限个人客户)和直销中心(仅限机构客户)销售本基金A类基金份额,'
               'C类基金份额暂不通过直销机构销售,C类基金份额后续若在直销机构上线销售,届时将在基金管理人网站公示。'),
])
def test_exact_c_share_outlet_and_conditional_closure(code, note):
    title = '示例基金' + OPEN
    body = (STARTS + table(shares(code), '开放').removeprefix('开放申购起始日' + DAY) + '注:' + note +
            '但基金管理人根据法律法规、中国证监会的要求或基金合同的规定公告暂停申购、赎回时除外。')
    assert len(read(code, title, body)['events']) == 6
    for bad in (body.replace('C类', 'A类'), body.replace('公告暂停', '现在暂停'), body + '暂停基金申购。',
                body + '单日申购金额上限为5元。'):
        pending(read(code, title, bad))

def test_huatai_same_cap_continues_after_sorting_window():
    code = '020466'
    name = '华泰柏瑞示例基金'
    ops = '申购(含转换转入、定期定额投资)'
    title = name + '暂停大额' + ops + '业务的公告'
    rule = f'单日单个基金账户单笔或累计超过10万元(不含10万元)的{ops}申请(A、C类份额合并计算):'
    sort = ('如单个基金账户日累计申请金额超过10万元,按申请金额从大到小进行排序,若存在单笔金额超过10万的申请,'
            '则对该笔申请不超过10万元(含10万元)的部分予以确认,其余申请(若有)不予确认;'
            '若单笔金额均未超过10万元,则逐笔累加至符合不超过10万元限额的申请给予确认,其余不予确认。')
    reject = (f'如单日单个基金账户单笔{ops}本基金的金额超过10万元(不含10万元),对该笔{ops}申请,本公司有权拒绝;'
              f'如单日单个基金账户多笔累计{ops}本基金的金额超过10万元(不含10万元),对超过限额的该笔或多笔{ops}申请,本公司有权拒绝。')
    notes = (f'本基金于{DAY}起暂停{rule}{sort}在本基金暂停大额{ops}期间,本基金的赎回、转换转出等业务正常办理。'
             f'本基金于{NEXT}起限制{rule}{reject}')
    amounts = ''.join('下属分级基金的限制' + op + '金额(单位:人民币元)' + '100,000.00' * 2
                      for op in ('申购', '转换转入', '定期定额投资'))
    body = printed_ac(code, name, 100000, ops, notes).replace('是是2、', '是是' + amounts + '2、')
    result = read(code, title, body, header=False)
    assert result['reason'] == 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP'
    assert len(result['events']) == 6
    assert all(e['limit'] == '100000' and e['end_date'] is None and e['inclusive'] for e in result['events'])
    for old, new in [(NEXT, DAY), ('起限制', '起恢复'), ('合并计算', '单独计算'), ('逐笔累加', '逐笔拒绝'),
                     ('超过10万的申请', '超过20万的申请'), ('有权拒绝', '全部接受'), ('(不含', '(含')]:
        assert old in body
        pending(read(code, title, body.replace(old, new, 1), header=False))


def test_wanjia_all_sales_exclusive_limit():
    name = '万家示例基金'
    ops = '申购(含转换转入、定期定额投资)'
    title = f'关于{name}暂停大额{ops}的公告'
    body = (f'公告送出日期:{DAY}1.公告基本信息基金名称{name}基金简称示例基金主代码161907'
            f'暂停大额{ops}起始日{DAY}暂停大额{ops}金额100万元暂停大额{ops}的原因说明'
            f'下属分级基金的基金简称示例A示例C下属分级基金的交易代码161907015558该分级基金是否暂停大额{ops}是是'
            f'该分级基金暂停大额{ops}金额100万元100万元2.其他需要提示的事项-1-(1)自{DAY}起,'
            f'投资者在本基金所有销售机构(包括代销及直销渠道)办理本基金(A类及C类份额合并计算)的{ops}业务时,'
            f'单日单个基金账户单笔或多笔累计金额日{ops}限额为100万元(不含100万元)。对超过100万元部分的申请基金管理人有权拒绝。'
            f'(2)在暂停本基金的大额{ops}期间,本基金的赎回及转换转出等业务正常办理。本基金恢复大额{ops}业务的具体时间将另行公告。'
            f'示例有限公司{DAY}-2-')
    result = read('161907', title, body, header=False)
    assert len(result['events']) == 6
    assert all(e['limit'] == '1000000' and e['inclusive'] is False and e['channel'] == 'ALL'
               and e['aggregation_codes'] == ['015558', '161907'] for e in result['events'])
    for old, new in [('不含', '含'), ('所有销售', '部分销售'), ('包括', '不包括'), ('100万元100万元', '100万元'),
                     ('合并计算', '分别计算'), ('-1-', '-3-'), ('-2-', '')]:
        pending(read('161907', title, body.replace(old, new, 1), header=False))


def test_huaan_four_class_cny_pause_only():
    from pam.market.purchase_notices.huaan import CNY

    fund = '华安纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)'
    ops = '申购及定期定额投资'
    title = f'关于{fund}暂停{ops}的公告'
    pairs = [('A类人民币', '040046'), ('C类人民币', '014978'), ('A类美元现钞', '040047'), ('A类美元现汇', '040048')]
    labels = ','.join(f'{kind}基金份额(基金代码:{code})' for kind, code in pairs)
    body = (f'公告送出日期:{DAY}1.公告基本信息基金名称{fund}基金主代码040046'
            f'暂停申购起始日{NEXT}暂停相关业务的起暂停定期定额投资{NEXT}始日、金额及原因起始日说明暂停申购及定期定'
            f'额投资原因说明本基金管理人决定自{NEXT}起暂停本基金的{ops}业务。'
            '下属分级基金的交易代码040046040047014978040048该分级基金是否暂停申购及定期定额投是是是是资'
            f'注:{fund}(以下简称“本基金”)共有4类份额,分别为{labels}。2.其他需要提示的事项(1)本基金自{NEXT}起暂停{ops}业务。'
            f'在暂停上述业务期间,投资者提交的开户、赎回及其他业务仍正常办理。恢复办理本基金的{ops}业务的日期,本公司将另行公告。'
            f'(2)投资者可登录本基金管理人网站。华安基金管理有限公司{DAY}')
    result = read('040046', title, body, header=False)
    assert len(result['events']) == 4
    assert {e['share_code'] for e in result['events']} == set(CNY)
    assert all(e['effective_date'] == '2026-01-08' and e['effect'] == 'SUSPENDED' for e in result['events'])
    for old, new in [('是是是是', '是是否是'), ('014978)', '040048)'), (NEXT, DAY), ('恢复办理', '不恢复办理')]:
        pending(read('040046', title, body.replace(old, new, 1), header=False))
