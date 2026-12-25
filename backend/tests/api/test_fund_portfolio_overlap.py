from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from pam.api.common import CurrentAssetReadContext
from pam.market.fund_portfolio_collection import Disclosure
from pam.market.fund_portfolio_resolver import Candidate
from pam.market.fund_portfolio_transport import DocumentRequest
from pam.market.models import FundPortfolioAttempt, FundPortfolioResult
from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser, post
from tests.assessment_fixtures import fund
from tests.market.test_fund_portfolio_store import AT, seed, sample, store

POST = '/api/v1/equity/overlap/'
GET = '/api/v1/equity/portfolio-disclosures/'


def publish_target(e):
    ev = store.archive_body(e['store'], e['owners'], 'document', b'%PDF-ETF',
                            at=AT, write_guard=lambda: None)
    candidate = Candidate('159525', 'FB030', date(2026, 10, 21), DocumentRequest('3'), '2026年第3季度报告')
    return store.publish(Disclosure('159525', candidate, ev.body_id, sample('159525', False)),
                         ev, write_guard=lambda: None)


def both(browser):
    with CaptureQueriesContext(connection) as queries:
        responses = [post(browser, POST, {}), browser.get(GET)]
    assert not any(q['sql'].lstrip().upper().startswith(('UPDATE', 'INSERT', 'DELETE')) for q in queries)
    assert all(response.status_code == 200 for response in responses)
    assert responses[0]['Cache-Control'] == 'no-store'
    data = responses[0].json()['data']
    cacheable = (data['run_id'] and not data.get('reason') and not data.get('owner_lookup_reason')
                 and data['status'] != 'MANUAL_REVIEW_REQUIRED')
    expected = 'private, no-cache, must-revalidate' if cacheable else 'no-store'
    assert responses[1]['Cache-Control'] == expected
    assert data == responses[1].json()['data']
    return data


def test_pending_before_valuation(asset_browser, asset_env):
    fund(asset_env, code='016453')
    data = both(asset_browser)
    assert data['status'] == 'DISCLOSURES_MISSING'
    pending, = data['pending_holdings']
    assert pending['share_code'] == '016453' and pending['valuation_pending'] and pending['collection_pending']
    seed(asset_env)
    attempt = FundPortfolioAttempt.objects.create(request_key='159525/FB030/20260930', slot_at=AT, claimed_at=AT)
    FundPortfolioResult.objects.create(attempt=attempt, completed_at=AT, reason='PORTFOLIO_TIMEOUT', status='FAILED')
    pending, = both(asset_browser)['pending_holdings']
    assert pending['last_collection_reason'] == 'PORTFOLIO_TIMEOUT'
    assert pending['coverage_kind'] == 'TARGET_UNAVAILABLE'
    publish_target(asset_env)
    data = both(asset_browser)
    pending, = data['pending_holdings']
    assert pending['valuation_pending'] and not pending['collection_pending']
    assert data['disclosures'][0]['target_disclosure']['report_end_date'] == '2026-09-30'
    assert not data['look_through']


def context(monkeypatch, values):
    accounts, metrics = [], {}
    for code, units, value in values:
        accounts.append(dict(entity=dict(id=code, module='equity', fund_code=code),
                             data=dict(units_scaled=units), reference=dict(entity_type='holding_revision', id=code)))
        metrics[f'fund.{code}.market_value'] = dict(state='EVALUATED' if value else 'NOT_EVALUATED',
                                                    unit='CNY', value=value)
    ctx = SimpleNamespace(manifest=dict(accounts=accounts), metrics=metrics,
                          valuation_date='2026-10-31', run_id='test')
    monkeypatch.setattr(CurrentAssetReadContext, 'load', lambda owner: ctx)


def test_auto_projection(asset_browser, asset_env, monkeypatch):
    seed(asset_env)
    publish_target(asset_env)
    context(monkeypatch, [('016452', 1, '1.001'), ('016453', 2, '2.002'),
                          ('000001', 2, '3.003'), ('000002', 0, None)])
    fund(asset_env, code='000003')
    monkeypatch.setattr('socket.socket.connect', lambda *args: pytest.fail('network access'))
    data = both(asset_browser)
    assert data['mode'] == 'AUTO' and data['status'] == 'PARTIAL'
    assert Decimal(data['denominator_minor']) == Decimal('600.6')
    assert Decimal(data['disclosed_coverage']) == Decimal('.0057')
    assert data['pairs'][0]['same_parent']
    group, = data['index_groups']
    assert group['member_codes'] == ['016452', '016453']
    assert group['index_name'] == '纳斯达克100指数'
    assert data['index_pairs'] == []
    assert data['ungrouped_funds'][0]['share_code'] == '000001'
    identity = next(d['index_identity'] for d in data['disclosures'] if d['share_code'] == '016453')
    assert identity == data['funds'][1]['index_identity'] == dict(
        index_id='NASDAQ100', index_name='纳斯达克100指数', verification_status='VERIFIED', reason=None)
    assert data['look_through'][0]['security_id'] == 'NVDA'
    assert len(data['look_through'][0]['contributions']) == 2
    missing = data['funds'][2]
    assert missing['disclosed_coverage'] == '0' and missing['unknown_weight'] == '1'
    assert [p['share_code'] for p in data['pending_holdings']] == ['000001', '000003']
    for body in ({'funds': []}, {'direct_holdings': []}):
        assert post(asset_browser, POST, body).json()['data']['mode'] == 'MANUAL'
    manual = dict(fund_code='A', parent_fund_code='P', holdings=[], portfolio_weight='1',
                  published_at='2026-10-20', report_end_date='2026-09-30')
    assert post(asset_browser, POST, dict(funds=[manual])).json()['data']['reason'] == 'FOF_ALLOCATION_UNVERIFIED'


def test_auto_cross_index_and_manual_preview(asset_browser, monkeypatch):
    context(monkeypatch, [(c, 1, '1') for c in ('007721', '016452', '025388')])
    data = both(asset_browser)
    assert data['status'] == 'DISCLOSURES_MISSING'
    assert data['ungrouped_funds'][0]['reason'] == 'REVIEW_REQUIRED'
    pair, = data['index_pairs']
    assert pair['member_pair_count'] == 0 and pair['member_pair_max'] is None
    assert pair['overlap_lower_bound'] is None and pair['portfolio_common_exposure_lower_bound'] is None
    funds = [dict(fund_code=c, holdings=[dict(market='US', security_id='X', weight_of_nav='1')],
                  portfolio_weight='.5', published_at='2026-10-20', report_end_date='2026-09-30')
             for c in ('007721', '016452')]
    preview = post(asset_browser, POST, dict(funds=funds)).json()['data']
    assert preview['mode'] == 'MANUAL' and len(preview['pairs']) == 1
    assert {'index_groups', 'index_pairs', 'ungrouped_funds'}.isdisjoint(preview)


def test_missing_metric_fails_closed(history_browser, monkeypatch):
    context(monkeypatch, [('016452', 1, '1'), ('016453', 1, None)])
    data = both(history_browser)
    assert data['status'] == 'MANUAL_REVIEW_REQUIRED' and data['disclosed_coverage'] is None
    assert data['reason'] == 'MARKET_VALUE_UNAVAILABLE'
    response = history_browser.get(GET, HTTP_IF_NONE_MATCH='*')
    assert response.status_code == 200 and not response.has_header('ETag')
    assert 'no-store' in response['Cache-Control']


@pytest.mark.parametrize('failure', [
    dict(status='MANUAL_REVIEW_REQUIRED'), dict(reason='MARKET_VALUE_UNAVAILABLE'),
    dict(owner_lookup_reason='OWNER_UNAVAILABLE'),
])
def test_disclosure_errors_never_cache(asset_browser, monkeypatch, failure):
    data = dict(owner_valuation_date=None, run_id='run', status='READY')
    monkeypatch.setattr('pam.api.equity.owner_portfolio', lambda *args: data)
    tag = asset_browser.get(GET)['ETag']
    data.update(failure)
    response = asset_browser.get(GET, HTTP_IF_NONE_MATCH=tag)
    assert response.status_code == 200 and not response.has_header('ETag')
    assert 'no-store' in response['Cache-Control']


def test_frozen_owner_run(asset_publication, asset_browser, monkeypatch):
    from pam.api.fund_portfolio_read import owner_portfolio
    from django.utils import timezone

    expected = both(asset_browser)
    assert Decimal(expected['denominator_minor']) == 100000
    previous = asset_browser.get(GET)['ETag']
    fund(asset_publication, code='016453')
    changed = asset_browser.get(GET, HTTP_IF_NONE_MATCH=previous)
    assert changed.status_code == 200 and changed['ETag'] != previous
    assert both(asset_browser)['pending_holdings'] != expected['pending_holdings']
    monkeypatch.setattr(CurrentAssetReadContext, 'load', lambda owner: pytest.fail('current context'))
    monkeypatch.setattr('pam.api.fund_portfolio_read.held_equity_share_codes',
                        lambda **kw: pytest.fail('current accounts'))
    day = dict(valuation_date='2026-10-12')
    foreign = owner_portfolio(asset_publication['owner'].pk + 1, date(2026, 10, 12), timezone.now())
    assert foreign['reason'] == 'HISTORICAL_VALUATION_UNAVAILABLE'
    assert foreign['run_id'] is None
    for response in (post(asset_browser, POST, day), asset_browser.get(GET, day)):
        data = response.json()['data']
        assert data['run_id'] == expected['run_id']
        assert data['owner_fund_codes'] == ['X']
        assert data['denominator_minor'] == expected['denominator_minor']
    unavailable = post(asset_browser, POST, dict(valuation_date='2026-10-11')).json()['data']
    assert unavailable['reason'] == 'HISTORICAL_VALUATION_UNAVAILABLE'
    assert not unavailable['owner_fund_codes']
    assert asset_browser.get(GET, dict(valuation_date='2999-01-01')).status_code == 400


def test_confirmed_deductions_and_exclusions(history_browser, monkeypatch):
    ctx = SimpleNamespace(run_id='run', valuation_date='2026-10-31', metrics={
        'fund.a.market_value': dict(state='EVALUATED', value='0.001', unit='CNY'),
        'fund.b.market_value': dict(state='EVALUATED', value='0.002', unit='CNY')})
    def account(identity, **changes):
        return dict(reference=dict(entity_type='holding_revision', id=identity),
                    entity=dict(id=identity, fund_code=identity, module='equity', **changes),
                    data=dict(units_scaled=0 if identity == 'a' else 1))
    effects = dict(a=dict(module='equity', manual_holding=True, units_micro=1),
                   b=dict(module='equity', manual_holding=False, confirmed_ref=dict(id='b'),
                          fund_code='b', units_micro=1))
    ctx.manifest = dict(accounts=[account('a'), account('c', archived_at='2026-01-01'),
                                  account('d', currency='USD')], dca_deduction_effects=dict(funds=effects))
    monkeypatch.setattr(CurrentAssetReadContext, 'load', lambda owner: ctx)
    data = both(history_browser)
    assert data['owner_fund_codes'] == ['a', 'b']
    assert Decimal(data['denominator_minor']) == Decimal('.3')
    assert data['unknown_weight'] == '1'


def test_disclosure_validator_binds_run_date_and_session(asset_browser, asset_publication):
    first = asset_browser.get(GET)
    tag = first['ETag']
    assert tag.startswith('W/"') and 'Cookie' in first['Vary']
    session = asset_browser.session
    session['_pam_started_at'] -= 45
    session['_pam_last_seen'] -= 45
    session.save()
    with CaptureQueriesContext(connection) as queries:
        cached = asset_browser.get(GET, HTTP_IF_NONE_MATCH=tag[2:])
    assert not any(q['sql'].lstrip().upper().startswith(('UPDATE', 'INSERT', 'DELETE')) for q in queries)
    assert asset_browser.session['_pam_last_seen'] == session['_pam_last_seen']
    assert asset_browser.get(GET, HTTP_IF_NONE_MATCH='*').status_code == 200
    assert cached.status_code == 304 and not cached.content
    assert cached['ETag'] == tag and 'Cookie' in cached['Vary']
    assert cached['Cache-Control'] == 'private, no-cache, must-revalidate'
    for query in ('?valuation_date=invalid', '?valuation_date=2999-01-01', '?other=1'):
        assert asset_browser.get(GET + query, HTTP_IF_NONE_MATCH=tag).status_code == 400
    missing = asset_browser.get(GET + '?valuation_date=2026-10-11', HTTP_IF_NONE_MATCH=tag)
    assert missing.status_code == 200 and not missing.has_header('ETag')
    session = asset_browser.session
    session.cycle_key()
    asset_browser.cookies['sessionid'] = session.session_key
    rotated = asset_browser.get(GET, HTTP_IF_NONE_MATCH=tag)
    assert rotated.status_code == 200 and rotated['ETag'] != tag
