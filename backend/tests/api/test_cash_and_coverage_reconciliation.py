from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.account_fixtures import post
from tests.database.test_cashflow_book import command
from tests.unit.test_liabilities import debt, state

CASH = '/api/v1/cash/reconciliation/'
TIMELINE = '/api/v1/finance/coverage/timeline/'


@pytest.fixture
def published(strategy_browser, strategy_owner):
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.assessment import calculate
    from pam.calculation.publication import publish
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion

    day = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    today = day.isoformat()
    for i, (kind, amount) in enumerate([('BASELINE', '1000'), ('EXPENSE', '20'), ('INCOME', '5')]):
        payload = command(kind, amount, as_of_date=today, generation=i, key=kind.lower())
        assert post(strategy_browser, '/api/v1/cash/events/', payload).status_code == 201
    budget = dict(month=today[:7], items=[dict(id='rent', name='Rent', amount_minor=10000,
                  expense_event_ids=[], calibrated_paid_minor=0, calibration_event_id=None)])
    value = state(as_of=today, salary_minor=0, include_bonds=False, expense_budget=budget,
                  liabilities=[debt(first_due=today, count=2, principal_minor=2**53+1)])
    response = post(strategy_browser, '/api/v1/finance/state/',
                    dict(payload=value, base_revision=None, base_generation=3), 'finance')
    assert response.status_code == 200, response.content
    owners = OwnerRegistry()
    capture = capture_inputs(owner_id=strategy_owner.pk, strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        owners=owners, valuation_date=day, valuation_at=datetime.now(timezone.utc), data_status='FRESH',
        calculation_closure_enabled=True, financial_state_enabled=True)
    publish(calculate(capture), owners=owners)
    return strategy_browser


def test_read_only_frozen_replay_and_pagination(published):
    original = published.get('/api/v1/finance/coverage/').json()
    cash = published.get('/api/v1/cash/').json()
    with CaptureQueriesContext(connection) as queries:
        for _ in range(2):
            timeline = published.get(TIMELINE).json()
            ledger = published.get(CASH, dict(filter='external', limit=1, offset=1)).json()
    writes = [q['sql'].split()[0] for q in queries if q['sql'].split()[0].upper() in
              ('INSERT', 'UPDATE', 'DELETE', 'REPLACE', 'CREATE', 'ALTER', 'DROP')]
    assert not writes
    for query in queries:
        assert not any(table in query['sql'].lower() for table in (
            'accounts_cashflowevent', 'accounts_financialstaterevision', 'accounts_dcadeductionrecord',
            'accounts_bondholdingrevision', 'accounts_cashpositionrevision'))
    for result in (timeline, ledger):
        for key in ('schema_version', 'run_id', 'strategy_version_id', 'data_generation', 'valuation_date'):
            assert result[key] == original[key] == cash[key]
    assert timeline['data']['forecast'] == original['data']['forecast']
    assert timeline['data']['forecast']['outstanding_principal_minor'] == str(2**53+1)
    trace = timeline['data']['timeline']
    assert trace['state'] == 'READY', trace
    assert trace['steps'][0]['intraday_after_payment_minor'] == 77500
    assert ledger['pagination'] == dict(limit=1, offset=1, count=2)
    row, = ledger['data']['events']
    assert (row['kind'], row['balance_before_minor'], row['balance_after_minor']) == ('INCOME', 98000, 98500)
    assert ledger['data']['cash_budget'] == cash['data']['cash_budget']
    assert ledger['data']['checks']['cash_bridge']['status'] == 'PASS'
    assert ledger['data']['checks']['salary']['status'] == 'NOT_APPLICABLE'
    assert ledger['data']['checks']['liabilities']['status'] == 'PASS'
    assert published.get(CASH+'?filter=all&offset=3').json()['data']['events'] == []
    assert published.get(CASH+'?filter=calibration').json()['pagination']['count'] == 1
    for category in ('debt', 'investment', 'dca'):
        assert published.get(CASH+'?filter='+category).json()['data']['events'] == []
    for query in ('filter=unknown', 'filter=all&filter=debt', 'offset=-1', 'limit=0', 'owner=1'):
        assert published.get(CASH+'?'+query).status_code == 400
    assert published.get(TIMELINE+'?limit=1').status_code == 400
    for path, before in (('/api/v1/finance/coverage/', original), ('/api/v1/cash/', cash)):
        after = published.get(path).json()
        assert after.pop('request_id') != before.pop('request_id')
        assert after == before


def test_mismatch_preserves_published_forecast(published, monkeypatch, strategy_owner):
    from pam.api.common import CurrentAssetReadContext
    from pam.core.transactions import read_transaction
    with read_transaction():
        ctx = CurrentAssetReadContext.load(strategy_owner.pk)
    ctx.assessment['financial']['payments'][0]['shortfall_minor'] = 123
    monkeypatch.setattr(CurrentAssetReadContext, 'load', staticmethod(lambda owner: ctx))
    data = published.get(TIMELINE).json()['data']
    assert data['forecast']['payments'][0]['shortfall_minor'] == 123
    assert data['timeline'] == dict(state='UNAVAILABLE', reason='FORECAST_MISMATCH', steps=[])


def test_legacy_snapshot_has_no_synthetic_ledger_or_forecast(asset_publication, asset_browser):
    cash = asset_browser.get(CASH).json()['data']
    assert not cash['events'] and cash['checks']['ledger']['status'] == 'UNKNOWN'
    assert cash['cash_bridge'] is None
    data = asset_browser.get(TIMELINE).json()['data']
    assert data['forecast'] == asset_browser.get('/api/v1/finance/coverage/').json()['data']['forecast']
    assert data['timeline']['state'] == 'UNAVAILABLE' and not data['timeline']['steps']


@pytest.mark.parametrize('path', [CASH, TIMELINE])
def test_owner_only(path, strategy_browser, monkeypatch):
    from pam.authentication import managed_accounts as managed
    from django.test import Client
    assert Client().get(path).status_code == 403
    monkeypatch.setattr(managed, 'enabled', lambda: True)
    monkeypatch.setattr(managed, 'role_for', lambda user: managed.ACCOUNT_ADMIN)
    assert strategy_browser.get(path).status_code == 403
