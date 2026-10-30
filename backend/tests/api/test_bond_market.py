from time import time
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.db import connection

from tests.collector.test_retention_foundation import market_template, env
from tests.collector.test_bond_contracts import publish, NOW
from pam.jobs.models import JobDefinition, JobRun

URL = '/api/v1/bonds/market-data/'


@pytest.fixture
def browser(env, settings):
    settings.ALLOWED_HOSTS = ['testserver']
    owner = get_user_model().objects.create(username='owner')
    client = Client()
    client.force_login(owner)
    session = client.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    return client


def test_dated_public_facts_without_holdings_or_valuation(env, browser, monkeypatch):
    _, row = publish(env)
    import socket
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: pytest.fail('GET must not fetch sources'))
    with CaptureQueriesContext(connection) as sql:
        response = browser.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert body['schema_version'] == 'bond-market-read-v1'
    assert response['Cache-Control'] == 'no-store'
    assert body['data']['quote_count'] == 0
    fact = body['data']['contracts'][0]
    assert fact['instrument_code'] == row.code
    assert fact['document_date'] == '2026-10-13'
    assert fact['fields']['票面利率/浮动债首次票面利率(%)'] == '2.50'
    assert fact['effectivity'] == 'DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN'
    assert fact['status'] == 'PARTIAL_DATED_FACT_REVISION'
    assert fact['source_url'].startswith('https://')
    assert fact['fetched_at'] == NOW.isoformat()
    assert 'run_id' not in body and 'ytm' not in fact
    # Existing authentication middleware renews only the session's last-seen.
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE'))
                   and 'django_session' not in q['sql'] for q in sql)
    assert not any('accounts_' in q['sql'] or 'calculation_' in q['sql'] for q in sql)


def test_failure_metadata_and_previous_success_are_separate(env, browser, monkeypatch):
    publish(env)
    job = JobDefinition.objects.create(job_key='bond-quote-refresh', handler_key='bond-quote-refresh',
        start_at=NOW, interval_seconds=3600, last_success_at=NOW)
    JobRun.objects.create(definition=job, scheduled_slot=NOW, config_version=1,
        status='FAILED', started_at=NOW, finished_at=NOW, error_category='SOURCE_CAPTURE_FAILED')
    JobRun.objects.create(definition=job, scheduled_slot=NOW + timedelta(hours=1), config_version=1,
        status='SKIPPED', finished_at=NOW + timedelta(hours=1), error_category='SKIPPED_CALENDAR')
    from pam.api import bond_market
    monkeypatch.setattr(bond_market, '_report', lambda source: dict(status='FAILED',
        attempted_at=NOW.isoformat(), checked_at=NOW.isoformat(), reason='SOURCE_CAPTURE_FAILED'))
    data = browser.get(URL).json()['data']
    assert len(data['contracts']) == 1
    assert data['sources'][0]['status'] == 'FAILED'
    assert data['sources'][0]['job_status'] == 'SKIPPED'
    assert data['sources'][0]['last_success_at'] == NOW.isoformat()
    assert data['sources'][0]['error_category'] == 'SOURCE_CAPTURE_FAILED'


def test_unverifiable_report_does_not_hide_accepted_disclosures(env, browser, monkeypatch):
    from pam.api import bond_market
    from django.core.exceptions import ValidationError
    publish(env)
    def invalid(source):
        raise ValidationError('Referenced evidence unavailable')
    monkeypatch.setattr(bond_market, '_report', invalid)
    data = browser.get(URL).json()['data']
    assert len(data['contracts']) == 1
    assert data['sources'][0]['status'] == 'UNKNOWN'
    assert data['sources'][0]['error_category'] == 'COLLECTION_REPORT_UNAVAILABLE'


def test_conflicting_dated_facts_not_arbitrarily_selected(env, browser):
    publish(env, coupon='2.50'); publish(env, coupon='2.60')
    fact = browser.get(URL).json()['data']['contracts'][0]
    assert fact['status'] == 'CONFLICT' and fact['fields'] == {}
    assert fact['reason'] == 'FIELD_CONFLICT'


def test_public_data_still_owner_only_get_only(env, browser):
    assert Client().get(URL).status_code == 403
    assert browser.post(URL, {}, content_type='application/json').status_code in (403, 405)
    assert browser.get(URL + '?arbitrary=1').status_code == 400
    other = get_user_model().objects.create(username='not-owner')
    browser.force_login(other)
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time(); session.save()
    assert browser.get(URL).status_code == 403
