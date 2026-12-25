"""Synthetic PDFs model split table labels without storing original disclosures."""
import pytest

from pam.market.purchase_notices.contracts import NOTICE_V11
from pam.market.purchase_monitor_parser import (
    NOTICE_V6_1, NOTICE_V6_2, NOTICE_V7, NOTICE_V8, NOTICE_V9, NOTICE_V10, PARSER_VERSION, REPLAY_PARSER_VERSIONS,
    SUPPORTED_PARSER_VERSIONS, parse_notice,
)
from pam.market.purchase_monitor_store import _validate_event

DAY = '2026年1月5日'
NEXT = '2026年1月8日'
PD = {'PURCHASE', 'DCA'}
ALL = PD | {'TRANSFER_IN'}
AC = {'123456': 'A', '123457': 'C'}
EFUND = {'161116': 'A', '007976': 'C'}
LION = {'320013': 'A', '027784': 'C'}
HTF = {'164701': 'A', '018543': 'C'}
FULL = '大额申购、转换转入及定期定额投资业务的公告'


def read(title, body, shares=AC, *, stamp=True, published='2026-01-05', pdf=None, version=PARSER_VERSION):
    parent = next(iter(shares))
    header = f'公告送出日期:{DAY}1.公告基本信息基金主代码{parent}' if stamp else ''
    result = parse_notice((pdf or title) + header + body, title=title, parent=parent, shares=shares,
                          published_on=published, parser_version=version)
    for event in result['events']:
        _validate_event(event, shares, version)
    return result


def pending(result):
    assert result['disposition'] == 'PENDING'
    assert not result['events']


def events(result, codes, effect, amount=None, *, end=None, ops=ALL, day='2026-01-05', previous=None):
    assert result['disposition'] == 'PARSED'
    rows = result['events']
    assert len(rows) == len(codes) * len(ops)
    assert {(e['share_code'], e['operation']) for e in rows} == {(c, op) for c in codes for op in ops}
    assert {(e['effect'], e['limit'], e['effective_date'], e['end_date'], e['previous_effective_date'])
            for e in rows} == {(effect, amount, day, end, previous)}
    if amount:
        assert all(e['aggregation'] == 'DAILY_ACCOUNT_SHARE' and e['inclusive'] for e in rows)


def table(shares, verb='暂停', flags='是是', cells='', split=False):
    names = ''.join(f'示例{k}' for k in shares.values())
    codes = ''.join(shares)
    label = codes + '交易代码' if split else '交易代码' + codes
    large = '大额' if verb != '开放' and next(iter(shares)) not in ('161116', '164701') else ''
    return (f'{verb}{large}申购起始日{DAY}下属分级基金的基金简称{names}下属分级基金的{label}'
            f'该分级基金是否{verb}申{flags}购、定期定额投资及转换转入{cells}')


def money(cap, n, width=2, excluded=''):
    return ('下属分级基金的限制申购金额(单位:元)' + f'{cap:,.2f}' * width + excluded) * n


@pytest.mark.parametrize(('heading', 'operative', 'expected'), [
    ('个人投资者和机构投资者', '个人投资者和机构投资者', 'PARSED'),
    ('个人及机构投资者', '机构投资者及个人投资者', 'PARSED'),
    ('', '个人客户与机构客户', 'PARSED'),
    ('个人投资者和机构投资者', '个人投资者', 'PENDING'),
    ('个人投资者', '个人及机构投资者', 'PENDING'),
    ('机构投资者', '个人及机构投资者', 'IRRELEVANT'),
])
def test_mixed_audience_preserves_v6_scope_resolution(heading, operative, expected):
    title = f'关于示例黄金基金暂停接受{heading}申购业务的公告'
    body = f'基金主代码160719。本基金管理人决定自{NEXT}起暂停接受{operative}申购业务。'
    kwargs = dict(shares={'160719': 'BASE'}, stamp=False, pdf=f'{title}。公告送出日期:{DAY}。')
    result = read(title, body, **kwargs)
    assert result == read(title, body, version=NOTICE_V6_1, **kwargs)
    assert result['disposition'] == expected
    if expected == 'PARSED':
        assert [e['customer'] for e in result['events']] == ['ALL']
    elif expected == 'IRRELEVANT':
        assert result['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    else:
        assert result['reason'] == 'UNRESOLVED_CUSTOMER_SCOPE'


def test_version_and_scoped_replay():
    assert PARSER_VERSION == NOTICE_V11
    assert NOTICE_V9 in SUPPORTED_PARSER_VERSIONS and NOTICE_V9 in REPLAY_PARSER_VERSIONS
    assert NOTICE_V8 in SUPPORTED_PARSER_VERSIONS and NOTICE_V8 in REPLAY_PARSER_VERSIONS
    assert NOTICE_V6_2 in SUPPORTED_PARSER_VERSIONS and NOTICE_V6_2 in REPLAY_PARSER_VERSIONS
    assert NOTICE_V7 in REPLAY_PARSER_VERSIONS and NOTICE_V7 not in SUPPORTED_PARSER_VERSIONS
    title = '示例基金A类基金份额、C类基金份额暂停机构投资者大额申购业务的公告'
    body = f'暂停大额申购起始日{DAY}2其他需要提示的事项决定自{DAY}起暂停本基金A类或C类机构投资者大额申购。'
    assert read(title, body)['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    assert read(title, body, version=NOTICE_V6_2) == read(title, body)
    for version in (NOTICE_V6_1, NOTICE_V7):
        pending(read(title, body, version=version))
    note = '本次限额相关业务安排仅涉及A类、C类和I类份额,T类份额暂不涉及。'
    with_note = body.replace('2其他', note + '2其他')
    assert read(title, with_note, {**AC, '123458': 'I'})['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    pending(read(title, with_note))
    for bad in (body.replace('或C类', '或E类'), body.replace(DAY, NEXT, 1), body + '个人投资者同时暂停申购。',
                body + '本基金暂停申购。', body + '公告发布日期:2026年1月7日。', body + '基金主代码654321'):
        pending(read(title, bad))


@pytest.mark.parametrize('kind', 'ACEIT')
def test_short_cancellation(kind):
    title = f'关于示例基金{kind}类份额取消非个人投资者大额申购业务的限制的公告'
    body = f'基金主代码123456。自{DAY}起取消本基金{kind}类份额非个人投资者大额申购业务的限制。管理有限公司二〇二六年一月五日'
    assert read(title, body, stamp=False)['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    pending(read(title, body.replace('五日', '七日'), stamp=False))
    pending(read(title, body + '个人客户暂停申购。', stamp=False))


def test_nonpersonal_neutral_title_and_combined_limits():
    title = '示例基金恢复大额申购、定投和转换转入业务的公告'
    body = f'恢复大额申购日{DAY}2其他需要提示的事项自{DAY}起取消本基金对非个人投资者大额申购、定投和转换转入业务的限制。'
    assert read(title, body)['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    for extra in ('A、C类合并计算。', '两类基金份额的申请金额合计不应超过10万元。', '同时适用于个人投资者。'):
        pending(read(title, body + extra))


def test_fee_promotion():
    title = '示例基金参加部分销售机构申购及/或定期定额投资申购费率优惠活动的公告'
    body = '适用基金申购费率优惠活动。'
    assert read(title, body) == dict(disposition='IRRELEVANT', reason='NO_PERSONAL_PURCHASE_RULE_CHANGE', events=[])
    pending(read(title, body + '暂停申购。'))


OPEN = '开放日常申购(赎回、转换、定期定额投资)业务公告'
STARTS = ''.join(f'{op}起始日{DAY}' for op in ('申购', '赎回', '转换转入', '转换转出', '定期定额投资'))


def test_ipo_opening():
    title = '示例基金' + OPEN
    body = STARTS + table(AC, '开放').removeprefix('开放申购起始日' + DAY)
    events(read(title, body), AC, 'OPEN')
    pending(read(title, body + '直销渠道除外。'))
    for bad in (body.replace(DAY, NEXT, 1), body.replace('是是', '是否'), body.replace('123457', '123459'),
                body.replace('示例A', '示例T'), body + '申购限额为100元。', body + 'C类基金份额暂不通过直销机构销售。'):
        pending(read(title, bad))


def test_opening_requires_all_monitored_codes():
    title = '示例基金' + OPEN
    body = STARTS + table(AC, '开放').removeprefix('开放申购起始日' + DAY)
    body += '投资者范围包括个人投资者、机构投资者。'
    events(read(title, body, {'123456': 'A'}), ['123456'], 'OPEN')
    pending(read(title, body, {**AC, '123458': 'I'}))


def test_targeted_openings():
    title = '示例基金T类份额' + OPEN
    body = (STARTS + '基金简称示例T下属分级基金的交易代码123458该分级基金是否开放申购、--是赎回'
            f'本基金T类基金份额自{DAY}起开放日常申购。')
    for catalog in (title, title.replace('T类份额', 'T类份额类份额')):
        assert read(catalog, body, pdf=title)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    pending(read(title, body.replace('--是', '是-是')))
    pending(read(title, body.replace('123458', '123456')))
    title = '示例基金之Y类份额' + OPEN
    shares = {**AC, '123458': 'Y'}
    body = (STARTS + table(shares, '开放', '--是').removeprefix('开放申购起始日' + DAY)
            + f'自{DAY}起开放本基金Y类基金份额的申购。')
    events(read(title, body, shares), ['123458'], 'OPEN')
    assert read(title, body)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    pending(read(title, body.replace('--是', '是-是'), shares))


def test_fullgoal_cap_excludes_t_and_removal_has_lineage():
    shares = {'021707': 'A', '021708': 'C'}
    columns = {**shares, '030331': 'T'}
    title = '关于富国示例基金(A、C类份额)暂停' + FULL
    term = '单个基金账户对本基金A、C类份额日累计金额超过1000万元(不含1000万元)的申购、转换转入及定期定额投资业务申请'
    body = (table(columns, flags='是是否', cells=money(10000000, 3, excluded='-'))
            + f'2.其他需要提示的事项决定自{DAY}起暂停接受{term},如日累计申请金额超过1000万元,有权拒绝。'
            '本基金A、C类份额单日单个基金账户累计金额1000万元(含1000万元)以下的申购、转换转入及定期定额投资业务正常办理。'
            '恢复时间另行公告。')
    events(read(title, body, shares), shares, 'LIMITED', '10000000')
    for bad in (body.replace('是是否', '是是是'), body.replace('.00-', '.00'), body.replace('1000万元', '500万元', 1),
                body.replace('10,000,000', '100,000', 1), body + '两类合并计算。', body + '所有份额合计。'):
        pending(read(title, bad, shares))
    title = title.replace('暂停', '恢复')
    body = (table(columns, '恢复', '是是-') + f'2.其他需要提示的事项原决定自2026年1月2日起暂停接受{term}。'
            f'现决定自{DAY}起恢复接受{term}。')
    events(read(title, body, shares), shares, 'LIMIT_REMOVED', '10000000', previous='2026-01-02')
    pending(read(title, body.replace('1月2日', '1月6日'), shares))


def test_pengyang_distinguishes_per_class_and_combined():
    shares = {'020115': 'A', '020116': 'C'}
    title = '鹏扬基金暂停及恢复' + FULL
    body = (table(shares, cells=money(5000000, 3)) + f'2.其他需要提示的事项自{DAY}(含)起,'
            '单个投资人单日累计申购(含转换转入、定期定额投资)本基金A类或C类基金份额的合计申请金额各类别均不应超过500万元。'
            f'自{NEXT}(含)起,本基金恢复大额申购(含转换转入、定期定额投资)业务,届时本公司将不再另行公告。')
    events(read(title, body, shares), shares, 'LIMITED', '5000000', end='2026-01-07')
    for bad in (body.replace('各类别均', ''), body.replace('或C类', '和C类'), body.replace(NEXT, DAY),
                body.replace('500万元', '50万元'), body + 'A类、C类合并计算。'):
        pending(read(title, bad, shares))


def test_galaxy_and_huaan():
    shares = {'021388': 'A', '021389': 'C'}
    title = '银河示例基金暂停' + FULL
    body = (table(shares, cells=money(1000000, 3, 1)) + f'注:决定自{DAY}起限制申购。'
            '单日单个基金账户对本基金A类、C类申购、转换转入、定期定额申请金额大于100万元,则100万元确认成功,超过100万元不予确认。'
            '如单日单个基金账户多笔累计申购金额大于100万元,逐笔累加至100万元。'
            f'自{NEXT}起,本基金将恢复办理大额申购、定期定额投资及转换转入业务,届时不再另行公告。')
    events(read(title, body, shares), shares, 'LIMITED', '1000000', end='2026-01-07')
    pending(read(title, body.replace('A类、C类', 'A类'), shares))
    shares = {'019911': 'A', '019912': 'C'}
    body = (table(shares, cells=money(3000000, 9, 1)) + '2其他需要提示的事项'
            '本基金每一类基金份额单日每个基金账户的累计申购、转换转入及定期定额投资的金额应不超过300万元,'
            '超过300万元有权拒绝。恢复业务将另行公告。')
    events(read('华安基金暂停' + FULL, body, shares), shares, 'LIMITED', '3000000')
    pending(read('华安基金暂停' + FULL, body.replace('每一类', '全部'), shares))


def test_invesco_amount_and_unconditional_resume():
    shares = {'016128': 'A', '016129': 'C'}
    title = '景顺长城示例基金暂停接受伍佰万元以上申购(含日常申购和定期定额申购)及转换转入业务的公告'
    body = (table(shares, cells=money(5000000, 9, 1)) + f'2其他需要提示的事项决定自{DAY}起,'
            '投资人通过所有销售机构和本公司直销中心申购(含日常申购和定期定额投资,下同)或转换转入本基金,'
            '单日每个基金账户累计的申请金额在本基金任意一类基金份额上应小于或等于500万元,超过500万元,累计金额大于500万元的申请确认失败。')
    events(read(title, body, shares), shares, 'LIMITED', '5000000')
    pending(read(title.replace('伍佰', '壹佰'), body, shares))
    title = title.replace('暂停', '恢复')
    body = table(shares, '恢复') + f'2其他需要提示的事项决定自{DAY}起,取消对景顺长城示例基金在申购(含日常申购和定期定额投资,下同)、转换转入业务的大额交易限制,最低申购1元。'
    events(read(title, body, shares), shares, 'OPEN')
    pending(read(title, body + '恢复后仍限额100元。', shares))


def test_china_amc_footer_and_cap_cancellation():
    title = '华夏黄金示例基金调整申购、定期定额申购及转换转入业务上限的公告'
    shares = {'008701': 'A', '008702': 'C'}
    body = (f'决定自{DAY}起调整华夏黄金示例基金(A类基金份额代码:008701,C类基金份额代码:008702,以下简称“本基金”)'
            f'申购上限,具体情况如下:自{DAY}起,单个投资人单日累计申购(含定期定额申购)及转换转入申请本基金A类或C类基金份额'
            f'的合计申请金额各类别均应不超过人民币7,500万元,如申请金额超过上述限制,有权拒绝。视同{DAY}的申购。'
            '华夏基金管理有限公司二○二六年一月五日')
    events(read(title, body, shares, stamp=False), shares, 'LIMITED', '75000000')
    for bad in ('各类别均', '008702', '一月五日'):
        pending(read(title, body.replace(bad, ''), shares, stamp=False))
    shares = {'021482': 'A', '021483': 'C'}
    title = '华夏中证红利示例基金恢复' + FULL
    body = table(shares, '恢复') + f'2其他需要提示的事项决定自{DAY}起取消华夏中证红利示例基金的申购、定期定额申购及转换转入业务上限。'
    events(read(title, body, shares), shares, 'OPEN')
    pending(read(title, body.replace('取消', '调整'), shares))


@pytest.mark.parametrize('gold,cap', [(True, n) for n in (10, 50, 100, 500, 5000, 10000)] + [(False, 10000000)])
def test_htf_named_amount_rows(gold, cap):
    shares = HTF if gold else {'020195': 'A', '020196': 'C'}
    title = '汇添富黄金(LOF)调整大额申购、定期定额投资业务限制金额的公告' if gold else '汇添富中证红利暂停' + FULL
    name = '汇添富黄金及贵金属(QDII-LOF-FOF)' if gold else '汇添富中证红利ETF发起式联接'
    ops = '申购、定期定额投资' if gold else '申购、转换转入、定期定额投资'
    large = '大额' + ops.replace('、', '、大额')
    action = '调整' + large + '业务限制金额' if gold else '暂停' + large + '业务'
    body = table(shares, cells=money(cap, 2 if gold else 3)).replace('暂停申购起始日', '暂停大额申购起始日') + '注:'
    if gold:
        body += f'{name}C自2025年12月2日起限制{large}业务,限制金额为20人民币元,详见本公司于2025年12月1日发布的《旧公告》。'
    for kind in 'AC':
        body += (f'自{DAY}起(含{DAY}),{name}{kind}{action},单日单个基金账户单笔或多笔累计{ops}的金额不应超过{cap}人民币元(含{cap}人民币元)。'
                 f'当单日某基金账户单笔或多笔累计{ops}该份额的金额超过{cap}人民币元,本公司将部分或全部拒绝。'
                 f'该份额暂停上述大额业务期间,其他业务仍照常办理。本基金{name}{kind}恢复{large}业务的具体时间将另行公告。')
    events(read(title, body, shares), shares, 'LIMITED', str(cap), ops=PD if gold else ALL)
    pending(read(title, body.replace(f'含{cap}人民币元', '含33人民币元', 1), shares))
    pending(read(title, body.replace(name + 'C', name + 'A'), shares))
    if not gold:
        for kind in 'AC':
            body = body.replace(f'本基金{name}{kind}恢复{large}业务的具体时间将另行公告。',
                                f'自{NEXT}起,本基金{name}{kind}将恢复办理{large}业务,届时将不再另行公告。')
        events(read(title, body, shares), shares, 'LIMITED', str(cap), end='2026-01-07')
        pending(read(title, body.replace(NEXT, '2026年1月9日', 1), shares))


def test_efund_single_day_catalogue_lead_needs_both_stamps_and_table():
    title = '易方达黄金主题(LOF)A类人民币份额暂停申购及定期定额投资业务的公告'
    body = ('基金管理人名称易方达基金管理有限公司' + table(EFUND, flags='是-', split=True)
            + f'注:决定自{DAY}起暂停本基金A类人民币份额的申购及定期定额投资业务,赎回业务照常办理。'
            f'本基金A类人民币份额恢复办理申购、定期定额投资业务的时间将另行公告。易方达基金管理有限公司{DAY}')
    events(read(title, body, EFUND, published='2026-01-04'), ['161116'], 'SUSPENDED', ops=PD)
    pending(read(title, body, EFUND, published='2026-01-03'))
    for bad in (body.removesuffix(DAY), body.replace(DAY, NEXT, 1), body.replace('是-', '是是'),
                body.replace('007976', '007977'), body.replace('人民币', '美元')):
        pending(read(title, bad, EFUND, published='2026-01-04'))


@pytest.mark.parametrize('cap', [10, 20])
def test_efund_currency_and_table(cap):
    title = '易方达黄金主题(LOF)A类人民币份额调整大额申购业务限制的公告'
    body = (table(EFUND, flags='是-', cells=money(cap, 1, 1, '-'), split=True)
            + '注:本次调整大额申购业务限制仅针对本基金A类人民币份额(基金代码:161116),'
            '本基金C类人民币份额(基金代码:007976)、A类美元份额(基金代码:007977)、C类美元份额(基金代码:007978)仍暂停申购及定期定额投资业务。'
            f'决定自{DAY}起调整本基金A类人民币份额大额申购业务限制,具体调整为:单日单个基金账户在全部销售机构累计申购(含定期定额投资,下同)'
            f'本基金A类人民币份额的金额不超过{cap}元(含)。如超过{cap}元,则{cap}元确认成功,超过{cap}元部分失败。'
            f'多笔超过{cap}元,累计不超过{cap}元。')
    events(read(title, body, EFUND), ['161116'], 'LIMITED', str(cap), ops=PD)
    pending(read(title, body.replace('007978', '007976'), EFUND))
    pending(read(title, body.replace('是-', '是是'), EFUND))


def test_harvest_limit_and_continuation():
    shares = {'160719': 'BASE'}
    title = '嘉实黄金(LOF)调整大额申购(含定期定额投资)业务的公告'
    body = (f'暂停大额申购起始日{DAY}暂停大额定期定额投资起{DAY}始日限制申购金额5起始日限制定期定额投资金额5(单位:人民币元)'
            f'决定自{DAY}起对本基金的申购(含定期定额投资)业务限额调整为:本基金单个开放日每个基金账户的累计申购(含定期定额投资)金额不得超过5元,如超过5元,有权拒绝。')
    events(read(title, body, shares), shares, 'LIMITED', '5', ops=PD)
    pending(read(title, body.replace('如超过5元', '如超过6元'), shares))
    title = '关于嘉实黄金证券投资基金(LOF)暂停申购(含定期定额投资)业务的提示性公告'
    body = ('于2025年12月1日发布了《嘉实黄金证券投资基金(LOF)暂停申购(含定期定额投资)业务的公告》,'
            '嘉实黄金(基金代码:160719)自2025年12月1日起暂停申购(含定期定额投资)业务。本基金继续暂停申购(含定期定额投资)业务。'
            f'在实施暂停申购(含定期定额投资)业务期间,赎回照常。恢复办理本基金的申购(含定期定额投资)业务的具体时间将另行公告。嘉实基金管理有限公司{DAY}')
    events(read(title, body, shares, stamp=False), shares, 'SUSPENDED', ops=PD, day='2025-12-01')
    pending(read(title, body.replace('继续', '曾'), shares, stamp=False))


@pytest.mark.parametrize('shares', [{'160719': 'BASE'}, EFUND, HTF])
def test_closures_expire_without_opening_other_classes(shares):
    body = f'交易所休市暂停申购起始日{DAY}暂停赎回起始日{DAY}暂停定期定额投资起始日{DAY}'
    title = f'嘉实黄金{DAY}暂停申购、赎回及定期定额投资业务的公告'
    if shares == HTF:
        title = '汇添富黄金因境外主要市场节假日暂停申购、赎回、定期定额投资业务的公告'
        body += table(shares).replace('暂停申购起始日', '暂停原因') + f'2其他需要提示的事项{NEXT},本基金将恢复办理申购、赎回、定期定额投资业务,申购限额仍为10人民币元,届时不再公告。'
    else:
        body += f'恢复申购日{NEXT}恢复赎回日{NEXT}恢复定期定额投资日{NEXT}'
        if shares == EFUND:
            title = title.replace('嘉实黄金', '易方达黄金主题')
            body += (table(shares, split=True).removeprefix('暂停申购起始日' + DAY)
                     + '本公告中暂停及恢复申购和定期定额投资业务仅针对本基金A类人民币份额。A类美元份额、C类人民币份额、C类美元份额自2022年3月7日起暂停申购及定期定额投资业务。'
                     '本次暂停及恢复赎回业务针对本基金所有基金份额类别(A类人民币份额基金代码为161116,A类美元份额基金代码为007977,'
                     'C类人民币份额基金代码为007976,C类美元份额基金代码为007978)。')
        else:
            body += f'{NEXT}起(含{NEXT})恢复本基金的日常申购(含定期定额投资)、赎回业务。'
    events(read(title, body, shares), ['161116'] if shares == EFUND else shares, 'SUSPENDED', end='2026-01-07', ops=PD)
    pending(read(title, body + '本基金自2026年1月7日起恢复申购业务。', shares))
    pending(read(title, body + '本基金暂停申购业务。', shares))
    pending(read(title, body.replace(NEXT, DAY), shares))
    pending(read(title, body.replace(DAY, NEXT, 1), shares))


def test_htf_suspension_and_t_only():
    title = '关于汇添富黄金(LOF)暂停申购、定期定额投资业务的公告'
    def suspension(kind):
        return f'{kind}暂停申购、定期定额投资业务期间,其他业务仍照常办理。{kind}恢复申购、定期定额投资业务的具体时间将另行公告。'
    table_text = (f'暂停申购起始日{DAY}暂停定期定额投资起始日{DAY}下属基金份额的基金简称示例A示例C'
                  '下属基金份额的交易代码164701018543该基金份额是否暂停上述是是业务注:')
    body = table_text + suspension('A') + suspension('C')
    events(read(title, body, HTF), HTF, 'SUSPENDED', ops=PD)
    title = title.replace('暂停', 'T类份额暂停')
    body = (table_text.replace('示例C', '示例C示例T').replace('018543', '018543030566').replace('是是', '--是')
            + suspension('T') + 'C自2025年8月14日起(含2025年8月14日)暂停申购、定期定额投资业务,详见2025年8月14日的公告。')
    assert read(title, body, HTF)['reason'] == 'OUTSIDE_CNY_QUERY_SCOPE'
    pending(read(title, body.replace('--是', '是-是'), HTF))


def test_lion_limit_and_cancellation():
    term = '单日单个基金账户单笔或多笔申请的累计金额应等于或低于1万元'
    title = '诺安全球黄金证券投资基金限制大额申购(含定投)业务的公告'
    body = (f'暂停大额申购起始日{DAY}限制申购金额10,000.00注:上述所称申购含定投。决定自{DAY}起对本基金的大额申购(含定投)业务进行限制,'
            f'即{term},如单日单个基金账户单笔或多笔申请的累计金额高于1万元的,可拒绝。')
    events(read(title, body, LION), LION, 'LIMITED', '10000', ops=PD)
    pending(read(title, body.replace('10,000.00', '20,000.00'), LION))
    title = title.replace('限制', '恢复')
    body = (f'恢复大额申购起始日{DAY}注:上述所称申购含定投。决定自{DAY}起,取消诺安全球黄金证券投资基金(以下简称“本基金”)'
            f'{term}的限制,恢复办理正常申购(含定投)业务。')
    events(read(title, body, LION), LION, 'OPEN', ops=PD)
    pending(read(title, body.replace('1万元', '2万元'), LION))


def test_lion_reviewed_calendar():
    title = '诺安全球黄金证券投资基金2026年境外主要市场节假日暂停申购、赎回及定投业务安排的公告'
    body = ('基金主代码:320013。暂停本基金的日常申购、赎回和定投申购业务,并自下列节假日的下一开放日恢复本基金的日常申购、赎回和定投申购业务:日期节假日名称'
            '2026年1月19日2026年4月3日2026年5月14日2026年5月25日2026年7月3日2026年8月31日2026年9月7日'
            '2026年11月26日2026年12月24日2026年12月25日2026年12月28日2026年12月31日若境外变化另行公告。诺安基金管理有限公司2025年12月26日')
    def calendar(text):
        return read(title, text, LION, stamp=False, published='2025-12-26')
    assert calendar(body)['reason'] == 'FOREIGN_HOLIDAY_CALENDAR_ONLY'
    pending(calendar(body.replace('1月19日', '1月20日')))
    pending(calendar(body.replace('若境外', '申购限额10元。若境外')))


def test_archived_combined_cap_stays_pending_in_v62():
    from pam.market.fund_announcements import extract_pdf
    from tests.market.test_purchase_monitor_v7 import ARCHIVE, read_notice

    text = extract_pdf(ARCHIVE.read_bytes())
    pending(read_notice(text, parser_version=NOTICE_V6_2))
    pending(read_notice(text.replace('合并计算', '合计'), parser_version=NOTICE_V6_2))
    assert read_notice(text, parser_version=NOTICE_V8) == read_notice(text, parser_version=NOTICE_V7)
    assert read_notice(text, parser_version=NOTICE_V7)['reason'] == 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP'


@pytest.mark.parametrize(('code', 'old', 'clause'), [
    ('161907', '', ',取消对本基金单日单个基金账户单笔或多笔累计金额100万元以上的大额申购(含转换转入、定期定额投资)申请的限制。'),
    ('023321', '', '取消本基金的申购(含定投及转换转入)金额上限,恢复办理本基金的大额申购(含定投及转换转入)业务。'),
    ('024252', '', '恢复办理本基金A类、C类基金份额个人投资者的申购、转换转入和定期定额投资业务。'),
    ('022097', '暂停大额申购、转换转入和定期定额投资业务。', '恢复上述业务。'),
    ('012761', '限制接受本基金的大额申购(含转换转入、定期定额投资)申请。', '恢复接受本基金的正常申购(含转换转入、定期定额投资)业务。'),
    ('020466', '限制接受本基金的大额申购(含转换转入、定期定额投资)申请。', '恢复接受本基金的正常申购(含转换转入、定期定额投资)业务。'),
])
def test_parent_resumptions(code, old, clause):
    shares = {code: 'A', '123457': 'C'}
    title = '示例基金恢复' + FULL
    if code == '024252':
        title = '示例基金恢复办理个人投资者申购、转换转入和定期定额投资业务的公告'
    history = '自2026年1月2日起' + old if old else ''
    body = table(shares, '恢复') + f'2其他需要提示的事项{history}决定自{DAY}起{clause}'
    result = read(title, body, shares)
    events(result, shares, 'OPEN')
    assert {e['customer'] for e in result['events']} == {'PERSONAL' if code == '024252' else 'ALL'}
    pending(read(title, body + '恢复后仍有申购限额。', shares))
    pending(read(title, body.replace(DAY, NEXT, 1), shares))


@pytest.mark.parametrize('temporary', [True, False])
def test_great_wall_explicit_unit_and_expiry(temporary):
    shares = {'022097': 'A', '022098': 'C'}
    title = '长城示例基金暂停' + ('及恢复' if temporary else '') + FULL
    body = table(shares, cells=money(5000000, 2)) + '2其他需要提示的事项'
    body += '单日每个基金账户对本基金A类、C类单一基金份额的累计申购(含转换转入、定期定额投资)金额均不得超过500万元。'
    body += f'自{NEXT}起,本基金将恢复办理大额申购、转换转入和定期定额投资业务。' if temporary else '恢复时间将另行公告。'
    events(read(title, body, shares), shares, 'LIMITED', '5000000', end='2026-01-07' if temporary else None)
    pending(read(title, body.replace('单一', '全部'), shares))


def test_china_amc_wan_table():
    shares = {'021482': 'A', '021483': 'C'}
    title = '华夏中证红利基金限制申购、定期定额申购及转换转入业务的公告'
    body = (table(shares, '限制') + '该基金份额类别限制申购金额100100(单位:万元)2其他需要提示的事项'
            f'决定自{DAY}起对本基金的申购(含定期定额申购)及转换转入业务合并进行限制,即自该日起'
            '单个投资人单日累计申购(含定期定额申购)及转换转入申请本基金A类或C类基金份额的合计申请金额各类别均应不超过人民币100万元,如申请金额超过上述限制,有权拒绝。')
    events(read(title, body, shares), shares, 'LIMITED', '1000000')
    pending(read(title, body.replace('100100', '100200'), shares))
    pending(read(title, body.replace('各类别均', ''), shares))


@pytest.mark.parametrize('taikang', [True, False])
def test_identified_prior_restrictions(taikang):
    shares = {'021415' if taikang else '023182': 'A', '123457': 'C'}
    title = '示例基金恢复' + FULL
    body = table(shares, '恢复') + '2其他需要提示的事项自2026年1月2日起'
    if taikang:
        term = '申购(含转换转入及定投)本基金A类或C类基金份额总金额均应不高于10万元(本基金A类、C类基金份额申请金额分别计算)'
        body += (f'单日单个基金账户的累计{term}。自{DAY}起,取消单日单个基金账户累计{term}的限制,'
                 '恢复办理大额申购(含转换转入及定投)业务,大额申购(含转换转入及定投)金额不设上限。')
    else:
        body += (f'单日单个基金账户单笔或多笔累计申购、转换转入、定期定额投资金额应不超过50万元。自{DAY}起取消上述限制,'
                 '恢复办理本基金的正常大额申购、转换转入及定期定额投资业务。')
    events(read(title, body, shares), shares, 'LIMIT_REMOVED', '100000' if taikang else '500000', previous='2026-01-02')
    pending(read(title, body.replace('1月2日', '1月7日'), shares))


def test_efund_signature_and_weekend():
    shares = {'020602': 'A', '020603': 'C'}
    title = '易方达示例基金暂停机构客户大额申购及大额转换转入业务的公告'
    body = ('公告送出日期:2026年1月3日1.公告基本信息基金主代码020602基金管理人名称易方达基金管理有限公司'
            f'暂停大额申购起始日{DAY}注:决定自{DAY}起暂停本基金机构客户在全部销售机构的大额申购、大额转换转入业务。'
            '2其他需要提示的事项易方达基金管理有限公司2026年1月3日')
    def parse(text):
        return read(title, text, shares, stamp=False, published='2026-01-02')
    assert parse(body)['reason'] == 'OUTSIDE_PERSONAL_INVESTOR_SCOPE'
    for bad in (body.replace('3日', '4日'), body.replace('3日', '4日', 1), body.replace(DAY, NEXT)):
        pending(parse(bad))

