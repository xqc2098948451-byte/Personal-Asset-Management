from datetime import date,datetime,timezone
from decimal import Decimal
from hashlib import sha256
import json
import pytest


def body(**changes):
    row=dict(bondCode='250003',bondName='合成固定债',issuer='合成发行人',currencyDesc='人民币',
        couponIntrstRate=.02,bondAccruedDate='2025-01-25',bondMaturityDate='2027-01-25',
        intrstAccrlMethDesc='附息式固定利率',intrstPayPeriod=12,prcpl=100,
        installmentPrcplRepayFlag='否',prptlBondFlag='0',optionTypeDesc=None,annualIntrstDayCode=1,
        periodValDate=[int(datetime(y,1,25,tzinfo=timezone.utc).timestamp()*1000)for y in (2027,2026)])
    row.update(changes)
    return json.dumps(dict(success=True,data=dict(list=[row])),ensure_ascii=False).encode()


def test_exact_raw_code_hash_month_units_and_complete_regular_dates():
    from pam.market.bond_calculation_terms import terms_from_reference
    raw=body();t=terms_from_reference('250003',raw,sha256(raw).hexdigest())
    assert t.period_months==12 and t.coupon_rate==Decimal('.02')
    assert t.cashflows==((date(2026,1,25),Decimal(2)),(date(2027,1,25),Decimal(102)))
    with pytest.raises(ValueError,match='HASH'):terms_from_reference('250003',raw,'0'*64)
    with pytest.raises(ValueError,match='IDENTITY'):terms_from_reference('250004',raw,sha256(raw).hexdigest())


@pytest.mark.parametrize('changes,reason',[
    ({'periodValDate':[]},'SCHEDULE'),({'intrstPayPeriod':1},'PERIOD'),
    ({'installmentPrcplRepayFlag':'是'},'INSTALLMENT'),({'prptlBondFlag':'1'},'PERPETUAL'),
    ({'optionTypeDesc':'可赎回'},'OPTION'),({'prcpl':99},'REDEMPTION'),
])
def test_unsupported_terms_are_specific(changes,reason):
    from pam.market.bond_calculation_terms import terms_from_reference
    raw=body(**changes)
    with pytest.raises(ValueError,match=reason):terms_from_reference('250003',raw,sha256(raw).hexdigest())


def test_discount_uses_exact_code_dated_redemption_proof():
    from pam.market.bond_calculation_terms import terms_from_reference
    end=date(2027,4,28)
    raw=body(bondCode='269968',intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,prcpl=99.44,bondAccruedDate='2026-10-28',bondMaturityDate=str(end),
        periodValDate=[int(datetime(2027,4,28,tzinfo=timezone.utc).timestamp()*1000)])
    assert terms_from_reference('269968',raw,sha256(raw).hexdigest()).cashflows==((end,Decimal(100)),)


def test_new_discount_code_uses_owner_par_assumption_not_issuance_price():
    from pam.market.bond_calculation_terms import terms_from_reference,term_payload
    end=date(2027,4,28)
    raw=body(bondCode='269999',intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,prcpl=99.44,bondAccruedDate='2026-10-28',bondMaturityDate=str(end),
        periodValDate=[int(datetime(2027,4,28,tzinfo=timezone.utc).timestamp()*1000)])
    terms=terms_from_reference('269999',raw,sha256(raw).hexdigest())
    assert terms.cashflows==((end,Decimal(100)),)
    payload=term_payload(terms)
    assert payload['redemption_reference']=='OWNER_CONFIRMED_CNY_DISCOUNT_PAR100_20261103'
    assert payload['legal_effectivity']=='UNKNOWN'


@pytest.mark.parametrize('changes,reason',[
    ({'currencyDesc':'美元'},'CURRENCY'),({'installmentPrcplRepayFlag':'是'},'INSTALLMENT'),
    ({'prptlBondFlag':'1'},'PERPETUAL'),({'optionTypeDesc':'可赎回'},'OPTION'),
    ({'couponIntrstRate':.01},'DISCOUNT_TERM'),
])
def test_owner_discount_assumption_does_not_bypass_model_limits(changes,reason):
    from pam.market.bond_calculation_terms import terms_from_reference
    fields=dict(bondCode='269999',intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,prcpl=99.44,bondAccruedDate='2026-10-28',bondMaturityDate='2027-04-28',
        periodValDate=[int(datetime(2027,4,28,tzinfo=timezone.utc).timestamp()*1000)])
    fields.update(changes);raw=body(**fields)
    with pytest.raises(ValueError,match=reason):terms_from_reference('269999',raw,sha256(raw).hexdigest())


def test_legacy_discount_error_uses_original_normalized_date_proof_check():
    from pam.market.bond_calculation_terms import terms_from_reference
    raw=body(bondCode='269968',intrstAccrlMethDesc='贴现',couponIntrstRate=0,
        intrstPayPeriod=None,prcpl=99.44,bondAccruedDate='20261028',bondMaturityDate='20270428',
        periodValDate=[int(datetime(2027,4,28,tzinfo=timezone.utc).timestamp()*1000)])
    with pytest.raises(ValueError,match='BOND_TERMS_REFERENCE_MISMATCH'):
        terms_from_reference('269968',raw,sha256(raw).hexdigest(),legacy=True)


@pytest.mark.parametrize('field',['intrstPayPeriod','prcpl','couponIntrstRate'])
@pytest.mark.parametrize('placeholder',['-','--','/'])
def test_source_numeric_placeholders_are_bounded_missing_inputs(field,placeholder):
    from pam.market.bond_calculation_terms import terms_from_reference
    raw=body(**{field:placeholder})
    with pytest.raises(ValueError,match='BOND_.*MISSING'):
        terms_from_reference('250003',raw,sha256(raw).hexdigest())
