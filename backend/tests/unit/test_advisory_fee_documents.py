import pytest

from pam.market.dividend_live_nav import catalog as dividend_catalog
from pam.market.gold_catalog import catalog as gold_catalog


DIVIDEND = [
    ('025457', '基金简称 T 申万菱信中证 A500 红利低波动指数 T 基金代码 T 031629', []),
    ('025388', '下属基金简称 万家红利低波动ETF联接A 下属基金代码 025388\n'
               '下属基金简称 万家红利低波动ETF联接C 下属基金代码 025389\n'
               '下属基金简称 万家红利低波动ETF联接T 下属基金代码 031383', ['025388', '025389']),
    ('024564', '下属基金简称 易 方 达 红 利 价 值ETF 联接 T 下属基金代码 030426', []),
    ('024252', '基金简称 T 申万菱信中证红利指数T 基金代码 T 030169', []),
    ('023613', '下属基金简称 中欧中证红利低波动指数 A 下属基金交易代码 023613\n'
               '下属基金简称 中欧中证红利低波动指数 C 下属基金交易代码 023614\n'
               '下属基金简称 中欧中证红利低波动指数 T 下属基金交易代码 030819', ['023613', '023614']),
]
GOLD = [
    ('008142', '下属基金简称 工银黄金 ETF 联接 T 下属基金交易代码 031266'),
    ('164701', '下属基金简称 汇添富黄金及贵金属（QDII-LOF-FOF）T 下属基金代码 030566'),
    ('014661', '基金简称T 天 弘 上 海 金ETF 发起联接T 基金代码T 031199'),
    ('009504', '份额简称 富国上海金 ETF 联接 T 份额代码 030324'),
    ('009033', '下属基金简称 建信上海金 ETF 联接 T 下属基金交易代码 031392'),
    ('000218', '下属基金简称 国泰黄金 ETF 联接 T 下属基金代码 030387'),
]


def document(parent, rows, *, date_line='送出日期：2026年12月3日', currency='人民币'):
    return (f'示例基金基金产品资料概要更新\n{date_line}\n本概要提供本基金的重要信息。\n'
            f'一、产品概况\n基金简称 示例基金 基金代码 {parent}\n{rows}\n'
            f'运作方式 普通开放式 交易币种 {currency}\n二、基金投资与净值表现')


@pytest.mark.parametrize(('parent', 'rows', 'expected'), DIVIDEND)
def test_dividend_advisory_share_documents_preserve_only_admitted_siblings(parent, rows, expected):
    from pam.market.eid_fee_document import advisory_fee_scope

    row = dict(fundCode=parent, reportSendDate='2026-12-03')
    admitted, advisory = advisory_fee_scope(document(parent, rows), row=row, shares=dividend_catalog()['shares'])
    assert admitted == [(code, 'CNY') for code in expected]
    assert set(advisory) == {rows.split()[-1]}


@pytest.mark.parametrize(('parent', 'rows'), GOLD)
def test_gold_advisory_share_documents_never_supply_the_parent_share(parent, rows):
    from pam.market.eid_fee_document import advisory_fee_scope

    date_line = '2026 年 12 月 03 日（信息截至：2026 年 12 月 02 日）' if parent == '009504' else '送出日期：2026年12月3日'
    row = dict(fundCode=parent, reportSendDate='2026-12-03')
    admitted, advisory = advisory_fee_scope(
        document(parent, rows, date_line=date_line), row=row, shares=gold_catalog()['shares'])
    assert admitted == []
    assert set(advisory) == {rows.split()[-1]}


def test_advisory_share_name_can_end_in_t_followed_by_cny():
    from pam.market.eid_fee_document import advisory_fee_scope

    row = dict(fundCode='539001', reportSendDate='2026-12-03')
    text = document('539001', '下属基金简称 建 信 纳 斯 达 克100指数（QDII）T 人民币 '
                               '下属基金交易代码 031065')
    assert advisory_fee_scope(text, row=row, shares={}) == ([], {'031065': '建信纳斯达克100指数(QDII)T人民币'})


@pytest.mark.parametrize(('parent', 'rows', 'expected'), [DIVIDEND[1], DIVIDEND[4]])
def test_dividend_combined_tables_keep_the_a_and_c_rates(parent, rows, expected):
    from pam.market.dividend_fee_parser import parse_fee
    from pam.market.eid_fee_document import advisory_fee_scope

    shares = dividend_catalog()['shares']
    text = document(parent, rows)
    row = dict(fundCode=parent, reportSendDate='2026-12-03', reportName='基金产品资料概要更新', uploadInfoId=1)
    _, advisory = advisory_fee_scope(text, row=row, shares=shares)
    share_names = [shares[code]['share_name'] for code in expected] + list(advisory.values())
    text += '\n（三）基金运作综合费用测算\n' + '\n'.join(
        f'{name}：基金运作综合费率（年化）\n{rate}%' for name, rate in zip(share_names, ('0.26', '0.46', '0.38'), strict=True))
    text += '\n四、风险揭示与重要提示'

    for code, rate in zip(expected, ('0.26', '0.46'), strict=True):
        payload = parse_fee(code, text, row=row, body_sha256='a' * 64)
        assert payload['comprehensive_rate'] == rate and payload['reason'] is None
    with pytest.raises(ValueError, match='DIVIDEND_FEE_SOURCE_IDENTITY'):
        parse_fee(next(iter(advisory)), text, row=row, body_sha256='a' * 64)


@pytest.mark.parametrize('issue', ['parent', 'date', 'currency', 'unidentified_code'])
def test_advisory_marker_does_not_hide_identity_failures(issue):
    from pam.market.eid_fee_document import advisory_fee_scope

    rows = DIVIDEND[2][1]
    if issue == 'unidentified_code':
        rows += '\n下属基金简称 另一份额 D 下属基金代码 039999'
    row = dict(fundCode='025457' if issue == 'parent' else '024564',
               reportSendDate='2026-12-02' if issue == 'date' else '2026-12-03')
    text = document('024564', rows, currency='美元' if issue == 'currency' else '人民币')
    with pytest.raises(ValueError, match='EID_FEE_ADVISORY_IDENTITY'):
        advisory_fee_scope(text, row=row, shares=dividend_catalog()['shares'])
