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


def test_disabled_calendar_updates_do_not_query_calendar_tables(calendar_owner, monkeypatch):
    from pam.market import calendar_runtime
    module = api()
    monkeypatch.setattr(calendar_runtime, 'status', lambda: dict(enabled=False, epoch='OFFLINE_2026',
        cache_max_age_seconds=30, read_error=None, last_read_succeeded=True))
    monkeypatch.setattr(module, 'read_status', lambda at: pytest.fail('Disabled update must not read new tables'), raising=False)
    body = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    assert body['data']['updates']['status'] == 'DISABLED'
    assert body['data']['updates']['store'] is None


def test_calendar_api_reads_dynamic_coverage_and_exact_early_close(calendar_owner, monkeypatch):
    from dataclasses import replace
    from datetime import date, time
    module = api()
    legacy = module.CALENDARS['us_nyse']
    dynamic = replace(legacy, version='LIVE-VERIFIED-2027', coverage_end=date(2027, 12, 31),
        trading_dates=legacy.trading_dates | {date(2027, 1, 4)},
        early_closes=((date(2027, 1, 4), time(13)),),
        coverage_periods=((date(2026, 1, 1), date(2027, 12, 31)),))
    monkeypatch.setattr(module, 'get_calendar', lambda identifier:
        dynamic if identifier == 'us_nyse' else module.CALENDARS.get(identifier), raising=False)
    monkeypatch.setattr(module.timezone, 'now', lambda: datetime(2027, 1, 4, 17, tzinfo=timezone.utc))
    body = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    selected = next(row for group in body['data']['groups'] for row in group['calendars'] if row['identifier'] == 'us_nyse')
    assert selected['version'] == 'LIVE-VERIFIED-2027'
    assert selected['today'] == {'date': '2027-01-04', 'status': 'OPEN', 'reason': 'TRADING_DAY'}
    assert selected['coverage_periods'] == [{'start': '2026-01-01', 'end': '2027-12-31'}]
    assert selected['early_closes'] == [{'date': '2027-01-04', 'time': '13:00'}]
    assert selected['today_early_close'] == '13:00'
    uncovered = replace(dynamic, coverage_periods=())
    monkeypatch.setattr(module, 'get_calendar', lambda identifier:
        uncovered if identifier == 'us_nyse' else module.CALENDARS.get(identifier))
    response = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    unknown = next(row for group in response['data']['groups'] for row in group['calendars'] if row['identifier'] == 'us_nyse')
    assert unknown['today']['status'] == 'UNKNOWN'
    assert unknown['coverage_periods'] == []
    assert unknown['today_early_close'] is None


def test_calendar_update_read_failure_does_not_report_healthy(calendar_owner, monkeypatch):
    from pam.market import calendar_runtime
    module = api()
    monkeypatch.setattr(calendar_runtime, 'status', lambda: dict(enabled=True, epoch='verified-epoch',
        cache_max_age_seconds=30, read_error=None, last_read_succeeded=True))
    def failed(at):
        raise ValueError('synthetic unavailable original metadata')
    monkeypatch.setattr(module, 'read_status', failed, raising=False)
    body = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    assert body['data']['updates']['status'] == 'UNKNOWN'
    assert body['data']['updates']['reason'] == 'CALENDAR_STATUS_UNAVAILABLE'
    assert body['data']['updates']['store'] is None
    assert 'synthetic unavailable' not in json.dumps(body)


def test_calendar_update_exposes_unpublished_coverage_and_last_failure(calendar_owner, monkeypatch):
    from pam.market import calendar_runtime
    module = api()
    monkeypatch.setattr(calendar_runtime, 'status', lambda: dict(enabled=True, epoch='verified-epoch',
        cache_max_age_seconds=30, read_error=None, last_read_succeeded=True))
    stored = dict(revisions=[], checks=[dict(status='FAILED', reason='ANNUAL_INCOMPLETE')],
        last_check=None, last_activation=None,
        uncovered=[dict(calendar_id='us_nasdaq', year=2027, reason='ANNUAL_EVIDENCE_MISSING')])
    monkeypatch.setattr(module, 'read_status', lambda at: stored, raising=False)
    body = json.loads(module.calendar_metadata(request_for(calendar_owner)).content)
    assert body['data']['updates']['status'] == 'DEGRADED'
    assert body['data']['updates']['store']['uncovered'][0]['year'] == 2027
    assert body['data']['updates']['store']['checks'][0]['reason'] == 'ANNUAL_INCOMPLETE'
