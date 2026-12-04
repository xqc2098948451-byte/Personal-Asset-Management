"""Owner-scoped history reads separate frozen original and selected corrected views."""
import json
import pytest
from django.db import connection
from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser, route
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report


def test_period_review_reconciles_frozen_thirty_yuan_in_transit(monkeypatch):
    from datetime import datetime, timezone
    from decimal import Decimal
    from types import SimpleNamespace
    from pam.history import period_review as module

    def publication(day, values):
        return dict(valuation_date=day, metrics=[dict(metric_key=key, state='EVALUATED', value=str(value))
            for key, value in values.items()])

    asset_values = {'allocation.equity': 400, 'allocation.bond': 300, 'allocation.gold': 100,
        'allocation.personal_total': 1000}
    opening = publication('2026-10-31', dict(asset_values, **{'cashflow.balance': 200, 'allocation.cash_total': 200,
        'allocation.pending_investment': 0, 'cashflow.pending_investment': 0}))
    closing = publication('2026-11-30', dict(asset_values, **{'cashflow.balance': 165, 'allocation.cash_total': 170,
        'allocation.pending_investment': 30, 'cashflow.pending_investment': 30}))
    prior = SimpleNamespace(payload=json.dumps({'publication': opening}), payload_hash='opening')
    monkeypatch.setattr(module.MonthlySnapshot.objects, 'filter', lambda **kwargs: SimpleNamespace(first=lambda: prior))
    monkeypatch.setattr(module, 'validate_snapshot_integrity', lambda *args, **kwargs: None)
    monkeypatch.setattr(module, 'frozen_inputs', lambda *args: None)
    result = module.period_review(SimpleNamespace(captured_at=datetime(2026, 12, 1, tzinfo=timezone.utc)),
        dict(period='2026-11', publication=closing), 1)
    assert result['pending_investment'] == dict(opening='0', closing='30', change='30')
    assert result['simulated_pending_investment']['closing'] == '30'
    assert result['cash_reconciliation']['closing'] == '5'
    assert (sum(Decimal(row['closing']) for row in result['assets']) + Decimal(result['pending_investment']['closing'])
            + Decimal(result['cash_reconciliation']['closing'])) == Decimal(result['totals']['gross']['closing'])


def test_history_list_and_detail_are_self_contained_and_write_free(history_api, history_browser):
    from pam.core.transactions import read_generation
    from pam.history.amendments import commit_snapshot_amendment
    from django.test.utils import CaptureQueriesContext
    e, browser = history_api, history_browser
    s = prepared(e)
    r = report(e).report
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    review = browser.get(route('SNAPSHOT', s.pk) + '?mode=ORIGINAL&review=1')
    assert review.status_code == 200
    review_data = review.json()['data']
    assert review_data['original']['payload'] is None and review_data['original']['payload_matches_effective'] is True
    assert review_data['effective'] == json.loads(s.payload)
    values = review_data['period_review']
    assert {asset['scope'] for asset in values['assets']} == {'equity', 'bond', 'gold', 'cash'}
    assert values['opening_hash'] is None and all(asset['change'] is None for asset in values['assets'])
    assert 'gross' in values['totals'] and 'net' in values['totals']
    assert values['liabilities'] is None
    assert values['daily_series'] == []
    assert review.json()['data']['original_hash'] == s.payload_hash
    generation = read_generation()
    with CaptureQueriesContext(connection) as queries:
        listing = browser.get('/api/v1/history/?limit=1')
        original = browser.get(route('SNAPSHOT', s.pk) + '?mode=ORIGINAL')
        corrected = browser.get(route('SNAPSHOT', s.pk))
        report_detail = browser.get(route('REPORT', r.pk))
    assert listing.status_code == original.status_code == corrected.status_code == report_detail.status_code == 200
    assert listing.json()['schema_version'] == 'history-read-v1'
    assert listing.json()['pagination'] == dict(limit=1, offset=0, count=2)
    data = corrected.json()['data']
    assert data['original_hash'] == s.payload_hash and data['effective_hash'] == a.corrected_payload_hash
    assert data['original']['payload'] == json.loads(s.payload)
    assert original.json()['data']['effective'] == json.loads(s.payload)
    assert original.json()['data']['original']['payload'] == json.loads(s.payload)
    assert data['effective']['accounts'][0]['data']['amount_minor'] == 120000
    assert data['integrity_status'] == 'VALID'
    assert data['calculation_reproduced'] is False
    assert report_detail.json()['data']['effective_hash'] == r.payload_hash
    assert report_detail.json()['data']['effective']['missing_periods']
    assert read_generation() == generation
    writes = [q['sql'] for q in queries if q['sql'].lstrip().split(' ', 1)[0].upper() in ('INSERT', 'UPDATE', 'DELETE', 'REPLACE')]
    assert writes and all('django_session' in sql for sql in writes)
    assert corrected['Cache-Control'] == 'no-store'


def test_report_review_reuses_frozen_computation_and_reads_current_period_series(history_api, history_browser, monkeypatch):
    from datetime import date
    import gzip
    from pam.history.models import DailyAssetSnapshot
    from pam.history import period_review

    e, browser = history_api, history_browser
    prepared(e)
    r = report(e, report_start_period='2026-10', report_end_period='2027-03').report
    path = route('REPORT', r.pk) + '?mode=ORIGINAL&review=1'
    first = browser.get(path)
    assert first.status_code == 200
    assert first.json()['data']['period_review']['daily_series'] == []
    monkeypatch.setattr(period_review, 'period_review', lambda *args, **kwargs: pytest.fail('review cache missed'))
    for day in [date(2026, 9, 30), date(2026, 10, 1), date(2027, 3, 31), date(2027, 4, 1)]:
        DailyAssetSnapshot.objects.create(owner=e['owner'], business_date=day, equity='123.456789123456789')
    second = browser.get(path, HTTP_ACCEPT_ENCODING='gzip')
    assert second.status_code == 200 and second['Content-Encoding'] == 'gzip'
    data = json.loads(gzip.decompress(second.content))['data']
    assert data['original']['payload_matches_effective'] is True
    assert data['effective'] == first.json()['data']['effective']
    assert [row['business_date'] for row in data['period_review']['daily_series']] == ['2026-10-01', '2027-03-31']
    assert data['period_review']['daily_series'][0]['equity'] == '123.456789123456789'


def test_list_projects_frozen_closing_metrics_for_snapshots_and_reports(history_api, history_browser):
    from pam.api.metrics import public_value
    from tests.history.helpers import historical_run, snapshot

    historical_run(history_api)
    frozen = snapshot(history_api).snapshot
    covered = report(history_api).report
    missing = report(history_api, report_start_period='2026-06', report_end_period='2026-11').report
    rows = {row['artifact_id']: row for row in history_browser.get('/api/v1/history/').json()['data']}
    publication = json.loads(frozen.payload)['publication']
    metrics = {m['metric_key']: public_value(m['value']) if m['state'] == 'EVALUATED' else None
               for m in publication['metrics']}
    for artifact in (frozen, covered):
        item = rows[str(artifact.pk)]
        assert item['valuation_date'] == publication['valuation_date']
        assert item['personal_total'] == metrics['allocation.personal_total']
        assert item['trend_metrics']['allocation.equity'] == metrics['allocation.equity']
        assert 'accounts' not in item and 'publication' not in item
    assert rows[str(missing.pk)]['valuation_date'] is None
    assert rows[str(missing.pk)]['trend_metrics'] == {}


def test_history_chain_order_and_stable_pagination(history_api, history_browser):
    from pam.history.amendments import commit_snapshot_amendment
    e, browser = history_api, history_browser
    s = prepared(e)
    chain = []
    for amount in (120000, 140000, 160000):
        p = fact_preview(e, s, amount=amount)
        chain.append(commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token))
    data = browser.get(route('SNAPSHOT', s.pk) + '?amendment_limit=1&amendment_offset=1').json()['data']
    assert [a['id'] for a in data['amendment_chain']] == [str(chain[1].pk)]
    assert data['amendment_chain'][0]['previous_amendment_id'] == str(chain[0].pk)
    report(e)
    all_rows = browser.get('/api/v1/history/').json()['data']
    paged = [browser.get(f'/api/v1/history/?limit=1&offset={i}').json()['data'][0] for i in range(2)]
    assert all_rows == paged


@pytest.mark.parametrize('query', ['limit=0', 'limit=101', 'offset=-1', 'mode=bad', 'limit=1&limit=2', 'path=/private'])
def test_history_list_rejects_invalid_query(history_api, history_browser, query):
    response = history_browser.get('/api/v1/history/?' + query)
    assert response.status_code == 400 and response.json()['code'] == 'INVALID_REQUEST'


def test_history_detail_missing_and_invalid_mode(history_api, history_browser):
    from uuid import uuid4
    assert history_browser.get(route('SNAPSHOT', uuid4())).status_code == 404
    s = prepared(history_api)
    assert history_browser.get(route('SNAPSHOT', s.pk) + '?mode=latest').status_code == 400
    assert history_browser.patch(route('SNAPSHOT', s.pk)).status_code in (403, 405)


def test_legal_market_gc_and_pruned_body_keep_history_integrity_valid(history_api, history_browser):
    from datetime import date
    from tests.collector.test_retention_foundation import add, NOW
    from tests.history.helpers import historical_run, snapshot
    from tests.history.test_snapshot_gc import supersede
    from pam.market.models import RetentionPin
    e, browser = history_api, history_browser
    nav = add(e, date(2020, 1, 2), '77')
    historical_run(e, observation_ids=(nav.pk,), data_status='STALE')
    s = snapshot(e).snapshot
    r = report(e).report
    before = [browser.get(route(kind, row.pk)).json()['data'] for kind, row in [('SNAPSHOT', s), ('REPORT', r)]]
    pins = RetentionPin.objects.count()
    supersede(e)
    assert e['service'].delete_observation(e['service'].candidate(nav.pk, NOW))
    assert e['service'].prune_body(e['service'].body_candidate(nav.evidence.body_id, NOW))
    assert e['m'].RawBody.objects.get(pk=nav.evidence.body_id).availability == 'PRUNED'
    for index, (kind, row) in enumerate([('SNAPSHOT', s), ('REPORT', r)]):
        result = browser.get(route(kind, row.pk))
        assert result.status_code == 200
        data = result.json()['data']
        assert data['integrity_status'] == 'VALID' and data['replay_availability'] == 'UNAVAILABLE'
        assert data['evidence_availability'] == 'UNAVAILABLE'
        assert data['original'] == before[index]['original'] and data['original_hash'] == before[index]['original_hash']
    assert RetentionPin.objects.count() <= pins


def test_history_report_exposes_original_multi_strategy_bindings(history_api, history_browser):
    from datetime import datetime, timezone
    from tests.history.helpers import snapshot
    from tests.history.test_reports import append_strategy
    e = history_api
    a = snapshot(e).snapshot
    append_strategy(e, datetime(2026, 11, 1, tzinfo=timezone.utc))
    b = snapshot(e, period='2026-11', clock=lambda: datetime(2026, 12, 6, tzinfo=timezone.utc)).snapshot
    r = report(e, report_start_period='2026-10', report_end_period='2027-03').report
    result = history_browser.get(route('REPORT', r.pk))
    assert result.status_code == 200
    bindings = result.json()['data']['strategy_bindings']
    assert bindings['2026-10'] == json.loads(a.payload)['strategy']
    assert bindings['2026-11'] == json.loads(b.payload)['strategy']
    assert bindings['2026-10'] != bindings['2026-11']


def test_period_movements_are_bound_to_owner_cutoff_and_confirmed_events(monkeypatch):
    from types import SimpleNamespace
    from pam.calculation.context import digest
    from pam.calculation.models import ValuationRun, json_text
    from pam.history.period_review import cash_movements, frozen_inputs

    def event(kind, day, minor):
        return dict(kind=kind, as_of_date=day, amount_minor=minor)

    events = [event('BASELINE', '2025-12-28', 10000), event('EXPENSE', '2025-12-31', 200),
              event('SALARY', '2026-01-02', 50000), event('EXPENSE', '2026-01-06', 2300),
              event('SIMULATED_INVESTMENT', '2026-01-06', 410),
              event('RECONCILE_INVESTMENT', '2026-01-08', 410),
              event('BALANCE_CHECK', '2026-01-10', 57000), event('EXPENSE', '2026-02-01', 670)]
    manifest = json_text({'cashflow': {'events': events}})
    run = SimpleNamespace(input_manifest=manifest, input_hash=digest(manifest))
    publication = {'run_id': 'frozen-run', 'input_hash': run.input_hash}

    def find_run(**binding):
        matched = binding == dict(owner_id=7, pk='frozen-run', input_hash=run.input_hash)
        return SimpleNamespace(only=lambda *fields: SimpleNamespace(first=lambda: run if matched else None))

    monkeypatch.setattr(ValuationRun.objects, 'filter', find_run)
    assert cash_movements(frozen_inputs(7, publication), '2025-12-31', '2026-01-31') == {
        'SALARY': '500.00', 'EXPENSE': '-23.00', 'INVESTMENT_BUY': '-4.10'}
    assert cash_movements(frozen_inputs(8, publication), '2025-12-31', '2026-01-31') is None
    assert cash_movements(frozen_inputs(7, publication), '2025-11-30', '2026-01-31') is None
    assert cash_movements(frozen_inputs(7, publication), '2026-01-12', '2026-01-31') == {}


def test_frozen_liability_details_distinguish_unknown_confirmed_empty_and_amounts():
    from pam.history.period_review import liability_details
    assert liability_details({}) is None
    def capture(confirmed, rows):
        return {'financial_state': {'payload': {'liabilities_confirmed': confirmed, 'liabilities': rows}}}
    assert liability_details(capture(False, [])) is None
    assert liability_details(capture(True, [])) == []
    debt = dict(name='合同', first_due='2026-06-30', paid_count=2, count=12, principal_minor=9007199254740993)
    assert liability_details(capture(True, [debt])) == [
        dict(name='合同',first_due='2026-06-30',paid=2,periods=12,principal='90071992547409.93')]
