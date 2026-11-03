"""Owner-only public calendar metadata needs no holdings, capture, or source I/O."""
from datetime import datetime, timezone
import importlib.util
import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
import pytest


def api():
    assert importlib.util.find_spec('pam.api.calendars') is not None, 'Read-only calendar API is missing'
    from pam.api import calendars
    return calendars


@pytest.fixture
def calendar_owner(strategy_disk):
    return get_user_model().objects.create(username='owner')


def request_for(owner, method='get', path='/api/v1/calendars/'):
    request = getattr(RequestFactory(), method)(path)
    request.user = owner
    request.request_id = 'synthetic-calendar-read-test'
    return request


def test_three_groups_return_today_coverage_version_and_evidence_without_writes_or_source_io(calendar_owner, monkeypatch):
    module = api()
    monkeypatch.setattr('pam.market.nav_disclosure_policy.active', lambda: True)
    monkeypatch.setattr(module.timezone, 'now', lambda: datetime(2026, 2, 14, 4, tzinfo=timezone.utc))
    import socket
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: pytest.fail('Calendar GET must not fetch sources'))
    with CaptureQueriesContext(connection) as sql:
        response = module.calendar_metadata(request_for(calendar_owner))
    assert response.status_code == 200
    assert response['Cache-Control'] == 'no-store'
    body = json.loads(response.content)
    assert body['schema_version'] == 'trading-calendars-read-v1'
    assert body['request_id'] == 'synthetic-calendar-read-test'
    groups = {group['group']: group['calendars'] for group in body['data']['groups']}
    assert set(groups) == {'bond', 'us_index_funds', 'domestic_gold_low_vol'}
    bond = {calendar['identifier']: calendar for calendar in groups['bond']}
    assert bond['cn_interbank_bond']['today'] == {'date': '2026-02-14', 'status': 'OPEN', 'reason': 'TRADING_DAY'}
    assert bond['abc_counter_bond']['today']['status'] == 'CLOSED'
    assert bond['abc_counter_bond']['coverage'] == {'start': '2025-12-31', 'end': '2026-12-31'}
    assert bond['cn_interbank_bond']['version']
    evidence = bond['cn_interbank_bond']['evidence'][0]
    assert evidence['url'] == 'https://www.chinamoney.com.cn/chinese/rdgz/20251219/3254572.html'
    assert evidence['published_on'] == '2025-12-19' and evidence['reviewed_on'] == '2026-11-03'
    assert body['data']['nav_disclosure'] == {'status': 'NOT_ASSESSED', 'reason': 'DISABLED_BY_OWNER',
        'policy': 'nav-disclosure-not-assessed-v1'}
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE', 'REPLACE')) for q in sql)
    assert not any('accounts_' in q['sql'] or 'calculation_' in q['sql'] for q in sql)


def test_nontrial_calendar_metadata_preserves_unavailable_deadline_status(calendar_owner):
    body = json.loads(api().calendar_metadata(request_for(calendar_owner)).content)
    assert body['data']['nav_disclosure'] == {'status': 'UNKNOWN', 'reason': 'PER_FUND_DEADLINES_REQUIRED'}


def test_calendar_get_keeps_market_local_dates_and_fund_subscription_identity(calendar_owner, monkeypatch):
    module = api()
    monkeypatch.setattr(module.timezone, 'now', lambda: datetime(2026, 11, 4, 1, tzinfo=timezone.utc))
    body = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    calendars = {calendar['identifier']: calendar for group in body['data']['groups'] for calendar in group['calendars']}
    assert calendars['us_nasdaq']['today']['date'] == '2026-11-03'
    assert calendars['us_nasdaq']['timezone'] == 'America/New_York'
    assert calendars['fund_019172_subscription']['today']['date'] == '2026-11-04'
    assert calendars['fund_019172_subscription']['timezone'] == 'Asia/Shanghai'
    assert calendars['fund_019172_subscription']['fund_code'] == '019172'
    assert calendars['us_nasdaq']['purpose'] == 'MARKET'
    assert calendars['fund_019172_subscription']['purpose'] == 'SUBSCRIPTION'


def test_next_year_remains_unknown_in_read_only_calendar_metadata(calendar_owner, monkeypatch):
    module = api()
    monkeypatch.setattr(module.timezone, 'now', lambda: datetime(2027, 1, 4, 12, tzinfo=timezone.utc))
    body = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    for group in body['data']['groups']:
        assert all(calendar['today']['status'] == 'UNKNOWN' for calendar in group['calendars'])


def test_calendar_metadata_preserves_existing_owner_get_and_selector_boundaries(calendar_owner):
    view = api().calendar_metadata
    assert view(request_for(AnonymousUser())).status_code == 403
    response = view(request_for(calendar_owner, 'post'))
    assert response.status_code == 405 and response['Allow'] == 'GET'
    assert view(request_for(calendar_owner, path='/api/v1/calendars/?date=2027-01-04')).status_code == 400
    other = get_user_model().objects.create(username='not-owner')
    assert view(request_for(other)).status_code == 403
