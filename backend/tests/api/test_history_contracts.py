"""Owner-scoped history reads separate frozen original and selected corrected views."""
import json
import pytest
from django.db import connection
from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser, route
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report


def test_history_list_and_detail_are_self_contained_and_write_free(history_api, history_browser):
    from pam.core.transactions import read_generation
    from pam.history.amendments import commit_snapshot_amendment
    from django.test.utils import CaptureQueriesContext
    e, browser = history_api, history_browser
    s = prepared(e)
    r = report(e).report
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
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
    assert data['effective']['accounts'][0]['data']['amount_minor'] == 120000
    assert data['integrity_status'] == 'VALID'
    assert data['calculation_reproduced'] is False
    assert report_detail.json()['data']['effective_hash'] == r.payload_hash
    assert report_detail.json()['data']['effective']['missing_periods']
    assert read_generation() == generation
    writes = [q['sql'] for q in queries if q['sql'].lstrip().split(' ', 1)[0].upper() in ('INSERT', 'UPDATE', 'DELETE', 'REPLACE')]
    assert writes and all('django_session' in sql for sql in writes)
    assert corrected['Cache-Control'] == 'no-store'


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
