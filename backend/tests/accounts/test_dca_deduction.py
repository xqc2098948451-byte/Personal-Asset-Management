from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.test import Client

from tests.account_fixtures import accept, candidate, money, post, preview, quantity
from tests.cash_fixtures import candidate as cash_candidate
from tests.jobs.test_formal_account_runtime import managed_users  # noqa: F401


BIND = '/api/v1/cash/dca-bindings/'
RECORDS = '/api/v1/cash/dca-deductions/'
DAY = date(2026, 10, 1)
AT = datetime(2026, 10, 1, 9, tzinfo=timezone.utc)
TERMS = {'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0.25'}


@pytest.fixture
def book(strategy_browser, strategy_owner, monkeypatch, request):
    cadence = getattr(request, 'param', 'DAILY')
    value = candidate(bucket='china_low_vol_dividend', code='021707')
    value['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    value['dca_changes'][0].update(frequency={'schema_version': 1, 'kind': cadence}, effective_date='2026-09-01',
        **({'purchase_terms': TERMS} if cadence != 'LEGACY' else {}))
    if cadence == 'LEGACY':
        value['dca_changes'][0]['frequency']['kind'] = 'DAILY'
    fund, _ = accept(strategy_browser, value)
    cash, _ = accept(strategy_browser, cash_candidate(amount='10'), key='dca-cash')
    plan = fund['dca_plans'][0]['plan_id']
    position = cash['cash_positions'][0]['position_id']
    monkeypatch.setattr('django.utils.timezone.now', lambda: AT - timedelta(minutes=1))
    return strategy_browser, strategy_owner, plan, position


def bind(book):
    browser, _, plan, position = book
    response = post(browser, BIND, {'plan_id': plan, 'cash_position_id': position})
    assert response.status_code == 200, response.content


def test_binding_requires_auth_and_csrf_and_lists_owner_accounts(book):
    browser, _, plan, position = book
    assert Client().get(RECORDS).status_code == 403
    assert browser.post(BIND, {'plan_id': plan, 'cash_position_id': position},
                        content_type='application/json').status_code == 403
    bind(book)
    data = browser.get(RECORDS).json()['data']
    assert data['plans'][0]['cash_position_id'] == position
    assert [row['id'] for row in data['cash_accounts']] == [position]
    assert data['records'] == []


@pytest.mark.parametrize('book', ['LEGACY'], indirect=True)
def test_binding_requires_purchase_terms_but_allows_unbinding(book):
    from pam.accounts.models import DCACashBinding
    from pam.core.transactions import read_generation

    browser, _, plan, position = book
    DCACashBinding.objects.create(plan_id=plan, cash_position_id=position, bound_at=AT)
    generation = read_generation()
    response = post(browser, BIND, {'plan_id': plan, 'cash_position_id': position})
    assert (response.status_code, response.json().get('code')) == (409, 'DCA_PURCHASE_TERMS_REQUIRED')
    assert read_generation() == generation
    assert post(browser, BIND, {'plan_id': plan, 'cash_position_id': None}).status_code == 200
    assert DCACashBinding.objects.get(plan_id=plan).cash_position_id is None


@pytest.mark.parametrize('book', ['LEGACY'], indirect=True)
def test_old_pending_deductions_remain_visible_with_their_reason(book, monkeypatch):
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision

    browser, _, plan, position = book
    revision = DCAPlanRevision.objects.get(plan_id=plan)
    common = dict(plan_id=plan, plan_revision=revision, cash_position_id=position, amount_minor=5025)
    pending = DCADeductionRecord.objects.create(**common, deduction_date=DAY)
    DCADeductionRecord.objects.create(**common, deduction_date=DAY + timedelta(days=1), status='REVERSED')
    recent = DCADeductionRecord.objects.create(**common, deduction_date=DAY + timedelta(days=10), status='REVERSED')
    monkeypatch.setattr('django.utils.timezone.now', lambda: AT + timedelta(days=35))
    rows = browser.get(RECORDS).json()['data']['records']
    assert [(row['id'], row.get('pending_reason')) for row in rows] == [
        (str(recent.pk), None), (str(pending.pk), 'MISSING_PURCHASE_TERMS')]
    assert 'pending_reason' in rows[0]


@pytest.mark.parametrize('book', ['LEGACY'], indirect=True)
def test_legacy_deduction_settles_using_updated_terms_without_rewriting_original(book, tmp_path):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision
    from tests.account_fixtures import revise

    browser, owner, plan, position = book
    original = DCAPlanRevision.objects.get(plan_id=plan)
    row = DCADeductionRecord.objects.create(plan_id=plan, plan_revision=original, cash_position_id=position,
        amount_minor=5025, deduction_date=DAY, created_at=AT)
    target = DAY + timedelta(days=7)
    later = AT + timedelta(days=8)
    nav = _capture_nav(tmp_path, target, later)
    as_of = max(later, nav.created_at)
    assert not refresh_deductions(owner.pk, at=as_of)
    assert browser.get(RECORDS).json()['data']['records'][0].get('pending_reason') == 'MISSING_PURCHASE_TERMS'

    holding = original.plan.holding
    value, bases = revise({'module': 'equity', 'holdings': [
        {'holding_id': str(holding.pk), 'revision_id': str(holding.revisions.get().pk)}],
        'dca_plans': [{'revision_id': str(original.pk)}]}, dca=True)
    value['dca_changes'][0].update(active=True, purchase_terms=TERMS)
    accept(browser, value, bases, key='legacy-dca-add-terms')
    assert browser.get(RECORDS).json()['data']['records'][0]['pending_reason'] is None

    assert refresh_deductions(owner.pk, at=as_of)
    row.refresh_from_db()
    original.refresh_from_db()
    assert row.plan_revision_id == original.pk and original.purchase_terms is None
    assert (row.status, row.confirmation_nav_date, row.confirmation_observation_id) == ('CONFIRMED', target, nav.pk)
    assert (row.confirmed_units_micro, row.net_amount_minor, row.fee_minor) == (25_000_000, 5000, 25)
    assert browser.get(RECORDS).json()['data']['records'][0]['pending_reason'] is None
    assert not refresh_deductions(owner.pk, at=as_of)


def test_daily_cutoff_negative_balance_pending_conservation_and_reversal(book):
    from pam.accounts.dca_deduction import cash_delta, refresh_deductions
    from pam.accounts.models import CashPositionRevision, DCADeductionRecord

    browser, owner, _, position = book
    bind(book)
    refresh_deductions(owner.pk, at=AT - timedelta(microseconds=1))
    assert not DCADeductionRecord.objects.exists()
    refresh_deductions(owner.pk, at=AT)
    refresh_deductions(owner.pk, at=AT)
    row = DCADeductionRecord.objects.get()
    assert row.status == 'PENDING_NAV' and row.deduction_date == DAY
    stored = browser.get(RECORDS).json()['data']['records'][0]
    assert stored['expected_confirmation_date'] == '2026-10-09'
    assert stored['confirmation_nav_date'] is None
    revision = CashPositionRevision.objects.get(position_id=position)
    effective = revision.amount_minor + cash_delta(revision, [row])
    assert effective == -4025
    assert effective + row.amount_minor == 1000
    route = f'{RECORDS}{row.pk}/reverse/'
    assert browser.post(route, {}, content_type='application/json').status_code == 403
    assert post(browser, route, {}).status_code == 200
    row.refresh_from_db()
    reversed_at = row.reversed_at
    assert row.status == 'REVERSED' and cash_delta(revision, [row]) == 0
    assert browser.get(RECORDS).json()['data']['records'][0]['expected_confirmation_date'] is None
    assert post(browser, route, {}).status_code == 200
    row.refresh_from_db()
    assert row.reversed_at == reversed_at


@pytest.mark.parametrize(('book', 'offsets'), [
    ('DAILY', list(range(9))), ('WORKDAY', [7, 8]), ('WEEKLY', [5]), ('MONTHLY', [0]),
], indirect=['book'])
def test_cadence_uses_natural_or_subscription_dates(book, offsets):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import DCADeductionRecord

    _, owner, _, _ = book
    bind(book)
    refresh_deductions(owner.pk, at=AT + timedelta(days=8))
    assert list(DCADeductionRecord.objects.order_by('deduction_date').values_list('deduction_date', 'amount_minor')) == [
        (DAY + timedelta(days=offset), 5025) for offset in offsets]


@pytest.mark.parametrize(('balance_day', 'created_at', 'expected'), [
    (DAY - timedelta(days=1), AT, -5025),
    (DAY, AT - timedelta(microseconds=1), -5025),
    (DAY, AT, 0),
    (DAY, AT + timedelta(minutes=1), 0),
    (DAY + timedelta(days=1), AT, 0),
])
def test_cash_reconciliation_anchor(balance_day, created_at, expected):
    from pam.accounts.dca_deduction import cash_delta

    revision = SimpleNamespace(as_of_date=balance_day, created_at=created_at)
    row = SimpleNamespace(deduction_date=DAY, status='PENDING_NAV', confirmed_at=None, reversed_at=None, amount_minor=5025)
    assert cash_delta(revision, [row]) == expected


@pytest.mark.parametrize(('status', 'limit', 'reason'), [
    ('SUSPENDED', None, 'DCA_PURCHASE_SUSPENDED'),
    ('LIMITED', '50.24', 'DCA_PURCHASE_LIMIT_EXCEEDED'),
    ('LIMITED', '50.25', ''),
])
def test_confirmed_fund_restrictions_skip_only_when_applicable(book, monkeypatch, status, limit, reason):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import DCADeductionRecord

    _, owner, _, _ = book
    event = dict(share_code='021707', currency='CNY', channel='ALL_CHANNELS', source_date=DAY.isoformat(),
                 effective_date=DAY.isoformat(), revision='synthetic', status=status, limit=limit)
    monkeypatch.setattr('pam.market.fund_disclosure_store.current_events',
                        lambda **_: [SimpleNamespace(payload={'events': [event]})])
    bind(book)
    refresh_deductions(owner.pk, at=AT)
    row = DCADeductionRecord.objects.get()
    assert (row.status, row.skip_reason) == ('SKIPPED' if reason else 'PENDING_NAV', reason)


def _capture_nav(tmp_path, day, at):
    from pam.jobs.formal_inputs import _nav_contracts
    from pam.market.contracts import NAV
    from pam.market.evidence import BodyStore, archive
    from pam.market.observations import accept as accept_observation
    from pam.market.registry import register_source

    contract = _nav_contracts()['021707']
    source = register_source(contract.spec)
    evidence = archive(source, BodyStore(tmp_path / 'bodies'), b'synthetic daily NAV fixture',
        fetched_at=at, as_of_date=day, mime_type=contract.spec.mime_types[0],
        request_path=contract.spec.paths[0], parser_version=contract.parser)
    return accept_observation(source, evidence, NAV('021707', contract.share_class, 'CNY', day, Decimal('2')),
                              observed_on=at.date())


@pytest.mark.parametrize(('module', 'code', 'bucket', 'deduction_day', 'target', 'expected'), [
    ('equity', '021707', 'china_low_vol_dividend', date(2026, 9, 30), date(2026, 9, 30), date(2026, 10, 8)),
    ('gold', '000307', None, date(2026, 10, 1), date(2026, 10, 8), date(2026, 10, 9)),
    ('equity', '019172', 'nasdaq100', date(2026, 10, 10), date(2026, 10, 12), date(2026, 10, 14)),
    ('equity', '019172', 'nasdaq100', date(2026, 10, 16), date(2026, 10, 16), date(2026, 10, 20)),
])
def test_settlement_waits_for_open_day_confirmation_and_uses_application_nav(
        monkeypatch, module, code, bucket, deduction_day, target, expected):
    from unittest.mock import Mock
    from pam.accounts import dca_deduction as deduction

    nav = SimpleNamespace(pk=uuid4(), payload={'unit_nav': '2'})
    exact_nav = Mock(return_value=nav)
    monkeypatch.setattr(deduction, '_exact_nav', exact_nav)
    plan = SimpleNamespace(module=module, fund=SimpleNamespace(fund_code=code), holding_id=uuid4(),
                           holding=SimpleNamespace(bucket=bucket))
    terms = {'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0.25'}
    row = SimpleNamespace(plan=plan, deduction_date=deduction_day, status='PENDING_NAV', amount_minor=5025,
                          plan_revision=SimpleNamespace(purchase_terms=terms), save=Mock())
    for day in (target, expected - timedelta(days=1)):
        at = datetime.combine(day, AT.time(), timezone.utc)
        assert deduction._settle(row, day, at) is False
        assert row.status == 'PENDING_NAV'
    exact_nav.assert_not_called()
    row.save.assert_not_called()

    at = datetime.combine(expected, AT.time(), timezone.utc)
    assert deduction._settle(row, expected, at) is True
    exact_nav.assert_called_once_with(code, target, at)
    assert (row.status, row.confirmation_nav_date, row.confirmation_observation_id) == ('CONFIRMED', target, nav.pk)
    assert (row.confirmed_units_micro, row.net_amount_minor, row.fee_minor) == (25_000_000, 5000, 25)


def _valuation(owner, at, *, observation_ids=()):
    from pam.calculation.assessment import calculate
    from pam.calculation.inputs import capture_inputs
    from pam.market.retention import OwnerRegistry
    from pam.strategy.service import current_activation

    capture = capture_inputs(owner_id=owner.pk, strategy_version_id=current_activation(owner.pk).strategy_version_id,
        valuation_date=at.date(), valuation_at=at, owners=OwnerRegistry(), data_status='FRESH',
        observation_ids=observation_ids, calculation_closure_enabled=True, active_nav_only=True)
    return {key: metric.value for key, metric in calculate(capture).metrics}


@pytest.mark.parametrize('manual_override', [False, True])
def test_valuation_conserves_assets_then_confirms_only_with_exact_nav(book, tmp_path, manual_override):
    from pam.accounts.dca_deduction import refresh_deductions, reverse_deduction
    from pam.accounts.models import AccountConfirmation, DCADeductionRecord, DCAPlan
    from pam.core.transactions import bump_generation, run_short_write
    from pam.core.values import utc_now
    from pam.market.retention import Policy, configure_policy
    from tests.account_fixtures import revise

    browser, owner, plan, _ = book

    def confirm_empty_modules():
        for module in ('bond', 'gold'):
            AccountConfirmation.objects.create(owner=owner, module=module, period='2026-09',
                as_of_date=DAY - timedelta(days=1), confirmed_at=AT - timedelta(days=1), source_kind='USER_MANUAL',
                content_hash='1' * 64, preview_id=uuid4(), idempotency_key=f'empty-{module}', request_hash='2' * 64,
                published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')

    run_short_write(confirm_empty_modules)
    configure_policy(Policy(version='UDR004-v1'))
    bind(book)
    refresh_deductions(owner.pk, at=AT)
    pending = _valuation(owner, AT)
    assert pending['allocation.cash_total'] == Decimal('-40.25')
    assert pending['allocation.pending_investment'] == Decimal('50.25')
    assert pending['allocation.personal_total'] == Decimal('10')
    row = DCADeductionRecord.objects.get()
    assert row.status == 'PENDING_NAV'
    assert post(browser, BIND, {'plan_id': plan, 'cash_position_id': None}).status_code == 200

    target = DAY + timedelta(days=7)
    later = datetime.combine(target + timedelta(days=1), AT.time(), timezone.utc)
    wrong_nav = _capture_nav(tmp_path, target - timedelta(days=1), later)
    refresh_deductions(owner.pk, at=max(later, wrong_nav.created_at))
    row.refresh_from_db()
    assert row.status == 'PENDING_NAV'
    exact_nav = _capture_nav(tmp_path, target, later)
    observed_at = max(later, exact_nav.created_at, wrong_nav.created_at)
    refresh_deductions(owner.pk, at=observed_at)
    row.refresh_from_db()
    assert (row.status, row.confirmation_nav_date, row.confirmed_units_micro, row.net_amount_minor, row.fee_minor) == (
        'CONFIRMED', target, 25_000_000, 5000, 25)
    confirmed = _valuation(owner, observed_at, observation_ids=(exact_nav.pk,))
    assert confirmed['allocation.pending_investment'] == 0
    assert confirmed['allocation.equity'] == 50
    assert confirmed['equity.total_cost'] == Decimal('50.25')
    assert confirmed['allocation.personal_total'] == Decimal('9.75')

    if manual_override:
        plan_row = DCAPlan.objects.get(pk=plan)
        holding = plan_row.holding
        previous = {'module': 'equity', 'holdings': [
            {'holding_id': str(holding.pk), 'revision_id': str(holding.revisions.get().pk)}],
            'dca_plans': [{'revision_id': str(plan_row.revisions.get().pk)}]}
        value, bases = revise(previous, cost='50.25', units='25')
        accept(browser, value, bases, key='manual-dca-holding')
        observed_at = utc_now()
        manual = _valuation(owner, observed_at, observation_ids=(exact_nav.pk,))
        assert manual['equity.total_cost'] == Decimal('50.25')
        assert manual['allocation.equity'] == 50

    assert reverse_deduction(owner.pk, row.pk, at=observed_at).status == 'REVERSED'
    restored = _valuation(owner, observed_at, observation_ids=(exact_nav.pk,))
    assert restored['allocation.personal_total'] == (60 if manual_override else 10)
    assert restored['equity.total_cost'] == (Decimal('50.25') if manual_override else 0)


def test_bound_cash_archive_is_blocked_until_unbound(book):
    from pam.accounts.models import CashPositionRevision
    from pam.core.transactions import read_generation

    browser, _, plan, _ = book
    cash, _ = accept(browser, cash_candidate(amount='0'), key='zero-dca-cash')
    position = cash['cash_positions'][0]['position_id']
    bind((browser, None, plan, position))
    revision = CashPositionRevision.objects.get(position_id=position)
    value = dict(schema_version=1, module='cash', period='2026-10', as_of=DAY.isoformat(),
        changes=[{'operation': 'ARCHIVE', 'position_id': position}], carry_forward=[], dca_changes=[])
    route = f'/api/v1/holdings/{position}/archive/preview/'
    bases = {position: {'cash_revision': str(revision.pk)}}
    response = preview(browser, value, bases, route=route)
    assert response.status_code == 409 and response.json()['code'] == 'CASH_ACCOUNT_BOUND_TO_DCA'
    assert post(browser, BIND, {'plan_id': plan, 'cash_position_id': None}).status_code == 200
    assert preview(browser, value, bases, generation=read_generation(), route=route).status_code == 200


def test_managed_investor_cannot_read_link_or_reverse_another_book(managed_users):
    from django.utils import timezone as django_timezone
    from pam.accounts.dca_deduction import SHANGHAI, cutoff, refresh_deductions
    from pam.accounts.models import DCADeductionRecord
    from tests.api.test_managed_accounts import client_for

    first, second = managed_users('dca-first'), managed_users('dca-second')
    browsers = []
    password = 'Synthetic investor only 314! Alpha'
    for user in (first, second):
        user.set_password(password)
        user.save(update_fields=['password'])
        browsers.append(client_for(user.username, password))
    own, other = browsers
    value = candidate(code='021707', bucket='china_low_vol_dividend')
    value['dca_changes'][0]['frequency']['kind'] = 'DAILY'
    value['dca_changes'][0]['purchase_terms'] = TERMS
    fund, _ = accept(own, value)
    cash, _ = accept(own, cash_candidate(), key='private-dca-cash')
    plan = fund['dca_plans'][0]['plan_id']
    position = cash['cash_positions'][0]['position_id']
    response = post(other, BIND, {'plan_id': plan, 'cash_position_id': position})
    assert response.status_code == 404
    bind((own, first, plan, position))
    at = django_timezone.now()
    refresh_deductions(first.pk, at=max(at, cutoff(at.astimezone(SHANGHAI).date())))
    deduction = DCADeductionRecord.objects.get(plan_id=plan)
    assert len(own.get(RECORDS).json()['data']['records']) == 1
    assert other.get(RECORDS).json()['data'] == {'plans': [], 'cash_accounts': [], 'records': []}
    assert post(other, f'{RECORDS}{deduction.pk}/reverse/', {}).status_code == 404
    deduction.refresh_from_db()
    assert deduction.status == 'PENDING_NAV'
