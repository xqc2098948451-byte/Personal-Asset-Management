from datetime import date
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client
from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser
from tests.history.helpers import cash, historical_run, snapshot


def test_owner_ledger_and_performance(history_api, history_browser, monkeypatch):
    from pam.accounts.models import CashflowEvent
    from pam.api.performance import EXTERNAL
    from pam.history.models import DailyAssetSnapshot

    assert EXTERNAL == {'SALARY': 1, 'INCOME': 1, 'EXPENSE': -1}
    owner = history_api['owner']
    cash(history_api)
    other = get_user_model().objects.create(username='other')
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: owner)
    for user, total in [(owner, '100'), (other, '999')]:
        DailyAssetSnapshot.objects.create(owner=user, business_date=date(2025, 1, 1), total_assets=total)
    DailyAssetSnapshot.objects.create(owner=owner, business_date=date(2026, 1, 1), total_assets='135')
    for i, (user, kind, amount) in enumerate([(owner, 'INCOME', 1000), (owner, 'EXPENSE', 500),
            (owner, 'SALARY', 2000), (owner, 'BALANCE_CHECK', 8000), (other, 'INCOME', 9999)]):
        CashflowEvent.objects.create(owner=user, kind=kind, amount_minor=amount,
            as_of_date=date(2026, 1, 1), idempotency_key=str(uuid4()), request_hash='a'*64,
            published_generation=100+i)
    with CaptureQueriesContext(connection) as queries:
        response = history_browser.get('/api/v1/performance/?window=1Y')
        exported = history_browser.get('/api/v1/export/')
    assert response.status_code == exported.status_code == 200
    data = response.json()['data']
    assert data['twr']['value'] == data['annualized_mwr']['value'] == '0.1'
    assert data['max_drawdown']['value'] == '0'
    body = exported.json()
    assert body['performance_summary']['twr'] == data['twr']
    assert len(body['cashflow_events']) == 4 and body['cash_positions'][0]['amount_minor'] == '100000'
    assert not any(key in exported.content for key in (b'hash', b'idempotency', b'owner_id', b'manifest'))
    assert not any(q['sql'].startswith(('INSERT INTO "accounts_', 'UPDATE "accounts_', 'DELETE')) for q in queries)
    for window in ('1M', '3M', '6M', 'YTD', 'ALL'):
        assert history_browser.get('/api/v1/performance/?window=' + window).json()['data']['window'] == window


def test_empty_and_guards(history_api, history_browser):
    for path in ('/api/v1/export/', '/api/v1/performance/'):
        assert Client().get(path).status_code == 403
        assert history_browser.get(path + '?owner=2').status_code == 400
    assert history_browser.get('/api/v1/export/?scope=bad').status_code == 400
    assert history_browser.get('/api/v1/performance/?window=2Y').status_code == 400
    data = history_browser.get('/api/v1/performance/').json()['data']
    assert data['twr']['not_evaluated_reason'] == 'INSUFFICIENT_POINTS'
    assert data['max_drawdown']['value'] is None


def test_frozen_snapshot_and_current(history_api, history_browser):
    cash(history_api)
    run = historical_run(history_api)
    snapshot(history_api)
    body = history_browser.get('/api/v1/export/?scope=snapshots').json()
    assert 'cash_positions' not in body
    assert body['monthly_snapshots'][0]['period'] == '2026-10'
    assert 'payload' not in body['monthly_snapshots'][0]
    result = history_browser.get('/api/v1/performance/').json()
    assert result['run_id'] == str(run.pk)


def test_current_close_replaces_same_day_and_tracks_recovery(history_api, history_browser, monkeypatch):
    from pam.api.common import CurrentAssetReadContext
    from pam.history.models import DailyAssetSnapshot

    for day, value in enumerate(('100', '80', '70'), 1):
        DailyAssetSnapshot.objects.create(owner=history_api['owner'], business_date=date(2026, 1, day),
                                          total_assets=value)
    row = dict(state='EVALUATED', unit='CNY', value='100')
    ctx = CurrentAssetReadContext('run', 'strategy', 1, '2026-01-03', '2026-01-03', None,
                                  [], {}, {'allocation.personal_total': row}, {}, {})
    monkeypatch.setattr(CurrentAssetReadContext, 'load', lambda owner_id: ctx)
    data = history_browser.get('/api/v1/performance/').json()['data']
    assert data['max_drawdown']['value'] == '0.2'
    assert data['peak_date'] == '2026-01-01' and data['trough_date'] == '2026-01-02'
    assert data['recovery_date'] == '2026-01-03' and data['duration_days'] == 2
    row['state'] = 'NOT_EVALUATED'
    missing = history_browser.get('/api/v1/performance/').json()['data']
    assert missing['twr']['not_evaluated_reason'] == 'MISSING_VALUATION'
