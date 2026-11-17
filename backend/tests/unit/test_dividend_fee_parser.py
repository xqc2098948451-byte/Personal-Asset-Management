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
