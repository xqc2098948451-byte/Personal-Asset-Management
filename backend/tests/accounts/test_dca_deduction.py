from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.test import Client

from pam.accounts.dca_confirmation import expected_confirmation
from pam.market import trading_calendars as calendars
from tests.account_fixtures import accept, candidate, money, post, preview, quantity
from tests.cash_fixtures import candidate as cash_candidate
from tests.jobs.test_formal_account_runtime import managed_users  # noqa: F401


BIND = '/api/v1/cash/dca-bindings/'
RECORDS = '/api/v1/cash/dca-deductions/'
DAY = date(2026, 10, 1)
AT = datetime(2026, 10, 1, 9, tzinfo=timezone.utc)
TERMS = {'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0.25'}


@pytest.fixture
def offline_calendars(monkeypatch):
    monkeypatch.setattr('pam.market.calendar_runtime.enabled', lambda: False)
    monkeypatch.setattr('pam.jobs.calendar_collection_policy.applies_on', lambda day: False)


@pytest.mark.usefixtures('offline_calendars')
@pytest.mark.parametrize(('code', 'bucket', 'market'), [
    ('016452', 'nasdaq100', 'nasdaq'), ('TEST-SP500', 'sp500', 'nyse'),
])
def test_dca_fallback_uses_both_markets(code, bucket, market):
    opened = calendars.evaluate_dca_subscription('equity', code, bucket, date(2026, 12, 1))
    assert (opened.status, opened.reason, opened.group, opened.market) == (
        'OPEN', 'TRADING_DAY', 'us_index_funds', market)
    for holiday, closed_market in [(date(2026, 11, 26), market), (date(2026, 10, 1), 'sse')]:
        closed = calendars.evaluate_dca_subscription('equity', code, bucket, holiday)
        assert (closed.status, closed.reason, closed.market) == (
            'CLOSED', f'{closed_market.upper()}_NON_TRADING_DAY', closed_market)
        assert (closed.calendar_id, closed.calendar_version) == (opened.calendar_id, opened.calendar_version)
    assert calendars.evaluate_dca_subscription('equity', code, bucket, date(2027, 1, 4)).status == 'UNKNOWN'


@pytest.mark.usefixtures('offline_calendars')
@pytest.mark.parametrize(('application', 'expected'), [
    (date(2026, 12, 1), '2026-12-03'),
    (date(2026, 11, 25), '2026-11-30'),
    (date(2026, 9, 30), '2026-10-09'),
])
def test_016452_t_plus_two_skips_market_holidays(application, expected):
    result = expected_confirmation('equity', '016452', 'nasdaq100', application)
    assert (result['status'], result['waiting_open_days'], result['expected_confirmation_date']) == (
        'ESTIMATED', 2, expected)


@pytest.mark.usefixtures('offline_calendars')
def test_dca_fallback_requires_both_open_but_honors_a_known_closure(monkeypatch):
    # Give NYSE different coverage from Nasdaq to verify the bucket selects the exchange.
    monkeypatch.setattr(calendars, 'get_calendar', lambda identifier: (
        None if identifier == 'us_nyse' else calendars.CALENDARS.get(identifier)))
    day = date(2026, 12, 1)
    assert calendars.evaluate_dca_subscription('equity', 'TEST-SP500', 'sp500', day).status == 'UNKNOWN'
    assert calendars.evaluate_dca_subscription('equity', '016452', 'nasdaq100', day).status == 'OPEN'
    closed = calendars.evaluate_dca_subscription('equity', 'TEST-SP500', 'sp500', date(2026, 10, 1))
    assert (closed.status, closed.reason) == ('CLOSED', 'SSE_NON_TRADING_DAY')
    assert calendars.evaluate_dca_subscription('equity', '016452', None, day).status == 'UNKNOWN'
    assert calendars.evaluate_dca_subscription('cash', '016452', 'nasdaq100', day).status == 'UNKNOWN'


@pytest.mark.usefixtures('offline_calendars')
def test_dca_fallback_preserves_exact_fund_calendar(monkeypatch):
    day = date(2026, 12, 1)
    identifier = 'fund_016452_subscription'
    dedicated = replace(calendars.CALENDARS['fund_019172_subscription'], identifier=identifier,
                        fund_code='016452', trading_dates=frozenset())
    monkeypatch.setattr(calendars, 'get_calendar', lambda key: (
        dedicated if key == identifier else calendars.CALENDARS.get(key)))
    result = calendars.evaluate_dca_subscription('equity', '016452', 'nasdaq100', day)
    assert (result.status, result.calendar_id) == ('CLOSED', identifier)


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


def test_forward_only_cutoff():
    from pam.accounts.dca_deduction import cutoff

    assert cutoff(date(2026, 12, 21)) == datetime(2026, 12, 21, 9, tzinfo=timezone.utc)
    assert cutoff(date(2026, 12, 22)) == datetime(2026, 12, 22, 15, 25, tzinfo=timezone.utc)


def test_formal_waits_for_review_then_replays_late_disclosure(book, monkeypatch):
    from pam.accounts.dca_deduction import change_binding, cutoff, refresh_deductions
    from pam.accounts.models import DCADeductionRecord
    from pam.accounts.purchase_notices import _monitor_parents
    from pam.jobs.models import SystemSetting
    from pam.market.purchase_monitor_collection import CHECK_PREFIX

    _, owner, plan, position = book
    day = date(2026, 12, 22)
    at = cutoff(day)
    change_binding(owner.pk, plan, position, at=at - timedelta(hours=5))
    monkeypatch.setattr('pam.jobs.formal_collection_scope.formal_policy_active', lambda: True)
    key = CHECK_PREFIX + _monitor_parents()['021707']
    states = [
        {'status': 'CHECKED', 'reviewed_on': '2026-12-21'},
        {'status': 'CHECK_FAILED', 'reviewed_on': str(day)},
        {'status': 'IN_PROGRESS', 'reviewed_on': str(day)},
        {'status': 'CHECKED_WITH_PENDING_DOCUMENTS', 'reviewed_on': str(day)},
    ]
    for version, state in enumerate(states, 1):
        SystemSetting.objects.update_or_create(pk=key, defaults={'value': state, 'version': version})
        assert not refresh_deductions(owner.pk, at=at)
        assert not DCADeductionRecord.objects.exists()

    late = at + timedelta(hours=1)
    event = dict(share_code='021707', currency='CNY', channel='ALL_CHANNELS', source_date=str(day),
                 effective_date=str(day), revision='synthetic', status='SUSPENDED', limit=None)
    monkeypatch.setattr('pam.market.fund_disclosure_store.current_events',
                        lambda at: [SimpleNamespace(pk=1, observed_at=late, payload={'events': [
                            event, dict(event, status='OPEN', source_date='2026-12-23')]})] if at >= late else [])
    SystemSetting.objects.filter(pk=key).update(version=len(states) + 1, value=dict(
        status='CHECKED', reviewed_on=str(day), checked_at=late.isoformat()))
    assert not refresh_deductions(owner.pk, at=at)
    assert refresh_deductions(owner.pk, at=late)
    assert not refresh_deductions(owner.pk, at=late)
    row = DCADeductionRecord.objects.get()
    assert (row.deduction_date, row.status, row.skip_reason) == (day, 'SKIPPED', 'DCA_PURCHASE_SUSPENDED')


def test_monitor_uncertainty_blocks_ungated_deduction(book, monkeypatch):
    from pam.accounts.dca_deduction import _purchase_restriction
    from pam.accounts.models import DCAPlanRevision
    from pam.jobs.models import SystemSetting
    from pam.market import purchase_monitor_store
    from pam.market.purchase_monitor_collection import CHECK_PREFIX

    revision = DCAPlanRevision.objects.get(plan_id=book[2])
    day = AT.date()
    pending = dict(source_date=str(day), disposition='PENDING', events=[])
    reports = []
    monkeypatch.setattr(purchase_monitor_store, 'latest_notices', lambda *args, **kwargs: reports)
    assert not _purchase_restriction(revision, day, AT)
    reports.append(('021707', '1', pending, AT))
    reason = 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    assert _purchase_restriction(revision, day, AT) == reason
    reports.clear()
    SystemSetting.objects.create(key=CHECK_PREFIX + '021707', version=1,
                                 value=dict(status='CHECKED', checked_on='2026-09-30'))
    assert _purchase_restriction(revision, day, AT) == reason


def test_explicit_gate_and_cutoff(book, monkeypatch):
    from pam.accounts.dca_deduction import change_binding, cutoff, refresh_deductions
    from pam.accounts.models import DCADeductionRecord
    from pam.accounts.purchase_notices import _monitor_parents
    from pam.market import purchase_monitor_collection as monitor

    _, owner, plan, position = book
    at = cutoff(date(2026, 12, 22))
    change_binding(owner.pk, plan, position, at=at - timedelta(hours=5))
    states = {}
    monkeypatch.setattr(monitor, 'checks_state', lambda **kwargs: states)
    assert not refresh_deductions(owner.pk, at=at, require_announcement_ready=True)
    states[_monitor_parents()['021707']] = dict(status='CHECKED', reviewed_on='2026-12-22')
    assert not refresh_deductions(owner.pk, at=at - timedelta(seconds=1), require_announcement_ready=True)
    assert refresh_deductions(owner.pk, at=at, require_announcement_ready=True)
    assert DCADeductionRecord.objects.get().status == 'PENDING_NAV'


def test_share_receipt_and_overlapping_monitor(book, monkeypatch):
    from pam.accounts.dca_deduction import _announcement_gate, cutoff
    from pam.accounts.purchase_notices import _monitor_parents
    from pam.jobs.models import JobDefinition
    from pam.market import announcement_checks, purchase_monitor_collection as monitor
    from pam.market.fund_return_contracts import share_scope

    day = date(2026, 12, 22)
    at = cutoff(day)
    states, receipts = {}, {}
    monkeypatch.setattr(monitor, 'checks_state', lambda **kwargs: states)
    monkeypatch.setattr(announcement_checks, 'latest', lambda at, **kwargs: receipts)
    for group in ('SP500', 'NASDAQ100'):
        code = next(iter(share_scope(group)))
        parent = _monitor_parents()[code]
        assert not _announcement_gate(at)(code, day)
        for result, stamp, ready in [('FAILED', at, False), ('PUBLISHED', at - timedelta(days=1), False),
                                     ('PUBLISHED', at + timedelta(seconds=1), False),
                                     ('UNCHANGED_RECONFIRMED', at, True), ('PUBLISHED', at, True)]:
            receipts[code] = dict(result=result, checked_at=stamp)
            assert _announcement_gate(at)(code, day) is ready
        states[parent] = dict(status='CHECK_FAILED')
        assert not _announcement_gate(at)(code, day)
    states[_monitor_parents()['000307']] = dict(status='CHECKED', reviewed_on=str(day))
    assert not _announcement_gate(at - timedelta(minutes=3))('000307', day)
    assert _announcement_gate(at)('000307', day)
    job = 'purchase-constraint-gold-refresh'
    JobDefinition.objects.create(job_key=job, handler_key=job, start_at=at - timedelta(days=1),
                                 interval_seconds=3600)
    gold = states[_monitor_parents()['000307']]
    gold['checked_at'] = (at - timedelta(hours=12)).isoformat()
    assert not _announcement_gate(at)('000307', day)
    gold['checked_at'] = (at - timedelta(minutes=14)).isoformat()
    assert _announcement_gate(at)('000307', day)


def test_bound_deduction_does_not_reconsume_legacy_natural_day(book):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.dca_schedule import source_label
    from pam.accounts.models import CashflowEvent, DCADeductionRecord, DCAPlanRevision
    from pam.core.transactions import bump_generation, run_short_write

    _, owner, plan, _ = book
    revision = DCAPlanRevision.objects.get(plan_id=plan)
    label = source_label({'origins': [
        dict(revision_id=str(revision.pk), date=DAY.isoformat(), amount_minor=5025),
        dict(revision_id=str(revision.pk), date=(DAY + timedelta(days=1)).isoformat(), amount_minor=5025),
    ]})
    run_short_write(lambda: CashflowEvent.objects.create(owner=owner, kind='SIMULATED_INVESTMENT',
        as_of_date=DAY + timedelta(days=1), amount_minor=10050, label=label, plan_id=plan, plan_revision=revision,
        idempotency_key='legacy-source-range', request_hash='a' * 64, published_generation=bump_generation()))
    bind(book)
    assert refresh_deductions(owner.pk, at=AT + timedelta(days=2))
    assert list(DCADeductionRecord.objects.values_list('deduction_date', flat=True)) == [DAY + timedelta(days=2)]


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


def test_confirmed_deduction_serializes_nav_and_local_confirmation_dates(book, monkeypatch):
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision

    browser, _, plan, position = book
    confirmed_at = AT + timedelta(hours=7)
    DCADeductionRecord.objects.create(plan_id=plan, plan_revision=DCAPlanRevision.objects.get(plan_id=plan),
        cash_position_id=position, amount_minor=1000, deduction_date=DAY, status='CONFIRMED',
        confirmation_nav_date=DAY, confirmed_at=confirmed_at, confirmed_units_micro=5_995_923)
    monkeypatch.setattr('django.utils.timezone.now', lambda: confirmed_at)

    row = browser.get(RECORDS).json()['data']['records'][0]
    assert (row['confirmation_nav_date'], row.get('confirmed_date'), row['confirmed_units_micro']) == (
        '2026-10-01', '2026-10-02', '5995923')


def test_linked_cash_transfers_keep_dca_deductions_until_balance_reconciliation(book):
    from pam.accounts.dca_deduction import cash_available_minor, refresh_deductions
    from pam.accounts.models import CashflowEvent, CashPositionRevision, InvestmentSettlement
    from pam.core.transactions import read_generation
    from tests.account_fixtures import commit_body
    from tests.api.test_investment_settlement import trade
    from tests.database.test_cashflow_book import command
    from tests.unit.test_liabilities import state

    browser, owner, _, position = book
    bind(book)
    refresh_deductions(owner.pk, at=AT)
    first = CashPositionRevision.objects.get(position_id=position)
    day = DAY.isoformat()
    for kind in ('BASELINE', 'BALANCE_CHECK'):
        response = post(browser, '/api/v1/cash/events/', command(kind, '10', as_of_date=day,
            generation=read_generation(), key=kind))
        assert response.status_code == 201, response.content
    payload = state(as_of=day, salary_cash_position_id=position)
    configured = post(browser, '/api/v1/finance/state/', dict(payload=payload,
        base_revision=None, base_generation=read_generation()), 'set-salary')
    assert configured.status_code == 200, configured.content
    response = post(browser, '/api/v1/cash/salary/credit/', dict(as_of_date=day,
        base_revision=configured.json()['data']['id'], base_generation=read_generation(),
        cash_revision_id=str(first.pk), amount=money('100')), 'dca-salary')
    assert response.status_code == 201, response.content
    credited = CashflowEvent.objects.get(kind='SALARY').cash_position_revision
    assert credited.amount_minor == 11000 and cash_available_minor(credited, DAY) == 5975

    buy = trade(as_of=day, base_generation=read_generation(), cash_position_id=position, amount=money('59.76'))
    insufficient = post(browser, '/api/v1/investments/preview/', buy)
    assert insufficient.status_code == 409 and insufficient.json()['code'] == 'INSUFFICIENT_SETTLEMENT_CASH'
    accepted = post(browser, '/api/v1/investments/preview/', dict(buy, amount=money('20')))
    assert accepted.status_code == 200, accepted.content
    confirmed = post(browser, '/api/v1/manual-confirmations/commit/', commit_body(accepted.json()['data']), 'dca-buy')
    assert confirmed.status_code == 201, confirmed.content
    debited = InvestmentSettlement.objects.get().cash_position_revision
    assert debited.amount_minor == 9000 and cash_available_minor(debited, DAY) == 3975

    next_day = (DAY + timedelta(days=1)).isoformat()
    response = post(browser, '/api/v1/cash/calibration/', dict(as_of_date=next_day, salary_in_balance=True,
        accounts=[dict(position_id=position, revision_id=str(debited.pk), amount=money('39.75'))],
        base_generation=read_generation(), idempotency_key='dca-reconciliation'))
    assert response.status_code == 201, response.content
    calibrated = CashPositionRevision.objects.get(pk=response.json()['data']['account_differences'][0]['revision_id'])
    assert cash_available_minor(calibrated, DAY + timedelta(days=1)) == 3975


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


@pytest.mark.parametrize(('status', 'limit', 'inclusive', 'reason'), [
    ('SUSPENDED', None, None, 'DCA_PURCHASE_SUSPENDED'),
    ('LIMITED', '50.24', True, 'DCA_PURCHASE_LIMIT_EXCEEDED'),
    ('LIMITED', '50.25', True, ''),
    ('LIMITED', '50.25', False, 'DCA_PURCHASE_LIMIT_EXCEEDED'),
    ('LIMITED', '50.25', None, ''),
])
def test_confirmed_fund_restrictions_skip_only_when_applicable(book, monkeypatch, status, limit, inclusive, reason):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import DCADeductionRecord

    _, owner, _, _ = book
    event = dict(share_code='021707', currency='CNY', channel='ALL_CHANNELS', source_date=DAY.isoformat(),
                 effective_date=DAY.isoformat(), revision='synthetic', status=status, limit=limit, threshold_inclusive=inclusive)
    monkeypatch.setattr('pam.market.fund_disclosure_store.current_events',
                        lambda **_: [SimpleNamespace(pk=1, observed_at=AT, payload={'events': [event]})])
    bind(book)
    refresh_deductions(owner.pk, at=AT)
    row = DCADeductionRecord.objects.get()
    assert (row.status, row.skip_reason) == ('SKIPPED' if reason else 'PENDING_NAV', reason)


def _capture_nav(tmp_path, day, at, code='021707'):
    from pam.jobs.formal_inputs import _nav_contracts
    from pam.market.contracts import NAV
    from pam.market.evidence import BodyStore, archive
    from pam.market.observations import accept as accept_observation
    from pam.market.registry import register_source

    contract = _nav_contracts()[code]
    source = register_source(contract.spec)
    evidence = archive(source, BodyStore(tmp_path / 'bodies'), b'synthetic daily NAV fixture',
        fetched_at=at, as_of_date=day, mime_type=contract.spec.mime_types[0],
        request_path=contract.spec.paths[0], parser_version=contract.parser)
    return accept_observation(source, evidence, NAV(code, contract.share_class, 'CNY', day, Decimal('2')),
                              observed_on=at.date())


def test_016452_workday_deduction_forecasts_and_settles_on_exact_nav(
        strategy_browser, strategy_owner, monkeypatch, tmp_path):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import DCADeductionRecord

    code = '016452'
    at = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)
    value = candidate(bucket='nasdaq100', code=code)
    value['changes'][0].update(units=quantity('0'), total_cost=money('0'))
    value['dca_changes'][0].update(frequency={'schema_version': 1, 'kind': 'WORKDAY'}, purchase_terms=TERMS)
    fund, _ = accept(strategy_browser, value)
    cash, _ = accept(strategy_browser, cash_candidate(amount='10'), key='dca-qdii-cash')
    plan = fund['dca_plans'][0]['plan_id']
    position = cash['cash_positions'][0]['position_id']
    monkeypatch.setattr('django.utils.timezone.now', lambda: at)
    bind((strategy_browser, strategy_owner, plan, position))

    assert refresh_deductions(strategy_owner.pk, at=at)
    row = DCADeductionRecord.objects.get(plan_id=plan, deduction_date=at.date())
    stored = strategy_browser.get(RECORDS).json()['data']['records'][0]
    assert (stored['status'], stored['expected_confirmation_date']) == ('PENDING_NAV', '2026-12-03')

    confirmation = at + timedelta(days=2)
    refresh_deductions(strategy_owner.pk, at=confirmation)
    row.refresh_from_db()
    assert row.status == 'PENDING_NAV'
    nav = _capture_nav(tmp_path, at.date(), confirmation, code=code)
    as_of = max(confirmation, nav.created_at)
    assert refresh_deductions(strategy_owner.pk, at=as_of)
    row.refresh_from_db()
    assert (row.status, row.confirmation_nav_date, row.confirmation_observation_id) == (
        'CONFIRMED', at.date(), nav.pk)
    assert (row.confirmed_units_micro, row.net_amount_minor, row.fee_minor) == (25_000_000, 5000, 25)
    assert not refresh_deductions(strategy_owner.pk, at=as_of)


@pytest.mark.parametrize(('module', 'code', 'bucket', 'deduction_day', 'target', 'expected'), [
    ('equity', '021707', 'china_low_vol_dividend', date(2026, 9, 30), date(2026, 9, 30), date(2026, 10, 8)),
    ('gold', '000307', None, date(2026, 10, 1), date(2026, 10, 8), date(2026, 10, 9)),
    ('equity', '019172', 'nasdaq100', date(2026, 10, 10), date(2026, 10, 12), date(2026, 10, 14)),
    ('equity', '019172', 'nasdaq100', date(2026, 10, 16), date(2026, 10, 16), date(2026, 10, 20)),
    ('equity', '016452', 'nasdaq100', date(2026, 11, 26), date(2026, 11, 27), date(2026, 12, 1)),
    ('equity', '016452', 'nasdaq100', date(2026, 10, 1), date(2026, 10, 8), date(2026, 10, 12)),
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


@pytest.mark.parametrize(('unit_nav', 'units_micro'), [
    ('1.6678', 6_000_000),
    ('1.0840', 9_230_000),
    ('1.1230', 8_900_000),
    ('16', 630_000),  # 0.625 rounds up to 0.63.
])
def test_settlement_rounds_net_purchase_units_half_up_to_hundredths(monkeypatch, unit_nav, units_micro):
    from unittest.mock import Mock
    from pam.accounts import dca_deduction as deduction

    monkeypatch.setattr(deduction, 'deduction_confirmation_dates', lambda row, day: (DAY, AT.date().isoformat()))
    nav = SimpleNamespace(pk=uuid4(), payload={'unit_nav': unit_nav})
    monkeypatch.setattr(deduction, '_exact_nav', lambda code, day, at: nav)
    row = SimpleNamespace(plan=SimpleNamespace(fund=SimpleNamespace(fund_code='021707')),
                          plan_revision=SimpleNamespace(purchase_terms=TERMS), amount_minor=1025, save=Mock())

    assert deduction._settle(row, DAY, AT) is True
    assert (row.confirmed_units_micro, row.net_amount_minor, row.fee_minor) == (units_micro, 1000, 25)


def _valuation(owner, at, *, observation_ids=()):
    from pam.calculation.assessment import calculate
    from pam.calculation.inputs import capture_inputs
    from pam.market.retention import OwnerRegistry, Policy, configure_policy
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
        from pam.accounts.models import CashflowEvent
        run_short_write(lambda: CashflowEvent.objects.get_or_create(
            owner=owner,
            kind='BASELINE',
            defaults=dict(
                as_of_date=DAY,
                created_at=AT - timedelta(hours=1),
                amount_minor=1000,
                idempotency_key=f'baseline-{owner.pk}',
                request_hash='3' * 64,
                published_generation=bump_generation(),
            ),
        ))
        plan_row = DCAPlan.objects.get(pk=plan)
        holding = plan_row.holding
        previous = {'module': 'equity', 'holdings': [
            {'holding_id': str(holding.pk), 'revision_id': str(holding.revisions.get().pk)}],
            'dca_plans': [{'revision_id': str(plan_row.revisions.get().pk)}]}
        value, bases = revise(previous, cost='50.25', units='25')
        value['funding_source'] = {'kind': 'HISTORICAL'}
        accept(browser, value, bases, key='manual-dca-holding')
        observed_at = utc_now()
        manual = _valuation(owner, observed_at, observation_ids=(exact_nav.pk,))
        assert manual['equity.total_cost'] == Decimal('50.25')
        assert manual['allocation.equity'] == 50

    assert reverse_deduction(owner.pk, row.pk, at=observed_at).status == 'REVERSED'
    restored = _valuation(owner, observed_at, observation_ids=(exact_nav.pk,))
    assert restored['allocation.personal_total'] == (60 if manual_override else 10)
    assert restored['equity.total_cost'] == (Decimal('50.25') if manual_override else 0)


@pytest.mark.parametrize('book', ['MONTHLY'], indirect=True)
def test_cash_bridge_aligns_valuation_budget_and_forecast_after_monthly_deduction(book, monkeypatch):
    import json
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.models import CashflowEvent, DCADeductionRecord
    from pam.calculation.publication import calculate, capture_inputs
    from pam.core.transactions import bump_generation, read_generation, run_short_write
    from pam.core.values import utc_now
    from pam.market.retention import OwnerRegistry, Policy, configure_policy
    from pam.strategy.service import current_activation
    from tests.unit.test_liabilities import debt, state

    browser, owner, plan, _ = book
    bind(book)
    refresh_deductions(owner.pk, at=AT)
    assert DCADeductionRecord.objects.filter(plan_id=plan, status='PENDING_NAV').exists()
    run_short_write(lambda: CashflowEvent.objects.create(owner=owner, kind='BASELINE',
        as_of_date=DAY, created_at=AT - timedelta(hours=4), amount_minor=61000,
        idempotency_key='cash-bridge-baseline', request_hash='a' * 64, published_generation=bump_generation()))
    valuation_day = DAY + timedelta(days=1)
    day = valuation_day.isoformat()
    payload = state(as_of=day, salary_minor=0, include_bonds=False, liabilities=[
        debt(first_due=day, count=1, payment_minor=60000, principal_minor=60000)],
        expense_budget=dict(month=day[:7], items=[]))
    saved = post(browser, '/api/v1/finance/state/', dict(payload=payload,
        base_revision=None, base_generation=read_generation()), 'cash-bridge-state')
    assert saved.status_code == 200, saved.content
    monkeypatch.setattr('pam.market.trading_calendars.evaluate_dca_subscription',
        lambda *args: SimpleNamespace(status='OPEN'))
    capture = capture_inputs(owner_id=owner.pk, strategy_version_id=current_activation(owner.pk).strategy_version_id,
        valuation_date=valuation_day, valuation_at=utc_now(), owners=OwnerRegistry(),
        calculation_closure_enabled=True, financial_state_enabled=True, data_status='MISSING')
    bridge = json.loads(capture.manifest)['cash_bridge']
    assert bridge == dict(ledger_balance_minor=61000, bound_deduction_net_minor=5025,
        balance_check_absorbed_minor=0, available_minor=55975, in_transit_minor=5025, future_reserve_minor=0)
    result = calculate(capture)
    metrics, finance = dict(result.metrics), json.loads(result.financial_manifest)
    assert metrics['allocation.cash_total'].value == Decimal('559.75')
    assert metrics['cashflow.balance'].value == Decimal('610')
    assert finance['cash_budget']['balance_minor'] == 55975
    assert finance['payments'][0]['shortfall_minor'] == 4025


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
    from pam.accounts.models import CashflowEvent
    from pam.core.transactions import bump_generation, run_short_write
    run_short_write(lambda: CashflowEvent.objects.create(
        owner=first, kind='BASELINE', as_of_date=date(2026, 9, 30),
        amount_minor=1000, idempotency_key=f'baseline-{first.pk}',
        request_hash='4' * 64, published_generation=bump_generation()))
    value = candidate(code='021707', bucket='china_low_vol_dividend')
    value['dca_changes'][0]['frequency']['kind'] = 'DAILY'
    value['dca_changes'][0]['purchase_terms'] = TERMS
    value['funding_source'] = {'kind': 'HISTORICAL'}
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


def test_binding_and_reversal_compare_expected_state(book):
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision

    browser, _, plan, position = book
    command = dict(plan_id=plan, cash_position_id=position, expected_cash_position_id=None)
    assert post(browser, BIND, command).status_code == 200
    stale = post(browser, BIND, dict(command, cash_position_id=None))
    assert stale.status_code == 409 and stale.json()['code'] == 'DCA_BINDING_CONFLICT'
    assert post(browser, BIND, dict(command, cash_position_id=None, expected_cash_position_id=position)).status_code == 200
    bind(book)
    row = DCADeductionRecord.objects.create(plan_id=plan, plan_revision=DCAPlanRevision.objects.get(plan_id=plan),
        cash_position_id=position, deduction_date=DAY, amount_minor=5025)
    route = f'{RECORDS}{row.pk}/reverse/'
    stale = post(browser, route, {'expected_status': 'CONFIRMED'})
    assert stale.status_code == 409 and stale.json()['code'] == 'DCA_DEDUCTION_STATE_CONFLICT'
    assert post(browser, route, {'expected_status': 'PENDING_NAV'}).status_code == 200
    assert post(browser, route, {'expected_status': 'PENDING_NAV'}).status_code == 409
    assert post(browser, route, b'').status_code == 200


def test_query_count_independent_of_record_count(book, offline_calendars):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision

    browser, _, plan, position = book
    revision = DCAPlanRevision.objects.get(plan_id=plan)
    counts = []
    for start, stop in ((0, 2), (2, 15)):
        for i in range(start, stop):
            DCADeductionRecord.objects.create(plan_id=plan, plan_revision=revision, cash_position_id=position,
                deduction_date=DAY - timedelta(days=i), amount_minor=5025)
        with CaptureQueriesContext(connection) as queries:
            records = browser.get(RECORDS).json()['data']['records']
        assert len(records) == stop and all(r['cash_account_name'] for r in records)
        counts.append(len(queries))
    assert counts[0] == counts[1]


def test_pending_supersession_requires_all_dates_and_verified_scope(book, monkeypatch):
    from pam.accounts.dca_deduction import _announcement_gate
    from pam.market import announcement_checks, purchase_monitor_collection, purchase_monitor_store

    day = date(2026, 12, 26)
    at = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
    state = dict(status='CHECKED_WITH_PENDING_DOCUMENTS', reviewed_on=str(day), pending_from='2026-10-01')
    monkeypatch.setattr(purchase_monitor_collection, 'checks_state',
                        lambda **kw: {'016452': state, '160719': state})
    channels = {'OTHER': {'state': 'LIMITED'}, 'MANAGER_OWN_DIRECT': {'state': 'OPEN'}}
    receipt = dict(result='PUBLISHED', state='LIMITED', checked_at=at, channels=channels)
    monkeypatch.setattr(announcement_checks, 'latest', lambda at, code: {code: receipt})
    event = dict(share_code='160719', operation='DCA', customer='ALL', channel='ALL', effect='OPEN',
                 aggregation=None, effective_date='2026-11-27', end_date=None)
    payload = dict(disposition='PARSED', source_date='2026-11-27', events=[event])
    monkeypatch.setattr(purchase_monitor_store, 'latest_notices', lambda parents, at: [
        (parents[0], '1', payload, at)])

    def ready(code, channel='OTHER'):
        return _announcement_gate(at)(code, day, channel)

    for invalid in ({}, [], {'1': {}}, {'1': {'published': '20261101'}},
                    {'1': {'published': '2026-10-01'}, '2': {'published': '2026-11-27'}}):
        state['pending_documents'] = invalid
        assert not ready('016452') and not ready('160719')
    state['pending_documents'] = {'1': {'published': '2026-10-01'}, '2': {'published': '2026-11-26'}}
    assert ready('160719')
    for channel in channels:
        assert ready('016452', channel)
        receipt['channels'] = {k: v for k, v in channels.items() if k != channel}
        assert not ready('016452', channel)
        del receipt['channels']
        assert not ready('016452', channel)
        receipt['channels'] = channels
    assert not ready('016452', None)
    channels['OTHER']['state'] = 'UNKNOWN'
    payload['source_date'] = '2026-11-26'
    assert not ready('016452') and not ready('160719')
    payload.update(source_date='2026-11-27', disposition='PENDING')
    assert not ready('160719')
    state['cursor'] = {'offset': 1}
    channels['OTHER']['state'] = 'OPEN'
    assert not ready('016452')


def test_refresh_waits_for_exact_supersession_then_posts_pending_nav(book, monkeypatch):
    from pam.accounts.dca_deduction import change_binding, cutoff, refresh_deductions
    from pam.accounts.models import DCADeductionRecord
    from pam.jobs.models import SystemSetting
    from pam.market import purchase_monitor_store
    from pam.market.purchase_monitor_collection import CHECK_PREFIX

    _, owner, plan, position = book
    day = date(2026, 12, 22)
    at = cutoff(day)
    change_binding(owner.pk, plan, position, at=at - timedelta(hours=5))
    SystemSetting.objects.create(key=CHECK_PREFIX + '021707', value=dict(
        status='CHECKED_WITH_PENDING_DOCUMENTS', reviewed_on=str(day), pending_from='2026-10-01',
        pending_documents={'1': {'published': '2026-10-01'}}))
    event = dict(share_code='021707', operation='DCA', customer='ALL', channel='MANAGER_OWN_DIRECT',
                 effect='OPEN', effective_date='2026-12-01', end_date=None, aggregation=None)
    pending = dict(disposition='PENDING', source_date='2026-11-01', events=[])
    parsed = dict(disposition='PARSED', source_date='2026-12-01', events=[event])
    rows = [('021707', '1', pending, at), ('021707', '2', parsed, at)]
    monkeypatch.setattr(purchase_monitor_store, 'latest_notices', lambda *args, **kwargs: rows)

    def refresh():
        return refresh_deductions(owner.pk, at=at, require_announcement_ready=True)

    for change in (dict(operation='PURCHASE'), dict(channel='OTHER'), dict(share_code='021708'),
                   dict(effective_date='2026-12-23'), dict(end_date='2026-12-21'), dict(customer='INSTITUTION')):
        parsed['events'] = [dict(event, **change)]
        assert not refresh()
    parsed['events'] = [event]
    rows.append(('021707', '3', dict(parsed, events=[dict(event, effect='SUSPENDED')]), at))
    assert not refresh()
    rows.pop()
    pending['source_date'] = '2026-12-02'
    assert not refresh()
    pending['source_date'] = '2026-11-01'
    parsed['source_date'] = '2026-11-01'
    assert not refresh()
    assert not DCADeductionRecord.objects.exists()
    parsed['source_date'] = '2026-12-01'
    assert refresh()
    assert not refresh()
    row = DCADeductionRecord.objects.get()
    assert (row.deduction_date, row.status) == (day, 'PENDING_NAV')


def test_stored_disclosures_supersede_pending_before_deduction(book, tmp_path):
    from pam.accounts.dca_deduction import change_binding, cutoff, refresh_deductions
    from pam.accounts.models import DCADeductionRecord
    from pam.jobs.models import SystemSetting
    from pam.market.evidence import BodyStore
    from pam.market.purchase_monitor_collection import CHECK_PREFIX, _pending_entry
    from pam.market.purchase_monitor_store import publish_notice
    from pam.market.retention import OwnerRegistry, Policy, configure_policy
    from tests.integration.test_purchase_monitor_backup import originals

    _, owner, plan, position = book
    day = date(2026, 12, 22)
    at = cutoff(day)
    change_binding(owner.pk, plan, position, at=at - timedelta(hours=5))
    configure_policy(Policy(version='UDR004-v1'))
    env = dict(store=BodyStore(tmp_path / 'monitor-bodies'), owners=OwnerRegistry())
    title = '关于示例基金恢复办理个人投资者申购、转换转入和定期定额投资业务的公告'

    def publish(doc, source, content):
        body, row, _, ev, cat = originals(env, parent='021707', title=title, content=content,
                                          at=at - timedelta(hours=1), doc_id=doc, published=source)
        record = publish_notice('021707', body, row, evidence=ev, catalog_evidence=cat, owners=env['owners'])
        return record, row

    old, row = publish(101, '2026-11-01', title + '。基金主代码021707。业务安排另行公告。')
    assert old.payload['disposition'] == 'PENDING'
    item = _pending_entry(old.catalog_evidence, row, day, old.payload['reason'], old.evidence)
    SystemSetting.objects.create(key=CHECK_PREFIX + '021707', value=dict(
        status='CHECKED_WITH_PENDING_DOCUMENTS', reviewed_on=str(day), pending_from=item['published'],
        pending_documents={'101': item}))
    assert not refresh_deductions(owner.pk, at=at, require_announcement_ready=True)
    assert not DCADeductionRecord.objects.exists()
    newer, _ = publish(102, '2026-12-01', title + '。公告送出日期：2026年12月1日。基金主代码：021707。'
                       '本基金管理人决定自2026年12月2日起恢复办理个人投资者申购、转换转入和定期定额投资业务。')
    assert newer.payload['disposition'] == 'PARSED'
    assert refresh_deductions(owner.pk, at=at, require_announcement_ready=True)
    assert not refresh_deductions(owner.pk, at=at, require_announcement_ready=True)
    record = DCADeductionRecord.objects.get()
    assert (record.deduction_date, record.status) == (day, 'PENDING_NAV')


def test_us_receipt_must_cover_pending_observation_and_route(monkeypatch):
    from pam.market import announcement_checks, purchase_monitor_collection, purchase_monitor_store
    from pam.market.purchase_notices.projection import dca_notices

    day = date(2026, 12, 22)
    at = datetime(2026, 12, 22, 10, tzinfo=timezone.utc)
    check = dict(status='CHECKED', reviewed_on=str(day), pending_documents={})
    receipt = dict(result='PUBLISHED', checked_at=at - timedelta(minutes=5),
                   channels={'OTHER': {'state': 'OPEN'}, 'MANAGER_OWN_DIRECT': {'state': 'UNKNOWN'}})
    payload = dict(disposition='PENDING', source_date='2026-10-01', events=[])
    overrides = {}
    monkeypatch.setattr(purchase_monitor_store, 'latest_overrides', lambda *a, **kw: overrides)
    monkeypatch.setattr(purchase_monitor_collection, 'checks_state', lambda **kw: {'016452': check})
    monkeypatch.setattr(announcement_checks, 'latest', lambda at, code: {code: receipt})
    monkeypatch.setattr(purchase_monitor_store, 'latest_notices', lambda *a, **kw: [
        ('016452', '1', payload, at - timedelta(minutes=1))])
    assert dca_notices('016452', 'OTHER', day, at)[0]['effect'] == 'UNKNOWN'
    receipt['checked_at'] = at
    assert not dca_notices('016452', 'OTHER', day, at)
    assert dca_notices('016452', 'MANAGER_OWN_DIRECT', day, at)[0]['effect'] == 'UNKNOWN'
    payload['source_date'] = '2026-12-01'
    assert dca_notices('016452', 'OTHER', day, at)[0]['effect'] == 'UNKNOWN'
    overrides['016452'] = {'1': object()}
    assert not dca_notices('016452', 'OTHER', day, at)
