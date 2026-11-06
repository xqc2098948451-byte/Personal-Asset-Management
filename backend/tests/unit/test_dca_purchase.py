from decimal import Decimal
import pytest
from pam.accounts.dca_purchase import normalize_terms, purchase_quote
from pam.market.eid_product_summaries import verified_summary


def terms(code='017641',discount='1'):
    return dict(schema_version=1,channel='OTHER',channel_name='测试渠道',discount=discount,
                official_summary=verified_summary(code))


def test_official_discount_quote_and_tier_boundary():
    assert purchase_quote('1000',terms()) == dict(fee='1.20',net='998.80',kind='RATE',value='0.0012')
    assert purchase_quote('500000',terms())['value']=='0.0008'
    assert purchase_quote('5000000',terms()) == dict(fee='100.00',net='4999900.00',kind='FIXED',value='100')


def test_direct_default_and_legacy_unknown():
    direct=dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    assert purchase_quote('1000',direct)['net']=='1000.00'
    assert purchase_quote('1000',None) is None


@pytest.mark.parametrize('discount',['-1','11','NaN','0.00001',1,True])
def test_invalid_discount(discount):
    with pytest.raises(ValueError): normalize_terms(terms(discount=discount))


def test_wrong_document_and_fee_exceeding_amount_rejected():
    value=terms(); value['official_summary']['subscription'][0]['value']='0'
    with pytest.raises(ValueError): normalize_terms(value)
    with pytest.raises(ValueError): purchase_quote('1',dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='2'))


def test_golden_fees_not_deducted_twice():
    assert purchase_quote('1000',terms('000307'))['fee']=='0.70'
    assert Decimal(purchase_quote('1000',terms('021707'))['net'])==Decimal('998.80')
