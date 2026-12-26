"""Official extracted summaries bind rates to exact CNY shares and sources."""
from hashlib import sha256
import json
from pathlib import Path

import pytest


FIXTURES = Path(__file__).parents[1] / 'fixtures/dividend_fees'


def original(code):
    source = next(row for row in json.loads((FIXTURES / 'provenance.json').read_text(
        encoding='utf-8'))['records'] if row['code'] == code)
    text = (FIXTURES / (code + '.txt')).read_text(encoding='utf-8')
    assert sha256(text.encode()).hexdigest() == source['text_sha256']
    return text, source


@pytest.mark.parametrize(('code', 'expected'), [('009051', '0.2'), ('009052', '0.3')])
def test_official_summary_has_exact_share_fee_and_operating_components(code, expected):
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original(code)
    fee = parse_fee(code, text, row=source['row'], body_sha256=source['document_sha256'])
    assert fee['comprehensive_rate'] == expected
    assert fee['reason'] is None
    assert fee['publication_date'] == '2026-08-11'
    assert fee['document_url'] == source['document_url']
    assert fee['document_sha256'] == source['document_sha256']
    assert fee['management_fee'] == '0.15'
    assert fee['custody_fee'] == '0.05'
    assert '基金销售相关费用' in fee['legal_fee_excerpt']
    assert '申购费' in fee['legal_fee_excerpt']
    assert 'subscription_status' not in fee
    # A-class has no printed sales-service row. Its absence cannot imply zero.
    if code == '009051':
        assert 'sales_service_fee' not in fee
    else:
        assert fee['sales_service_fee'] == '0.1'


def test_official_provisional_comprehensive_rate_stays_unknown():
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('021707')
    fee = parse_fee('021707', text, row=source['row'], body_sha256=source['document_sha256'])
    assert fee['comprehensive_rate'] is None
    assert fee['reason'] == 'EID_COMPREHENSIVE_NOT_MEASURED'


@pytest.mark.parametrize(('code', 'rate'), [('020456', '0.67'), ('020457', '1.07'), ('024611', '0.77')])
def test_combined_disclosure_binds_each_rate_to_its_printed_share_class(code, rate):
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('020456')
    fee = parse_fee(code, text, row=source['row'], body_sha256=source['document_sha256'])
    assert fee['comprehensive_rate'] == rate
    assert fee['reason'] is None
    assert 'sales_service_fee' not in fee


@pytest.mark.parametrize(('code', 'rate'), [('020456', None), ('020457', '1.07'), ('024611', '0.77')])
def test_combined_disclosure_isolates_a_missing_fee_table_class(code, rate):
    import re
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('020456')
    text = re.sub(r'平安上证红利低波动指数\s+A(?=\s+基金运作综合费率)', '未标注份额', text)
    fee = parse_fee(code, text, row=source['row'], body_sha256=source['document_sha256'])
    assert fee['comprehensive_rate'] == rate
    assert fee['reason'] == (None if rate is not None else 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS')


@pytest.mark.parametrize('c_value', ['', '1.07%–1.20%', '1.07% 1.20%', '-1.07%'])
def test_partial_combined_disclosure_requires_the_exact_single_rate_cell(c_value):
    import re
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('020456')
    text = re.sub(r'平安上证红利低波动指数\s+A(?=\s+基金运作综合费率)', '未标注份额', text)
    text, matches = re.subn(r'(持有期\s*间\s+)1\.07%', lambda match: match[1] + c_value, text)
    assert matches == 1
    fee = parse_fee('020457', text, row=source['row'], body_sha256=source['document_sha256'])
    assert fee['comprehensive_rate'] is None
    assert fee['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'


def test_duplicate_exact_fee_heading_is_ambiguous_only_for_that_share():
    import re
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('020456')
    text = re.sub(r'(平安上证红利低波动指数\s+)A(?=\s+基金运作综合费率)', r'\g<1>C', text)
    fees = {code: parse_fee(code, text, row=source['row'], body_sha256=source['document_sha256'])
            for code in ('020456', '020457', '024611')}
    assert {code: fee['comprehensive_rate'] for code, fee in fees.items()} == {
        '020456': None, '020457': None, '024611': '0.77',
    }


@pytest.mark.parametrize(('fields', 'code'), [
    ('基金代码 005561\n基金代码 Y 022900\n', '022900'),
    ('基金代码 008114\n基金代码A 008114\n100ETF联接A\n', '008114'),
    ('基金代码 008164\n50ETF联接 C\n', '008164'),
])
def test_pdf_layout_preserves_exact_share_code(fields, code):
    from pam.market.dividend_fee_parser import summary_identities
    share_class = {'022900': 'Y', '008114': 'A', '008164': 'C'}[code]
    text = f'测试基金（{share_class}类份额）基金产品资料概要\n一、产品概况\n{fields}交易币种 人民币\n二、投资信息'
    assert summary_identities(text) == [(code, 'CNY')]


@pytest.mark.parametrize('mutate', [
    lambda text, row: (text.replace('交易币种                       人民币', '交易币种                       美元'), row),
    lambda text, row: (text.replace('下属基金代码                     009051', '下属基金代码                     009052'), row),
    lambda text, row: (text, dict(row, fundCode='012643')),
    lambda text, row: (text, dict(row, reportSendDate='2026-08-12')),
])
def test_mismatched_currency_share_parent_or_publication_rejected(mutate):
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('009051')
    altered, row = mutate(text, source['row'])
    assert altered != text or row != source['row']
    with pytest.raises(ValueError):
        parse_fee('009051', altered, row=row, body_sha256=source['document_sha256'])


def test_negative_or_multiple_comprehensive_values_do_not_become_rates():
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('009051')
    for value in ('-0.20%', '0.20% 0.30%'):
        altered = text.replace('0.20%', value)
        fee = parse_fee('009051', altered, row=source['row'], body_sha256=source['document_sha256'])
        assert fee['comprehensive_rate'] is None
        assert fee['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'


def test_official_iso_send_date_binds_combined_summary_without_using_compilation_day():
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('022144')
    for code in ('022144', '022145'):
        fee = parse_fee(code, text, row=source['row'], body_sha256=source['document_sha256'])
        assert fee['publication_date'] == '2025-12-08'
        assert fee['comprehensive_rate'] is None
        assert fee['reason'] == 'EID_COMPREHENSIVE_NOT_DISCLOSED'
    with pytest.raises(ValueError):
        parse_fee('022144', text, row=dict(source['row'], reportSendDate='2025-12-05'),
                  body_sha256=source['document_sha256'])


WRAPPED_SUMMARY = '''中加沪深300红利低波动指数证券投资基金基金产品资料概要更新
送出日期:2026年03月16日
一、产品概况
基金简称  中加沪深300红利低波动  基金代码  024906
下属基金份额类  中加沪深300红利低波动  下属基金份额类  024906
别  指数A  别代码
下属基金份额类  中加沪深300红利低波动  下属基金份额类  024907
别  指数C  别代码
基金类型  股票型  交易币种  人民币
二、投资信息
三、费用
基金运作综合费用测算
中加沪深300红利低波动指数A
基金运作综合费率(年化)
-
注:费用测算说明。
中加沪深300红利低波动指数C
基金运作综合费率(年化)
-
注:费用测算说明。
四、风险揭示'''
WRAPPED_ROW = dict(fundCode='024906', reportName='中加沪深300红利低波动指数基金产品资料概要更新',
                   uploadInfoId=1443279, reportSendDate='2026-03-16')


@pytest.mark.parametrize('code', ['024906', '024907'])
def test_wrapped_share_identity_preserves_undisclosed_dash(code):
    from pam.market.dividend_fee_parser import parse_fee, summary_identities

    assert summary_identities(WRAPPED_SUMMARY)==[('024906','CNY'),('024907','CNY')]
    fee = parse_fee(code, WRAPPED_SUMMARY, row=WRAPPED_ROW, body_sha256='a'*64)
    assert fee['comprehensive_rate'] is None
    assert fee['reason']=='EID_COMPREHENSIVE_NOT_DISCLOSED'
    assert fee['comprehensive_parser_version']=='DIVIDEND_COMPREHENSIVE_V4'
    assert parse_fee(code, WRAPPED_SUMMARY, row=WRAPPED_ROW, body_sha256='a'*64,
                     parser_version=fee['comprehensive_parser_version'])==fee


@pytest.mark.parametrize(('old','new'), [('指数C  别代码','指数A  别代码'), ('024907\n','024906\n'),
    ('交易币种  人民币','交易币种  美元'), ('指数C  别代码','指数C  其他字段')])
def test_wrapped_share_rejects_inexact_identity(old, new):
    from pam.market.dividend_fee_parser import summary_identities

    with pytest.raises(ValueError, match='EID_SUMMARY_EXACT_SHARE_MISSING'):
        summary_identities(WRAPPED_SUMMARY.replace(old,new))


def combined_summary(name, codes, tables):
    title = name + '证券投资基金基金产品资料概要更新'
    header = (f'{title}\n送出日期：2026年10月20日\n一、产品概况\n'
              f'基金代码 A {codes[0]}\n基金代码 C {codes[1]}\n交易币种 人民币\n二、投资信息\n'
              '三、费用\n（三）基金运作综合费用测算\n')
    text = header + tables.replace('<页眉>', title) + '\n四、风险揭示'
    row = dict(fundCode=codes[0], uploadInfoId=12345, reportSendDate='2026-10-20', reportName=title)
    return text, row


@pytest.mark.parametrize(('name', 'codes', 'a_table', 'c_rate', 'a_rate'), [
    ('兴业中证红利指数', ('022290', '022291'),
     '兴业中证红利指数  A\n第 1页，共 2页\n\f\n<页眉>\n基金运作综合费率（年化）\n持有期间  0.68%', '0.88', '0.68'),
    ('万家中证红利ETF联接', ('161907', '015558'),
     '万家中证红利 ETF 联接 A\n基金运作 综合费率（年化）\n1\n\f\n<页眉>\n持有期 间  0.61%', '0.71', '0.61'),
])
def test_named_fee_table_can_span_a_verified_page_boundary(name, codes, a_table, c_rate, a_rate):
    from pam.market.dividend_fee_parser import parse_fee

    c_table = f'{name} C\n基金运作综合费率（年化）\n持有期间 {c_rate}%'
    tables = a_table + '\n' + c_table + '\n注：基金运作综合费率（年化）根据现行费率测算。'
    text, row = combined_summary(name, codes, tables)
    before = parse_fee(codes[0], text, row=row, body_sha256='a'*64, parser_version='DIVIDEND_COMPREHENSIVE_V2')
    assert before['comprehensive_rate'] is None
    updated = parse_fee(codes[0], text, row=row, body_sha256='a'*64)
    assert updated['comprehensive_rate'] == a_rate
    assert updated['comprehensive_parser_version'] == 'DIVIDEND_COMPREHENSIVE_V5'
    assert parse_fee(codes[0], text, row=row, body_sha256='a'*64,
                     parser_version=updated['comprehensive_parser_version']) == updated
    assert parse_fee(codes[1], text, row=row, body_sha256='a'*64)['comprehensive_rate'] == c_rate


@pytest.mark.parametrize(('footer', 'header'), [('2', '<页眉>'), ('1', '其他基金资料概要')])
def test_unrecognised_text_between_share_and_rate_keeps_the_fee_ambiguous(footer, header):
    from pam.market.dividend_fee_parser import parse_fee

    name = '兴业中证红利指数'
    tables = (f'{name} A\n{footer}\n\f\n{header}\n基金运作综合费率（年化）\n持有期间  0.68%\n'
              f'{name} C\n基金运作综合费率（年化）\n持有期间  0.88%')
    text, row = combined_summary(name, ('022290', '022291'), tables)
    a = parse_fee('022290', text, row=row, body_sha256='a'*64)
    assert a['comprehensive_rate'] is None
    assert a['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'


def december_advisory(parent):
    from tests.unit.test_advisory_fee_documents import document

    prefix, tail, t_code = {
        '021707': ('富国中证红利低波动ETF发', '起式联接', '030331'),
        '023746': ('华富新华中诚信红利价值', '指数', '032113'),
        '022144': ('银华中证高股息策略ETF发', '起式联接', '032056'),
    }[parent]
    members = [('022144', 'A'), ('022145', 'C')] if parent == '022144' else []
    if parent == '023746':
        fields = f'基金简称T{prefix}基金代码T{t_code}\n{tail}T'
    else:
        fields = ''.join(f'下属基金简称{prefix}下属基金交易代码{code}\n{tail}{kind}\n'
                         for code, kind in members + [(t_code, 'T')])
    text = document(parent, fields).replace(
        f'基金简称 示例基金 基金代码 {parent}', f'基金简称{prefix}基金代码{parent}\n{tail}')
    if members:
        text += '\n（三）基金运作综合费用测算\n' + ''.join(
            f'{prefix}{tail}{kind}\n基金运作综合费率（年化）\n{rate}%\n'
            for kind, rate in [('A', '0.4'), ('C', '0.6'), ('T', '0.9')]) + '四、风险揭示'
    row = dict(fundCode=parent, reportSendDate='2026-12-03', reportName=text.splitlines()[0],
               reportCode='FA010080', tableName='PDF', uploadInfoId=1600000 + int(t_code))
    return text, row


@pytest.mark.parametrize('parent,admitted,extra', [
    ('021707', [], {'030331': '富国中证红利低波动ETF发起式联接T'}),
    ('023746', [], {'032113': '华富新华中诚信红利价值指数T'}),
    ('022144', [('022144', 'CNY'), ('022145', 'CNY')], {'032056': '银华中证高股息策略ETF发起式联接T'}),
])
def test_december_wrapped_advisory_scope(parent, admitted, extra):
    from pam.market.dividend_fee_parser import parse_fee
    from pam.market.dividend_live_nav import catalog
    from pam.market.eid_fee_document import advisory_fee_scope, publication_date

    text, row = december_advisory(parent)
    shares = catalog()['shares']
    assert publication_date(text) == row['reportSendDate']
    assert advisory_fee_scope(text, row=row, shares=shares) == (admitted, extra)
    for code, _ in admitted:
        fee = parse_fee(code, text, row=row, body_sha256='a'*64)
        assert fee['publication_date'] == fee['catalog_row']['reportSendDate'] == '2026-12-03'
        assert fee['comprehensive_rate'] == {'022144': '0.4', '022145': '0.6'}[code]
    with pytest.raises(ValueError):
        parse_fee(next(iter(extra)), text, row=row, body_sha256='a'*64)
    for invalid, source in ((text, row | dict(reportSendDate='2026-12-02')),
                            (text.replace('人民币', '美元'), row),
                            (text.replace(next(iter(extra)), parent), row)):
        with pytest.raises(ValueError, match='EID_FEE_ADVISORY_IDENTITY'):
            advisory_fee_scope(invalid, row=source, shares=shares)


def advisory_c_summary():
    from tests.unit.test_advisory_fee_documents import DIVIDEND, document

    parent, rows, _ = next(item for item in DIVIDEND if item[0] == '023613')
    header = document(parent, rows)
    title = header.splitlines()[0]
    name = '中欧中证红利低波动指数'
    label = '基金运作综合费率（年化）'
    text = (header + '\f' * 4 + '\n（三）基金运作综合费用测算\n'
            f'{name} A\n{label}\n0.68%\n{name} C\n{label}\n第 5页共 8页\n\f{title}\n'
            f'0.88%\n{name} T\n{label}\n0.66%\n注：{label}根据现行费率测算。\n四、风险揭示\f\f第8页')
    row = dict(fundCode=parent, uploadInfoId=1634200, reportSendDate='2026-12-03', reportName=title)
    return text, row


def test_advisory_c_fee_across_unpunctuated_page_footer():
    from pam.market.dividend_fee_parser import AMBIGUOUS_RATE, PAGE_BREAK_VERSION, parse_fee

    text, row = advisory_c_summary()
    for v in range(2, 6):
        old = parse_fee('023614', text, row=row, body_sha256='a'*64, parser_version=f'DIVIDEND_COMPREHENSIVE_V{v}')
        assert old['reason'] == AMBIGUOUS_RATE
    fee = parse_fee('023614', text, row=row, body_sha256='a'*64)
    assert fee['comprehensive_rate'] == '0.88'
    assert fee['comprehensive_parser_version'] == PAGE_BREAK_VERSION
    assert parse_fee('023614', text, row=row, body_sha256='a'*64, parser_version=PAGE_BREAK_VERSION) == fee


CATEGORY_HEADER = '基金运作综合费用测算明细的类别       基金运作综合费率（年化）'
XINGYIN = '兴银中证红利低波动指数发起'


def category_fees(a_cell, *, c_letter='C'):
    from pam.market.dividend_fee_parser import parse_fee

    # Reverse the printed order to keep the identity independent of the catalogue order.
    tables = (f'{XINGYIN}{c_letter}\n{CATEGORY_HEADER}\n-       1.15%\n注：费用说明。\n'
              f'{XINGYIN}A\n{CATEGORY_HEADER}\n{a_cell}\n注：费用说明。')
    codes = ('024630', '024631')
    text, row = combined_summary(XINGYIN, codes, tables)
    return [parse_fee(code, text, row=row, body_sha256='a'*64) for code in codes]


def test_combined_fee_reads_rate_column_under_its_named_share():
    a, c = category_fees('-       1.05%')
    assert [a['comprehensive_rate'], c['comprehensive_rate']] == ['1.05', '1.15']


@pytest.mark.parametrize('a_cell', ['-1.05%', '- 1.05%', '-       -1.05%', '-       1.05% 至 1.25%',
                                    '-       1.05%\n-       1.25%', '-       —', '1.05%       -'])
def test_ambiguous_fee_column_does_not_borrow_the_other_rate(a_cell):
    a, c = category_fees(a_cell)
    assert a['comprehensive_rate'] is None
    assert c['comprehensive_rate'] == '1.15'


def test_two_tables_with_same_share_heading_leave_both_shares_unknown():
    fees = category_fees('-       1.05%', c_letter='A')
    assert all(fee['comprehensive_rate'] is None and fee['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'
               for fee in fees)


def test_second_unlabelled_annual_table_under_same_heading_is_ambiguous():
    extra = '-       1.05%\n注：费用说明。\n' + CATEGORY_HEADER + '\n-       1.35%'
    a, c = category_fees(extra)
    assert a['comprehensive_rate'] is None
    assert a['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'
    assert c['comprehensive_rate'] == '1.15'


def test_placeholder_in_fee_column_retains_undisclosed_reason():
    a, _ = category_fees('-       —')
    assert a['comprehensive_rate'] is None
    assert a['reason'] == 'EID_COMPREHENSIVE_NOT_DISCLOSED'


@pytest.mark.parametrize('code', ['028257', '028258'])
def test_initial_summary_with_main_code_and_explicit_no_estimate(code):
    from pam.market.dividend_fee_parser import parse_fee, summary_identities

    text = (WRAPPED_SUMMARY.replace('中加沪深300红利低波动', '平安中证 A500红利低波')
            .replace('指数A', '动 ETF联接A').replace('指数C', '动 ETF联接C')
            .replace('基金代码  024906', '基金主代码  024906')
            .replace('024906', '028257').replace('024907', '028258'))
    text = text.split('基金运作综合费用测算')[0] + '(三)基金运作综合费用测算\n无。\n四、风险揭示'
    row = dict(WRAPPED_ROW, fundCode='028257', reportCode='FA010070',
               reportName='平安中证A500红利低波动ETF联接基金产品资料概要')
    assert summary_identities(text) == [('028257', 'CNY'), ('028258', 'CNY')]
    fee = parse_fee(code, text, row=row, body_sha256='a'*64)
    assert fee['comprehensive_rate'] is None
    assert fee['reason'] == 'EID_COMPREHENSIVE_NOT_MEASURED'
    assert fee['comprehensive_parser_version'] == 'DIVIDEND_COMPREHENSIVE_V5'
    assert parse_fee(code, text, row=row, body_sha256='a'*64, parser_version=fee['comprehensive_parser_version']) == fee
    with pytest.raises(ValueError):
        parse_fee(code, text, row=row, body_sha256='a'*64, parser_version='DIVIDEND_COMPREHENSIVE_V4')
    for altered in (text.replace('基金主代码  028257', '基金主代码  028258'),
                    text.replace('动 ETF联接C', '动 ETF联接A')):
        with pytest.raises(ValueError):
            summary_identities(altered)


def test_single_share_rate_cell_dash_is_undisclosed_and_replays_with_its_version():
    from pam.market.dividend_fee_parser import parse_fee

    text = ('招商测试基金（A类份额）基金产品资料概要\n送出日期：2026年1月28日\n一、产品概况\n'
            '基金代码 026671\n下属基金代码 026671\n交易币种 人民币\n二、投资信息\n三、费用\n'
            '(三) 基金运作综合费用测算\n基金运作综合费率（年化）\n-       -\n注：费用说明。\n四、风险揭示')
    row = dict(fundCode='026671', uploadInfoId=12345, reportSendDate='2026-01-28', reportName='基金产品资料概要')
    fee = parse_fee('026671', text, row=row, body_sha256='a'*64)
    assert fee['comprehensive_rate'] is None
    assert fee['reason'] == 'EID_COMPREHENSIVE_NOT_DISCLOSED'
    assert fee['comprehensive_parser_version'] == 'DIVIDEND_COMPREHENSIVE_V5'
    assert parse_fee('026671', text, row=row, body_sha256='a'*64, parser_version=fee['comprehensive_parser_version']) == fee
    old = parse_fee('026671', text, row=row, body_sha256='a'*64, legacy=True)
    assert old['reason'] == 'EID_COMPREHENSIVE_VALUE_AMBIGUOUS'
