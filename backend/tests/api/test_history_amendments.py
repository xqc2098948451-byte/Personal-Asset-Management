"""Stateless preview/commit and durable exact response recovery."""
from copy import deepcopy
from datetime import timedelta
import pytest
from tests.api.history_helpers import (env, market_template, history_env, history_api, history_browser,
    post, route, browser_for)
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report
from tests.integration.test_history_amendment_idempotency import counts


def correction_request(e, s, **changes):
    p = fact_preview(e, s, amount=e['cash_revision'].amount_minor + 20000)
    import json
    return dict(base_latest_amendment_id=p.base_latest_amendment_id,
        corrections=json.loads(p.correction_input_manifest)['specs'], reason=p.reason,
        requires_recompute=False) | changes


def preview(browser, kind, identity, req):
    result = post(browser, route(kind, identity, 'preview'), req)
    assert result.status_code == 200, result.content
    return dict(correction_request=req, preview=result.json()['data'])


def commit(browser, kind, identity, body, key='test-key'):
    return post(browser, route(kind, identity, 'commit'), body, HTTP_IDEMPOTENCY_KEY=key)


def test_preview_is_write_free_and_commit_replays_original_after_chain_advances(history_api, history_browser):
    from django.test.utils import CaptureQueriesContext
    from django.db import connection
    e, browser = history_api, history_browser
    s = prepared(e)
    req = correction_request(e, s)
    with CaptureQueriesContext(connection) as queries:
        body = preview(browser, 'SNAPSHOT', s.pk, req)
    assert counts() == (0, 0, 0)
    writes = [q['sql'] for q in queries if q['sql'].lstrip().split(' ', 1)[0].upper() in ('INSERT', 'UPDATE', 'DELETE', 'REPLACE')]
    assert all('django_session' in sql for sql in writes)
    assert not {'proposed_corrected_payload', 'proposed_correction_manifest', 'correction_input_manifest'} & set(body['preview'])
    with CaptureQueriesContext(connection) as commit_queries:
        first = commit(browser, 'SNAPSHOT', s.pk, body)
    assert first.status_code == 201, first.content
    assert first.json()['replayed'] is False and counts() == (1, 1, 1)
    inserts = [q['sql'] for q in commit_queries if q['sql'].lstrip().upper().startswith('INSERT')]
    assert len(inserts) == 3
    for table in ('history_historycorrectionrun', 'history_snapshotamendment', 'core_apimutationreceipt'):
        assert sum(table in sql for sql in inserts) == 1
    changes = [q['sql'] for q in commit_queries if q['sql'].lstrip().upper().startswith(('UPDATE', 'DELETE', 'REPLACE'))]
    assert all('django_session' in sql for sql in changes)
    later = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    assert commit(browser, 'SNAPSHOT', s.pk, later, 'later-key').status_code == 201
    replay = commit(browser_for(e), 'SNAPSHOT', s.pk, body)
    assert replay.status_code == 200 and replay.json()['replayed'] is True
    assert replay.json()['data'] == first.json()['data'] and counts() == (2, 2, 2)
    conflict = commit(browser, 'SNAPSHOT', s.pk, later)
    assert conflict.status_code == 409 and conflict.json()['code'] == 'IDEMPOTENCY_CONFLICT'


def test_report_isolation_and_same_key_independent_mutation_kind(history_api, history_browser):
    e, browser = history_api, history_browser
    s = prepared(e)
    r = report(e).report
    frozen = browser.get(route('REPORT', r.pk)).json()['data']
    body = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    first = commit(browser, 'SNAPSHOT', s.pk, body)
    assert first.status_code == 201
    assert browser.get(route('REPORT', r.pk)).json()['data'] == frozen
    req = dict(base_latest_amendment_id=None, snapshot_amendment_ids=[first.json()['data']['id']],
        include_new_snapshots=False, reason='Explicit report correction', requires_recompute=False)
    rb = preview(browser, 'REPORT', r.pk, req)
    result = commit(browser, 'REPORT', r.pk, rb)
    assert result.status_code == 201 and result.json()['data']['artifact_id'] == str(r.pk)
    assert commit(browser, 'REPORT', r.pk, rb).json()['data'] == result.json()['data']
    assert counts() == (2, 1, 2)
    assert browser.get(route('REPORT', r.pk) + '?mode=ORIGINAL').json()['data']['effective_hash'] == r.payload_hash


def test_first_challenge_expiry_but_successful_replay_ignores_old_challenge(history_api, history_browser, monkeypatch):
    from pam.core.values import utc_now
    from pam.api import history_mutations
    e, browser = history_api, history_browser
    s = prepared(e)
    body = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    current = utc_now()
    monkeypatch.setattr(history_mutations, 'utc_now', lambda: current + timedelta(hours=1))
    expired = commit(browser, 'SNAPSHOT', s.pk, body)
    assert expired.status_code == 409 and expired.json()['code'] == 'PREVIEW_EXPIRED'
    assert counts() == (0, 0, 0)
    monkeypatch.setattr(history_mutations, 'utc_now', lambda: current)
    first = commit(browser, 'SNAPSHOT', s.pk, body)
    assert first.status_code == 201
    monkeypatch.setattr(history_mutations, 'utc_now', lambda: current + timedelta(hours=1))
    assert commit(browser_for(e), 'SNAPSHOT', s.pk, body).json()['data'] == first.json()['data']


def test_recompute_unavailable_and_stale_base_are_explicit(history_api, history_browser):
    e, browser = history_api, history_browser
    s = prepared(e)
    req = correction_request(e, s)
    body = preview(browser, 'SNAPSHOT', s.pk, req | dict(requires_recompute=True))
    assert body['preview']['status'] == 'RECOMPUTE_UNAVAILABLE'
    result = commit(browser, 'SNAPSHOT', s.pk, body)
    assert result.status_code == 409 and result.json()['code'] == 'RECOMPUTE_UNAVAILABLE'
    good = preview(browser, 'SNAPSHOT', s.pk, req)
    assert commit(browser, 'SNAPSHOT', s.pk, good).status_code == 201
    stale = post(browser, route('SNAPSHOT', s.pk, 'preview'), req)
    assert stale.status_code == 409 and stale.json()['code'] == 'AMENDMENT_CHAIN_CONFLICT'
    loser = commit(browser, 'SNAPSHOT', s.pk, good, 'different-key')
    assert loser.status_code == 409 and loser.json()['code'] == 'AMENDMENT_CHAIN_CONFLICT'


def test_receipt_cannot_resolve_current_latest_instead_of_original(history_api, history_browser):
    from django.db import connection
    from pam.core.models import ApiMutationReceipt
    e, browser = history_api, history_browser
    s = prepared(e)
    body = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    first = commit(browser, 'SNAPSHOT', s.pk, body)
    assert first.status_code == 201
    later = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    second = commit(browser, 'SNAPSHOT', s.pk, later, 'later')
    assert second.status_code == 201
    exact = second.json()['data']
    with connection.cursor() as cursor:
        cursor.execute('DROP TRIGGER core_api_receipt_no_update')
        cursor.execute('UPDATE core_apimutationreceipt SET result_id=%s,result_hash=%s WHERE idempotency_key=%s',
            [exact['id'].replace('-', ''), exact['manifest_hash'], 'test-key'])
    result = commit(browser, 'SNAPSHOT', s.pk, body)
    assert result.status_code == 503 and result.json()['code'] == 'INTEGRITY_FAILURE'
    assert counts() == (2, 2, 2)
