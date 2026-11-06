"""Exact purchase fees frozen with each plan revision, never NAV operating fees."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from functools import lru_cache
import re

from pam.core.values import INT64_MAX
from pam.market.eid_product_summaries import verified_summaries


@lru_cache(maxsize=1)
def _seed_tiers():
    # Monthly checks may quote hundreds of applications. Parse the reviewed
    # package once and retain immutable tier tuples, never caller-owned dicts.
    result={}
    for row in verified_summaries():
        key=(row['code'],row['body_sha256'])
        result.setdefault(key,set()).add(tuple(tuple(t[k] for k in ('lower','upper','kind','value')) for t in row['subscription']))
    return result


def decimal_text(value, *, places, maximum):
    if type(value) is not str or len(value)>40 or re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]{1,'+str(places)+'})?',value) is None:
        raise ValueError('DCA_FEE_EXACT_DECIMAL')
    number=Decimal(value)
    if number>maximum: raise ValueError('DCA_FEE_BOUND')
    return format(number.normalize(),'f') if number else '0'


def normalize_terms(value):
    if type(value) is not dict or type(value.get('schema_version')) is not int or value['schema_version']!=1:
        raise ValueError('DCA_PURCHASE_TERMS_VERSION')
    if value.get('channel')=='MANAGER_OWN_DIRECT':
        if set(value)!={'schema_version','channel','fee_amount'}: raise ValueError('DCA_FEE_SHAPE')
        return dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount=decimal_text(value['fee_amount'],places=2,maximum=Decimal(INT64_MAX)/100))
    if (value.get('channel')!='OTHER' or set(value)!={'schema_version','channel','channel_name','discount','official_summary'}
            or type(value['channel_name']) is not str or not 0<len(value['channel_name'].strip())<=80
            or any(ord(c)<32 for c in value['channel_name'])):
        raise ValueError('DCA_FEE_CHANNEL')
    summary=value['official_summary']
    validate_summary_terms(summary)
    return dict(schema_version=1,channel='OTHER',channel_name=value['channel_name'].strip(),
        discount=decimal_text(value['discount'],places=4,maximum=Decimal(10)),official_summary=summary)


def validate_summary_terms(summary):
    """Pure historical-shape validation; live evidence binding is in resolve().

    Restore of an immutable personal fact must not depend on the current market
    database. Original creation still requires exact server-stored EID evidence.
    """
    from datetime import date, datetime
    from pam.market.fund_fee_contracts import fee_codes
    from pam.market.eid_product_summaries import VERSION, document_url
    if (type(summary) is not dict or summary.get('version')!=VERSION or summary.get('code') not in fee_codes()
            or summary.get('currency')!='CNY' or summary.get('customer')!='ORDINARY'
            or type(summary.get('body_sha256')) is not str or re.fullmatch('[0-9a-f]{64}',summary['body_sha256']) is None
            or type(summary.get('source_url')) is not str or '?' not in summary['source_url']
            or type(summary.get('subscription')) is not list or not 1<=len(summary['subscription'])<=16):
        raise ValueError('DCA_OFFICIAL_FEE_SHAPE')
    identity=summary['source_url'].rsplit('=',1)[-1]
    if summary['source_url']!=document_url(identity): raise ValueError('DCA_OFFICIAL_SOURCE')
    if date.fromisoformat(summary['publication_date'])>date.fromisoformat(summary['verified_on']):
        raise ValueError('DCA_OFFICIAL_SOURCE_DATE')
    captured=datetime.fromisoformat(summary['captured_at'])
    if captured.utcoffset() is None or captured.utcoffset().total_seconds()!=0:
        raise ValueError('DCA_OFFICIAL_CAPTURE_DATE')
    previous='0'
    for index,tier in enumerate(summary['subscription']):
        if type(tier) is not dict or set(tier)!={'lower','upper','kind','value'} or tier['lower']!=previous:
            raise ValueError('DCA_OFFICIAL_TIER')
        decimal_text(tier['lower'],places=2,maximum=Decimal(INT64_MAX)/100)
        if tier['upper'] is not None:
            decimal_text(tier['upper'],places=2,maximum=Decimal(INT64_MAX)/100)
            if Decimal(tier['upper'])<=Decimal(tier['lower']): raise ValueError('DCA_OFFICIAL_TIER')
        elif index!=len(summary['subscription'])-1: raise ValueError('DCA_OFFICIAL_TIER')
        if tier['kind'] not in ('RATE','FIXED'): raise ValueError('DCA_OFFICIAL_TIER')
        decimal_text(tier['value'],places=8 if tier['kind']=='RATE' else 2,
            maximum=Decimal(1) if tier['kind']=='RATE' else Decimal(INT64_MAX)/100)
        previous=tier['upper']
    if previous is not None: raise ValueError('DCA_OFFICIAL_TIER')
    known=_seed_tiers().get((summary['code'],summary['body_sha256']))
    tiers=tuple(tuple(t[k] for k in ('lower','upper','kind','value')) for t in summary['subscription'])
    if known and tiers not in known:
        raise ValueError('DCA_OFFICIAL_FEE_UNVERIFIED')


def purchase_quote(amount, terms):
    if terms is None: return None
    amount=Decimal(decimal_text(amount,places=2,maximum=Decimal(INT64_MAX)/100))
    terms=normalize_terms(terms)
    with localcontext() as context:
        context.prec=64
        if terms['channel']=='MANAGER_OWN_DIRECT':
            kind='FIXED'; value=Decimal(terms['fee_amount'])
        else:
            matches=[t for t in terms['official_summary']['subscription'] if Decimal(t['lower'])<=amount
                     and (t['upper'] is None or amount<Decimal(t['upper']))]
            if len(matches)!=1: raise ValueError('DCA_FEE_TIER_MISSING')
            tier=matches[0];kind=tier['kind'];value=Decimal(tier['value'])*Decimal(terms['discount'])/10
        if kind=='RATE':
            net=(amount/(1+value)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP); fee=amount-net
        elif kind=='FIXED':
            fee=value.quantize(Decimal('.01'),rounding=ROUND_HALF_UP);net=amount-fee
        else: raise ValueError('DCA_FEE_KIND')
        if not 0<=net<=amount: raise ValueError('DCA_FEE_EXCEEDS_AMOUNT')
        return dict(fee=format(fee,'.2f'),net=format(net,'.2f'),kind=kind,
                    value=format(value.normalize(),'f') if value else '0')
