from copy import deepcopy
from datetime import date
import pytest

from tests.account_fixtures import accept, candidate, commit_body, money, post, revise


def test_monthly_check_preserves_report_and_prior_forecast(strategy_browser):
    from pam.accounts.models import FundCalculationCheck
    value = candidate(code='017641')
    value['dca_changes'][0].update(frequency={'schema_version': 1, 'kind': 'WORKDAY'}, effective_date='2026-10-30')
    accepted, _ = accept(strategy_browser, value)
    assert FundCalculationCheck.objects.count() == 1
    first = FundCalculationCheck.objects.get()
    assert first.payload['prediction']['reasons'] == ['BASELINE_MISSING_OR_UNRESOLVED']
    response = strategy_browser.get('/api/v1/system/fund-checks/')
    assert response.status_code == 200
    read = response.json()['data']['rows'][0]
    from datetime import datetime
    assert datetime.fromisoformat(read['checked_at']) == first.created_at
    assert read['as_of_date'] == first.payload['as_of_date']

    value, bases = revise(accepted, cost='1200', units='600')
    value.update(period='2026-11', as_of='2026-11-04')
    value['changes'][0]['reported'] = dict(market_value=money('1180'), unrealized_pl=money('-20'), nav_date='2026-11-03')
    current, binding = accept(strategy_browser, value, bases, key='monthly-november')
    row = FundCalculationCheck.objects.exclude(pk=first.pk).get()
    recorded = deepcopy(row.payload)
    assert row.payload['reported']['unrealized_pl']['value'] == '-20'
    assert row.payload['comparison']['total_cost'] == dict(expected='1100.75', reported='1200.00', difference='99.25', status='DIFFERENCE')
    assert row.payload['comparison']['units']['expected'] is None
    assert 'FEE_UNCONFIRMED' in row.payload['prediction']['reasons']
    assert [r['confirmation']['expected_confirmation_date'] for r in row.payload['prediction']['applications']] == [
        '2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06']

    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'monthly-november')
    assert replay.status_code == 200
    assert FundCalculationCheck.objects.count() == 2
    next_value, next_bases = revise(current, cost='1300', units='620')
    next_bases[current['holdings'][0]['holding_id']]['dca_revision'] = accepted['dca_plans'][0]['revision_id']
    next_value.update(period='2026-11', as_of='2026-11-05')
    accept(strategy_browser, next_value, next_bases, key='monthly-november-correction')
    row.refresh_from_db()
    assert row.payload == recorded
    response = strategy_browser.get('/api/v1/system/fund-checks/')
    assert response.status_code == 200, response.content
    assert len(response.json()['data']['rows']) == 3


def test_reported_cost_mismatch_cannot_be_accepted(strategy_browser):
    from tests.account_fixtures import preview
    value = candidate(dca=False)
    value['changes'][0]['reported'] = dict(market_value=money('900'), unrealized_pl=money('-50'), nav_date=None)
    response = preview(strategy_browser, value)
    assert response.status_code == 400
    assert response.json()['code'] == 'REPORTED_FUND_COST_MISMATCH'


def test_month_end_waiting_application_carries_into_next_baseline_period(strategy_browser):
    from pam.accounts.models import FundCalculationCheck
    value = candidate(code='017641')
    value.update(period='2026-10', as_of='2026-10-30')
    value['dca_changes'][0].update(frequency={'schema_version': 1, 'kind': 'WORKDAY'}, effective_date='2026-10-30')
    accepted, _ = accept(strategy_browser, value)
    value, bases = revise(accepted)
    value.update(period='2026-11', as_of='2026-11-03')
    accept(strategy_browser, value, bases, key='month-end-pending')
    row = FundCalculationCheck.objects.order_by('-created_at').first()
    assert row.payload['prediction']['applications'][0]['date'] == '2026-10-30'
    assert row.payload['comparison']['total_cost']['expected'] == '1050.50'


def test_zero_amount_plan_never_blocks_a_later_holding_confirmation(strategy_browser):
    from pam.accounts.models import FundCalculationCheck
    value = candidate(code='017641')
    value.update(period='2026-10', as_of='2026-10-30')
    value['dca_changes'][0].update(amount=money('0'), frequency={'schema_version': 1, 'kind': 'WORKDAY'}, effective_date='2026-10-30')
    accepted, _ = accept(strategy_browser, value)
    value, bases = revise(accepted)
    value.update(period='2026-11', as_of='2026-11-03')
    accept(strategy_browser, value, bases, key='zero-plan-confirmation')
    row = FundCalculationCheck.objects.order_by('-created_at').first()
    assert row.payload['prediction']['applications'] == []
    assert row.payload['comparison']['units']['status'] == 'MATCH'


def test_report_including_pending_purchase_cost_is_not_compared_as_settled_cost(strategy_browser):
    from pam.accounts.models import FundCalculationCheck
    value = candidate(code='017641', dca=False)
    accepted, _ = accept(strategy_browser, value)
    value, bases = revise(accepted, cost='1100.25')
    value['changes'][0]['in_transit'] = dict(kind='AMOUNT', value=money('100'), included_in_total_cost='YES',
        included_in_cash='NO', attribution='HOLDING')
    accept(strategy_browser, value, bases, key='pending-cost-confirmation')
    row = FundCalculationCheck.objects.order_by('-created_at').first()
    assert row.payload['comparison']['total_cost']['status'] == 'NOT_EVALUATED'
    assert 'REPORTED_PENDING_BASIS_UNRESOLVED' in row.payload['prediction']['reasons']


@pytest.mark.parametrize('active', [True, False])
def test_future_effective_plan_revision_does_not_revive_the_replaced_plan(strategy_browser, active):
    from pam.accounts.models import DCAPlan, FundCalculationCheck
    from pam.api.fund_checks import upcoming
    value = candidate(code='017641')
    value.update(period='2026-10', as_of='2026-10-30')
    value['dca_changes'][0].update(frequency={'schema_version': 1, 'kind': 'WORKDAY'}, effective_date='2026-10-30')
    accepted, _ = accept(strategy_browser, value)
    plan_value, bases = revise(accepted, dca=True)
    plan_value.update(changes=[], period='2026-11', as_of='2026-11-02')
    plan_value['dca_changes'][0].update(active=active, frequency={'schema_version': 1, 'kind': 'WORKDAY'}, effective_date='2026-11-10')
    changed, _ = accept(strategy_browser, plan_value, bases, key='future-effective-plan')
    value, bases = revise(accepted)
    value.update(period='2026-11', as_of='2026-11-04')
    bases[accepted['holdings'][0]['holding_id']]['dca_revision'] = changed['dca_plans'][0]['revision_id']
    accept(strategy_browser, value, bases, key='future-plan-holding-check')
    row = FundCalculationCheck.objects.order_by('-created_at').first()
    assert row.payload['comparison']['total_cost']['expected'] == '1050.50'
    owner_id = DCAPlan.objects.get().owner_id
    projected = upcoming(owner_id, date(2026, 11, 4))
    if active:
        assert projected[0]['confirmation']['application_date'] == '2026-11-10'
    else:
        assert projected == []


def test_personal_backup_restores_the_exact_immutable_check(strategy_browser, strategy_owner, tmp_path):
    import sqlite3
    from pam.accounts.models import FundCalculationCheck
    from pam.backup.split_export import create_personal_backup
    from pam.backup.split_restore import restore_personal
    from pam.market.evidence import BodyStore
    accept(strategy_browser, candidate(dca=False))
    check = FundCalculationCheck.objects.get()
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    record = create_personal_backup(BodyStore(tmp_path / 'bodies'), packages, owner=strategy_owner)
    receipt = restore_personal(record, packages, restores, 'fund-check', owner=strategy_owner)
    assert receipt.status == 'PASS'
    with sqlite3.connect(restores / 'fund-check' / 'database.sqlite3') as database:
        assert database.execute('SELECT payload_hash FROM accounts_fundcalculationcheck WHERE id=?',
            [check.pk.hex]).fetchone() == (check.payload_hash,)


def test_upcoming_estimate_includes_unheld_low_vol_plan(strategy_browser):
    from uuid import uuid4
    from pam.accounts.models import DCAPlan
    from pam.api.fund_checks import upcoming
    value = candidate(code='021707', bucket='china_low_vol_dividend')
    value['changes'] = []
    plan = value['dca_changes'][0]
    plan.pop('holding_id')
    plan.update(plan_id=str(uuid4()), fund_code='021707', frequency={'schema_version': 1, 'kind': 'WORKDAY'}, effective_date='2026-11-02')
    accept(strategy_browser, value)
    owner_id = DCAPlan.objects.get().owner_id
    projected = upcoming(owner_id, date(2026, 11, 2))
    assert projected[0]['confirmation']['expected_confirmation_date'] == '2026-11-03'


def test_check_is_immutable_and_archive_rejects_a_rebound_report(strategy_browser):
    import json
    import sqlite3
    import pytest
    from django.db import connection, IntegrityError, transaction
    from pam.accounts.models import FundCalculationCheck
    from pam.backup import split_contract
    from pam.backup.restore import RestoreInvalid
    accept(strategy_browser, candidate(dca=False))
    row = FundCalculationCheck.objects.get()
    with pytest.raises(IntegrityError, match='IMMUTABLE_RECORD'), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('DELETE FROM accounts_fundcalculationcheck WHERE id=%s', [row.pk.hex])
    with sqlite3.connect(connection.settings_dict['NAME']) as database:
        tables = split_contract.projection(database)
    check = tables['accounts_fundcalculationcheck']['rows'][0]
    columns = split_contract.TABLES['accounts_fundcalculationcheck']
    payload = json.loads(check[columns.index('payload')])
    payload['comparison']['units']['reported'] = '999999'
    check[columns.index('payload')] = split_contract.canonical(payload).decode()
    check[columns.index('payload_hash')] = split_contract.digest(payload)
    with pytest.raises(RestoreInvalid, match='fund check'):
        split_contract.validate_tables(tables)
