from datetime import date
from decimal import Decimal as D, localcontext

import pytest

from pam.calculation.fund_portfolio_projection import project_portfolio, select_disclosure
from pam.market.fund_index_identity import resolve_fund_index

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


def test_same_june_end_different_report_type_keeps_direct_only():
    end = date(2026, 6, 30)
    root = dict(feeder(), report_end_date=end, report_type='FB010')
    etf = report('159525', [item('GOOG', '.5')], report_end_date=end, report_type='FB030')
    rows = {'016452': [root], '159525': [etf]}
    result = project_portfolio([position('016452')], rows, DAY)
    assert result['funds'][0]['coverage_kind'] == 'TARGET_UNAVAILABLE'
    assert result['unknown_weight'] == D('.99')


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


def test_seven_funds_preserve_raw_pairs_and_compress_us_indices():
    codes = ['007721', '050025', '000834', '015299', '016452', '025388', '999999']
    rows = {c: [report(c, [item('X', f'.{i}')])] for i, c in enumerate(codes, 1)}
    result = project_portfolio([position(c) for c in codes], rows, DAY)
    assert result['status'] == 'PARTIAL'
    assert result['disclosed_coverage'] == D('.4')
    stock, = result['look_through']
    assert stock['portfolio_weight'] == D('.4')
    assert [c['share_code'] for c in stock['contributions']] == codes
    assert result['pairs'] == [
        dict(fund_a=a, fund_b=b, same_parent=False, overlap_lower_bound=D(f'.{i}'))
        for i, a in enumerate(codes, 1) for b in codes[i:]]
    assert [g['member_codes'] for g in result['index_groups']] == [codes[2:5], codes[:2]]
    assert [f['share_code'] for f in result['ungrouped_funds']] == codes[5:]
    assert all(f['verification_status'] == 'UNVERIFIED' for f in result['ungrouped_funds'])
    pair, = result['index_pairs']
    with localcontext() as ctx:
        ctx.prec = 100
        assert pair == dict(index_a='NASDAQ100', index_b='SP500', overlap_lower_bound=D('.15'),
                            portfolio_common_exposure_lower_bound=D('.3') / 7,
                            common_securities=[dict(market='US', security_id='X')],
                            member_pair_count=6, member_pair_min=D('.1'), member_pair_max=D('.2'))


def test_fractional_minor_units_serialize_zero_exposure_without_exponent():
    import json
    from django.core.serializers.json import DjangoJSONEncoder

    codes = ['007721', '016452']
    positions = [position(c, D('1.000000')) for c in codes]
    rows = {c: [report(c, [item(c, '.5')])] for c in codes}
    result = project_portfolio(positions, rows, DAY)
    pair, = result['index_pairs']
    assert pair['portfolio_common_exposure_lower_bound'].as_tuple() == D(0).as_tuple()
    assert json.loads(json.dumps(pair, cls=DjangoJSONEncoder))['portfolio_common_exposure_lower_bound'] == '0'
    empty = project_portfolio(positions, {}, DAY)
    assert str(empty['disclosed_coverage']) == '0'
    assert [str(g['disclosed_coverage']) for g in empty['index_groups']] == ['0', '0']


def test_missing_member_value_and_proxy_isolation():
    codes = ['007721', '050025', '016452', '000834', '009051', '999999']
    positions = [dict(position(c, value), is_proxy=i >= 3)
                 for i, (c, value) in enumerate(zip(codes, [1, 3, 1, 2, 2, 1]))]
    rows = {c: [report(c, [item('X', '.8')])] for c in codes}
    rows['050025'][0]['published_at'] = '2026-11-01'
    with localcontext() as ctx:
        ctx.prec = 4
        result = project_portfolio(positions, rows, DAY)
    nasdaq, sp = result['index_groups']
    assert nasdaq['member_codes'] == ['016452']
    assert sp['market_value_minor'] == 4 and sp['unknown_weight'] == D('.8')
    assert sp['holdings'][0]['weight_of_nav'] == sp['disclosed_coverage'] == D('.2')
    pair, = result['index_pairs']
    assert pair['overlap_lower_bound'] == D('.2')
    assert pair['portfolio_common_exposure_lower_bound'] == D('.08')
    assert pair['member_pair_count'] == 1 and pair['member_pair_min'] == D('.8')
    assert result['ungrouped_funds'] == []
    proxy = result['proxy']
    assert [g['member_codes'] for g in proxy['index_groups']] == [['009051'], ['000834']]
    assert proxy['index_pairs'][0]['portfolio_common_exposure_lower_bound'] == D('.16')
    assert proxy['ungrouped_funds'][0]['share_code'] == '999999'


def test_dividend_identity_and_conflicting_bindings(monkeypatch):
    codes = ['009051', '012761']
    result = project_portfolio([position(c) for c in codes], {}, DAY)
    assert [(g['index_id'], g['index_name']) for g in result['index_groups']] == [
        ('000015', '上证红利'), ('000922', '中证红利')]
    assert result['index_pairs'][0]['overlap_lower_bound'] is None
    assert result['index_pairs'][0]['portfolio_common_exposure_lower_bound'] is None
    assert result['index_pairs'][0]['member_pair_min'] is None
    assert resolve_fund_index('025388')['reason'] == 'REVIEW_REQUIRED'
    assert resolve_fund_index('999999', '009051')['verification_status'] == 'UNVERIFIED'
    assert resolve_fund_index('009051', '012761')['verification_status'] == 'UNVERIFIED'
    monkeypatch.setattr('pam.market.fund_index_identity._us_shares',
                        lambda: {'007721': dict(parent_code='007721', target_index=['SP500', 'NASDAQ100'])})
    assert resolve_fund_index('007721')['verification_status'] == 'UNVERIFIED'


def test_archived_names_and_additive_issuer_view():
    holdings = [dict(item('00700', '.03', market='HK'), security_name='腾 讯\n控 股'),
                dict(item('AAPL', '.05'), security_name='APPLE   INC'),
                item('GOOG', '.01'), item('GOOGL', '.02'), item('BRK.A', '.03'), item('BRK.B', '.04')]

    def project(rows):
        return project_portfolio([position('000001')], {'000001': [report('000001', rows)]}, DAY)

    result = project(holdings)
    assert result['disclosed_coverage'] == D('.18')
    names = {r['security_id']: r.get('security_name') for r in result['look_through']}
    assert len(names) == 6 and names['00700'] == '腾讯控股' and names['AAPL'] == 'APPLE INC'
    assert result['issuer_groups'] == [
        dict(issuer_id='alphabet', issuer_name='Alphabet (GOOGL/GOOG)',
             share_classes=['GOOGL', 'GOOG'], portfolio_weight=D('.03')),
        dict(issuer_id='berkshire_hathaway', issuer_name='Berkshire Hathaway',
             share_classes=['BRK.A', 'BRK.B'], portfolio_weight=D('.07'))]
    assert project(holdings[:3])['issuer_groups'] == []
