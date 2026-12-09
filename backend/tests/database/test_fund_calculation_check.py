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

def test_dated_historical_evidence_is_signed_replayable_and_independent(strategy_browser):
    from tests.account_fixtures import preview
    from pam.accounts.models import HoldingRevision, AccountConfirmation
    from pam.core.transactions import read_generation

    first, _ = accept(strategy_browser, candidate(dca=False))
    current_value, bases = revise(first, units='90')
    current_value.update(period='2026-11', as_of='2026-11-03')
    latest, _ = accept(strategy_browser, current_value, bases, key='dated-latest')
    value, bases = revise(latest, units='15', cost='25')
    value.update(period='2026-10', as_of='2026-10-15')
    value['changes'][0]['reported'] = dict(market_value=money('30'), unrealized_pl=money('5'), nav_date=None)
    identity = first['holdings'][0]['holding_id']
    route = f'/api/v1/holdings/{identity}/fund-check/'
    response = strategy_browser.get(route, {'as_of': value['as_of']})
    assert response.status_code == 200
    context = response.json()['data']
    assert context['mode'] == 'HISTORICAL'
    assert context['baseline_revision_id'] == first['holdings'][0]['revision_id']
    assert context['prediction']['expected']['units'] == '12.345678'
    assert context['records'] == []
    assert preview(strategy_browser, value, bases).status_code == 409
    value['fund_check_basis'] = context['basis_hash']
    binding = preview(strategy_browser, value, bases).json()['data']
    body = commit_body(binding)
    forged = deepcopy(body)
    forged['candidate']['fund_check_basis'] = 'e' * 64
    assert post(strategy_browser, '/api/v1/manual-confirmations/commit/', forged, 'dated-key').status_code == 409
    before = read_generation()
    competing = preview(strategy_browser, value, bases).json()['data']
    saved = post(strategy_browser, '/api/v1/manual-confirmations/commit/', body, 'dated-key')
    assert saved.status_code == 201, saved.content
    assert saved.json()['data']['historical_only'] is True
    fence = dict(preview_id=body['preview_id'], content_hash=body['content_hash'], base_generation=body['base_generation'])
    assert post(strategy_browser, '/api/v1/investments/abandon/', {**fence, 'content_hash': 'f' * 64}).status_code == 409
    resolved = post(strategy_browser, '/api/v1/investments/abandon/', fence)
    assert resolved.status_code == 200
    assert resolved.json()['data']['lookup'] == 'FOUND'
    from types import SimpleNamespace
    from pam.accounts.errors import ConfirmationError
    from pam.accounts.investment_settlement import abandon_investment
    with pytest.raises(ConfirmationError, match='PREVIEW_OWNER_OR_HASH_DIFFERS'):
        abandon_investment(SimpleNamespace(pk=-1), **fence)

    assert post(strategy_browser, '/api/v1/manual-confirmations/commit/', body, 'dated-key').status_code == 200
    assert post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(competing), 'competing').status_code == 409
    assert read_generation() == before + 1
    assert AccountConfirmation.objects.count() == HoldingRevision.objects.count() == 2
    row = strategy_browser.get(route, {'as_of': value['as_of']}).json()['data']['records'][0]
    assert row['comparison']['units']['difference'] == '2.654322'
    assert row['reported']['nav_date'] is None
    assert strategy_browser.get(route, {'as_of': '2026-10-16'}).json()['data']['records'] == []
    assert strategy_browser.get(route.replace(identity, '00000000-0000-4000-8000-000000000001'), {'as_of': value['as_of']}).status_code == 404
    assert strategy_browser.get(route, {'as_of': '2026-09-01'}).json()['data']['prediction']['expected']['units'] is None


def test_dated_current_correction_preserves_original_prediction(strategy_browser):
    from pam.accounts.models import FundCalculationCheck
    first, _ = accept(strategy_browser, candidate(dca=False))
    value, bases = revise(first, units='19')
    value.update(period='2026-10', as_of='2026-10-02')
    value['changes'][0]['reported'] = dict(market_value=money('1000.25'), unrealized_pl=money('0'), nav_date=None)
    route = '/api/v1/holdings/' + first['holdings'][0]['holding_id'] + '/fund-check/'
    selected = strategy_browser.get(route, {'as_of': value['as_of']})
    assert selected.status_code == 200
    value['fund_check_basis'] = selected.json()['data']['basis_hash']
    saved, _ = accept(strategy_browser, value, bases, key='dated-current')
    value['changes'][0]['units']['value'] = '20'
    bases[first['holdings'][0]['holding_id']]['holding_revision'] = saved['holdings'][0]['revision_id']
    value['fund_check_basis'] = strategy_browser.get(route, {'as_of': value['as_of']}).json()['data']['basis_hash']
    accept(strategy_browser, value, bases, key='dated-correction')
    checks = list(FundCalculationCheck.objects.order_by('created_at'))
    assert checks[-1].payload['prediction'] == checks[-2].payload['prediction']
    assert [row['comparison']['units']['reported'] for row in strategy_browser.get(route, {'as_of': value['as_of']}).json()['data']['records']] == ['20','19']


def test_dated_check_exact_nav_plan_dates_archive_replay_and_ownership(strategy_browser, strategy_owner, tmp_path, publish_nav):
    import sqlite3
    from datetime import datetime, timezone
    from django.contrib.auth import get_user_model
    from django.db import connection, IntegrityError, transaction
    from pam.accounts.models import DatedFundCheck, Holding
    from pam.backup.split_export import create_personal_backup
    from pam.backup.split_restore import restore_personal
    from pam.market.evidence import BodyStore
    from pam.market.fund_live_nav import resolve_live_nav_contract
    initial = candidate(code='017641')
    initial['dca_changes'][0]['amount'] = money('0')
    first, _ = accept(strategy_browser, initial)
    value, bases = revise(first)
    value.update(period='2026-10', as_of='2026-10-25')
    latest, _ = accept(strategy_browser, value, bases, key='october-current')
    value, bases = revise(latest)
    holding_id = first['holdings'][0]['holding_id']
    bases[holding_id]['dca_revision'] = first['dca_plans'][0]['revision_id']
    route = f'/api/v1/holdings/{holding_id}/fund-check/'
    contract = resolve_live_nav_contract('017641')
    for day in (15, 16):
        publish_nav(contract, contract.spec, date(2026, 10, day), datetime(2026, 10, day, 15, tzinfo=timezone.utc), str(day))
    first_day = strategy_browser.get(route, {'as_of': '2026-10-15', 'nav_date':'2026-10-15'}).json()['data']
    second_day = strategy_browser.get(route, {'as_of': '2026-10-16', 'nav_date':'2026-10-16'}).json()['data']
    assert first_day['prediction']['valuation_nav']['value'] == '15'
    assert second_day['prediction']['valuation_nav']['value'] == '16'
    assert first_day['plan']['revision_id'] == first['dca_plans'][0]['revision_id']
    assert first_day['basis_hash'] != second_day['basis_hash']
    value.update(period='2026-10', as_of='2026-10-15', fund_check_basis=first_day['basis_hash'])
    value['changes'][0]['reported'] = dict(market_value=money('1000.25'), unrealized_pl=money('0'), nav_date='2026-10-15')
    evidence, _ = accept(strategy_browser, value, bases, key='historical-archive')
    row = DatedFundCheck.objects.get()
    lookup = strategy_browser.get(route, {'preview_id': evidence['preview_id']}).json()['data']['receipt']
    assert lookup == evidence
    with pytest.raises(IntegrityError, match='IMMUTABLE_RECORD'), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute('DELETE FROM accounts_datedfundcheck WHERE id=%s', [row.pk.hex])
    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    record = create_personal_backup(BodyStore(tmp_path / 'bodies'), packages, owner=strategy_owner)
    assert restore_personal(record, packages, restores, 'dated-check', owner=strategy_owner).status == 'PASS'
    with sqlite3.connect(restores / 'dated-check' / 'database.sqlite3') as restored:
        assert restored.execute('SELECT payload_hash FROM accounts_datedfundcheck WHERE id=?', [row.pk.hex]).fetchone() == (row.payload_hash,)
    from uuid import uuid4
    from pam.backup import split_contract
    from pam.backup.financial_state import validate_financial_state
    from pam.backup.restore import RestoreInvalid
    from pam.core.postgresql_guards import _source_guards
    with sqlite3.connect(connection.settings_dict['NAME']) as database:
        catalog = database.execute("SELECT tbl_name,name,sql FROM sqlite_master WHERE type='trigger' ORDER BY rowid DESC")
        _source_guards(catalog.fetchall(), asset_removal=True, cash_account_settlement=True, bond_bank=True)
        tables = split_contract.projection(database)
    refusal = dict(id=uuid4().hex, owner_id=strategy_owner.pk, preview_id=row.preview_id.hex,
                   content_hash=row.content_hash, base_generation=row.published_generation - 1,
                   published_generation=row.published_generation, created_at=row.created_at.isoformat())
    target = tables['accounts_investmentresolution']
    values = [refusal[key] for key in target['columns']]
    target['rows'].append(values)
    with pytest.raises(RestoreInvalid, match='financial state'):
        validate_financial_state(tables)
    with pytest.raises(IntegrityError, match='completed preview cannot be abandoned'), transaction.atomic(), connection.cursor() as cursor:
        columns = ','.join(target['columns'])
        params = ','.join(['%s'] * len(values))
        cursor.execute(f'INSERT INTO accounts_investmentresolution ({columns}) VALUES ({params})', values)
    owner2 = get_user_model().objects.create_user(username='foreign-synthetic')
    source = Holding.objects.get(pk=holding_id)
    other = Holding.objects.create(owner=owner2, module=source.module, fund=source.fund, bucket=source.bucket)
    assert strategy_browser.get(f'/api/v1/holdings/{other.pk}/fund-check/', {'as_of': '2026-10-15'}).status_code == 403


@pytest.fixture
def publish_nav(tmp_path):
    from decimal import Decimal
    from hashlib import sha256
    from pam.market.contracts import NAV, canonical
    from pam.market.evidence import archive, BodyStore
    from pam.market.models import Observation
    from pam.market.registry import register_source

    store = BodyStore(tmp_path / 'bodies')

    def publish(contract, spec, on, instant, value, previous=None):
        source = register_source(spec)
        evidence = archive(source, store, f'{contract.code}-{spec.version}-{on}-{value}'.encode(), fetched_at=instant,
            mime_type=spec.mime_types[0], request_path=spec.paths[0], parser_version=contract.parser, as_of_date=on)
        nav = NAV(contract.code, contract.share_class, contract.currency, on, Decimal(value))
        payload = nav.payload()
        return Observation.objects.create(source=source, evidence=evidence, kind='nav', semantic_key=contract.key,
            as_of_date=on, calendar_id=spec.calendar_id, source_timezone=spec.timezone, created_at=instant,
            previous_identity=previous.pk if previous else None, nav_revision=1 if previous else 0,
            payload=payload, payload_hash=sha256(canonical(payload).encode()).hexdigest())
    return publish


def test_captured_nav_contracts_use_exact_source_date_and_cutoff(strategy_disk, publish_nav):
    from dataclasses import replace
    from datetime import datetime, timedelta, timezone
    from pam.accounts.fund_reconciliation import _captured_navs
    from pam.market import dividend_live_nav, fund_live_nav, gold_nav

    day = date(2026, 10, 15)
    cutoff = datetime(2026, 10, 16, 1, tzinfo=timezone.utc)
    for contract in (fund_live_nav.resolve_live_nav_contract('006075'),
                     dividend_live_nav.resolve_contract('005125'), gold_nav.resolve_contract('000216')):
        accepted = publish_nav(contract, contract.spec, day, cutoff, '1.25')
        publish_nav(contract, replace(contract.spec, version='synthetic-other-version'), day, cutoff, '9.99')
        publish_nav(contract, replace(contract.spec, identifier='synthetic-unrelated-source'), day, cutoff, '9.90')
        publish_nav(replace(contract, code='123456'), contract.spec, day, cutoff, '9.80')
        publish_nav(contract, contract.spec, day - timedelta(days=1), cutoff, '5.50')
        corrected = publish_nav(contract, contract.spec, day, cutoff + timedelta(seconds=1), '1.30', accepted)
        selected = _captured_navs(contract.code, day, day, cutoff)
        assert selected == {day.isoformat(): dict(value='1.25', observation_id=str(accepted.pk), payload_hash=accepted.payload_hash)}
        assert _captured_navs(contract.code, day, day, cutoff + timedelta(seconds=1))[day.isoformat()]['observation_id'] == str(corrected.pk)
