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


def test_recurring_calibration_crosses_month_and_keeps_revisions(strategy_owner, strategy_browser):
    from pam.accounts.financial_state import add_months
    from pam.accounts.models import CashflowEvent, FinancialStateRevision
    from pam.accounts.monthly_expenses import validate_evidence
    from pam.core.transactions import read_generation
    from tests.unit.test_liabilities import state

    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    last = add_months(today.replace(day=1), -1)
    current, previous = today.isoformat(), last.isoformat()
    saved, _ = accept(strategy_browser, candidate(as_of=previous, period=previous[:7]))
    budget = dict(month=previous[:7], items=[
        dict(id='rent', name='rent', amount_minor=10000, cadence='MONTHLY'),
        dict(id='annual', name='annual', amount_minor=15000, cadence='ANNUAL', due_month=last.month),
        dict(id='utility', name='utility', amount_minor=6000, cadence='MONTHLY'),
    ])
    initial = post(strategy_browser, '/api/v1/finance/state/', dict(payload=state(as_of=previous, expense_budget=budget),
        base_revision=None, base_generation=read_generation()), 'phase1-budget')
    assert initial.status_code == 200, initial.content
    initial_payload = initial.json()['data']['payload']

    def body(cash_positions, day, key, payments):
        return dict(as_of_date=day, salary_in_balance=False, base_generation=read_generation(), idempotency_key=key,
            accounts=[dict(position_id=row['position_id'], revision_id=row['revision_id'], amount=money('1000.00'))
                for row in cash_positions], fixed_expense_paid=payments)

    first = body(saved['cash_positions'], previous, 'phase1-last', {
        'rent': {'amount': money('80.00'), 'settled': True},
        'annual': {'amount': money('200.00'), 'settled': True},
    })
    first_result = post(strategy_browser, '/api/v1/cash/calibration/', first)
    assert first_result.status_code == 201, first_result.content
    old = FinancialStateRevision.objects.latest('published_generation')
    data = strategy_browser.get('/api/v1/cash/calibration-context/').json()['data']
    items = {item['id']: item for item in data['fixed_expense_items']}
    assert items['rent']['paid_period'] is None and items['rent']['paid_minor'] == 0
    assert items['annual']['settled'] == (last.year == today.year)
    assert data['today_dca_deductions'] == {'count': 0, 'total_minor': 0}
    assert data['fx_rate'] is None

    invalid = body(data['cash_positions'], current, 'phase1-unsettled',
        {'rent': {'amount': money('120.00'), 'settled': False}})
    assert post(strategy_browser, '/api/v1/cash/calibration/', invalid).status_code == 400
    assert CashflowEvent.objects.count() == 1
    second = body(data['cash_positions'], current, 'phase1-current', {
        'rent': {'amount': money('120.00'), 'settled': True, 'update_reference': True},
        'utility': {'amount': None, 'settled': True},
    })
    result = post(strategy_browser, '/api/v1/cash/calibration/', second)
    assert result.status_code == 201, result.content
    assert post(strategy_browser, '/api/v1/cash/calibration/', second).json()['data'] == result.json()['data']
    assert CashflowEvent.objects.count() == 2
    latest = FinancialStateRevision.objects.latest('published_generation')
    updated = latest.payload['expense_budget']
    assert updated['month'] == current[:7]
    assert updated['items'][0]['original_amount_minor'] == updated['items'][0]['amount_minor'] == 12000
    assert old.payload['expense_budget']['items'][0]['amount_minor'] == 10000
    assert old.previous_revision.payload == initial_payload
    validate_evidence(strategy_owner.pk, updated, today)
    data = strategy_browser.get('/api/v1/cash/calibration-context/').json()['data']
    items = {item['id']: item for item in data['fixed_expense_items']}
    assert items['rent']['status'] == items['utility']['status'] == 'PAID'
    assert items['utility']['remaining_minor'] == items['utility']['paid_minor'] == 0


def test_calibration_context_sums_actual_dca_deductions_for_today(strategy_owner, strategy_browser):
    from datetime import timedelta
    from pam.accounts.models import DCADeductionRecord
    from tests.account_fixtures import candidate as fund_candidate

    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    cash, _ = accept(strategy_browser, candidate(as_of=today.isoformat(), period=today.isoformat()[:7]), key='dca-cash')
    fund, _ = accept(strategy_browser, fund_candidate(code='021707'), key='dca-fund')
    plan = fund['dca_plans'][0]
    source = dict(plan_id=plan['plan_id'], plan_revision_id=plan['revision_id'],
        cash_position_id=cash['cash_positions'][0]['position_id'])
    DCADeductionRecord.objects.create(**source, deduction_date=today, amount_minor=5025)
    DCADeductionRecord.objects.create(**source, deduction_date=today - timedelta(days=1), amount_minor=1234)
    data = strategy_browser.get('/api/v1/cash/calibration-context/').json()['data']
    assert data['today_dca_deductions'] == {'count': 1, 'total_minor': 5025}
