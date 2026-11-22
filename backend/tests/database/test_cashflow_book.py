from datetime import date

import pytest
from django.db import DatabaseError, connection, transaction

from tests.account_fixtures import money


def command(kind='BASELINE', amount='1000', *, generation=0, key='baseline', **changes):
    return dict(kind=kind, as_of_date='2026-11-03', amount=money(amount) if amount is not None else None,
                label=None, simulation_id=None, actual_revision_id=None,
                plan_id=None, base_generation=generation, idempotency_key=key) | changes


def test_cashflow_generation_idempotency_and_raw_immutability(strategy_owner):
    from pam.accounts.cashflow import record_cashflow, snapshot_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.core.errors import StaleGeneration
    from pam.core.transactions import read_generation
    from pam.core.models import CoreAudit
    first = record_cashflow(owner=strategy_owner, value=command())
    assert read_generation() == 1
    assert CoreAudit.objects.count() == 1
    assert record_cashflow(owner=strategy_owner, value=command()) == first
    assert read_generation() == 1
    assert CoreAudit.objects.count() == 1
    with pytest.raises(ConfirmationError, match='IDEMPOTENCY_CONFLICT'):
        record_cashflow(owner=strategy_owner, value=command(amount='999'))
    with pytest.raises(StaleGeneration):
        record_cashflow(owner=strategy_owner, value=command('INCOME', '10', key='income'))
    assert snapshot_cashflow(strategy_owner.pk, date(2026, 11, 3))['events'] == [first]
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('UPDATE accounts_cashflowevent SET amount_minor=0')


def test_future_cash_fact_cannot_block_current_business_dates(strategy_owner):
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import CashflowEvent
    from pam.core.values import utc_now

    future = (utc_now().astimezone(ZoneInfo('Asia/Shanghai')).date() + timedelta(days=1)).isoformat()
    with pytest.raises(ConfirmationError, match='CASHFLOW_DATE_IN_FUTURE'):
        record_cashflow(owner=strategy_owner, value=command(as_of_date=future))
    assert CashflowEvent.objects.count() == 0


def test_unconfigured_simulation_and_unchecked_salary_make_no_changes(strategy_owner):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import read_generation
    with pytest.raises(ConfirmationError, match='CASH_SIMULATION_UNSET'):
        record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None))
    assert read_generation() == 0 and CashflowEvent.objects.count() == 0
    record_cashflow(owner=strategy_owner, value=command())
    with pytest.raises(ConfirmationError, match='INVALID_CASHFLOW_TRANSITION'):
        record_cashflow(owner=strategy_owner, value=command('SALARY', '100', generation=1, key='salary'))
    assert read_generation() == 1 and CashflowEvent.objects.count() == 1


def test_explicit_simulation_is_separate_from_actual_holdings_and_one_per_date(normal_dca_evidence, strategy_owner, strategy_browser):
    from pam.accounts.cashflow import record_cashflow, snapshot_cashflow, project_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import HoldingRevision, BondHoldingRevision
    from tests.account_fixtures import accept, candidate
    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    value['dca_changes'][0]['amount'] = money('100')
    value['dca_changes'][0]['purchase_terms'] = dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    accepted, _ = accept(strategy_browser, value)
    plan_id = accepted['dca_plans'][0]['plan_id']
    holdings_before = HoldingRevision.objects.count()
    record_cashflow(owner=strategy_owner, value=command(generation=1))
    record_cashflow(owner=strategy_owner, value=command('SIMULATION_PLAN', None, generation=2, key='plan', plan_id=plan_id))
    sim = record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None, generation=3, key='sim', plan_id=plan_id))
    result = project_cashflow(snapshot_cashflow(strategy_owner.pk, date.max), date(2026, 11, 3))
    assert result['balance'] + result['pending_investment'] == 1000
    assert HoldingRevision.objects.count() == holdings_before and BondHoldingRevision.objects.count() == 0
    with pytest.raises(ConfirmationError, match='INVALID_CASHFLOW_TRANSITION'):
        record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None, generation=4, key='sim-duplicate', plan_id=plan_id))
    with pytest.raises(ConfirmationError, match='CASH_PENDING_RECONCILIATION_REQUIRED'):
        record_cashflow(owner=strategy_owner, value=command('BALANCE_CHECK', '1000', generation=4, key='check-pending'))
    cancel = command('CANCEL_SIMULATION', None, generation=4, key='cancel', simulation_id=sim['id'])
    cancelled = record_cashflow(owner=strategy_owner, value=cancel)
    assert record_cashflow(owner=strategy_owner, value=cancel) == cancelled
    with pytest.raises(ConfirmationError, match='INVALID_CASHFLOW_TRANSITION'):
        record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None, generation=5, key='same-opportunity', plan_id=plan_id))
    record_cashflow(owner=strategy_owner, value=command('BALANCE_CHECK', '1000', generation=5, key='check-clear'))
    with pytest.raises(ConfirmationError, match='CASH_SIMULATION_DATE_CLOSED'):
        record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None, generation=6, key='closed',
            plan_id=plan_id, as_of_date='2026-11-07'))
    snapshot = snapshot_cashflow(strategy_owner.pk, date.max)
    assert project_cashflow(snapshot, date(2026, 11, 7))['balance'] == 1000
    assert sim in snapshot['events'] and cancelled in snapshot['events']


def test_actual_settlement_requires_a_later_confirmed_matching_cost_increment(normal_dca_evidence, strategy_browser, strategy_owner):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.errors import ConfirmationError
    from tests.account_fixtures import accept, candidate, revise
    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    value['changes'][0]['total_cost'] = money('100')
    value['dca_changes'][0]['amount'] = money('100')
    value['dca_changes'][0]['purchase_terms'] = dict(schema_version=1,channel='MANAGER_OWN_DIRECT',fee_amount='0')
    original, _ = accept(strategy_browser, value)
    plan_id = original['dca_plans'][0]['plan_id']
    record_cashflow(owner=strategy_owner, value=command(generation=1))
    record_cashflow(owner=strategy_owner, value=command('SIMULATION_PLAN', None, generation=2, key='plan', plan_id=plan_id))
    sim = record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None, generation=3, key='sim', plan_id=plan_id))
    settlement = command('RECONCILE_INVESTMENT', None, generation=4, key='settle')
    settlement.update(simulation_id=sim['id'], actual_revision_id=original['holdings'][0]['revision_id'])
    with pytest.raises(ConfirmationError, match='ACTUAL_INVESTMENT_CONFIRMATION_REQUIRED'):
        record_cashflow(owner=strategy_owner, value=settlement)
    change, bases = revise(original, cost='250')
    change.update(period='2026-11', as_of='2026-11-03')
    mismatch, _ = accept(strategy_browser, change, bases, key='cost-mismatch')
    settlement.update(base_generation=5, actual_revision_id=mismatch['holdings'][0]['revision_id'])
    with pytest.raises(ConfirmationError, match='ACTUAL_INVESTMENT_CONFIRMATION_REQUIRED'):
        record_cashflow(owner=strategy_owner, value=settlement)
    change, bases = revise(mismatch, cost='350')
    bases[change['changes'][0]['holding_id']]['dca_revision'] = original['dca_plans'][0]['revision_id']
    change.update(period='2026-11', as_of='2026-11-03')
    matched, _ = accept(strategy_browser, change, bases, key='cost-matched')
    settlement.update(base_generation=6, actual_revision_id=matched['holdings'][0]['revision_id'])
    assert record_cashflow(owner=strategy_owner, value=settlement)['simulation_id'] == sim['id']


def test_cashflow_write_guard_runs_before_idempotency_or_any_mutation(strategy_owner):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import read_generation

    def stale_lease():
        raise RuntimeError('synthetic stale lease')

    with pytest.raises(RuntimeError, match='stale lease'):
        record_cashflow(owner=strategy_owner, value=command(), write_guard=stale_lease)
    assert read_generation() == 0 and CashflowEvent.objects.count() == 0


def test_manual_simulation_rejects_new_plan_revision_without_reenable(strategy_browser, strategy_owner):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import read_generation
    from tests.account_fixtures import accept, candidate, revise
    value = candidate(code='017641')
    value.update(period='2026-11', as_of='2026-11-03')
    original, _ = accept(strategy_browser, value)
    plan_id = original['dca_plans'][0]['plan_id']
    record_cashflow(owner=strategy_owner, value=command(generation=1))
    record_cashflow(owner=strategy_owner, value=command('SIMULATION_PLAN', None, generation=2, key='enable', plan_id=plan_id))
    change, bases = revise(original, dca=True)
    change.update(period='2026-11', as_of='2026-11-03')
    change['dca_changes'][0].update(active=True, effective_date='2026-11-03')
    accept(strategy_browser, change, bases, key='new-plan-version')
    before = (CashflowEvent.objects.count(), read_generation())
    with pytest.raises(ConfirmationError, match='CASH_SIMULATION_UNSET'):
        record_cashflow(owner=strategy_owner, value=command('SIMULATED_INVESTMENT', None,
            generation=read_generation(), key='changed-plan-simulation', plan_id=plan_id))
    assert (CashflowEvent.objects.count(), read_generation()) == before

def test_daily_simulation_accumulates_closed_days_once_and_keeps_origin_range(normal_dca_evidence, strategy_owner,strategy_browser):
    from pam.accounts.cashflow import record_cashflow
    from tests.account_fixtures import accept,candidate
    value=candidate(code='017641');value.update(period='2026-11',as_of='2026-11-06')
    value['dca_changes'][0].update(amount=money('100'),frequency={'schema_version':1,'kind':'DAILY'},effective_date='2026-11-06',
        purchase_terms={'schema_version':1,'channel':'MANAGER_OWN_DIRECT','fee_amount':'0'})
    accepted,_=accept(strategy_browser,value)
    plan=accepted['dca_plans'][0]['plan_id']
    record_cashflow(owner=strategy_owner,value=command(generation=1,as_of_date='2026-11-06'))
    record_cashflow(owner=strategy_owner,value=command('SIMULATION_PLAN',None,generation=2,key='enable-accrual',plan_id=plan,as_of_date='2026-11-06'))
    first=record_cashflow(owner=strategy_owner,value=command('SIMULATED_INVESTMENT',None,generation=3,key='friday-accrual',plan_id=plan,as_of_date='2026-11-06'))
    request=command('SIMULATED_INVESTMENT',None,generation=4,key='monday-accrual',plan_id=plan,as_of_date='2026-11-09')
    monday=record_cashflow(owner=strategy_owner,value=request)
    assert first['amount_minor']==10000
    assert monday['amount_minor']==30000
    assert '2026-11-07' in monday['label'] and '2026-11-09' in monday['label']
    assert record_cashflow(owner=strategy_owner,value=request)==monday

    from pam.backup.split_contract import projection
    from pam.backup.calculation_closure import validate_personal_closure
    from pam.backup.restore import RestoreInvalid
    import sqlite3,json
    from uuid import uuid4
    with sqlite3.connect(connection.settings_dict['NAME']) as native:tables=projection(native)
    validate_personal_closure(tables)
    table=tables['accounts_cashflowevent'];columns=table['columns']
    row=next(r for r in table['rows'] if r[columns.index('id')]==monday['id'].replace('-',''))
    origins=json.loads(row[columns.index('label')][5:]);origins[0][0]=str(uuid4())
    row[columns.index('label')]='DCA1:'+json.dumps(origins,separators=(',',':'))
    with pytest.raises(RestoreInvalid):validate_personal_closure(tables)

def test_unknown_purchase_fee_preserves_all_cash_and_original_natural_dates(strategy_owner,strategy_browser):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.models import CashflowEvent
    from tests.account_fixtures import accept,candidate
    value=candidate(code='017641');value.update(period='2026-11',as_of='2026-11-03')
    value['dca_changes'][0].update(frequency={'schema_version':1,'kind':'DAILY'},effective_date='2026-11-03')
    accepted,_=accept(strategy_browser,value);plan=accepted['dca_plans'][0]['plan_id']
    record_cashflow(owner=strategy_owner,value=command(generation=1))
    record_cashflow(owner=strategy_owner,value=command('SIMULATION_PLAN',None,generation=2,key='unknown-fee-enable',plan_id=plan))
    with pytest.raises(ConfirmationError,match='DCA_FEE_REQUIRES_REVIEW'):
        record_cashflow(owner=strategy_owner,value=command('SIMULATED_INVESTMENT',None,generation=3,key='unknown-fee-apply',plan_id=plan))
    assert CashflowEvent.objects.count()==2
