from datetime import date, datetime, timezone
from copy import deepcopy

import pytest

from tests.account_fixtures import post
from tests.unit.test_liabilities import state, debt


def test_personal_state_is_cas_idempotent_owner_only_and_never_changes_cash(strategy_browser,strategy_owner):
    from pam.accounts.models import CashflowEvent, FinancialStateRevision
    from pam.core.transactions import read_generation
    value=dict(payload=state(liabilities=[debt()]),base_revision=None,base_generation=read_generation())
    response=post(strategy_browser,'/api/v1/finance/state/',value,'finance-1')
    assert response.status_code==200,response.content
    saved=response.json()['data']
    assert saved['payload']==value['payload'] and saved['id']
    assert CashflowEvent.objects.count()==0
    assert post(strategy_browser,'/api/v1/finance/state/',value,'finance-1').json()['data']['id']==saved['id']
    assert FinancialStateRevision.objects.count()==1
    stale = post(strategy_browser, '/api/v1/finance/state/', value, 'finance-other')
    assert stale.status_code == 409 and stale.json()['code'] == 'STALE_FINANCIAL_REVISION'
    assert stale.json()['details'] == {'field': 'base_revision'}
    bad=deepcopy(value);bad['payload']['salary_minor']+=1
    assert post(strategy_browser,'/api/v1/finance/state/',bad,'finance-1').status_code==409
    invalid = post(strategy_browser, '/api/v1/finance/state/',
        dict(value, payload=dict(value['payload'], salary_minor='untrusted-input')), 'invalid-salary')
    assert invalid.status_code == 400 and invalid.json()['code'] == 'INVALID_FINANCIAL_STATE'
    assert invalid.json()['details'] == {'field': 'salary_minor'}
    assert b'untrusted-input' not in invalid.content
    strategy_browser.logout()
    assert strategy_browser.get('/api/v1/finance/state/').status_code==403


def test_financial_state_capture_is_opt_in_and_immutable_at_valuation_cutoff(strategy_owner):
    from pam.accounts.financial_state import save_financial_state
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.liabilities import POLICY as LIABILITY_FORECAST_POLICY
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from pam.core.transactions import read_generation
    row=save_financial_state(strategy_owner,state(),None,read_generation(),'test-state')
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,owners=OwnerRegistry(),valuation_date=date(2026,11,8),
        valuation_at=datetime.now(timezone.utc),financial_state_enabled=True,data_status='FRESH')
    import json
    p=json.loads(capture.manifest)
    assert p['financial_state']['id']==str(row.pk)
    assert p['financial_state_policy']=='PERSONAL_FINANCIAL_STATE_V1'
    assert p['liability_forecast_policy'] == LIABILITY_FORECAST_POLICY
    assert any(r['$ref']['id']==str(row.pk) for r in json.loads(capture.context_manifest)['account_revision_refs'])


def test_real_coupon_capture_and_archive_bind_the_settled_bond_code(strategy_owner,strategy_browser):
    from tests.api.test_investment_settlement import baseline,trade
    from tests.account_fixtures import commit_body,money
    from pam.calculation.inputs import capture_inputs
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from pam.backup import split_contract
    from pam.backup.financial_state import validate_financial_state
    from pam.backup.restore import RestoreInvalid
    from django.db import connection
    import json,pytest,sqlite3
    baseline(strategy_owner)
    buying=trade(module='bond',instrument_code='250420',bucket=None,
        quantity={'value':'1','unit':'bond_units','scale':6},amount=money('100'))
    binding=post(strategy_browser,'/api/v1/investments/preview/',buying).json()['data']
    saved=post(strategy_browser,'/api/v1/manual-confirmations/commit/',commit_body(binding),'coupon-buy').json()['data']
    receiving=trade('COUPON',module='bond',holding_id=saved['holdings'][0]['holding_id'],instrument_code=None,bucket=None,
        quantity={'value':'0','unit':'bond_units','scale':6},amount=money('2'),base_generation=2)
    binding=post(strategy_browser,'/api/v1/investments/preview/',receiving).json()['data']
    result=post(strategy_browser,'/api/v1/manual-confirmations/commit/',commit_body(binding),'coupon-received')
    assert result.status_code==201,result.content
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        owners=OwnerRegistry(),valuation_date=date(2026,11,3),valuation_at=datetime.now(timezone.utc),
        data_status='FRESH',calculation_closure_enabled=True,financial_state_enabled=True)
    manifest=json.loads(capture.manifest)
    assert manifest['settled_bond_coupons'][0]['code']=='250420'
    assert manifest['settled_bond_coupons'][0]['amount_minor']==200
    with sqlite3.connect(connection.settings_dict['NAME']) as native:
        tables=split_contract.projection(native)
    validate_financial_state(tables)
    columns=tables['calculation_inputcapture']['columns'];row=tables['calculation_inputcapture']['rows'][0]
    altered=json.loads(row[columns.index('manifest')]);altered['settled_bond_coupons'][0]['code']='WRONG'
    row[columns.index('manifest')]=json.dumps(altered)
    with pytest.raises(RestoreInvalid):validate_financial_state(tables)


def test_owner_expense_receipt_and_contract_flow_through_one_frozen_account(strategy_owner,strategy_browser):
    import json,sqlite3,pytest
    from django.db import connection
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.assessment import calculate
    from pam.calculation.publication import publish
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from pam.backup import split_contract
    from pam.backup.financial_state import validate_financial_state
    from pam.backup.restore import RestoreInvalid
    from tests.database.test_cashflow_book import command
    from zoneinfo import ZoneInfo
    day=datetime.now(ZoneInfo('Asia/Shanghai')).date()
    sday=day.isoformat()
    assert post(strategy_browser,'/api/v1/cash/events/',command(as_of_date=sday)).status_code==201
    receipt=post(strategy_browser,'/api/v1/cash/events/',command('EXPENSE','20',as_of_date=sday,generation=1,key='rent')).json()['data']['id']
    preview=post(strategy_browser,'/api/v1/finance/installments/preview/',dict(rule='INTEREST_ONLY',opening_principal_minor=50000,
        annual_rate='12',first_due=sday,count=2,rows=None))
    assert preview.status_code==200,preview.content
    schedule=preview.json()['data']
    budget=dict(month=sday[:7],items=[dict(id='fixed',name='生活费',amount_minor=10000,
        expense_event_ids=[receipt],calibrated_paid_minor=0,calibration_event_id=None)])
    value=state(as_of=sday,salary_minor=0,include_bonds=False,liabilities=[debt(
        first_due=sday,count=2,payment_minor=0,principal_minor=40000,schedule=schedule)],expense_budget=budget)
    body=dict(payload=value,base_revision=None,base_generation=2)
    saved=post(strategy_browser,'/api/v1/finance/state/',body,'monthly')
    assert saved.status_code==200,saved.content
    assert post(strategy_browser,'/api/v1/finance/state/',body,'monthly').json()['data']==saved.json()['data']
    owners=OwnerRegistry()
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        owners=owners,valuation_date=day,valuation_at=datetime.now(timezone.utc),data_status='FRESH',
        calculation_closure_enabled=True,financial_state_enabled=True)
    calculated=calculate(capture)
    forecast=json.loads(calculated.financial_manifest)
    assert forecast['outstanding_principal_minor']==40000
    assert forecast['payments'][0]['amount_minor']==500
    assert forecast['payments'][0]['available_before_minor']==90000
    assert forecast['cash_budget']['available_minor']==90000
    assert forecast['cash_budget']['remaining_fixed_minor']==8000
    assert dict(calculated.metrics)['allocation.cash_total'].value==980
    publish(calculated,owners=owners)
    fixed=strategy_browser.get('/api/v1/cash/').json()['data']['cash_budget']
    assert strategy_browser.get('/api/v1/finance/state/').json()['published_budget']==fixed==forecast['cash_budget']
    assert strategy_browser.get('/api/v1/finance/coverage/').json()['data']['forecast']==forecast
    with sqlite3.connect(connection.settings_dict['NAME']) as native:
        tables=split_contract.projection(native)
    validate_financial_state(tables)
    cash=tables['accounts_cashflowevent']
    row=next(r for r in cash['rows'] if r[cash['columns'].index('kind')]=='EXPENSE')
    row[cash['columns'].index('kind')]='INCOME'
    with pytest.raises(RestoreInvalid):validate_financial_state(tables)


def test_unsafe_minor_units_round_trip_without_changing_stored_integers(strategy_owner,strategy_browser):
    from pam.accounts.models import FinancialStateRevision
    from pam.core.transactions import read_generation
    penny = '9007199254740993'
    contract = dict(rule='CONTRACT',opening_principal_minor=penny,annual_rate=None,
        first_due='2026-11-19',count=1,rows=[dict(date='2026-11-19',principal_minor=penny,interest_minor=1)])
    result = post(strategy_browser,'/api/v1/finance/installments/preview/',contract)
    assert result.status_code == 200, result.content
    assert result.json()['data']['rows'] == contract['rows']
    body = dict(payload=dict(state(), salary_minor=penny),base_revision=None,base_generation=read_generation())
    url = '/api/v1/finance/state/'
    saved = post(strategy_browser,url,body,'exact-pennies')
    assert saved.status_code == 200, saved.content
    assert FinancialStateRevision.objects.get().payload['salary_minor'] == int(penny)
    assert strategy_browser.get(url).json()['data']['payload']['salary_minor'] == penny
    body['payload']['salary_minor'] = int(penny)
    assert post(strategy_browser,url,body,'exact-pennies').json()['data'] == saved.json()['data']


def test_future_financial_date_is_rejected_but_future_repayments_are_allowed(strategy_browser):
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from pam.core.transactions import read_generation
    from tests.unit.test_liabilities import debt

    day = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    future = (day + timedelta(days=40)).isoformat()
    payload = state(as_of=future, liabilities=[debt(first_due=future, count=1)])
    request = dict(payload=payload, base_revision=None, base_generation=read_generation())
    rejected = post(strategy_browser, '/api/v1/finance/state/', request, 'reject-future')
    assert rejected.status_code == 400 and rejected.json()['code'] == 'FINANCIAL_DATE_IN_FUTURE'
    assert rejected.json()['details'] == {'latest_date': day.isoformat(), 'submitted_date': future}
    payload['as_of'] = day.isoformat()
    assert post(strategy_browser, '/api/v1/finance/state/', request, 'future-payment').status_code == 200


@pytest.mark.parametrize('has_prior_budget', [True, False])
def test_correcting_an_existing_future_financial_revision(strategy_browser, strategy_owner, has_prior_budget):
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from pam.accounts.financial_models import FinancialStateRevision
    from pam.core.transactions import read_generation

    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    future = (today + timedelta(days=40)).isoformat()
    url = '/api/v1/finance/state/'
    def budget(day, name):
        return {'month': day[:7], 'items': [dict(id='item', name=name, amount_minor=100,
            expense_event_ids=[], calibrated_paid_minor=0, calibration_event_id=None)]}
    prior_budget = budget(today.isoformat(), 'current')
    future_budget = budget(future, 'future')
    def write(day, revision, key, **extra):
        return post(strategy_browser, url, dict(payload=state(as_of=day, **extra), base_revision=revision,
                    base_generation=read_generation()), key)

    assert write(future, None, 'invalid-future').status_code == 400
    saved = write(today.isoformat(), None, 'today', **({'expense_budget': prior_budget} if has_prior_budget else {}))
    assert saved.status_code == 200
    first = FinancialStateRevision.objects.get(pk=saved.json()['data']['id'])
    # A fact recorded by a pre-fix release stays in the revision history.
    from unittest.mock import patch
    with patch('pam.accounts.financial_state.datetime', wraps=datetime) as clock:
        clock.now.return_value = datetime.now(ZoneInfo('Asia/Shanghai')) + timedelta(days=40)
        recorded = write(future, str(first.pk), 'old-future', expense_budget=future_budget)
    assert recorded.status_code == 200
    legacy = FinancialStateRevision.objects.get(pk=recorded.json()['data']['id'])
    assert write((today - timedelta(days=1)).isoformat(), str(legacy.pk), 'before-prior').status_code == 400
    assert write(today.isoformat(), str(legacy.pk), 'wrong-budget',
                 expense_budget=budget(future, 'different budget')).status_code == 400
    # The liability editor posts the complete loaded payload, including its unchanged budget.
    repaired = write(today.isoformat(), str(legacy.pk), 'correct-date', expense_budget=future_budget)
    assert repaired.status_code == 200, repaired.content
    current = FinancialStateRevision.objects.get(pk=repaired.json()['data']['id'])
    assert current.previous_revision_id == legacy.pk and current.payload.get('expense_budget') == (prior_budget if has_prior_budget else None)
    legacy.refresh_from_db()
    assert legacy.payload['expense_budget'] == future_budget
    assert write(today.isoformat(), str(legacy.pk), 'correct-date', expense_budget=future_budget).json()['data'] == repaired.json()['data']
    assert write(today.isoformat(), str(legacy.pk), 'correct-date').json()['data'] == repaired.json()['data']
