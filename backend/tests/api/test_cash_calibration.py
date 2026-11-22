from datetime import datetime
from zoneinfo import ZoneInfo
from tests.account_fixtures import accept,post,money
from tests.cash_fixtures import candidate


def test_calibration_owner_api_has_no_inferred_payroll_state_and_no_side_effect_on_get(strategy_owner,strategy_browser):
    from pam.accounts.models import CashflowEvent,FinancialStateRevision
    from pam.core.transactions import read_generation
    day=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    saved,_=accept(strategy_browser,candidate(as_of=day,period=day[:7]))
    before=read_generation()
    context=strategy_browser.get('/api/v1/cash/calibration-context/').json()
    assert context['data']['salary_in_balance'] is None and context['data']['salary_day'] is None
    assert read_generation()==before and CashflowEvent.objects.count()==FinancialStateRevision.objects.count()==0
    body=dict(as_of_date=day,salary_in_balance=False,base_generation=before,idempotency_key='api-cal',
        accounts=[dict(position_id=r['position_id'],revision_id=r['revision_id'],amount=money('88.88')) for r in saved['cash_positions']])
    result=post(strategy_browser,'/api/v1/cash/calibration/',body,'api-cal')
    assert result.status_code==201,result.content
    assert result.json()['data']['balance_minor']==8888
    diff=result.json()['data']['account_differences'][0]
    assert diff['actual_minor']=='8888' and diff['difference_minor']==str(8888-100025)
    assert diff['previous_revision_id']==body['accounts'][0]['revision_id']
    assert strategy_browser.get('/api/v1/cash/calibration-context/').json()['data']['last_account_check']['rows']==[diff]
    assert strategy_browser.get('/api/v1/cash/calibration-context/').json()['data']['salary_in_balance'] is False
    assert post(strategy_browser,'/api/v1/cash/calibration/',body,'api-cal').json()['data']==result.json()['data']
    strategy_browser.logout()
    assert strategy_browser.get('/api/v1/cash/calibration-context/').status_code==403


def test_calibration_binds_partial_monthly_expense_to_the_same_balance_receipt(strategy_owner,strategy_browser):
    from pam.accounts.models import FinancialStateRevision,CashflowEvent
    from pam.accounts.monthly_expenses import validate_evidence
    from pam.core.transactions import read_generation
    from tests.unit.test_liabilities import state
    day=datetime.now(ZoneInfo('Asia/Shanghai')).date()
    saved,_=accept(strategy_browser,candidate(as_of=day.isoformat(),period=day.isoformat()[:7]))
    budget=dict(month=day.isoformat()[:7],items=[dict(id='rent',name='租金',amount_minor=10000,
        expense_event_ids=[],calibration_event_id=None,calibrated_paid_minor=0)])
    payload=state(as_of=day.isoformat(),expense_budget=budget)
    assert post(strategy_browser,'/api/v1/finance/state/',dict(payload=payload,base_revision=None,base_generation=read_generation()),'budget').status_code==200
    body=dict(as_of_date=day.isoformat(),salary_in_balance=True,accounts=[dict(position_id=r['position_id'],
        revision_id=r['revision_id'],amount=money('100.00')) for r in saved['cash_positions']],
        base_generation=read_generation(),idempotency_key='expenses',fixed_expense_paid={'rent':money('37.23')})
    assert post(strategy_browser,'/api/v1/cash/calibration/',body).status_code==201
    updated=FinancialStateRevision.objects.latest('published_generation').payload['expense_budget']
    assert updated['items'][0]['calibrated_paid_minor']==3723
    assert updated['items'][0]['calibration_event_id']==str(CashflowEvent.objects.get().pk)
    validate_evidence(strategy_owner.pk,updated,day)
    assert post(strategy_browser,'/api/v1/cash/calibration/',body).status_code==201
    assert CashflowEvent.objects.count()==1
