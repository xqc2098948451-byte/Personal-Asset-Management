from datetime import date
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client
from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.accounts.test_dca_deduction import book  # noqa: F401
from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser
from tests.history.helpers import cash, historical_run, snapshot


def test_owner_ledger_and_performance(history_api, history_browser, monkeypatch):
    from pam.accounts.models import CashflowEvent
    from pam.api.performance import EXTERNAL
    from pam.history.models import DailyAssetSnapshot

    assert EXTERNAL == {'SALARY': 1, 'INCOME': 1, 'EXPENSE': -1}
    owner = history_api['owner']
    cash(history_api)
    other = get_user_model().objects.create(username='other')
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: owner)
    for user, total in [(owner, '100'), (other, '999')]:
        DailyAssetSnapshot.objects.create(owner=user, business_date=date(2025, 1, 1), total_assets=total)
    DailyAssetSnapshot.objects.create(owner=owner, business_date=date(2026, 1, 1), total_assets='135')
    for i, (user, kind, amount) in enumerate([(owner, 'INCOME', 1000), (owner, 'EXPENSE', 500),
            (owner, 'SALARY', 2000), (owner, 'BALANCE_CHECK', 8000), (other, 'INCOME', 9999)]):
        CashflowEvent.objects.create(owner=user, kind=kind, amount_minor=amount,
            as_of_date=date(2026, 1, 1), idempotency_key=str(uuid4()), request_hash='a'*64,
            published_generation=100+i)
    with CaptureQueriesContext(connection) as queries:
        response = history_browser.get('/api/v1/performance/?window=1Y')
        exported = history_browser.get('/api/v1/export/')
    assert response.status_code == exported.status_code == 200
    data = response.json()['data']
    assert data['twr']['value'] == data['annualized_mwr']['value'] == '0.1'
    assert data['max_drawdown']['value'] == '0'
    assert data['twr_is_approximated'] is False
    CashflowEvent.objects.create(owner=owner, kind='INCOME', amount_minor=100,
        as_of_date=date(2025, 6, 1), idempotency_key=str(uuid4()), request_hash='b'*64, published_generation=200)
    gap = history_browser.get('/api/v1/performance/?window=1Y').json()['data']
    assert gap['twr_is_approximated'] is True and gap['twr']['value'] == '0.09'
    body = exported.json()
    assert body['performance_summary']['twr'] == data['twr']
    assert data['benchmarks'] == [] and 'benchmarks' not in body['performance_summary']
    assert len(body['cashflow_events']) == 4 and body['cash_positions'][0]['amount_minor'] == '100000'
    assert not any(key in exported.content for key in (b'hash', b'idempotency', b'owner_id', b'manifest'))
    assert not any(q['sql'].startswith(('INSERT INTO "accounts_', 'UPDATE "accounts_', 'DELETE')) for q in queries)
    for window in ('1M', '3M', '6M', 'YTD', 'ALL'):
        assert history_browser.get('/api/v1/performance/?window=' + window).json()['data']['window'] == window


def test_empty_and_guards(history_api, history_browser):
    for path in ('/api/v1/export/', '/api/v1/performance/'):
        assert Client().get(path).status_code == 403
        assert history_browser.get(path + '?owner=2').status_code == 400
    assert history_browser.get('/api/v1/export/?scope=bad').status_code == 400
    assert history_browser.get('/api/v1/performance/?window=2Y').status_code == 400
    data = history_browser.get('/api/v1/performance/').json()['data']
    assert data['twr']['not_evaluated_reason'] == 'INSUFFICIENT_POINTS'
    assert data['max_drawdown']['value'] is None


def test_frozen_snapshot_and_current(history_api, history_browser):
    cash(history_api)
    run = historical_run(history_api)
    snapshot(history_api)
    body = history_browser.get('/api/v1/export/?scope=snapshots').json()
    assert 'cash_positions' not in body
    assert body['monthly_snapshots'][0]['period'] == '2026-10'
    assert 'payload' not in body['monthly_snapshots'][0]
    result = history_browser.get('/api/v1/performance/').json()
    assert result['run_id'] == str(run.pk)


def test_current_close_replaces_same_day_and_tracks_recovery(history_api, history_browser, monkeypatch):
    from pam.api.common import CurrentAssetReadContext
    from pam.history.models import DailyAssetSnapshot

    for day, value in enumerate(('100', '80', '70'), 1):
        DailyAssetSnapshot.objects.create(owner=history_api['owner'], business_date=date(2026, 1, day),
                                          total_assets=value)
    row = dict(state='EVALUATED', unit='CNY', value='100')
    ctx = CurrentAssetReadContext('run', 'strategy', 1, '2026-01-03', '2026-01-03', None,
                                  [], {}, {'allocation.personal_total': row}, {}, {})
    monkeypatch.setattr(CurrentAssetReadContext, 'load', lambda owner_id: ctx)
    data = history_browser.get('/api/v1/performance/').json()['data']
    assert data['max_drawdown']['value'] == '0.2'
    assert data['peak_date'] == '2026-01-01' and data['trough_date'] == '2026-01-02'
    assert data['recovery_date'] == '2026-01-03' and data['duration_days'] == 2
    row['state'] = 'NOT_EVALUATED'
    missing = history_browser.get('/api/v1/performance/').json()['data']
    assert missing['twr']['not_evaluated_reason'] == 'MISSING_VALUATION'


def test_cutoff_salary_and_cumulative_expense_evidence(history_api, history_browser, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.accounts.models import CashflowEvent, FinancialStateRevision
    from pam.accounts.financial_state import digest, normalize_financial_state
    from pam.accounts.cashflow_settlement import SALARY_INCLUDED_LABEL
    from pam.api.common import CurrentAssetReadContext
    from pam.history.models import DailyAssetSnapshot

    owner = history_api['owner']
    opening, closing = date(2026, 1, 1), date(2026, 1, 4)
    at = datetime(2026, 1, 4, 8, tzinfo=timezone.utc)
    DailyAssetSnapshot.objects.create(owner=owner, business_date=opening, total_assets='100')
    row = dict(state='EVALUATED', unit='CNY', value='115')
    ctx = CurrentAssetReadContext('run', 'strategy', 1, (at+timedelta(hours=1)).isoformat(),
                                  closing.isoformat(), at, [], {}, {'allocation.personal_total': row}, {}, {})
    monkeypatch.setattr(CurrentAssetReadContext, 'load', lambda owner_id: ctx)

    def event(gen, kind, amount, label=None, when=at):
        return CashflowEvent.objects.create(owner=owner, kind=kind, amount_minor=amount,
            as_of_date=opening if gen == 1 else closing, created_at=when, label=label,
            idempotency_key=str(uuid4()), request_hash='a'*64, published_generation=gen)

    event(1, 'BASELINE', 10000)
    receipt = event(2, 'EXPENSE', 200)
    prior = None
    for generation, payment in [(3, 400), (4, 500)]:
        check = event(generation, 'BALANCE_CHECK', 12000-payment+100, SALARY_INCLUDED_LABEL)
        item = dict(id='rent', name='月租', amount_minor=500, expense_event_ids=[str(receipt.pk)],
                    calibration_event_id=str(check.pk), calibrated_paid_minor=payment)
        payload = normalize_financial_state(dict(as_of=closing.isoformat(), liabilities_confirmed=False,
            liabilities=[], include_cash=True, include_bonds=True, salary_minor=2000, salary_day=4,
            salary_in_balance=True, salary_balance_month='2026-01', monthly_dca_minor=None,
            remaining_dca_minor=None, remaining_dca_month=None, expense_budget=dict(month='2026-01', items=[item])))
        prior = FinancialStateRevision.objects.create(owner=owner, as_of_date=closing, payload=payload,
            previous_revision=prior, content_hash=digest(payload), published_generation=generation,
            idempotency_key=str(uuid4()), created_at=at)
    event(5, 'INCOME', 9000, when=at+timedelta(seconds=1))
    data = history_browser.get('/api/v1/performance/').json()['data']
    assert data['basis'] == 'PERSONAL_TOTAL' and data['observation_count'] == 2 and data['max_gap_days'] == 3
    assert data['twr']['value'] == '0' and data['unattributed_cash_change'] == '1'


def test_price_benchmarks_require_matching_dates(monkeypatch):
    from decimal import Decimal
    from unittest.mock import Mock
    from pam.api.performance import _benchmarks, DailyReferenceSnapshot

    days = [date(2026, 1, n) for n in (5, 6, 7)]
    query = Mock()
    monkeypatch.setattr(DailyReferenceSnapshot.objects, 'filter', query)
    rows = [('SP500', day, dict(feed_key='SP500', variant='PRICE', currency='USD',
                               business_date=day.isoformat(), close=close))
            for day, close in zip(days, ('100', '120', '110'))]
    query.return_value.order_by.return_value.values_list.return_value = rows
    curve = [dict(date=days[0]), dict(date=days[2])]
    result, = _benchmarks(curve)
    assert result['currency'] == 'USD' and result['price_only']
    assert [point['rate'] for point in result['curve']] == [0, Decimal('0.1')]
    rows[-1][2]['close'] = '0'
    assert _benchmarks(curve) == []


def test_dca_export_allowlist(book):
    from pam.accounts.models import DCADeductionRecord, DCAPlanRevision

    browser, _, plan, position = book
    row = DCADeductionRecord.objects.create(plan_id=plan, plan_revision=DCAPlanRevision.objects.get(plan_id=plan),
        cash_position_id=position, deduction_date=date(2026, 10, 1), amount_minor=5025)
    scoped = browser.get('/api/v1/export/?scope=dca_deductions').json()
    assert 'cash_positions' not in scoped
    assert scoped['dca_deductions'] == browser.get('/api/v1/export/').json()['dca_deductions']
    record, = scoped['dca_deductions']
    assert set(record) == {'id', 'plan_id', 'fund_code', 'cash_position_id', 'deduction_date', 'amount_minor',
                           'status', 'skip_reason', 'confirmation_nav_date', 'confirmed_units_micro',
                           'net_amount_minor', 'fee_minor', 'created_at', 'reversed_at'}
    assert (record['id'], record['fund_code'], record['amount_minor']) == (str(row.pk), '021707', '5025')
