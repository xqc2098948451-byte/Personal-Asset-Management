"""Synthetic normalized inputs; these tests never broaden the wire validator."""
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
import importlib.util
from uuid import uuid4

import pytest

from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate, ChinaBondQuoteRowCandidate

DAY = date(2026, 10, 12)
NOW = datetime(2026, 10, 12, 9, tzinfo=timezone.utc)


def feature():
    assert importlib.util.find_spec('pam.market.bond_quotes'), 'WU017 normalizer missing'
    from pam.market import bond_quotes
    return bond_quotes


def candidate(**changes):
    row = ChinaBondQuoteRowCandidate('999999', '合成债券', '记账式国债', '2.3500', '9.5000',
        '101.2500', '99.1250', '10年', '15:04:05')
    return ChinaBondQuoteCandidate('SOURCE05', 'CHINABOND_ABC_0002', '1', 'S05-REAL-OBSERVED-STRICT-v2',
        uuid4(), 'a' * 64, DAY.isoformat(), NOW, (replace(row, **changes),))


def binding(c, **changes):
    return replace(feature().DateBindingEvidence(DAY, DAY, 'query-1', 'query-1', 'query-1',
        c.raw_evidence_id, c.raw_sha256, c.validator_version, True, 'CONFLICT_FREE'), **changes)


def normalize(c=None, **kwargs):
    c = c or candidate()
    return feature().normalize(c, date_binding=kwargs.pop('date_binding', binding(c)),
        observed_on=DAY, **kwargs)


def test_exact_direction_and_observed_provenance():
    result = normalize()
    assert result.quote_date == DAY
    assert [(s.side, s.price) for s in result.sides] == [
        ('CLIENT_BUY', '101.25'), ('CLIENT_SELL', '99.125')]
    assert all(s.provenance['price'] == 'SOURCE_OBSERVED' for s in result.sides)
    assert all(s.ytm_status == 'NOT_EVALUATED' and s.ytm_value is None for s in result.sides)
    assert result.sides[0].original_tenor == '10年'


def test_normalized_nested_provenance_is_immutable():
    side = normalize().sides[0]
    with pytest.raises(TypeError):
        side.provenance['price'] = 'FORGED'


@pytest.mark.parametrize('source,category', [('记账式国债','TREASURY'), ('地方政府债','LOCAL_GOVERNMENT'),
    ('国开债','CDB'), ('农发债','ADBC'), ('进出口债','EXIMBANK')])
def test_five_categories_allow_new_code(source, category):
    assert normalize(candidate(bond_type=source)).sides[0].category == category


def test_other_category_explicitly_excluded():
    result = normalize(candidate(bond_type='企业债'))
    assert result.sides == () and result.exclusions == (('999999', 'BOND002_OUT_OF_SCOPE'),)


@pytest.mark.parametrize('buy,sell,want', [('101','99',2), ('101',None,1), (None,'99',1), (None,None,0)])
def test_independent_synthetic_availability(buy, sell, want):
    assert len(normalize(candidate(client_buy_full_price=buy, client_sell_full_price=sell)).sides) == want


@pytest.mark.parametrize('price', ['0','-1','NaN','Infinity','1,001','1e2',' 101','101x','1000000.1', 101.0,
    '0.0000000000000000001'])
def test_bad_price_rejects_without_guessing_or_rounding(price):
    with pytest.raises(ValueError): normalize(candidate(client_buy_full_price=price))


@pytest.mark.parametrize('changes', [dict(request_context_date=None), dict(ui_title_date=None),
    dict(query_identity=''), dict(ui_query_identity='old-query'), dict(response_query_identity='other-xhr'),
    dict(validation_pass=False), dict(validator_binding='S05-REAL-OBSERVED-STRICT-v1'),
    dict(date_conflict_status='UNKNOWN'), dict(date_conflict_status='MIXED'), dict(explicit_date_count=2),
    dict(ui_title_date=date(2026,10,11)), dict(raw_sha256='b'*64), dict(raw_evidence_id=uuid4())])
def test_each_date_condition_missing_or_conflicting_prevents_dated_publication(changes):
    c = candidate()
    with pytest.raises(ValueError): normalize(c, date_binding=binding(c, **changes))


def test_future_date_and_row_date_are_not_promoted():
    c = candidate()
    with pytest.raises(ValueError):
        feature().normalize(c, date_binding=binding(c), observed_on=date(2026,10,11))
    with pytest.raises(ValueError): normalize(candidate(raw_row_quote_date=DAY))


@pytest.mark.parametrize('raw_time', ['25:00:00','12:60:00','12:00','12:00:00x',''])
def test_bad_time_preserves_date_price_but_has_no_timestamp(raw_time):
    policy = feature().OwnerTimezonePolicy(DAY, None)
    result = normalize(candidate(raw_quote_time=raw_time), timezone_policy=policy)
    assert result.quote_date == DAY and result.sides[0].quote_timestamp is None


@pytest.mark.parametrize('policy_state', ['missing','revoked','future','expired'])
def test_missing_or_inactive_owner_policy_has_no_timestamp(policy_state):
    policies = dict(missing=None, revoked=feature().OwnerTimezonePolicy(DAY,None,revoked=True),
        future=feature().OwnerTimezonePolicy(date(2026,10,13),None),
        expired=feature().OwnerTimezonePolicy(date(2026,10,1),date(2026,10,11)))
    assert normalize(timezone_policy=policies[policy_state]).sides[0].quote_timestamp is None


def test_owner_beijing_time_is_explicit_and_not_official():
    side = normalize(timezone_policy=feature().OwnerTimezonePolicy(DAY,None)).sides[0]
    assert side.quote_timestamp == '2026-10-12T15:04:05+08:00'
    assert side.provenance['timezone_basis'] == 'OWNER_CONFIRMED_BEIJING_TIME_V1'
    assert side.provenance['official_source_timezone_claim'] is False


def complete_contract():
    from pam.calculation.bonds import (BondTerms, BondConventions, BondCalculationInput, BondQuote,
        CouponType, DayCountConvention, YieldCompounding, YieldFrequency, PaymentCalendar,
        BusinessDayConvention, QuoteSide, PriceBasis, PRICE_UNIT_PER_100)
    from pam.core.references import RevisionRef
    end = date(2027,10,12)
    terms = BondTerms('CNY',DAY,DAY,end,CouponType.FIXED,Decimal('0'),(DAY,end),Decimal('100'),0)
    conventions = BondConventions(DayCountConvention.ACTUAL_365_FIXED,YieldCompounding.COMPOUNDED,
        YieldFrequency.ANNUAL,PaymentCalendar.NULL,BusinessDayConvention.UNADJUSTED,0,False)
    value = BondCalculationInput(Decimal('100'),terms,conventions,
        BondQuote(QuoteSide.CLIENT_SELL,PriceBasis.DIRTY,Decimal('100'),PRICE_UNIT_PER_100,None,DAY),
        DAY,DAY,RevisionRef('bond_instrument_revision',uuid4(),1))
    return feature().ExactCalculationContract('999999',value,'synthetic-complete-v1',
        frozenset(feature().MANDATORY_INPUTS),'ACCEPTED_CURRENT',((end,Decimal('100')),),DAY,
        'ACCEPTED_EXPLICIT_SETTLEMENT_DATE')


def test_complete_exact_contract_calculates_both_sides_with_own_price():
    sides = normalize(candidate(client_buy_full_price='101',client_sell_full_price='99')).sides
    contract = complete_contract()
    buy, sell = [feature().evaluate_ytm(s,DAY,contract,calculated_at=NOW) for s in sides]
    assert buy['status'] == sell['status'] == 'CALCULATED'
    assert abs(Decimal(buy['value']) - (Decimal(100)/Decimal(101)-1)) < Decimal('1e-10')
    assert abs(Decimal(sell['value']) - (Decimal(100)/Decimal(99)-1)) < Decimal('1e-10')
    assert buy['origin'] == sell['origin'] == 'SYSTEM_CALCULATED'
    assert buy['input_hash'] != sell['input_hash']


@pytest.mark.parametrize('missing', ['maturity_date','coupon_schedule','principal_schedule','face_amount','currency',
    'day_count','yield_compounding','yield_frequency','settlement_convention','settlement_days','payment_calendar',
    'business_day_convention','ex_coupon','include_settlement_date_flows','issue_accrual_date',
    'irregular_reference_periods','current_contract_effectivity','accepted_conventions_revision'])
def test_each_mandatory_accepted_input_missing_yields_not_evaluated(missing):
    contract = complete_contract()
    contract = replace(contract,accepted_fields=contract.accepted_fields-{missing})
    for side in normalize().sides:
        result = feature().evaluate_ytm(side,DAY,contract,calculated_at=NOW)
        assert result['value'] is None and result['status'] == 'NOT_EVALUATED'
        assert result['reason'] == 'MISSING_'+missing.upper()


def test_wrong_instrument_contract_rejected_and_solver_failure_closed(monkeypatch):
    side = normalize().sides[0]
    with pytest.raises(ValueError):
        feature().evaluate_ytm(side,DAY,replace(complete_contract(),instrument_code='111111'),calculated_at=NOW)
    def fail(*args): raise RuntimeError('private solver diagnostics')
    monkeypatch.setattr(feature(),'solve_ytm',fail)
    result = feature().evaluate_ytm(side,DAY,complete_contract(),calculated_at=NOW)
    assert result['value'] is None and result['reason'] == 'SOLVER_FAILED'


def test_inconsistent_explicit_settlement_contract_is_not_evaluated():
    contract = complete_contract()
    data = contract.calculation_input
    data = replace(data,conventions=replace(data.conventions,settlement_days=2))
    result = feature().evaluate_ytm(normalize().sides[0],DAY,replace(contract,calculation_input=data),calculated_at=NOW)
    assert result['value'] is None and result['reason'] == 'SETTLEMENT_CONVENTION_MISMATCH'
