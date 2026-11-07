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


def test_combined_unlabelled_class_rates_stay_unknown_instead_of_choosing_one():
    from pam.market.dividend_fee_parser import parse_fee
    text, source = original('020456')
    for code in ('020456', '020457', '024611'):
        fee = parse_fee(code, text, row=source['row'], body_sha256=source['document_sha256'])
        assert fee['comprehensive_rate'] is None
        assert fee['reason'] is not None
        assert 'sales_service_fee' not in fee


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
