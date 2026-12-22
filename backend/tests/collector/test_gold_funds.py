"""Gold exact identity boundaries; fixtures are archived official responses."""
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parents[1] / 'fixtures' / 'gold'
DAY = date(2026, 11, 7)


@pytest.mark.parametrize(('parent', 'company'), [
    ('000307', '易方达基金管理有限公司'),
    ('160719', '嘉实基金管理有限公司'),
])
def test_gold_official_detail_reads_management_company_from_paired_row(parent, company):
    from pam.market.gold_store import profile_from_detail
    profile = profile_from_detail(parent, (FIXTURES / f'{parent}.html').read_bytes(), observed_on=DAY)
    assert profile['manager_name'] == company


def test_real_domestic_placeholder_columns_are_not_funds():
    from pam.market.gold_nav import exact_navs
    result = exact_navs('000216', (FIXTURES / '000216.html').read_bytes(), observed_on=DAY)
    assert set(result) == {'000216', '000217', '022653'}
    assert result['000216'].currency == 'CNY'


def test_real_jiashi_uses_base_route_and_never_invents_a():
    from pam.market.gold_nav import exact_navs, GoldEIDRequest, resolve_contract
    result = exact_navs('160719', (FIXTURES / '160719.html').read_bytes(), observed_on=DAY)
    assert set(result) == {'160719'}
    assert result['160719'].share_class == 'BASE'
    request = GoldEIDRequest('nav', '160719', date(2026, 11, 1), DAY)
    assert request.path.endswith('getPublicFundJZInfoMore.do')
    assert 'classification' not in request.query
    assert resolve_contract('160719').share_class == 'BASE'


def test_original_000307_contract_is_reused_and_only_42_codes_added():
    from pam.market.gold_catalog import catalog
    from pam.market.gold_nav import new_codes, resolve_contract
    from pam.market.funds import NAV_CONTRACTS
    assert resolve_contract('000307') is NAV_CONTRACTS['000307']
    assert len(catalog()['parents']) == 18
    assert len(catalog()['shares']) == 43
    assert len(new_codes()) == 42
    assert '000307' not in new_codes()


def test_changed_exact_code_or_usd_label_cannot_be_admitted():
    from pam.market.gold_nav import exact_navs
    body = (FIXTURES / '161116.html').read_bytes()
    assert set(exact_navs('161116', body, observed_on=DAY)) == {'161116', '007976'}
    for altered in (body.replace(b'(007976)', b'(007977)'),
                    body.replace('净值日报易方达黄金主题（QDII-LOF-FOF）C'.encode(),
                                 '净值日报易方达黄金主题（QDII-LOF-FOF）美元C'.encode())):
        with pytest.raises(ValueError):
            exact_navs('161116', altered, observed_on=DAY)


def test_requests_are_bounded_and_scope_rechecked_at_send(monkeypatch):
    from pam.market.gold_nav import GoldEIDRequest
    from pam.market.eid_transport import EIDHTTP
    for args in [('detail', '999999'), ('nav', '007977', DAY, DAY),
                 ('nav', '161116', date(2026, 1, 1), DAY), ('document', '161116', None, None, 0)]:
        with pytest.raises(ValueError):
            GoldEIDRequest(*args)
    request = GoldEIDRequest('detail', '161116')
    object.__setattr__(request, 'code', '999999')
    with pytest.raises(ValueError):
        EIDHTTP().get(request, guard=lambda: None)


def test_real_qdii_summary_is_exact_cny_and_preserves_fee_terms():
    from pam.market.gold_collectors import parse_fee
    text = (FIXTURES / '1554168.txt').read_text(encoding='utf-8')
    row = dict(fundCode='161116', uploadInfoId=1554168, reportSendDate='2026-08-21',
               reportName='易方达黄金主题产品资料概要', reportCode='FA010080', tableName='PDF')
    payload = parse_fee('161116', text, row=row, body_sha256='a' * 64)
    assert payload['comprehensive_rate'] is not None
    assert '申购' in payload['legal_fee_excerpt']
    with pytest.raises(ValueError):
        parse_fee('007976', text, row=row, body_sha256='a' * 64)
    usd = (FIXTURES / '1554154.txt').read_text(encoding='utf-8')
    with pytest.raises(ValueError):
        parse_fee('161116', usd, row=dict(row, uploadInfoId=1554154), body_sha256='b' * 64)


def report_text(period='2026Q3', benchmark='上海黄金交易所Au99.99现货实盘合约收盘价收益率×95%+活期存款税后利率×5%'):
    title = '2026年第三季度报告' if period == '2026Q3' else '2025年年度报告'
    stage = '过去三个月' if period == '2026Q3' else '过去一年'
    dates = '2026年7月1日起至9月30日止' if period == '2026Q3' else '2025年1月1日起至12月31日止'
    return (f'易方达黄金主题 {title} 161116 007976 本报告期自{dates} '
            f'A类人民币份额(份额代码:161116) C类人民币份额(份额代码:007976) 业绩比较基准：{benchmark}\n'
            f'3.2.1基金份额净值增长率 A类人民币 阶段 {stage} 12.345% 1.2% 11.111% 1.1% 1.234% 0.1% '
            f'C类人民币 阶段 {stage} 12.100% 1.2% 11.111% 1.1% 0.989% 0.1% 3.2.2其他')


def test_report_decimal_column_three_and_historical_benchmark_version():
    from pam.market.gold_returns import parse_report
    result = parse_report('161116', '2026Q3', report_text(), publication_date='2026-10-25')
    a = next(r for r in result if r['share_code'] == '161116')
    assert a['deviation_pp'] == '1.234'
    assert '95%' in a['benchmark_name']
    changed = parse_report('161116', '2026Q3', report_text(benchmark='变更后基准；本期发生基准变更'), publication_date='2026-10-25')
    assert changed[0]['benchmark_version'] != result[0]['benchmark_version']
    assert changed[0]['benchmark_changed'] is True
    with pytest.raises(ValueError):
        parse_report('161116', '2026Q3', report_text().replace('1.234%', '2.234%'), publication_date='2026-10-25')


def test_common_benchmark_is_independent_decimal_endpoint_calculation():
    from pam.market.gold_returns import benchmark_payload
    payload = benchmark_payload('2026Q3', base_date='2026-06-30', base_value='750',
                                end_date='2026-09-30', end_value='825')
    assert Decimal(payload['return_pct']) == Decimal('10')
    assert payload['currency'] == 'CNY' and payload['unit'] == 'CNY/gram'
    with pytest.raises(ValueError):
        benchmark_payload('2026Q3', base_date='2026-07-01', base_value='750',
                          end_date='2026-09-30', end_value='825')


def test_scope_is_optional_sealed_and_has_no_implicit_activation(monkeypatch):
    from pam.market import gold_scope
    monkeypatch.setattr(gold_scope, '_value', None)
    assert gold_scope.enabled() is False
    manifest = gold_scope.expected_manifest()
    gold_scope.install_scope(manifest)
    assert gold_scope.enabled() is True
    manifest['share_codes'].append('999999')
    with pytest.raises(ValueError):
        gold_scope.install_scope(manifest)


@pytest.mark.parametrize('parent,period,filename,published,expected', [
    ('000307', '2026Q3', '1609005.txt', '2026-10-27', {'000307': '-0.01', '002963': '-0.1'}),
    ('161116', '2026Q3', '1609164.txt', '2026-10-27', {'161116': '-0.43', '007976': '-0.46'}),
    ('161116', '2025Y', '1457728.txt', '2026-03-31', {'161116': '-39.41', '007976': '-39.08'}),
])
def test_actual_full_reports_keep_exact_cny_period_columns(parent, period, filename, published, expected):
    from pam.market.gold_returns import parse_report
    text = (FIXTURES / filename).read_text(encoding='utf-8')
    rows = parse_report(parent, period, text, publication_date=published)
    assert {r['share_code'] for r in rows} == set(expected)
    assert all(r['status'] == 'AVAILABLE' for r in rows)
    for row in rows:
        if expected[row['share_code']] is not None:
            assert row['deviation_pp'] == expected[row['share_code']]
    assert all(r['benchmark_name'] != '报告所列基准，名称待核验' for r in rows)
    if filename == '1609164.txt':
        assert '95%' in rows[0]['benchmark_name'] and rows[0]['benchmark_changed'] is True
        assert '2026年7月27日' in rows[0]['benchmark_change_note']
    if filename == '1609005.txt':
        assert rows[0]['benchmark_name'].startswith('按上海黄金交易所Au99.99')
        assert '投资策略' not in rows[0]['benchmark_name']


def test_real_qdii_pdf_worker_matches_archived_text_fee():
    from pam.market.gold_collectors import parse_fee
    from pam.market.fund_announcements import extract_pdf
    from hashlib import sha256
    body = (FIXTURES / '1554168.pdf').read_bytes()
    text = extract_pdf(body)
    row = dict(fundCode='161116', uploadInfoId=1554168, reportSendDate='2026-08-21', reportName='黄金主题产品资料概要')
    result = parse_fee('161116', text, row=row, body_sha256=sha256(body).hexdigest())
    assert result['management_fee'] == '1'
    assert result['custody_fee'] == '0.2'
    assert result['comprehensive_rate'] == '1.24'


def test_report_wrong_full_period_dates_cannot_be_accepted():
    from pam.market.gold_returns import parse_report
    text = (FIXTURES / '1609164.txt').read_text(encoding='utf-8')
    with pytest.raises(ValueError):
        parse_report('161116', '2026Q3', text.replace('本报告期自 2026 年 7 月 1 日起至 9 月 30 日止',
                                                    '本报告期自 2026 年 8 月 1 日起至 9 月 30 日止'), publication_date='2026-10-27')


@pytest.mark.parametrize(('parent', 'codes', 'a_name', 'c_name', 'title', 'before_section', 'suffix'), [
    ('009198', ('009198', '021740'), '前海开源黄金ETF联接A', '前海开源黄金ETF联接C',
     '2026年第3季度报告', '\f\n前海开源黄金ETF联接基金2026年第3季度报告\n5\n', ''),
    ('009504', ('009504', '009505'), '富国上海金ETF联接A', '富国上海金ETF联接C',
     '二 0 二六年第 3 季度报告', '\n', ''),
    ('014661', ('014661', '014662'), '天弘上海金ETF发起联接A', '天弘上海金ETF发起联接C',
     '2026年第3季度报告', '\n', '净值表现'),
], ids=['section-after-page-number', 'chinese-year', 'domestic-share-heading'])
def test_gold_replays_verified_domestic_report_layouts(parent, codes, a_name, c_name, title, before_section, suffix):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report
    text = (f'{a_name} {title} 基金主代码 {parent} 下属分级基金的交易代码 {codes[0]} {codes[1]} '
        f'本报告期自2026年7月1日起至9月30日止 单位：人民币元 {before_section}'
        f'3.2.1基金份额净值增长率 {a_name}{suffix}\n阶段 过去三个月 3.16% 1.27% 3.26% 1.27% -0.10% 0.00% '
        f'{c_name}{suffix}\n阶段 过去三个月 3.08% 1.27% 3.26% 1.27% -0.18% 0.00% 3.2.2其他')
    rows = parse_report(parent, '2026Q3', text, publication_date='2026-10-27')
    assert {r['share_code']: r['deviation_pp'] for r in rows} == {codes[0]: '-0.1', codes[1]: '-0.18'}
    assert all(identity_from_report(r, text) is not None for r in rows)
    assert all(identity_from_report(r, text.replace('人民币元', '美元')) is None for r in rows)


def test_history_endpoint_requires_whole_range_and_latest_valid_close():
    from pam.market.gold_returns import parse_history_endpoint
    body = ('<table><tr><th>日期</th><th>合约</th><th>开盘价</th><th>最高价</th><th>最低价</th><th>收盘价</th></tr>'
            '<tr><td>2026-06-29</td><td>Au99.99</td><td>1</td><td>1</td><td>1</td><td>748</td></tr>'
            '<tr><td>2026-06-30</td><td>Au99.99</td><td>1</td><td>1</td><td>1</td><td>750</td></tr></table>').encode()
    endpoint = parse_history_endpoint(body, target=date(2026, 7, 1), before=True,
                                      captured_at=datetime(2026, 11, 7, tzinfo=timezone.utc))
    assert endpoint == {'date': '2026-06-30', 'value': '750'}


def test_gold_parser_rejects_forged_contract_and_same_date_conflicts():
    from dataclasses import replace
    from pam.market.gold_nav import resolve_contract
    from pam.market.adapters.fund_nav import parse_nav
    contract = resolve_contract('160719')
    body = (FIXTURES / '160719.html').read_bytes()
    assert parse_nav(contract, body, observed_on=DAY).nav.unit_nav == Decimal('1.805')
    with pytest.raises(ValueError):
        parse_nav(replace(contract, currency='USD'), body, observed_on=DAY)
    with pytest.raises(ValueError):
        parse_nav(contract, body.replace(b'2026-11-04', b'2026-11-05'), observed_on=DAY)


@pytest.mark.parametrize('filename,expected', [('1503235.txt', {'160719'}), ('1498190.txt', {'320013', '027784'})])
def test_real_base_and_combined_summaries_establish_explicit_currency(filename, expected):
    from pam.market.gold_collectors import summary_identities
    identities = summary_identities((FIXTURES / filename).read_text(encoding='utf-8'))
    assert set(identities) == {(code, 'CNY') for code in expected}


def qianhai_combined_summary():
    return ('前海开源黄金ETF联接基金产品资料概要更新\n送出日期：2025年12月10日\n'
            '一、产品概况 基金代码009198 基金代码A009198 基金代码C021740 交易币种人民币\n'
            '二、基金投资与净值表现\n（三）基金运作综合费用测算\n'
            '前海开源黄金ETF联接A：基金运作综合费率（年化）0.71%\n'
            '前海开源黄金ETF联接C：基金运作综合费率（年化）1.06%\n4\f'
            '前海开源黄金交易型开放式证券投资基金联接基金基金产品资料概要更新\n'
            '注：其他运作费用以最近一次基金年报披露的相关数据为基准测算。\n四、风险揭示')


@pytest.mark.parametrize('code,parent,instance,day,rate', [
    ('320013', '320013', 1498190, '2026-05-29', '1.3'),
    ('027784', '320013', 1498190, '2026-05-29', '1.5'),
    ('009198', '009198', 1401050, '2025-12-10', '0.71'),
    ('021740', '009198', 1401050, '2025-12-10', '1.06'),
])
def test_gold_combined_summary_selects_explicit_share_rate(code, parent, instance, day, rate):
    from pam.market.gold_collectors import parse_fee
    text = ((FIXTURES / '1498190.txt').read_text(encoding='utf-8') if parent == '320013'
            else qianhai_combined_summary())
    row = dict(fundCode=parent, uploadInfoId=instance, reportSendDate=day, reportName='基金产品资料概要更新')
    payload = parse_fee(code, text, row=row, body_sha256='a' * 64)
    assert payload['comprehensive_rate'] == rate
    assert payload['reason'] is None


def test_gold_combined_advisory_table_is_exact_and_unique():
    from pam.market.gold_catalog import catalog, COMBINED_FEE_SHARES, COMBINED_FEE_V2
    from pam.market.gold_collectors import _combined_fee

    name = '诺安全球黄金（QDII-FOF）'
    table = name + '{}：基金运作综合费率（年化）{}%'
    pair = COMBINED_FEE_SHARES['320013']
    kwargs = dict(shares=catalog()['shares'], pair=pair, parser_version=COMBINED_FEE_V2)
    base = '基金运作综合费用测算' + table.format('A', '1.30') + table.format('C', '1.50')
    advisory = table.format('T', '1.10')
    for code, expected in zip(pair, ('1.30', '1.50'), strict=True):
        assert _combined_fee(code, base + advisory, **kwargs)['comprehensive_rate'] == expected
        for extra in (advisory * 2, table.format('D', '1.10'), advisory + '1.11%'):
            assert _combined_fee(code, base + extra, **kwargs)['comprehensive_rate'] is None


def test_gold_combined_summary_rejects_duplicate_class_heading():
    from pam.market.gold_collectors import parse_fee
    text = qianhai_combined_summary().replace('联接C：', '联接A：')
    row = dict(fundCode='009198', uploadInfoId=1401050, reportSendDate='2025-12-10',
               reportName='基金产品资料概要更新')
    payload = parse_fee('009198', text, row=row, body_sha256='a' * 64)
    assert payload['comprehensive_rate'] is None
    assert payload['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'


def test_summary_exact_code_with_wrong_named_class_cannot_admit_currency():
    from pam.market.gold_store import identity_from_summary
    text = (FIXTURES / '1554168.txt').read_text(encoding='utf-8')
    wrong = text.replace('）A（', '）C（')
    row = dict(fundCode='161116', uploadInfoId=1554168, reportSendDate='2026-08-21')
    with pytest.raises(ValueError):
        identity_from_summary('161116', wrong, row=row)


def test_gold_fee_parser_accepts_class_at_end_of_title_independently(monkeypatch):
    from pam.market import dividend_fee_parser, gold_collectors

    def unavailable(*args, **kwargs):
        raise AssertionError('Gold must not depend on the dividend fee parser')

    monkeypatch.setattr(dividend_fee_parser, 'parse_fee', unavailable)
    text = ('黄金基金（黄金ETF联接A）基金产品资料概要更新\n'
            '黄金基金（黄金ETF联接A）基金产品资料概要更新\n'
            '送出日期：2026年8月21日\n本概要提供本基金的重要信息。\n'
            '一、产品概况 下属基金代码 000216 交易币种 人民币\n'
            '二、投资信息\n三、基金运作综合费用测算 基金运作综合费率（年化）0.65%\n'
            '四、风险揭示')
    row = dict(fundCode='000216', uploadInfoId=1554168, reportSendDate='2026-08-21',
               reportName='黄金基金产品资料概要更新')
    assert gold_collectors.parse_fee('000216', text, row=row, body_sha256='a' * 64)['comprehensive_rate'] == '0.65'
    with pytest.raises(ValueError, match='GOLD_SUMMARY_EXACT_CLASS'):
        gold_collectors.summary_identities(text.replace('联接A）', '联接C）', 1))
    with pytest.raises(ValueError, match='GOLD_SUMMARY_EXACT_CLASS'):
        gold_collectors.summary_identities(text.replace('联接A）', '（QDII）'))


def test_full_report_parser_rejects_summary_even_with_performance_table():
    from pam.market.gold_returns import parse_report
    text = report_text().replace('2026年第三季度报告', '2026年第三季度报告摘要')
    with pytest.raises(ValueError):
        parse_report('161116', '2026Q3', text, publication_date='2026-10-25')


@pytest.mark.parametrize('replacement', ['A类港币', 'A类英镑'])
def test_explicit_cny_code_note_does_not_override_non_cny_performance_heading(replacement):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report
    text = report_text().replace('A类人民币 阶段', replacement + ' 阶段')
    row = next(r for r in parse_report('161116', '2026Q3', text, publication_date='2026-10-25') if r['share_code'] == '161116')
    assert identity_from_report(row, text) is None


@pytest.mark.parametrize('base,end', [('2026-06-25', '2026-09-30'), ('2026-06-30', '2026-09-21')])
def test_gold_rejects_early_trading_endpoints(base, end):
    from pam.market.gold_returns import benchmark_payload
    with pytest.raises(ValueError):
        benchmark_payload('2026Q3', base_date=base, base_value='750', end_date=end, end_value='825')


def test_mid_autumn_closure_before_2023_national_day():
    from pam.market.gold_returns import benchmark_payload
    result = benchmark_payload('2023Q3', base_date='2023-06-30', base_value='750',
                               end_date='2023-09-28', end_value='825')
    assert result['end_date'] == '2023-09-28'
