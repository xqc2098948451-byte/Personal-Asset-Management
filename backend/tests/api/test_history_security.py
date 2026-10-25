"""Owner/session/CSRF, bounded typed input, challenge and durable replay security."""
from copy import deepcopy
import json
from time import time
from uuid import uuid4
import pytest
from django.test import Client
from tests.api.history_helpers import (env, market_template, history_env, history_api, history_browser,
    post, route, browser_for)
from tests.api.test_history_amendments import correction_request, preview, commit
from tests.history.test_amendments import prepared
from tests.integration.test_history_amendment_idempotency import counts


@pytest.mark.parametrize('key', ['', 'x'*129, 'é', 'with space', 'key,key', 'x\n', 'a/b', 'x%3A'])
def test_invalid_idempotency_keys_are_rejected_without_writes(history_api, history_browser, key):
    s = prepared(history_api)
    body = preview(history_browser, 'SNAPSHOT', s.pk, correction_request(history_api, s))
    result = commit(history_browser, 'SNAPSHOT', s.pk, body, key)
    assert result.status_code == 400 and result.json()['code'] == 'INVALID_IDEMPOTENCY_KEY'
    assert counts() == (0, 0, 0)


@pytest.mark.parametrize('key', ['x', 'x'*128])
def test_valid_key_bounds_and_missing_key(history_api, history_browser, key):
    s = prepared(history_api)
    body = preview(history_browser, 'SNAPSHOT', s.pk, correction_request(history_api, s))
    assert post(history_browser, route('SNAPSHOT', s.pk, 'commit'), body).json()['code'] == 'INVALID_IDEMPOTENCY_KEY'
    assert commit(history_browser, 'SNAPSHOT', s.pk, body, key).status_code == 201


@pytest.mark.parametrize('field,value', [('challenge', 'tampered'), ('domain_token', 'tampered'),
    ('preview_hash', 'a'*64), ('manifest_hash', 'a'*64), ('correction_input_hash', 'a'*64),
    ('corrected_payload_hash', 'a'*64)])
def test_first_execution_rejects_tampering(history_api, history_browser, field, value):
    s = prepared(history_api)
    body = preview(history_browser, 'SNAPSHOT', s.pk, correction_request(history_api, s))
    body['preview'][field] = value
    result = commit(history_browser, 'SNAPSHOT', s.pk, body)
    assert result.status_code == 409 and result.json()['code'] == 'INVALID_PREVIEW'
    assert counts() == (0, 0, 0)


def test_cross_session_first_commit_rejected_but_new_session_replay_allowed(history_api, history_browser):
    e, browser = history_api, history_browser
    s = prepared(e)
    body = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    other = browser_for(e)
    assert commit(other, 'SNAPSHOT', s.pk, body).json()['code'] == 'INVALID_PREVIEW'
    assert counts() == (0, 0, 0)
    first = commit(browser, 'SNAPSHOT', s.pk, body)
    assert first.status_code == 201
    # Transport signature spelling is excluded from semantic identity.
    body['preview']['challenge'] = 'old-challenge-no-longer-verifiable'
    body['preview']['domain_token'] = 'old-domain-token-no-longer-verifiable'
    replay = commit(other, 'SNAPSHOT', s.pk, body)
    assert replay.status_code == 200 and replay.json()['data'] == first.json()['data']
    assert counts() == (1, 1, 1)


def test_auth_csrf_expiry_and_foreign_owner_are_closed(history_api, history_browser):
    from django.contrib.auth import get_user_model
    e, browser = history_api, history_browser
    s = prepared(e)
    body = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    assert Client().get('/api/v1/history/').json()['code'] == 'AUTH_REQUIRED'
    no_csrf = browser.post(route('SNAPSHOT', s.pk, 'commit'), body, content_type='application/json', HTTP_IDEMPOTENCY_KEY='x')
    assert no_csrf.status_code == 403 and no_csrf.json()['code'] == 'CSRF_FAILED'
    session = browser.session
    session['_pam_last_seen'] = time() - 86400
    session.save()
    expired = commit(browser, 'SNAPSHOT', s.pk, body)
    assert expired.status_code == 403 and expired.json()['code'] == 'SESSION_EXPIRED'
    assert commit(browser_for(e), 'SNAPSHOT', s.pk, body).json()['code'] == 'INVALID_PREVIEW'
    # Issue a new challenge in a currently valid session, then prove another
    # owner cannot learn or replay the durable successful receipt.
    valid = browser_for(e)
    fresh = preview(valid, 'SNAPSHOT', s.pk, body['correction_request'])
    assert commit(valid, 'SNAPSHOT', s.pk, fresh).status_code == 201
    other = get_user_model().objects.create(username='foreign-owner')
    foreign = browser_for(e | dict(owner=other))
    denied = commit(foreign, 'SNAPSHOT', s.pk, body)
    assert denied.status_code == 403 and denied.json()['code'] == 'OWNER_REQUIRED'
    assert counts() == (1, 1, 1)


@pytest.mark.parametrize('raw', ['{"reason":"a","reason":"b"}', '{"x":NaN}', '{"x":Infinity}',
    '{"x":-Infinity}', '{"x":1e999}', '['*1100 + '0' + ']'*1100, '{"path":"' + 'x'*33000 + '"}'],
    ids=['duplicate', 'nan', 'infinity', 'negative-infinity', 'overflow-exponent', 'deep', 'oversize'])
def test_malformed_or_unbounded_json_rejected(history_api, history_browser, raw):
    s = prepared(history_api)
    result = post(history_browser, route('SNAPSHOT', s.pk, 'preview'), raw)
    assert result.status_code == 400 and result.json()['code'] == 'INVALID_REQUEST'
    assert counts() == (0, 0, 0)


def test_nonfinite_nested_commit_semantics_is_invalid_request(history_api, history_browser):
    s = prepared(history_api)
    body = preview(history_browser, 'SNAPSHOT', s.pk, correction_request(history_api, s))
    body['preview']['original_strategy_bindings'] = dict(invalid='EXPONENT_MARKER')
    raw = json.dumps(body).replace('"EXPONENT_MARKER"', '1e999')
    result = commit(history_browser, 'SNAPSHOT', s.pk, raw)
    assert result.status_code == 400 and result.json()['code'] == 'INVALID_REQUEST'


@pytest.mark.parametrize('number', ['1.5', '1e2', '-0.0'])
def test_finite_float_semantics_are_rejected_before_mutation(history_api, history_browser, number):
    s = prepared(history_api)
    body = preview(history_browser, 'SNAPSHOT', s.pk, correction_request(history_api, s))
    body['preview']['original_strategy_bindings'] = dict(invalid='FLOAT_MARKER')
    raw = json.dumps(body).replace('"FLOAT_MARKER"', number)
    result = commit(history_browser, 'SNAPSHOT', s.pk, raw)
    assert result.status_code == 400 and result.json()['code'] == 'INVALID_REQUEST'
    assert counts() == (0, 0, 0)


def test_size_bounded_deep_preview_returns_safe_json_error(history_api, history_browser):
    s = prepared(history_api)
    payload = preview(history_browser, 'SNAPSHOT', s.pk, correction_request(history_api, s))
    payload['preview']['original_strategy_bindings'] = 'DEPTH_MARKER'
    template = json.dumps(payload)
    history_browser.raise_request_exception = False
    for depth in (64, 800, 900, 920, 940, 960, 970, 980, 990, 1000):
        nested = '{"x":' * depth + '0' + '}' * depth
        raw = template.replace('"DEPTH_MARKER"', nested)
        result = commit(history_browser, 'SNAPSHOT', s.pk, raw)
        assert result.status_code in (400, 409), (depth, result.status_code)
        assert result.json()['code'] in ('INVALID_REQUEST', 'INVALID_PREVIEW')
    assert counts() == (0, 0, 0)


def test_route_request_mismatch_and_no_generic_input(history_api, history_browser):
    e, browser = history_api, history_browser
    s = prepared(e)
    req = correction_request(e, s)
    body = preview(browser, 'SNAPSHOT', s.pk, req)
    assert commit(browser, 'SNAPSHOT', uuid4(), body).status_code == 400
    for extra in ('url', 'path', 'upload', 'corrected_payload', 'owner_id'):
        bad = post(browser, route('SNAPSHOT', s.pk, 'preview'), req | {extra: 'forbidden'})
        assert bad.status_code == 400
    for method in ('put', 'patch', 'delete'):
        result = getattr(browser, method)(route('SNAPSHOT', s.pk), {}, content_type='application/json',
            HTTP_X_CSRFTOKEN=browser.cookies['csrftoken'].value)
        assert result.status_code == 405
    for suffix in ('restore/', 'upload/', 'replay/pin/', 'evidence/release/'):
        assert browser.get(route('SNAPSHOT', s.pk) + suffix).status_code == 404
    assert counts() == (0, 0, 0)


def test_same_kind_cross_artifact_key_conflicts(history_api, history_browser):
    from tests.history.test_reports import report
    e, browser = history_api, history_browser
    s = prepared(e)
    a = report(e).report
    b = report(e, report_kind='ANNUAL', report_start_period='2025-11', report_end_period='2026-10').report
    body = preview(browser, 'SNAPSHOT', s.pk, correction_request(e, s))
    first = commit(browser, 'SNAPSHOT', s.pk, body)
    assert first.status_code == 201
    req = dict(base_latest_amendment_id=None, snapshot_amendment_ids=[first.json()['data']['id']], include_new_snapshots=False,
        reason='Explicit derived correction', requires_recompute=False)
    left = preview(browser, 'REPORT', a.pk, req)
    right = preview(browser, 'REPORT', b.pk, req)
    assert commit(browser, 'REPORT', a.pk, left).status_code == 201
    result = commit(browser, 'REPORT', b.pk, right)
    assert result.status_code == 409 and result.json()['code'] == 'IDEMPOTENCY_CONFLICT'
