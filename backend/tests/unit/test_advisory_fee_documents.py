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


@pytest.mark.parametrize(('parent', 'fields', 'code', 'name'), [
    ('007721', '基金简称T天弘标普500发起基金代码T031530(QDII-FOF)T', '031530', '天弘标普500发起(QDII-FOF)T'),
    ('018043', '基金简称T天弘纳斯达克100指数发起基金代码T030178(QDII)T', '030178', '天弘纳斯达克100指数发起(QDII)T'),
    ('014661', '基金简称T天弘上海金ETF发起基金代码T031199联接T', '031199', '天弘上海金ETF发起联接T'),
    ('008114', '基金简称T天弘中证红利低波动基金代码T031343100ETF联接T', '031343', '天弘中证红利低波动100ETF联接T'),
    ('009477', '下属基金简称中银上海金ETF联接下属基金代码031967基金T', '031967', '中银上海金ETF联接基金T'),
    ('164701', '下属基金简称汇添富黄金及贵金属下属基金代码030566(QDII-LOF-FOF)T', '030566', '汇添富黄金及贵金属(QDII-LOF-FOF)T'),
    ('009051', '下属基金简称易方达中证红利ETF联下属基金代码030571接T', '030571', '易方达中证红利ETF联接T'),
    ('012643', '下属基金简称招商中证红利ETF下属基金代码032005联接T', '032005', '招商中证红利ETF联接T'),
    ('012712', '下属基金简称建信沪深300红利ETF发起下属基金交易代码031453式联接T', '031453', '建信沪深300红利ETF发起式联接T'),
    ('020120', '下属基金简称宝盈华证龙头红利50指数下属基金交易代码031706发起式T', '031706', '宝盈华证龙头红利50指数发起式T'),
])
def test_wrapped_t_share(parent, fields, code, name):
    from pam.market.confirmed_funds import catalog
    from pam.market.eid_fee_document import advisory_fee_scope
    from pam.market.eid_product_summaries import catalog_summary_identities

    shares = catalog()['shares'] | dividend_catalog()['shares'] | gold_catalog()['shares']
    row = dict(fundCode=parent, reportSendDate='2026-12-03')
    text = document(parent, fields + '基金管理人示例')
    assert advisory_fee_scope(text, row=row, shares=shares) == ([], {code: name})
    assert catalog_summary_identities(text, row=row, shares=shares) == []
    assert advisory_fee_scope(text.replace('T基金管理人', 'A基金管理人'), row=row, shares=shares) is None
    with pytest.raises(ValueError):
        advisory_fee_scope(text, row=row | dict(reportName='示例基金(A类份额)基金产品资料概要'), shares=shares)
    with pytest.raises(ValueError):
        advisory_fee_scope(text.replace(code, parent), row=row, shares=shares)


@pytest.mark.parametrize(('parent', 'targets', 'fields'), [
    ('007721', ('007721', '007722', '022523'), '基金简称T天弘标普500发起基金代码T031530(QDII-FOF)T'),
    ('018043', ('018043', '018044', '022525'), '基金简称T天弘纳斯达克100指数发起基金代码T030178(QDII)T'),
])
def test_newer_advisory_does_not_block_june_summaries(parent, targets, fields, monkeypatch):
    from datetime import date, datetime, timezone
    import json
    from types import SimpleNamespace
    from pam.market.eid_product_collection import collect_product_summary

    rows = [dict(fundCode=parent, reportCode='FA010080', reportName='基金产品资料概要更新',
                 reportSendDate=day, uploadInfoId=identity, tableName='PDF')
            for identity, day in ((2, '2026-12-01'), (1, '2026-06-01'))]
    raw = json.dumps(dict(iTotalRecords=2, aaData=rows)).encode()
    newer = document(parent, fields, date_line='送出日期2026年12月1日')
    monkeypatch.setattr('pam.market.fund_fee_supplement.supplement', lambda payload, **kwargs: payload)

    class Client:
        def get(self, request, *, guard):
            body = raw if request.kind == 'summary' else str(request.offset).encode()
            return SimpleNamespace(body=body, url=request.url, fetched_at=datetime(2026, 12, 13, tzinfo=timezone.utc))

    for code in targets:
        older = document(parent, '下属基金交易代码' + code, date_line='送出日期2026年6月1日')
        parsed, evidence = collect_product_summary(
            code, client=Client(), guard=lambda: None, observed_on=date(2026, 12, 13),
            extract={b'2': newer, b'1': older}.__getitem__)
        assert [item['body'] for item in evidence] == [raw, b'2', b'1']
        assert parsed['code'] == code and parsed['publication_date'] == '2026-06-01'


@pytest.mark.parametrize(('parent', 'prefix', 'tail', 'code'), [
    ('018043', '天弘纳斯达克100指', '数发起(QDII)', '030178'),
    ('008114', '天弘中证红利低波动', '100ETF联接', '031343'),
])
def test_both_rows_wrap_after_code(parent, prefix, tail, code):
    from pam.market.confirmed_funds import catalog
    from pam.market.eid_fee_document import advisory_fee_scope

    shares = catalog()['shares'] | dividend_catalog()['shares']
    row = dict(fundCode=parent, reportSendDate='2026-12-03')
    fields = (f'基金简称{prefix}基金代码{parent}{tail}'
              f'基金简称T{prefix}基金代码T{code}{tail}T基金管理人示例')
    text = document(parent, fields).replace(f'基金简称 示例基金 基金代码 {parent}', '')
    assert advisory_fee_scope(text, row=row, shares=shares) == ([], {code: prefix + tail + 'T'})
    for bad in (parent + '9', '999999', parent + '100'):
        with pytest.raises(ValueError, match='EID_FEE_ADVISORY_IDENTITY'):
            advisory_fee_scope(text.replace(parent, bad), row=row, shares=shares)
    assert advisory_fee_scope(text.replace(code, code + '9'), row=row, shares=shares) is None


def test_standalone_t_requires_catalog_and_pdf_family_code_and_date():
    from pam.market.eid_fee_document import advisory_fee_scope

    title = '交银施罗德中证红利低波动100指数型证券投资基金(T类份额)基金产品资料概要更新'
    row = dict(fundCode='020156', reportName=title, reportSendDate='2026-11-30')
    text = (title + '编制日期:2026-11-27送出日期:2026-11-30本概要一、产品概况'
            '交银中证红利基金简称低波动100指基金代码031725数T交银施罗德基金交易币种人民币二、投资')
    shares = dividend_catalog()['shares']
    assert advisory_fee_scope(text, row=row, shares=shares) == ([], {'031725': '交银中证红利低波动100指数T'})
    for marker in ('T份额', '(T)'):
        assert advisory_fee_scope(text.replace('(T类份额)', marker), row=row, shares=shares)[0] == []
    for changes in (dict(fundCode='020157'), dict(reportName=title.replace('T', 'A')),
                    dict(reportName=title.replace('交银', '其他')), dict(reportSendDate='2026-11-29')):
        with pytest.raises(ValueError):
            advisory_fee_scope(text, row=row | changes, shares=shares)
    for replacement in ('020156', '020157', '031725031726', '031725基金代码031726'):
        with pytest.raises(ValueError):
            advisory_fee_scope(text.replace('031725', replacement), row=row, shares=shares)


@pytest.mark.parametrize('parent,code,tail,sibling', [
    ('021375', '030499', '数发起', '021376'),
    ('020672', '029944', '动100指数发起式', None),
    ('020602', '030336', 'ETF联接发起式', None),
    ('020195', '030116', '发起式联接', None),
    ('025682', '030839', '略ETF发起式联接', None),
    ('025388', '031383', '低波动ETF联接', '025389'),
    ('024564', '030426', 'ETF联接', None),
    ('025457', '031629', '利低波动指数', None),
    ('024252', '030169', '', None),
])
def test_november_dividend_wrapped_headers(parent, code, tail, sibling):
    from pam.market.eid_fee_document import advisory_fee_scope

    shares = dividend_catalog()['shares']
    stem = shares[parent]['share_name'][:-1]
    prefix = stem.removesuffix(tail)
    assert prefix + tail == stem
    members = [(parent, 'A'), (sibling, 'C')] if sibling else []
    if sibling or parent == '024564':
        fields = ''.join(f'下属基金简称{prefix}下属基金代码{member}{tail}{kind}'
                         for member, kind in members + [(code, 'T')])
    else:
        fields = f'基金简称T{prefix}基金代码T{code}{tail}T'
    text = document(parent, fields, date_line='送出日期2026年11月30日').replace(
        f'基金简称 示例基金 基金代码 {parent}', f'基金简称{prefix}基金代码{parent}{tail}')
    row = dict(fundCode=parent, reportSendDate='2026-11-30')
    assert advisory_fee_scope(text, row=row, shares=shares) == (
        [(c, 'CNY') for c, _ in members], {code: stem + 'T'})
    for change in (dict(reportSendDate='2026-11-29'), dict(fundCode='999999'),
                   dict(reportName='示例基金(C类份额)基金产品资料概要')):
        with pytest.raises(ValueError):
            advisory_fee_scope(text, row=row | change, shares=shares)
    assert advisory_fee_scope(text.replace('运作方式', '未知字段运作方式'), row=row, shares=shares) is None
    if sibling:
        with pytest.raises(ValueError):
            advisory_fee_scope(text.replace(sibling + tail + 'C', sibling + tail + 'A'), row=row, shares=shares)


@pytest.mark.parametrize('kind', list('ACDEFIY'))
def test_wrapped_sibling_code_and_printed_class_must_agree(kind):
    from pam.market.eid_fee_document import advisory_fee_scope

    row = dict(fundCode='021375', reportSendDate='2026-11-30')
    shares = {'021376': dict(parent_code='021375', share_class=kind)}
    fields = (f'下属基金简称示例指下属基金交易代码021376数发起{kind}'
              '下属基金简称示例指下属基金交易代码030499数发起T')
    text = document('021375', fields, date_line='送出日期2026年11月30日')
    assert advisory_fee_scope(text, row=row, shares=shares) == ([('021376', 'CNY')], {'030499': '示例指数发起T'})
    with pytest.raises(ValueError):
        advisory_fee_scope(text, row=row, shares={'021376': dict(parent_code='021375', share_class='T')})


def test_wrapped_advisory_ignores_adjacent_iso_dates_but_rejects_extra_codes():
    from pam.market.eid_fee_document import advisory_fee_scope

    shares = dividend_catalog()['shares']
    stem = shares['022144']['share_name'][:-1]
    prefix = stem.removesuffix('起式联接')
    fields = ''.join(f'下属基金简称{prefix}下属基金代码{member}起式联接{kind}'
                     for member, kind in (('022144', 'A'), ('022145', 'C'), ('032056', 'T')))
    text = (f'示例基金产品资料概要更新编制日期:2026-11-30送出日期:2026-12-02本概要'
            f'一、产品概况基金简称{prefix}基金代码022144起式联接{fields}'
            f'基金管理人测试交易币种人民币张亦驰2024-12-032012-08-01谭普景2025-12-052013-07-24二、投资')
    row = dict(fundCode='022144', reportSendDate='2026-12-02', reportName='示例基金产品资料概要更新')
    assert advisory_fee_scope(text, row=row, shares=shares) == (
        [('022144', 'CNY'), ('022145', 'CNY')], {'032056': stem + 'T'})
    with pytest.raises(ValueError):
        advisory_fee_scope(text.replace('二、', '附注032099二、'), row=row, shares=shares)
