"""Explicit plain contractual-date model from an exact retained public response.

This is a reference-based system estimate, not legal-effectivity admission.
Coupon dates are unadjusted contractual dates; T+0 uses the quote business date.
An absent optional-feature description is not a legal assertion of no options.
"""
from datetime import date,datetime,timezone
from decimal import Decimal,DecimalException
from hashlib import sha256
import json

from pam.calculation.bonds.market_metrics import ContractualBond,VERSION
from .bond_reference import parse_reference

SCOPE='REFERENCE_PLAIN_CONTRACTUAL_DATE_ESTIMATE'
# Exact dated public redemption facts, independently checked against ABC's
# sales announcements. Never extrapolate these to another code/date/principal.
DISCOUNT_REDEMPTIONS={
    '2604103':('2026-09-24','2027-03-25','https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202609/t20260921_2677807.htm'),
    '269955':('2026-09-03','2027-03-04','https://ewealth.abchina.com/bond/knowinfo/FundBulletin/202609/t20260902_2667863.htm'),
    '269968':('2026-10-28','2027-04-28','https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202610/t20261028_2692137.htm'),
}
# Owner confirmed on 2026-11-03: ordinary CNY discount bonds repay 100 per
# 100 face at maturity. This is an explicit calculation assumption, not a
# claim that each code has an independently retained official redemption proof.
OWNER_DISCOUNT_PAR='OWNER_CONFIRMED_CNY_DISCOUNT_PAR100_20261103'
METHOD_REFERENCE='https://www.chinaratings.com.cn/upload/docs/2024-12-05/doc_8611733369236.pdf'
SETTLEMENT_REFERENCE='https://www.abchina.com/cn/aboutabc/nonghzx/newscenter/201807/t20180711_1521811.htm'


def owner_discount_assumption(fields):
    proof=DISCOUNT_REDEMPTIONS.get(fields.get('bondCode'))
    return fields.get('intrstAccrlMethDesc')=='贴现' and (
        not proof or (fields.get('bondAccruedDate'),fields.get('bondMaturityDate'))!=proof[:2])


def number(fields,key):
    value=fields.get(key)
    try:
        if value in(None,'','-','--','/'):raise ValueError()
        out=Decimal(value)
        if not out.is_finite():raise ValueError()
        return out
    except (DecimalException,TypeError,ValueError):raise ValueError('BOND_'+key.upper()+'_MISSING')from None


def validate_terms_fields(terms,f):
    """All cashflow-defining scalars, not merely dates/coupon self-consistency."""
    if (f.get('bondCode')!=terms.code or f.get('currencyDesc')!='人民币'
        or f.get('installmentPrcplRepayFlag')!='否' or f.get('prptlBondFlag')!='0'
        or f.get('optionTypeDesc')not in(None,'','无','否')):raise ValueError('BOND_TERMS_REFERENCE_MISMATCH')
    if (str(terms.start),str(terms.maturity),terms.coupon_rate)!=(f.get('bondAccruedDate'),f.get('bondMaturityDate'),number(f,'couponIntrstRate')):
        raise ValueError('BOND_TERMS_REFERENCE_MISMATCH')
    if terms.redemption_per_100!=100:raise ValueError('BOND_REDEMPTION_UNPROVEN')
    if terms.period_months:
        if (f.get('intrstAccrlMethDesc')!='附息式固定利率' or number(f,'intrstPayPeriod')!=terms.period_months
            or number(f,'prcpl')!=100):raise ValueError('BOND_TERMS_REFERENCE_MISMATCH')
    else:
        if f.get('intrstAccrlMethDesc')!='贴现':raise ValueError('BOND_TERMS_REFERENCE_MISMATCH')
    if f.get('redempDate')not in(None,'',str(terms.maturity)):raise ValueError('BOND_REDEMPTION_DATE_CONFLICT')


def terms_from_reference(code,body,body_sha256,*,legacy=False):
    if type(body)is not bytes or sha256(body).hexdigest()!=body_sha256:raise ValueError('BOND_REFERENCE_HASH')
    payload=parse_reference(code,body);f=payload['fields']
    if f.get('currencyDesc')!='人民币':raise ValueError('BOND_CURRENCY_UNSUPPORTED')
    if f.get('installmentPrcplRepayFlag')!='否':raise ValueError('BOND_INSTALLMENT_UNSUPPORTED')
    if f.get('prptlBondFlag')!='0':raise ValueError('BOND_PERPETUAL_UNSUPPORTED')
    if f.get('optionTypeDesc')not in(None,'','无','否'):raise ValueError('BOND_OPTION_UNSUPPORTED')
    try:start=date.fromisoformat(f['bondAccruedDate']);end=date.fromisoformat(f['bondMaturityDate'])
    except (KeyError,TypeError,ValueError):raise ValueError('BOND_DATES_MISSING')from None
    if f.get('redempDate')not in(None,'',str(end)):raise ValueError('BOND_REDEMPTION_DATE_CONFLICT')
    style=f.get('intrstAccrlMethDesc')
    if style=='贴现':
        if legacy:
            proof=DISCOUNT_REDEMPTIONS.get(code)
            if not proof or (str(start),str(end))!=proof[:2]:raise ValueError('BOND_REDEMPTION_PROOF_MISSING')
        months=0
    elif style=='附息式固定利率':
        period=number(f,'intrstPayPeriod')
        if period not in(Decimal(6),Decimal(12)):raise ValueError('BOND_COUPON_PERIOD_UNSUPPORTED')
        months=int(period)
        if number(f,'prcpl')!=100:raise ValueError('BOND_REDEMPTION_UNPROVEN')
    else:raise ValueError('BOND_COUPON_STYLE_UNSUPPORTED')
    # parse_reference has already checked unique response/code, scalar types,
    # bounded integer epochs and duplicate JSON keys before this extraction.
    values=json.loads(body)['data']['list'][0].get('periodValDate',[])
    days=[]
    for epoch in values:
        stamp=datetime.fromtimestamp(epoch/1000,timezone.utc)
        if stamp.time().isoformat()!='00:00:00':raise ValueError('BOND_SCHEDULE_TIME_UNSUPPORTED')
        days.append(stamp.date())
    if not days or len(set(days))!=len(days):raise ValueError('BOND_SCHEDULE_MISSING_OR_DUPLICATE')
    terms=ContractualBond(code,start,end,number(f,'couponIntrstRate'),months,(start,*sorted(days)),Decimal(100))
    validate_terms_fields(terms,f)
    return terms


def term_payload(terms):
    proof=DISCOUNT_REDEMPTIONS.get(terms.code)
    redemption_reference=(proof[2] if proof and proof[:2]==(str(terms.start),str(terms.maturity))
        else OWNER_DISCOUNT_PAR)if terms.period_months==0 else'EXACT_REFERENCE_REMAINING_PRINCIPAL_100_NON_INSTALLMENT'
    return dict(code=terms.code,start=str(terms.start),maturity=str(terms.maturity),
        coupon_rate=str(terms.coupon_rate),period_months=terms.period_months,
        schedule=[str(d)for d in terms.schedule],redemption_per_100=str(terms.redemption_per_100),
        version=VERSION,scope=SCOPE,settlement='QUOTE_DATE_T0',calendar='CONTRACTUAL_UNADJUSTED',
        legal_effectivity='UNKNOWN',redemption_reference=redemption_reference)


def from_payload(p):
    t=ContractualBond(p['code'],date.fromisoformat(p['start']),date.fromisoformat(p['maturity']),
        Decimal(p['coupon_rate']),p['period_months'],tuple(date.fromisoformat(d)for d in p['schedule']),Decimal(p['redemption_per_100']))
    if term_payload(t)!=p:raise ValueError('BOND_TERMS_PAYLOAD')
    return t
