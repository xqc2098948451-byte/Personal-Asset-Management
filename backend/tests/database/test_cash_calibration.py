from datetime import date
import pytest
from tests.account_fixtures import accept,money
from tests.cash_fixtures import candidate


def test_calibration_updates_each_account_atomically_and_retries_once(strategy_owner,strategy_browser):
    from pam.accounts.cash_calibration import calibrate
    from pam.accounts.models import CashPositionRevision,CashflowEvent,FinancialStateRevision
    from pam.core.transactions import read_generation
    value=candidate(as_of='2026-11-01',period='2026-11',amount='100')
    other=candidate(as_of='2026-11-01',period='2026-11',amount='200')['changes'][0]
    value['changes'].append(other)
    saved,_=accept(strategy_browser,value)
    body=dict(as_of_date='2026-11-09',salary_in_balance=True,base_generation=read_generation(),
        accounts=[dict(position_id=r['position_id'],revision_id=r['revision_id'],amount=money('150')) for r in saved['cash_positions']],idempotency_key='calibration-one')
    result=calibrate(strategy_owner,body,today=date(2026,11,9))
    assert result['balance_minor']==30000
    assert CashPositionRevision.objects.count()==4
    assert CashflowEvent.objects.get().amount_minor==30000
    assert FinancialStateRevision.objects.get().payload['salary_balance_month']=='2026-11'
    assert FinancialStateRevision.objects.get().payload['salary_in_balance'] is True
    assert calibrate(strategy_owner,body,today=date(2026,11,9))==result
    assert read_generation()==2
    # Both the new monthly salary payload and all prior cash revisions remain
    # valid under the existing PERSONAL archive closure, without a schema bump.
    from pam.backup.split_contract import projection
    from pam.backup.calculation_closure import validate_personal_closure
    from pam.backup.financial_state import validate_financial_state
    from django.db import connection
    import sqlite3
    with sqlite3.connect(connection.settings_dict['NAME']) as native:tables=projection(native)
    validate_personal_closure(tables)
    validate_financial_state(tables)



@pytest.mark.parametrize('day,status', [('2026-11-10',False),('2026-10-31',False),('2026-11-09',None)])
def test_calibration_rejects_future_older_or_unselected_payroll_without_partial_write(strategy_owner,strategy_browser,day,status):
    from pam.accounts.cash_calibration import calibrate
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import CashPositionRevision,CashflowEvent
    saved,_=accept(strategy_browser,candidate(as_of='2026-11-01',period='2026-11'))
    with pytest.raises(ConfirmationError):
        calibrate(strategy_owner,dict(as_of_date=day,salary_in_balance=status,base_generation=1,
            accounts=[dict(position_id=r['position_id'],revision_id=r['revision_id'],amount=money('10')) for r in saved['cash_positions']],idempotency_key='bad-cal'),today=date(2026,11,9))
    assert CashPositionRevision.objects.count()==1 and CashflowEvent.objects.count()==0

def test_second_account_write_failure_rolls_back_calibration_balance_and_salary(strategy_owner,strategy_browser,monkeypatch):
    from pam.accounts.cash_calibration import calibrate
    from pam.accounts import cash
    from pam.accounts.models import CashPositionRevision,CashflowEvent,FinancialStateRevision
    from pam.core.transactions import read_generation
    value=candidate(as_of='2026-11-01',period='2026-11',amount='100')
    value['changes'].append(candidate(as_of='2026-11-01',period='2026-11')['changes'][0])
    saved,_=accept(strategy_browser,value)
    original=cash.write_revision;calls=0
    def failing(*args,**kwargs):
        nonlocal calls
        calls+=1
        if calls==2:raise RuntimeError('synthetic second account failure')
        return original(*args,**kwargs)
    monkeypatch.setattr(cash,'write_revision',failing)
    with pytest.raises(RuntimeError,match='synthetic second account failure'):
        calibrate(strategy_owner,dict(as_of_date='2026-11-09',salary_in_balance=False,base_generation=1,
            accounts=[dict(position_id=r['position_id'],revision_id=r['revision_id'],amount=money('10')) for r in saved['cash_positions']],idempotency_key='rollback-cal'),today=date(2026,11,9))
    assert read_generation()==1
    assert CashPositionRevision.objects.count()==2
    assert CashflowEvent.objects.count()==FinancialStateRevision.objects.count()==0
