from datetime import date
from decimal import Decimal as D, localcontext

import pytest

from pam.calculation.fund_portfolio_projection import project_portfolio, select_disclosure

DAY = date(2026, 10, 31)
END = date(2026, 9, 30)


def item(code, weight, kind='EQUITY', market='US'):
    return dict(security_id=code, weight_of_nav=weight, instrument_kind=kind, market=market)


def report(parent, holdings, target=None, **changes):
    return dict(parent_code=parent, report_end_date=END, published_at=DAY, report_type='FB030',
                observed_at='2026-11-01', payload_hash=parent, target_etf_code=target and target['security_id'],
                payload=dict(share_codes=[parent], holdings=holdings + ([target] if target else []),
                             target_etf=target, body_sha256=parent)) | changes


def feeder():
    row = report('016452', [item('GOOG', '.01')], item('159525', '.95', 'FUND', 'CN'))
    row['payload']['share_codes'].append('016453')
    return row


def position(code, amount=1):
    return dict(share_code=code, market_value_minor=amount, holding_id=code, ref_id=code, is_proxy=False)


def test_two_hops_share_classes_and_fof():
    etf = report('159525', [item('GOOG', '.1'), item('GOOGL', '.02')])
    fof = report('007721', [item(x, '.3', 'FUND') for x in ('SPY', 'IVV', 'VOO')])
    rows = {'016452': [feeder()], '159525': [etf], '007721': [fof]}
    result = project_portfolio([position(c) for c in ('016452', '016453', '007721', '000001')],
                               rows, DAY, parents={'016453': ['016452']})
    assert result['pairs'] == [dict(fund_a='016452', fund_b='016453', same_parent=True,
                                    overlap_lower_bound=D('.124'))]
    assert result['disclosed_coverage'] == D('.062')
    assert result['unknown_weight'] == D('.938')
    assert result['funds'][2]['fund_holdings'] == fof['payload']['holdings']
    assert result['funds'][3]['unknown_weight'] == 1
    a, b = result['look_through']
    assert (a['security_id'], b['security_id']) == ('GOOG', 'GOOGL')
    assert a['portfolio_weight'] == D('.0525')
    assert [c['share_code'] for c in a['contributions']] == ['016452', '016453']
    c = a['contributions'][1]
    assert c['weight_of_nav'] == c['direct_weight'] + c['target_weight'] * c['target_equity_weight']
    assert (c['evidence_hash'], c['target_evidence_hash']) == ('016452', '159525')


@pytest.mark.parametrize('change', [None, dict(report_end_date=date(2026, 6, 30)),
    dict(published_at='2026-10-31T16:00:00Z'), dict(published_at='2026-09-29'),
    dict(target_etf_code='000002')])
def test_unavailable_target_keeps_direct_only(change):
    rows = {'016452': [feeder()], '159525': [] if change is None else [
        report('159525', [item('GOOG', '.5')], **change)]}
    result = project_portfolio([position('016452')], rows, DAY)
    assert result['funds'][0]['coverage_kind'] == 'TARGET_UNAVAILABLE'
    assert result['unknown_weight'] == D('.99')
    assert result['look_through'][0]['portfolio_weight'] == D('.01')


def test_selection():
    a = report('A', [], id='a', report_type='FB010', published_at='2026-10-31T15:59:59Z')
    b = dict(a, id='b', observed_at='2026-10-30', payload=dict(a['payload'], supersedes_id='a'))
    future = dict(b, id='c', published_at='2026-11-01', payload=dict(b['payload'], supersedes_id='b'))
    q = dict(a, report_type='FB030', observed_at='2026-11-02')
    assert select_disclosure([q, a, b, future], DAY) is b
    assert select_disclosure([dict(a, report_end_date=date(2026, 6, 30)), q], DAY) is q
    assert select_disclosure([q, dict(q, observed_at='2026-11-01')], DAY) is q
    assert select_disclosure([future], DAY) is None


def test_full_precision_and_proxy():
    t = '0.123456789012345678901234'
    root = report('A', [], item('159525', t, 'FUND', 'CN'))
    rows = {'A': [root], '159525': [report('159525', [item('GOOG', t)])],
            'B': [report('B', [item('GOOG', '1')])]}
    with localcontext() as ctx:
        ctx.prec = 5
        result = project_portfolio([position('A'), dict(position('B'), is_proxy=True)], rows, DAY)
        ctx.prec = 60
        assert result['disclosed_coverage'] == D(t)**2 / 2
    assert result['proxy']['disclosed_coverage'] == D('.5')
    assert result['pairs'] == []
