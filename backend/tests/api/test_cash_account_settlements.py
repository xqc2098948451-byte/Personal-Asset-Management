from tests.account_fixtures import accept, money, post
from tests.cash_fixtures import candidate
from tests.database.test_cashflow_book import command
from tests.jobs.test_formal_account_runtime import managed_users  # noqa: F401
from tests.unit.test_liabilities import debt, state

DAY = '2026-11-20'
SALARY = '/api/v1/cash/salary/credit/'
FIXED = '/api/v1/finance/expenses/settle/'
DEBT = '/api/v1/finance/liabilities/repay/'


def prepare(browser, *, included=False):
    from pam.core.transactions import read_generation

    account, _ = accept(browser, candidate(), key='cash-for-payments')
    cash = account['cash_positions'][0]
    saved = post(browser, '/api/v1/finance/state/', dict(base_revision=None, base_generation=read_generation(),
        payload=state(as_of=DAY, salary_cash_position_id=cash['position_id'], salary_balance_month=DAY[:7],
            liabilities=[debt(cash_position_id=cash['position_id'])], expense_budget=dict(month=DAY[:7],
                items=[dict(id='rent', name='Rent', amount_minor=3000, cadence='MONTHLY',
                    cash_position_id=cash['position_id'])]))), 'payment-state')
    assert saved.status_code == 200, saved.content
    for kind, key in (('BASELINE', 'payment-baseline'), ('BALANCE_CHECK', 'payment-check')):
        response = post(browser, '/api/v1/cash/events/', command(kind, '1000.25', as_of_date=DAY,
            generation=read_generation(), key=key))
        assert response.status_code == 201, response.content
    if included:
        response = post(browser, '/api/v1/cash/calibration/', dict(as_of_date=DAY, salary_in_balance=True,
            accounts=[dict(position_id=cash['position_id'], revision_id=cash['revision_id'], amount=money('1000.25'))],
            base_generation=read_generation(), idempotency_key='includes-salary'))
        assert response.status_code == 201, response.content
        cash['revision_id'] = response.json()['data']['account_differences'][0]['revision_id']
    from pam.accounts.models import FinancialStateRevision
    row = FinancialStateRevision.objects.latest('published_generation')
    return dict(as_of_date=DAY, base_generation=read_generation(), base_revision=str(row.pk),
        cash_revision_id=cash['revision_id'], amount=money('10.01'))


def test_salary_credit_has_monthly_identity_and_account_closure(strategy_browser, monkeypatch):
    from django.core.exceptions import ValidationError
    from pam.accounts.models import CashflowEvent, CashPositionRevision, FinancialStateRevision
    from pam.core.transactions import read_generation

    body = prepare(strategy_browser)
    before = CashPositionRevision.objects.count(), FinancialStateRevision.objects.count(), read_generation()

    def fail_save(*args, **kwargs):
        raise ValidationError('Synthetic cashflow persistence failure')

    with monkeypatch.context() as injected:
        injected.setattr(CashflowEvent, 'save', fail_save)
        assert post(strategy_browser, SALARY, body, 'salary-first').status_code == 503
    assert (CashPositionRevision.objects.count(), FinancialStateRevision.objects.count(), read_generation()) == before
    response = post(strategy_browser, SALARY, body, 'salary-first')
    assert response.status_code == 201, response.content
    event = CashflowEvent.objects.get(kind='SALARY')
    assert event.cash_position_revision.amount_minor == 101026
    assert FinancialStateRevision.objects.latest('published_generation').payload['salary_in_balance'] is True
    assert post(strategy_browser, SALARY, body, 'salary-first').json()['data'] == response.json()['data']
    assert post(strategy_browser, SALARY, dict(body, amount=money('11.01')), 'salary-first').status_code == 409
    stale = post(strategy_browser, SALARY, body, 'salary-stale')
    assert stale.status_code == 409 and stale.json()['code'] == 'STALE_FINANCIAL_REVISION'
    assert stale.json()['details'] == {'field': 'base_revision'}
    current = response.json()['data']
    duplicate = post(strategy_browser, SALARY, dict(body, base_generation=current['generation'],
        base_revision=current['financial_revision_id'], cash_revision_id=current['cash_position_revision_id']), 'salary-second')
    assert duplicate.status_code == 409 and duplicate.json()['code'] == 'SALARY_ALREADY_RECORDED'
    assert duplicate.json()['details'] == {'period': DAY[:7]}
    assert CashflowEvent.objects.filter(kind='SALARY').count() == 1


def test_salary_in_calibration_cannot_be_credited(strategy_browser):
    from pam.accounts.models import CashflowEvent

    body = prepare(strategy_browser, included=True)
    response = post(strategy_browser, SALARY, body, 'salary-duplicate')
    assert response.status_code == 409 and response.json()['code'] == 'SALARY_ALREADY_RECORDED'
    assert response.json()['details'] == {'period': DAY[:7]}
    assert not CashflowEvent.objects.filter(kind='SALARY').exists()


def test_salary_marked_in_financial_state_returns_the_included_period(strategy_browser, strategy_owner):
    from pam.accounts.models import FinancialStateRevision

    body = prepare(strategy_browser)
    previous = FinancialStateRevision.objects.filter(owner=strategy_owner).latest('published_generation')
    response = post(strategy_browser, '/api/v1/finance/state/', dict(base_revision=str(previous.pk),
        base_generation=body['base_generation'], payload=dict(previous.payload, salary_in_balance=True)), 'salary-status')
    assert response.status_code == 200, response.content
    saved = response.json()['data']
    duplicate = post(strategy_browser, SALARY, dict(body, base_revision=saved['id'],
        base_generation=saved['base_generation']), 'salary-included')
    assert duplicate.status_code == 409 and duplicate.json()['code'] == 'SALARY_ALREADY_INCLUDED'
    assert duplicate.json()['details'] == {'period': DAY[:7]}


def test_expense_and_debt_debit_are_distinct_and_idempotent(strategy_browser):
    from pam.accounts.models import CashflowEvent, FinancialStateRevision
    from pam.core.transactions import read_generation

    body = prepare(strategy_browser)
    out_of_order = post(strategy_browser, DEBT, dict(body, debt_id='loan-1', installment_index=2), 'loan-out-of-order')
    assert out_of_order.status_code == 409 and out_of_order.json()['code'] == 'LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE'
    assert out_of_order.json()['details'] == {'expected_installment': 1, 'submitted_installment': 2}
    insufficient = post(strategy_browser, FIXED, dict(body, expense_id='rent', settled=True, amount=money('1001')), 'rent-too-large')
    assert insufficient.status_code == 409 and insufficient.json()['code'] == 'INSUFFICIENT_SETTLEMENT_CASH'
    assert insufficient.json()['details'] == {'field': 'amount', 'balance_scope': 'cash_account'}
    expense = dict(body, expense_id='rent', settled=False)
    response = post(strategy_browser, FIXED, expense, 'rent-first')
    assert response.status_code == 201, response.content
    event = CashflowEvent.objects.get(kind='EXPENSE')
    assert event.cash_position_revision.amount_minor == 99024
    assert post(strategy_browser, FIXED, expense, 'rent-first').json()['data'] == response.json()['data']
    assert post(strategy_browser, FIXED, expense, 'rent-second').status_code == 409
    state_row = FinancialStateRevision.objects.latest('published_generation')
    fixed = state_row.payload['expense_budget']['items'][0]
    assert fixed['expense_event_ids'] == [str(event.pk)] and fixed['paid_period'] == DAY[:7] and not fixed['settled']

    debt_payment = dict(body, base_generation=read_generation(), base_revision=str(state_row.pk),
        debt_id='loan-1', installment_index=1, cash_revision_id=str(event.cash_position_revision_id),
        amount=money('110'), principal_minor=9000)
    response = post(strategy_browser, DEBT, debt_payment, 'loan-first')
    assert response.status_code == 201, response.content
    assert post(strategy_browser, DEBT, debt_payment, 'loan-first').json()['data'] == response.json()['data']
    assert post(strategy_browser, DEBT, debt_payment, 'loan-second').status_code == 409
    repayment = CashflowEvent.objects.filter(kind='EXPENSE').exclude(pk=event.pk).get()
    assert repayment.cash_position_revision.amount_minor == 88024
    state_row = FinancialStateRevision.objects.latest('published_generation')
    assert state_row.payload['liabilities'][0]['paid_count'] == 1
    assert state_row.payload['liabilities'][0]['principal_minor'] == 111000
    assert state_row.payload['expense_budget']['items'][0]['expense_event_ids'] == [str(event.pk)]
    state_row.payload['expense_budget']['items'][0]['expense_event_ids'] = [str(repayment.pk)]
    rejected = post(strategy_browser, '/api/v1/finance/state/', dict(payload=state_row.payload,
        base_revision=str(state_row.pk), base_generation=read_generation()), 'misattributed-debt')
    assert rejected.status_code == 400


def test_zero_contract_installment_has_durable_receipt_without_cash_debit(strategy_browser):
    from pam.accounts.installments import preview_schedule
    from pam.accounts.models import CashflowEvent, CashPositionRevision, FinancialStateRevision

    body = prepare(strategy_browser)
    previous = FinancialStateRevision.objects.latest('published_generation')
    loan = previous.payload['liabilities'][0]
    schedule = preview_schedule('INTEREST_ONLY', 10000, '0', DAY, 2)
    new_loan = dict(loan, schedule=schedule, principal_minor=10000, first_due=DAY, count=2, payment_minor=0)
    changed = post(strategy_browser, '/api/v1/finance/state/', dict(base_generation=body['base_generation'],
        base_revision=str(previous.pk), payload=dict(previous.payload, liabilities=[new_loan])), 'zero-schedule')
    assert changed.status_code == 200, changed.content
    saved = changed.json()['data']
    body = dict(body, base_generation=saved['base_generation'], base_revision=saved['id'],
        amount=money('0.00'), debt_id='loan-1', installment_index=1, principal_minor=0)
    before = CashflowEvent.objects.count(), CashPositionRevision.objects.count()
    receipt = post(strategy_browser, DEBT, body, 'zero-contract')
    assert receipt.status_code == 201, receipt.content
    data = receipt.json()['data']
    assert data['amount_minor'] == 0 and data['cash_position_revision_id'] is None
    assert post(strategy_browser, DEBT, body, 'zero-contract').json()['data'] == data
    assert post(strategy_browser, DEBT, dict(body, amount=money('0.01')), 'zero-contract').json()['code'] == 'IDEMPOTENCY_CONFLICT'
    assert (CashflowEvent.objects.count(), CashPositionRevision.objects.count()) == before
    current = FinancialStateRevision.objects.get(pk=data['financial_revision_id']).payload['liabilities'][0]
    assert (current['paid_count'], current['principal_minor']) == (1, 10000)

    final = dict(body, base_generation=data['generation'], base_revision=data['financial_revision_id'],
        amount=money('100.00'), installment_index=2, principal_minor=10000)
    assert post(strategy_browser, DEBT, final, 'positive-contract').status_code == 201
    assert FinancialStateRevision.objects.latest('published_generation').payload['liabilities'][0]['principal_minor'] == 0


def test_final_fixed_expense_duplicate_returns_period(strategy_browser):
    body = dict(prepare(strategy_browser), expense_id='rent', settled=True)
    first = post(strategy_browser, FIXED, body, 'rent-final')
    assert first.status_code == 201, first.content
    saved = first.json()['data']
    duplicate = post(strategy_browser, FIXED, dict(body, base_generation=saved['generation'],
        base_revision=saved['financial_revision_id'], cash_revision_id=saved['cash_position_revision_id']), 'rent-duplicate')
    assert duplicate.status_code == 409 and duplicate.json()['code'] == 'FIXED_EXPENSE_ALREADY_SETTLED'
    assert duplicate.json()['details'] == {'period': DAY[:7]}


def test_cross_owner_cash_binding_is_rejected(managed_users):
    from pam.core.transactions import read_generation
    from tests.api.test_managed_accounts import client_for

    browsers = []
    password = 'Synthetic investor only 314! Alpha'
    for name in ('payment-first', 'payment-second'):
        user = managed_users(name)
        user.set_password(password)
        user.save(update_fields=['password'])
        browsers.append(client_for(user.username, password))
    foreign, strategy_browser = browsers
    account, _ = accept(foreign, candidate(), key='foreign-cash')
    position = account['cash_positions'][0]
    response = post(strategy_browser, '/api/v1/finance/state/', dict(base_revision=None,
        base_generation=read_generation(), payload=state(salary_cash_position_id=position['position_id'])), 'foreign-binding')
    assert response.status_code == 409, response.content
    body = prepare(strategy_browser)
    response = post(strategy_browser, FIXED, dict(body, expense_id='rent', settled=True,
        cash_position_id=position['position_id'], cash_revision_id=position['revision_id']), 'foreign-payment')
    assert response.status_code == 409 and response.json()['code'] == 'SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE'
    assert response.json()['details'] == {'field': 'cash_position_id'}
    assert position['position_id'].encode() not in response.content
    assert position['revision_id'].encode() not in response.content


def test_linked_salary_and_expense_restore_with_exact_evidence(strategy_browser, strategy_owner, tmp_path):
    import sqlite3
    from django.db import connection
    from pam.backup.split_contract import projection
    from pam.backup.split_export import create_personal_backup
    from pam.backup.split_restore import restore_personal
    from pam.market.evidence import BodyStore

    body = prepare(strategy_browser)
    salary = post(strategy_browser, SALARY, body, 'backup-salary')
    assert salary.status_code == 201, salary.content
    result = salary.json()['data']
    expense = post(strategy_browser, FIXED, dict(body, expense_id='rent', settled=True,
        base_generation=result['generation'], base_revision=result['financial_revision_id'],
        cash_revision_id=result['cash_position_revision_id']), 'backup-expense')
    assert expense.status_code == 201, expense.content
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    backup = create_personal_backup(BodyStore(tmp_path / 'bodies'), packages, owner=strategy_owner)
    receipt = restore_personal(backup, packages, restores, 'cash-settlement', owner=strategy_owner)
    assert receipt.status == 'PASS'
    with sqlite3.connect(connection.settings_dict['NAME']) as source, sqlite3.connect(
            restores / 'cash-settlement/database.sqlite3') as target:
        active = projection(source)
        restored = projection(target)
        for table in ('accounts_cashflowevent', 'accounts_cashpositionrevision', 'accounts_financialstaterevision'):
            assert active[table] == restored[table]
import pytest



@pytest.mark.parametrize('strategy_disk', [('accounts', '0022_dca_deductions')], indirect=True)
def test_pre_settlement_personal_archive_restores_and_upgrades(strategy_owner, tmp_path, monkeypatch):
    import sqlite3
    from datetime import date
    from django.db import connection, connections
    from django.db.migrations.executor import MigrationExecutor
    from pam.backup import split_contract, split_export
    from pam.backup.split_restore import restore_personal
    from pam.core.transactions import bump_generation
    from pam.market.evidence import BodyStore

    executor = MigrationExecutor(connection)
    history = executor.loader.project_state([('accounts', '0022_dca_deductions')]).apps
    event_model = history.get_model('accounts', 'CashflowEvent')
    event = event_model.objects.create(owner_id=strategy_owner.pk, kind='BASELINE', as_of_date=date.fromisoformat(DAY),
        amount_minor=10000, idempotency_key='legacy-baseline', request_hash='0' * 64,
        published_generation=bump_generation())
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    def previous_release_package(snapshot, database, record):
        return split_export._personal_package(split_contract.projection(snapshot, omit_sessions=True),
            split_contract.migrations(snapshot), split_contract.schema_hash(snapshot), split_export._hash(database), record)

    with monkeypatch.context() as previous_release:
        previous_release.setattr(split_export, '_personal_from_snapshot', previous_release_package)
        backup = split_export.create_personal_backup(BodyStore(tmp_path / 'bodies'), packages, owner=strategy_owner)
    receipt = restore_personal(backup, packages, restores, 'legacy-cashflow', owner=strategy_owner)
    assert receipt.status == 'PASS'
    restored = restores / 'legacy-cashflow/database.sqlite3'
    with sqlite3.connect(restored) as database:
        original = split_contract.projection(database)['accounts_cashflowevent']
        assert original['columns'] == list(split_contract.LEGACY_CASHFLOW_COLUMNS)
    connections.close_all()
    original_name = connection.settings_dict['NAME']
    try:
        connection.settings_dict['NAME'] = str(restored)
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        from pam.accounts.models import CashflowEvent
        upgraded = CashflowEvent.objects.get(pk=event.pk)
        assert upgraded.amount_minor == 10000
        assert upgraded.cash_position_revision_id is None and upgraded.deduplication_key is None
    finally:
        connections.close_all()
        connection.settings_dict['NAME'] = original_name
