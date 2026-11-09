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
    assert strategy_browser.get('/api/v1/cash/calibration-context/').json()['data']['salary_in_balance'] is False
    assert post(strategy_browser,'/api/v1/cash/calibration/',body,'api-cal').json()['data']==result.json()['data']
    strategy_browser.logout()
    assert strategy_browser.get('/api/v1/cash/calibration-context/').status_code==403
