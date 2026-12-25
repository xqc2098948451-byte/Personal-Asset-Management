from datetime import date
from decimal import Decimal as D

import pytest
from pam.calculation.fund_overlap import calculate_overlap

DAY = date(2024, 4, 10)
X = dict(security_id='123', market='SZ')
A = dict(fund_code='A', portfolio_weight='.4', published_at='2024-04-10', report_end_date='2024-03-31',
         holdings=[dict(X, weight_of_nav='.15'), dict(X, market='SH', weight_of_nav='.25')])
B = dict(A, fund_code='B', holdings=[dict(X, weight_of_nav='.2')])


def test_zero_coverage_and_security_exposure_are_canonical():
    fund = dict(A, holdings=[dict(X, weight_of_nav='0.00000000')])
    result = calculate_overlap([fund], [], DAY)
    assert str(result['disclosed_coverage']) == '0'
    assert str(result['look_through'][0]['portfolio_weight']) == '0'


def test_partial_with_direct():
    result = calculate_overlap([A, B], [dict(X, portfolio_weight='.2')], DAY)
    assert result['status'] == 'PARTIAL'
    assert result['pairs'][0]['overlap_lower_bound'] == D('.15')
    assert result['look_through'][0] == dict(X, portfolio_weight=D('.34'))
    assert result['disclosed_coverage'] == D('.44')
    assert result['unknown_weight'] == D('.56')
    assert result['funds'][0]['unknown_weight'] == D('.60')


def test_value_denominator_and_proxy():
    funds = [dict(A, market_value_minor=20), dict(B, market_value_minor=80, is_proxy=True)]
    for fund in funds:
        del fund['portfolio_weight']
    result = calculate_overlap(funds, [], DAY)
    assert not result['pairs']
    assert result['disclosed_coverage'] == D('.08')
    assert result['proxy']['disclosed_coverage'] == D('.16')
    assert calculate_overlap([], [], DAY)['status'] == 'DISCLOSURES_MISSING'


@pytest.mark.parametrize('funds', [
    [dict(A, published_at=None)], [dict(A, holdings=[dict(market='X', weight_of_nav='.15')])],
    [dict(A, holdings=[X])], [dict(A, holdings=[dict(X, weight_of_nav='NaN')])],
    [A, dict(A, evidence_hash='other')], [dict(A, portfolio_weight=None)],
    [dict(A, disclosed_coverage_ratio='1')], [dict(A, parent_fund_code='B'), dict(B, parent_fund_code='A')],
    [A, dict(B, parent_fund_code='A')]])
def test_integrity_gates(funds):
    result = calculate_overlap(funds, [], DAY)
    assert result['status'] == 'MANUAL_REVIEW_REQUIRED'
    assert result['pairs'] == [] and result['unknown_weight'] is None


def test_local_publication_cutoff():
    result = calculate_overlap([dict(A, published_at='2024-04-10T16:00:00Z')], [], DAY)
    assert result['status'] == 'REJECTED_FUTURE_DISCLOSURE'


def test_empty_disclosure_has_no_computable_pair():
    result = calculate_overlap([A, dict(B, holdings=[])], [], DAY)
    assert not result['pairs'] and result['status'] == 'PARTIAL'
    assert result['funds'][1]['unknown_weight'] == 1
