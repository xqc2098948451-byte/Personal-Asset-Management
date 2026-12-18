import gzip
import json
from datetime import date, timedelta
from decimal import Decimal as D
from uuid import uuid4
from unittest.mock import MagicMock

import httpx
import pytest
from django.utils import timezone

from pam.calculation.asymmetric_capital import (allocate_increment, remaining_limits, short_bond_minor,
    split_savings, survival_floor)
from pam.calculation.goals import downshift
from pam.strategy.presets import PRESETS, preset
from pam.strategy.schema import PARAMETER_REGISTRY_V4, normalize_candidate
from tests.collector.test_retention_foundation import env, market_template, NOW
from tests.calculation.test_publication import publication_env, capture

DAY = date(2026, 1, 1)


@pytest.mark.parametrize('name', PRESETS)
def test_preset(name):
    value = preset(name)
    assert normalize_candidate(value) == value
    params = {k: v['value'] for k, v in value['parameters'].items()}
    assert sum(D(v) for k, v in params.items() if k.startswith('bond.benchmark.tenor.')) == 1
    assert params['bond.benchmark.tenor.6'] == ('0.34782' if name == 'AGGRESSIVE' else '0.645951')
    assert params['bond.duration.target'] == dict(CONSERVATIVE='1.9538', BALANCED='1.8982', AGGRESSIVE='3.0067')[name]
    for side in ('lower', 'upper'):
        assert params[f'bond.ytm.{side}_tolerance'] == '0.0025'
    assert params['allocation.equity.lower_tolerance'] == dict(
        CONSERVATIVE='0.005', BALANCED='0.015', AGGRESSIVE='0.045')[name]
    assert value['parameters'].keys() == PARAMETER_REGISTRY_V4.keys()
    assert not any(k.startswith(('allocation.investment_cash', 'settings.rebalance', 'rebalance.'))
                   for k in value['parameters'])
    assert value['parameters']['cash.emergency.include_in_strategic_denominator']['value'] is False


@pytest.mark.parametrize('key,value', [
    ('survival.tier1_cash_months', 9), ('survival.tier2_total_months', 5),
    ('survival.tier2_total_months', 10), ('survival.short_bond_max_days', 366),
    ('asymmetric.tactical_derivatives_enabled', True), ('asymmetric.strategic_share', '0.9'),
    ('bond.barbell.short_share', '0.2'), ('goal.downshift_rearm_ratio', '1'),
    ('goal.downshift_mode', 'UNKNOWN'), ('allocation.gold.upper', '0.21')])
def test_closed_v4(key, value):
    candidate = preset()
    candidate['parameters'][key]['value'] = value
    with pytest.raises(ValueError):
        normalize_candidate(candidate)


def test_floor():
    debts = [dict(first_due='2026-01-15', payment_minor=10, paid_count=0, count=3)]
    result = survival_floor(220, 1000, 100, debts, DAY)
    assert result['state'] == 'COVERED'
    assert result['cash_used_minor'] == 220 and result['bond_used_minor'] == 410
    gap = survival_floor(120, 1000, 100, debts, DAY)
    assert gap['shortfall_minor'] == 100 and gap['warn_only']
    assert survival_floor(900, 1000, 100, [], DAY)['cash_used_minor'] == 600
    assert survival_floor(100, 0, 100, None, DAY)['state'] == 'UNKNOWN'


@pytest.mark.parametrize('days,quote,expected', [(365, None, 9800), (366, None, 0),
    (30, D('99.5'), 9950), (-1, D('99'), 0)])
def test_short_bond(days, quote, expected):
    assert short_bond_minor({'bond_code': 'x'}, [], DAY, 365, 10000, quote,
                            {'maturity': str(DAY + timedelta(days=days))}) == expected


def test_cash_only_plan():
    assert split_savings(1100, 100) == dict(strategic_minor=950, tactical_minor=50, top_up_minor=100)
    assert split_savings(1100, 100, paused=True)['strategic_minor'] == 1000
    limits = remaining_limits([{'entity': dict(fund_code='A', bucket='sp500')}],
        [dict(code='A', state='CONSTRAINED', limit_unit='CURRENCY_AMOUNT', limit_text='2',
              aggregation_codes=['B'])], {'B': 50}, 300)
    result = allocate_increment(300, dict(sp500=200, gold=500),
        dict(sp500=(D('.4'), D('.6')), gold=(D('.4'), D('.6'))), limits)
    assert result == dict(buy_minor=dict(sp500=150, gold=0), q1_minor=dict(sp500=150), unallocated_minor=0)


def test_goal():
    def step(phase, value, fresh=True):
        return downshift(phase, 'AUTO', D(value), 100, D('.95'), fresh)
    assert step('ACTIVE', 100) == ('DOWNSHIFT', False)
    assert step('DOWNSHIFT', 95) == ('DOWNSHIFT', False)
    assert step('DOWNSHIFT', 94, False) == ('DOWNSHIFT', False)
    assert step('DOWNSHIFT', 94) == ('REARM_PENDING', True)
    assert step('REARM_PENDING', 94) == ('REARM_PENDING', True)


@pytest.fixture
def v4_env(publication_env, settings):
    from pam.core.transactions import read_generation
    from pam.strategy.service import preview, create_version, configuration
    e = publication_env
    actor = e['owner']
    actor.username = 'owner'
    actor.save()
    settings.PAM_AUTH_KEY_CONFIGURED = True
    auth = dict(actor=actor, session_key=uuid4().hex)
    data = preview(candidate=preset(), base_generation=read_generation(), base_version=str(e['strategy'].pk), **auth)
    version = create_version(**{k: v for k, v in data.items() if k not in ('expires_at', 'change_summary')},
                             idempotency_key=uuid4().hex, **auth).version
    assert configuration(version) == preset()
    e['strategy'] = version
    return e


def test_v4_create_and_publish(v4_env):
    from pam.calculation.publication import calculate, publish
    from pam.strategy.models import CapitalState
    e = v4_env
    actor = e['owner']
    captured = capture(e)
    result = calculate(captured)
    published = publish(result, owners=e['owners'])
    assert CapitalState.objects.get(owner=actor).assessment_id == published.assessment_id
    assert publish(calculate(captured), owners=e['owners']).replayed
    assert json.loads(result.financial_manifest)['capital']['floor']['state'] == 'UNKNOWN'
    assert not json.loads(result.rebalance_manifest)['enabled']
    from django.db import connection
    from pam.backup.restore import _verify_strategy_configurations
    import sqlite3
    with sqlite3.connect(connection.settings_dict['NAME']) as db:
        db.row_factory = sqlite3.Row
        _verify_strategy_configurations(db)


@pytest.mark.parametrize('alert', [False, True])
def test_reservation_is_bound_to_posted_income(v4_env, monkeypatch, alert):
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.models import CashflowEvent
    from pam.calculation.capital_state import command
    from pam.calculation.publication import calculate, publish
    from pam.core.transactions import read_generation, run_short_write
    from pam.strategy.errors import StrategyError
    from tests.database.test_cashflow_book import command as receipt
    from tests.integration.test_calculation_closure import liability_capture
    e = v4_env
    owner = e['owner']
    liability_capture(e, cash='500', fixed=1000)
    record_cashflow(owner=owner, value=receipt('INCOME', '100', generation=read_generation(),
        key='external', as_of_date=NOW.date().isoformat()))
    event = CashflowEvent.objects.get(owner=owner, kind='INCOME')
    if alert:
        from pam.history.models import DailyAssetSnapshot
        DailyAssetSnapshot.objects.create(owner=owner, business_date=NOW.date() - timedelta(days=1),
                                          total_assets='800')
    captured = capture(e, valuation_at=timezone.now(), financial_state_enabled=True, calculation_closure_enabled=True)
    result = calculate(captured)
    metrics = dict(result.metrics)
    assert metrics['allocation.personal_total'].value == D(600)
    assert metrics['allocation.strategic_base'].value == D(360)
    report = json.loads(result.financial_manifest)['capital']
    assert report['floor']['cash_used_minor'] == 24000
    assert report['drawdown_alert'] is alert
    if alert:
        assert D(report['portfolio_drawdown']) == D('-0.375')
    assert sum(report['plan']['buy_minor'].values()) + sum(report['plan']['q1_minor'].values()) == 36000
    published = publish(result, owners=e['owners'])
    monkeypatch.setattr(timezone, 'localdate', lambda: NOW.date())
    from pam.calculation.capital_state import snapshot
    _, data = snapshot(owner.pk)
    assert data['current'] and data['downshift_mode'] == 'AUTO'
    assert data['pending_savings'] == [dict(event_key=str(event.pk), kind='INCOME', label=event.label,
                                           as_of_date=event.as_of_date.isoformat(), amount_minor=10000)]
    body = dict(action='RESERVE', assessment_id=str(published.assessment_id), event_id=str(event.pk), net_minor=10000)
    for _ in range(2):
        assert run_short_write(lambda: command(owner.pk, body)) == dict(
            strategic_minor=10000 if alert else 9500, tactical_minor=0 if alert else 500, top_up_minor=0)
    assert snapshot(owner.pk)[1]['pending_savings'] == []
    with pytest.raises(StrategyError, match='EVENT_CONFLICT'):
        run_short_write(lambda: command(owner.pk, dict(body, net_minor=9900)))


def test_service_queue(env, monkeypatch):
    from pam.api.system_health import _sources
    from pam.core.email_alerts import enqueue, deliver_due
    from datetime import datetime, UTC
    monkeypatch.setattr(timezone, 'now', lambda: datetime(2026, 9, 10, 21, tzinfo=UTC))
    monkeypatch.setattr('pam.market.calendar_runtime.enabled', lambda: False)
    from pam.market.fmsa_sync import SERIES, sync_fmsa
    from pam.strategy.models import AlertDelivery, FmsaSnapshot
    from pam.market.source_policy import _state
    for key in ('PAM_FMSA_TOKEN', 'PAM_SMTP_PASS'):
        monkeypatch.setenv(key, uuid4().hex)
    monkeypatch.setenv('PAM_FMSA_BASE_URL', 'https://example.invalid')
    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', 'true')
    monkeypatch.setenv('PAM_SMTP_USER', 'sender@example.invalid')
    monkeypatch.setenv('PAM_ALERT_TO', 'recipient@example.invalid')
    calls = []
    def reply(request):
        assert request.method == 'GET' and request.headers['Accept-Encoding'] == 'gzip'
        assert request.headers['Authorization'].startswith('Bearer ')
        if request.url.path == '/api/valuation/summary':
            return httpx.Response(200, json={'status': 'ok'})
        calls.append(request.url.params['series'])
        points = [dict(date=str(DAY + timedelta(days=i)), value=price)
                  for i, price in enumerate([300] + [100] * 251 + [75])]
        return httpx.Response(200, headers={'Content-Encoding': 'gzip'},
                              content=gzip.compress(json.dumps({'points': points}).encode()))
    result = sync_fmsa(transport=httpx.MockTransport(reply))
    assert calls == list(SERIES)
    assert result.signals['sp500']['drawdown'] == '-0.25'
    assert _state('source', 'fmsa_sync').payload['error'] == 'OK'
    from pam.jobs.capital_services import refresh_fmsa
    assert refresh_fmsa(transport=httpx.MockTransport(lambda _: httpx.Response(503))) is None
    assert AlertDelivery.objects.filter(rule_key='fmsa:system').count() == 1
    assert FmsaSnapshot.objects.count() == 1
    now = timezone.now()
    assert enqueue('survival', now=now)
    assert not enqueue('survival', now=now + timedelta(hours=23))
    assert enqueue('survival', now=now + timedelta(days=1))
    enqueue('q1', 'one', now=now)
    enqueue('q1', 'two', now=now)
    smtp = MagicMock()
    smtp.return_value.__enter__.return_value.send_message.return_value = {}
    monkeypatch.setattr('smtplib.SMTP_SSL', smtp)
    assert deliver_due(now=now)['sent'] == 9
    assert deliver_due(now=now + timedelta(days=1))['sent'] == 3
    assert smtp.call_count == 11
    smtp.side_effect = OSError()
    enqueue('qdii', now=now)
    assert deliver_due(now=now)['sent'] == 0
    assert AlertDelivery.objects.get(rule_key='qdii:').error == 'SMTP_FAILURE'
    # Service heartbeats carry failure_stage outside the collector policy schema.
    sources = {r['identifier']: r for r in _sources()}
    assert {'email_alerts', 'fmsa_sync'} <= sources.keys()
    assert sources['email_alerts']['last_outcome'] == 'NETWORK'
    assert sources['email_alerts']['failure_stage'] == 'SMTP_FAILURE'


def test_guard_translation():
    from pam.core.postgresql_guards import _compiled_guards
    guards = _compiled_guards(True, True, True, True)
    before = _compiled_guards(True, True, True)
    assert [(g.trigger_name, g.function) for g in guards] == [(g.trigger_name, g.function) for g in before]
    assert any(g.name == 'strategy_parameter_schema_guard' and 'survival.tier1_cash_months' in g.body for g in guards)


def test_guard_inventory(env):
    from django.db import connection
    from pam.core.postgresql_guards import _source_guards
    with connection.cursor() as cursor:
        cursor.execute("SELECT tbl_name,name,sql FROM sqlite_master WHERE type='trigger' ORDER BY rowid DESC")
        rows = cursor.fetchall()
    assert _source_guards(rows, asset_removal=True, cash_account_settlement=True, bond_bank=True, strategy_v4=True)


def test_goal_rearm_requires_current_confirmation(v4_env, monkeypatch):
    from pam.calculation.publication import calculate, publish
    from pam.calculation.capital_state import command, publish_capital
    from pam.core.transactions import run_short_write
    from pam.strategy.errors import StrategyError
    from pam.strategy.models import CapitalState
    e = v4_env
    owner = e['owner'].pk
    published = publish(calculate(capture(e)), owners=e['owners'])
    body = dict(action='REARM', assessment_id=str(published.assessment_id))
    monkeypatch.setattr(timezone, 'localdate', lambda: NOW.date())
    def submit():
        return run_short_write(lambda: command(owner, body))
    def transition(previous, phase, confirm):
        report = dict(floor=dict(state='COVERED'), previous_phase=previous, phase=phase,
                      can_confirm=confirm, plan=None)
        run_short_write(lambda: publish_capital(owner, published.assessment_id, report))
    transition('ACTIVE', 'DOWNSHIFT', False)
    with pytest.raises(StrategyError, match='INVALID_PHASE'):
        submit()
    transition('DOWNSHIFT', 'REARM_PENDING', True)
    assert submit() == {'phase': 'ACTIVE'}
    assert not CapitalState.objects.get(owner_id=owner).can_confirm
    with pytest.raises(StrategyError, match='STALE_ASSESSMENT'):
        submit()


def test_preset_api(v4_env, settings, monkeypatch):
    from django.test import Client
    settings.ALLOWED_HOSTS = ['testserver']
    browser = Client()
    from time import time
    browser.force_login(v4_env['owner'])
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    response = browser.get('/api/v1/strategies/presets/')
    assert response.status_code == 200
    assert response.json()['data'] == dict(default='BALANCED', presets={k: preset(k) for k in PRESETS})
    from pam.calculation.publication import calculate, publish
    assert browser.get('/api/v1/strategy/capital/').status_code == 404
    publish(calculate(capture(v4_env)), owners=v4_env['owners'])
    monkeypatch.setattr('pam.strategy.api.read_generation', lambda: -1)
    response = browser.get('/api/v1/strategy/capital/')
    assert response.status_code == 200
    from pam.calculation.models import CurrentAssessment
    run = CurrentAssessment.objects.get(owner=v4_env['owner']).assessment.run
    assert not response.json()['data']['current']
    assert response.json()['run_id'] == str(run.pk)
    assert response.json()['data_generation'] == run.data_generation
    assert response.json()['data']['report']['drawdown_threshold'] == '-0.25'


def test_fmsa_rejects_partial_and_foreign_units(env, monkeypatch):
    from pam.market.fmsa_sync import rolling_signal, sync_fmsa
    from pam.strategy.models import FmsaSnapshot
    with pytest.raises(ValueError):
        rolling_signal([dict(date=str(DAY), value=100)])
    with pytest.raises(ValueError):
        rolling_signal([dict(date=str(DAY), value=100)] * 252)
    monkeypatch.setenv('PAM_FMSA_BASE_URL', 'https://example.invalid')
    monkeypatch.setenv('PAM_FMSA_TOKEN', uuid4().hex)
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={'currency': 'CNY', 'points': []}))
    assert sync_fmsa(transport=transport) is None
    assert not FmsaSnapshot.objects.exists()


def test_raw_v4_guards(env):
    from django.db import connection, IntegrityError, transaction
    from pam.strategy.models import StrategyVersion
    version = StrategyVersion.objects.create(content_hash='a' * 64, change_summary={'kind': 'USER_CHANGE', 'changes': []},
        parent_version=StrategyVersion.objects.first(), source='USER_CHANGE', authority=None,
        preview_id=uuid4(), idempotency_key='v4-guard', request_hash='b' * 64, published_generation=1,
        effective_at=timezone.now())
    assert version.schema_version == 4
    for key, kind, unit, raw, scaled in [
        ('survival.tier2_total_months', 'integer', 'months', '5', None),
        ('survival.short_bond_max_days', 'integer', 'days', '366', None),
        ('goal.downshift_rearm_ratio', 'decimal', 'fraction', '"1"', 1000000),
        ('asymmetric.tactical_derivatives_enabled', 'boolean', 'boolean', 'true', None),
        ('settings.rebalance.enabled', 'boolean', 'boolean', 'true', None),
        ('allocation.investment_cash.lower', 'decimal', 'fraction', '"0"', 0),
    ]:
        with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute('INSERT INTO strategy_strategyparameter '
                '(id,strategy_version_id,key,value_type,unit,canonical_value,scaled_value) '
                'VALUES (%s,%s,%s,%s,%s,%s,%s)', [uuid4().hex, version.pk.hex, key, kind, unit, raw, scaled])


def test_publication_alert_switch_window_and_savepoint(v4_env, monkeypatch):
    from django.db import IntegrityError
    from pam.calculation.capital_state import publish_capital
    from pam.core.transactions import run_short_write
    from pam.strategy.models import AlertDelivery, CapitalState

    owner = v4_env['owner'].pk
    report = dict(previous_phase='ACTIVE', phase='DOWNSHIFT', can_confirm=False, plan=None,
                  floor={'state': 'SHORTFALL'}, drawdown_alert=True, anomaly=True, resumed=True)
    now = timezone.now()
    monkeypatch.setattr(timezone, 'now', lambda: now)

    assessment_id = uuid4()

    def publish():
        run_short_write(lambda: publish_capital(owner, assessment_id, report))
        report['previous_phase'] = report['phase']

    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', '0')
    publish()
    assert not AlertDelivery.objects.exists()
    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', '1')
    publish()
    now += timedelta(hours=23)
    publish()
    keys = AlertDelivery.objects.values_list('rule_key', flat=True)
    assert sorted(keys.all()) == [f'{rule}:{owner}' for rule in ('downshift', 'drawdown', 'q1', 'qdii', 'survival')]
    now += timedelta(hours=1)
    report.update(phase='REARM_PENDING', anomaly=False, plan={'q1_minor': {'sp500': 1}})
    with monkeypatch.context() as patch:
        patch.setattr(AlertDelivery.objects, 'create', MagicMock(side_effect=IntegrityError()))
        publish()
    assert CapitalState.objects.get(owner_id=owner).phase == 'REARM_PENDING'
    assert keys.count() == 5
    publish()
    assert keys.count() == 9
    assert list(keys).count(f'qdii:{owner}') == 1
    assert f'rearm_pending:{owner}' in keys


def test_warn_only_floor_and_q1_resume(v4_env, monkeypatch):
    from pam.calculation.capital_state import publish_capital
    from pam.calculation.publication import calculate, publish
    from pam.core.transactions import run_short_write
    from pam.strategy.models import AlertDelivery, CapitalState
    from tests.integration.test_calculation_closure import liability_capture
    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', 'true')
    e = v4_env
    captured = liability_capture(e, cash='100', fixed=1000)
    result = calculate(captured)
    report = json.loads(result.financial_manifest)['capital']
    assert report['floor']['shortfall_minor'] == 14000
    assert report['floor']['warn_only']
    assert dict(result.metrics)['allocation.strategic_base'].value == 0
    published = publish(result, owners=e['owners'])
    owner = e['owner'].pk
    assert AlertDelivery.objects.filter(rule_key=f'survival:{owner}').count() == 1
    report.update(resumed=True, anomaly=False)
    run_short_write(lambda: publish_capital(owner, published.assessment_id, report))
    assert CapitalState.objects.get(owner_id=owner).phase == 'ACTIVE'
    digest = AlertDelivery.objects.get(rule_key=f'q1:{owner}')
    assert digest.due_at > digest.created_at


def test_allocation_lower_before_midpoint_and_suspended_queue():
    result = allocate_increment(100, dict(sp500=300, gold=600),
        dict(sp500=(D('.4'), D('.5')), gold=(D('.5'), D('.6'))), {'sp500': 0})
    assert result == dict(buy_minor=dict(sp500=0, gold=0), q1_minor=dict(sp500=100), unallocated_minor=0)
    assert split_savings(75, 100) == dict(strategic_minor=0, tactical_minor=0, top_up_minor=75)


def test_disabled_mail_and_failure_retry(env, monkeypatch):
    from pam.core.email_alerts import enqueue, deliver_due
    from pam.strategy.models import AlertDelivery
    monkeypatch.delenv('PAM_EMAIL_ALERTS_ENABLED', raising=False)
    monkeypatch.delenv('PAM_SMTP_PASS', raising=False)
    assert enqueue('qdii') is None
    assert not AlertDelivery.objects.exists()
    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', '1')
    monkeypatch.setattr('smtplib.SMTP_SSL', MagicMock(side_effect=OSError()))
    now = timezone.now()
    item = enqueue('qdii', now=now)
    for i in range(5):
        stats = deliver_due(now=now + timedelta(minutes=10*i))
        assert stats['sent'] == 0 and stats['retry'] == int(i < 4) and stats['failed'] == int(i == 4)
    item.refresh_from_db()
    assert item.status == 'FAILED' and item.attempts == 5 and item.error == 'SMTP_FAILURE'


@pytest.mark.parametrize('name,targets,equity,bonds,months,threshold', [
    ('CONSERVATIVE', (30, 60, 10), (30, 40, 30), (65, 25, 10), 9, '-0.20'),
    ('BALANCED', (55, 35, 10), (25, 40, 35), (65, 25, 10), 9, '-0.25'),
    ('AGGRESSIVE', (80, 10, 10), (25, 40, 35), (35, 35, 30), 8, '-0.35'),
])
def test_round37(name, targets, equity, bonds, months, threshold):
    from types import SimpleNamespace
    from pam.calculation.asymmetric_capital import capital_report
    params = preset(name)['parameters']

    def parameter(key):
        item = params[key]
        return D(item['value']) if item['type'] == 'decimal' else item['value']

    assert parameter('survival.tier2_total_months') == months
    for group, keys, weights in [('allocation', ('equity', 'bond', 'gold'), targets),
            ('equity', ('sp500', 'nasdaq100', 'china_low_vol_dividend'), equity)]:
        for key, weight in zip(keys, weights, strict=True):
            assert parameter(f'{group}.{key}.lower') * 100 == weight - 5
            assert parameter(f'{group}.{key}.upper') * 100 == weight + 5
    assert [parameter(f'bond.barbell.{k}_share') * 100 for k in ('short', 'med', 'long')] == list(bonds)
    state = dict(phase='ACTIVE', reserved_minor=0, spent={}, queue={},
                 history=dict(previous='100', ratio='1', flow_minor=0))
    amount = SimpleNamespace(value=100 * (1 + D(threshold)))
    zero = SimpleNamespace(value=D(0))
    allocation = SimpleNamespace(coverage_complete=True, personal_total=amount, cash_total=amount,
                                 equity=zero, bond=zero, gold=zero)
    floor = survival_floor(0, 0, 0, [], DAY)
    def report():
        payload = dict(capital_ruleset='ROUND_3_7', capital_state=state, accounts=[])
        return capital_report(payload, parameter, floor, allocation, [], [], None, True, dict(enabled=False))
    result = report()
    assert result['tier'] == name and result['drawdown_threshold'] == threshold
    assert result['drawdown_alert'] and result['tactical_frozen'] and not result['tier_upshift_allowed']
    assert result['plan']['buy_minor']['equity'] > 0
    for group in ('equity', 'bond', 'gold'):
        key = f'settings.{group}.enabled'
        previous = params.get(key)
        params[key] = dict(type='boolean', value=False)
        disabled = report()['plan']
        assert disabled['buy_minor'][group] == 0
        assert disabled['unallocated_minor'] >= result['plan']['buy_minor'][group]
        if group == 'equity':
            assert not any(disabled['equity_minor'].values()) and not disabled['q1_minor']
        if group == 'bond':
            assert not any(disabled['barbell_minor'].values())
        if previous is None:
            del params[key]
        else:
            params[key] = previous
    amount.value += D('0.01')
    assert not report()['drawdown_alert']
    amount.value = D(50)
    state['history']['flow_minor'] = 5000
    for history in (state['history'], dict(valid=False), dict(previous='0', ratio='1', flow_minor=0)):
        state['history'] = history
        invalid = report()
        assert invalid['portfolio_drawdown'] is None
        assert invalid['drawdown_alert'] and invalid['tactical_frozen'] and not invalid['tier_upshift_allowed']
    state['history'] = None
    state['phase'] = 'DOWNSHIFT'
    assert report()['tactical_frozen'] and report()['plan']['buy_minor']['equity'] > 0


def test_three_generations_of_equity_caps_and_shared_limits():
    from types import SimpleNamespace
    from pam.calculation.asymmetric_capital import capital_report

    params = preset()['parameters']

    def parameter(key):
        item = params[key]
        return D(item['value']) if item['type'] == 'decimal' else item['value']

    state = dict(phase='ACTIVE', reserved_minor=0, spent={}, queue={},
                 plan_buckets={'A': 'sp500', 'B': 'nasdaq100'})
    payload = dict(capital_state=state, accounts=[])
    allocation = SimpleNamespace(coverage_complete=True, personal_total=SimpleNamespace(value=D(110)),
        cash_total=SimpleNamespace(value=D(100)), equity=SimpleNamespace(value=D(10)),
        bond=SimpleNamespace(value=D(0)), gold=SimpleNamespace(value=D(0)))
    positions = [SimpleNamespace(equity_bucket='sp500', value=D(10))]
    constraints = [dict(code=code, state='NORMAL') for code in ('A', 'B')]

    def orders():
        return capital_report(payload, parameter, survival_floor(0, 0, 0, [], DAY), allocation,
                              positions, constraints, None, True, dict(enabled=False))['plan']['equity_minor']

    assert orders() == dict(sp500=512, nasdaq100=2420, china_low_vol_dividend=2117)
    state.update(history=None, fmsa=None)
    assert orders() == dict(sp500=0, nasdaq100=0, china_low_vol_dividend=5050)
    positions.clear()
    allocation.equity.value = D(0)
    constraints[0]['aggregation_codes'] = ['C']
    constraints.append(dict(code='C', state='SUSPENDED'))
    assert orders()['sp500'] > 0
    payload['capital_ruleset'] = 'ROUND_3_7'
    assert orders()['sp500'] == 0
    positions.append(SimpleNamespace(equity_bucket='sp500', value=D(10)))
    allocation.equity.value = D(10)
    assert orders() == dict(sp500=0, nasdaq100=0, china_low_vol_dividend=5050)


def test_cap_excludes_queued_cash_and_never_forces_sales():
    from pam.calculation.asymmetric_capital import equity_increment
    bands = dict(sp500=(D('.50'), D('.60')), nasdaq100=(D('.30'), D('.40')),
                 china_low_vol_dividend=(D('.05'), D('.15')))
    for current in (0, 74, 75, 90):
        holdings = dict(sp500=30 if current else 0, nasdaq100=max(0, current - 30),
                        china_low_vol_dividend=100 - current if current else 0)
        result = equity_increment(101, holdings, bands, dict(sp500=18, nasdaq100=101))
        buys = result['buy_minor']
        assert buys['sp500'] <= 18
        assert sum(buys.values()) + sum(result['q1_minor'].values()) + result['unallocated_minor'] == 101
        if current >= 75:
            assert buys['china_low_vol_dividend'] == 101 and not result['q1_minor']
        else:
            assert current + buys['sp500'] + buys['nasdaq100'] <= D('.75') * (sum(holdings.values()) + sum(buys.values()))
        assert result['us_equity_capped']


def test_captured_alert_and_fmsa_are_replayable(v4_env, settings):
    from pam.calculation.publication import calculate, publish
    from pam.history.models import DailyAssetSnapshot
    from pam.strategy.models import FmsaSnapshot
    from pam.strategy.errors import StrategyError
    from pam.strategy.service import preview, create_version, reactivate, _check_tier_change
    from pam.core.transactions import read_generation
    from tests.unit.test_strategy_schema import configured_candidate
    from tests.integration.test_calculation_closure import liability_capture
    e = v4_env
    liability_capture(e, cash='500', fixed=1000)
    DailyAssetSnapshot.objects.create(owner=e['owner'], business_date=NOW.date() - timedelta(days=1),
                                      total_assets='1000')
    at = timezone.now()
    FmsaSnapshot.objects.create(fetched_at=at - timedelta(seconds=1), signals={}, valuation={})
    FmsaSnapshot.objects.create(fetched_at=at, signals=dict(sp500=dict(date=str(NOW.date()), drawdown='-0.1'),
        ndx100_tr=dict(available=False), sp500_tr=dict(date=str(NOW.date()))), valuation=dict(PE=20.5, raw={}))
    captured = capture(e, valuation_at=at, financial_state_enabled=True, calculation_closure_enabled=True)
    auth = dict(actor=e['owner'], session_key=uuid4().hex)
    v3 = configured_candidate()
    binding = preview(candidate=v3, base_generation=read_generation(), base_version=str(e['strategy'].pk), **auth)
    FmsaSnapshot.objects.create(fetched_at=at, signals={}, valuation={})
    result = calculate(captured)
    report = json.loads(result.financial_manifest)['capital']
    assert report['drawdown_alert'] and report['tactical_frozen']
    assert list(report['fmsa']['signals']) == ['sp500']
    assert report['fmsa']['valuation'] == {'PE': '20.5'}
    publish(result, owners=e['owners'])
    # Block both legs of v4 -> v3 -> v4, including a preview issued before the freeze.
    with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
        create_version(**{k: v for k, v in binding.items() if k not in ('expires_at', 'change_summary')},
                       idempotency_key=uuid4().hex, **auth)
    with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
        preview(candidate=v3, base_generation=read_generation(), base_version=str(e['strategy'].pk), **auth)
    with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
        _check_tier_change(e['owner'].pk, v3, preset('AGGRESSIVE'))
    for lower, upper in [('0.60', '0.70'), ('0.49', '0.61'), ('0.51', '0.60')]:
        candidate = preset()
        candidate['parameters']['allocation.equity.lower']['value'] = lower
        candidate['parameters']['allocation.equity.upper']['value'] = upper
        with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
            _check_tier_change(e['owner'].pk, preset(), candidate)
    _check_tier_change(e['owner'].pk, preset(), preset('CONSERVATIVE'))
    with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
        reactivate(version_id=str(e['strategy'].parent_version_id), base_version=str(e['strategy'].pk),
                   expected_generation=read_generation())
    with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
        preview(candidate=preset('AGGRESSIVE'), base_generation=read_generation(),
                base_version=str(e['strategy'].pk), actor=e['owner'], session_key=uuid4().hex)


def test_group_caps_are_permutation_invariant():
    from itertools import permutations
    facts = [
        dict(code='A', state='NORMAL', aggregation_codes=['B', 'A']),
        dict(code='B', state='CONSTRAINED', aggregation_codes=['C'], limit_unit='CURRENCY_AMOUNT',
             limit_text='3', threshold_inclusive=False),
        dict(code='C', state='CONSTRAINED', aggregation_codes=['B'], limit_unit='CURRENCY_AMOUNT', limit_text='5'),
        dict(code='D', state='CONSTRAINED', limit_unit='CURRENCY_AMOUNT', limit_text='1.009'),
    ]
    buckets = dict(A='sp500', B='sp500', C='sp500', D='nasdaq100')
    for order in permutations(facts):
        spent = dict(A=50, B=10, C=20, D=10)
        assert remaining_limits([], order, spent, 1000, buckets) == dict(sp500=219, nasdaq100=90)
        blocked = (*order, dict(code='B', state='SUSPENDED'))
        assert remaining_limits([], blocked, spent, 1000, buckets) == dict(sp500=0, nasdaq100=90)
        assert remaining_limits([], order, spent, 1000, dict(buckets, C='nasdaq100'))['sp500'] == 0


@pytest.mark.parametrize('total,inflow', [('50', 5000), ('0', 0), ('-1', 0), ('50', 5100)])
def test_invalid_history_cannot_reset_peak(monkeypatch, total, inflow):
    from pam.calculation.adapters import capital_state as adapter
    rows = MagicMock()
    flows = MagicMock()
    rows.order_by.return_value.values_list.return_value = [
        (DAY, '100'), (DAY + timedelta(days=1), total), (DAY + timedelta(days=2), '200')]
    flows.values_list.return_value = [(DAY + timedelta(days=1), 'SALARY', inflow)]
    monkeypatch.setattr(adapter.DailyAssetSnapshot.objects, 'filter', lambda **kwargs: rows)
    monkeypatch.setattr(adapter.CashflowEvent.objects, 'filter', lambda **kwargs: flows)
    assert adapter.portfolio_history(1, DAY + timedelta(days=3), NOW) == dict(valid=False)


def test_v4_three_generation_golden_replay(v4_env):
    from pam.calculation.assessment import calculate_manifest
    from tests.integration.test_calculation_closure import liability_capture
    captured = liability_capture(v4_env, cash='500', fixed=1000)
    manifest = json.loads(captured.manifest)
    assert manifest['capital_ruleset'] == 'ROUND_3_7'

    def report():
        return json.loads(calculate_manifest(captured, manifest).financial_manifest)['capital']

    current = report()
    assert 'drawdown_alert' in current and 'us_equity_capped' in current['plan']
    del manifest['capital_ruleset']
    assert report() == current
    manifest['capital_ruleset'] = 'UNKNOWN'
    with pytest.raises(ValueError, match='Unsupported capital ruleset'):
        report()
    del manifest['capital_ruleset']
    state = manifest['capital_state']
    state['history'] = dict(previous='1000', ratio='1', flow_minor=0)
    state['fmsa'] = dict(signals={}, valuation={})
    transitional = report()
    assert transitional['portfolio_drawdown'] == '-0.5'
    assert transitional['drawdown_alert'] and transitional['fmsa'] == state['fmsa']
    state['history']['flow_minor'] = 50000
    assert report()['portfolio_drawdown'] == '-1'
    manifest['capital_ruleset'] = 'ROUND_3_7'
    assert report()['portfolio_drawdown'] is None and report()['drawdown_alert']
    del manifest['capital_ruleset'], state['history'], state['fmsa']
    legacy = report()
    # Frozen reference from f419b416 for the same synthetic v4 parameters.
    assert legacy == dict(
        floor=dict(state='COVERED', tier1_minor=17000, tier2_minor=24000, tier1_gap_minor=0,
                   cash_used_minor=24000, bond_used_minor=0, eligible_bond_minor=0,
                   shortfall_minor=0, warn_only=True),
        phase='ACTIVE', can_confirm=False, previous_phase='ACTIVE', tactical_reserved_minor=0,
        resumed=False, anomaly=False,
        plan=dict(buy_minor=dict(equity=5005, bond=9100, gold=2600),
                  q1_minor=dict(sp500=3575, nasdaq100=5720), unallocated_minor=0,
                  q1_destinations=['MMF', 'SHORT_BOND'],
                  equity_minor=dict(sp500=0, nasdaq100=0, china_low_vol_dividend=5005),
                  barbell_minor=dict(short=5915, med=2275, long=910)))
    expected = dict(legacy, tier='BALANCED', drawdown_mode='ALERT_ONLY', drawdown_alert=False,
                    portfolio_drawdown=None, drawdown_threshold='-0.25', tactical_frozen=False,
                    tier_upshift_allowed=True, strategic_dca_continues=True,
                    plan=dict(legacy['plan'], us_equity_share=None, us_equity_capped=False))
    assert current == expected
    assert transitional == dict(expected, fmsa=dict(signals={}, valuation={}), portfolio_drawdown='-0.5',
                                drawdown_alert=True, tactical_frozen=True, tier_upshift_allowed=False)


def test_downshift_off_and_missing_evidence(v4_env):
    from pam.calculation.publication import calculate, publish
    from pam.strategy.service import _check_tier_change
    from pam.strategy.models import CapitalState
    from pam.strategy.errors import StrategyError

    owner = v4_env['owner']
    off = preset()
    off['parameters']['goal.downshift_mode']['value'] = 'OFF'
    _check_tier_change(owner.pk, preset(), preset('AGGRESSIVE'))
    publish(calculate(capture(v4_env)), owners=v4_env['owners'])
    state = CapitalState.objects.get(owner=owner)
    _check_tier_change(owner.pk, preset(), off)
    for phase in ('REARM_PENDING', 'DOWNSHIFT'):
        state.phase = phase
        state.save()
        with pytest.raises(StrategyError, match='TIER_UPSHIFT_FROZEN'):
            _check_tier_change(owner.pk, preset(), off)
    for phase, assessment in (('ACTIVE', None), ('ACTIVE', uuid4()), ('DOWNSHIFT', None)):
        state.phase, state.assessment_id = phase, assessment
        state.save()
        with pytest.raises(StrategyError, match='CAPITAL_EVIDENCE_UNAVAILABLE'):
            _check_tier_change(owner.pk, preset(), preset('AGGRESSIVE'))


def test_history_loss_freezes_new_captures_only(v4_env):
    from pam.calculation.publication import calculate, publish
    from pam.history.models import DailyAssetSnapshot
    from tests.integration.test_calculation_closure import liability_capture

    first = liability_capture(v4_env, cash='500', fixed=1000)
    def report(captured):
        return json.loads(calculate(captured).financial_manifest)['capital']

    assert not report(first)['drawdown_alert']
    DailyAssetSnapshot.objects.create(owner=v4_env['owner'], business_date=NOW.date()-timedelta(days=1),
                                      total_assets='1000')
    def current():
        return capture(v4_env, valuation_at=timezone.now(), financial_state_enabled=True,
                       calculation_closure_enabled=True)

    frozen = current()
    assert report(frozen)['drawdown_alert']
    publish(calculate(frozen), owners=v4_env['owners'])
    rows = DailyAssetSnapshot.objects.filter(owner=v4_env['owner'])
    rows.update(total_assets=None)
    assert report(current())['drawdown_alert']
    rows.delete()
    assert report(current())['drawdown_alert']
    assert not report(first)['drawdown_alert']


def test_capital_health_and_worker_exit(env, monkeypatch):
    from io import StringIO
    from django.core.management import call_command, CommandError
    from pam.api.system_health import _capital_services
    from pam.core import email_alerts as mail

    def services():
        return {item['identifier']: item for item in _capital_services()}

    for key in ('PAM_EMAIL_ALERTS_ENABLED', 'PAM_FMSA_TOKEN', 'PAM_FMSA_BASE_URL'):
        monkeypatch.delenv(key, raising=False)
    assert {k: v['status'] for k, v in services().items()} == dict(email_alerts='DISABLED', fmsa_sync='DISABLED')
    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', '1')
    monkeypatch.setenv('PAM_FMSA_BASE_URL', 'https://example.invalid')
    assert all(row['status'] == 'NEVER_RUN' for row in services().values())
    now = timezone.now()
    mail.record_service('fmsa_sync', 'OK', now - timedelta(minutes=46))
    mail.deliver_due(now=now)
    assert services()['fmsa_sync']['status'] == 'STALE'
    assert services()['email_alerts']['status'] == 'HEALTHY'
    assert services()['email_alerts']['last_success_at'] is None
    monkeypatch.setattr(mail, '_send', lambda batch: None)
    mail.enqueue('survival', now=now)
    assert mail.deliver_due(now=now)['sent'] == 1
    item = mail.enqueue('qdii', now=now)
    assert services()['email_alerts']['pending_count'] == 1
    item.attempts = 4
    item.save()
    monkeypatch.setattr(mail, '_send', MagicMock(side_effect=OSError()))
    output = StringIO()
    with pytest.raises(CommandError, match='EMAIL_DELIVERY_FAILED'):
        call_command('run_capital_services', stdout=output)
    stats = json.loads(output.getvalue())['email_alerts']
    assert stats == dict(sent=0, retry=0, failed=1, claimed=1, oldest_due=now.isoformat())
    alert = services()['email_alerts']
    assert alert['status'] == 'FAILED' and alert['last_success_at'] == now.isoformat()
    assert alert['terminal_failures'] == 1 and alert['pending_count'] == 0
    monkeypatch.setattr('pam.jobs.capital_services.sync_fmsa', lambda: None)
    output = StringIO()
    with pytest.raises(CommandError, match='FMSA_REFRESH_FAILED'):
        call_command('run_capital_services', '--auto-sync-fmsa', stdout=output)
    assert json.loads(output.getvalue())['fmsa_sync'] == 'FAILED'
    after = services()['email_alerts']
    assert after['terminal_failures'] == 1 and after['last_success_at'] == now.isoformat()


def test_claim_clock_token_and_bounds(env, monkeypatch):
    from pam.core import email_alerts as mail
    monkeypatch.setenv('PAM_EMAIL_ALERTS_ENABLED', '1')
    monkeypatch.setattr(mail, 'MAX_DELIVERIES', 2)
    now = timezone.now()
    for i in range(3):
        mail.enqueue('survival', str(i), now=now)
    clock = [now]
    monkeypatch.setattr(timezone, 'now', lambda: clock[0])
    tokens = set()

    def send(batch):
        item = batch[0]
        item.refresh_from_db()
        assert item.due_at == clock[0] + timedelta(minutes=10)
        tokens.add(item.error)
        if len(tokens) == 1:
            item.error = 'CLAIM:replacement'
            item.save()
        clock[0] += timedelta(minutes=2)

    monkeypatch.setattr(mail, '_send', send)
    stats = mail.deliver_due()
    assert stats['claimed'] == 2 and stats['sent'] == 1 and len(tokens) == 2
    assert mail.AlertDelivery.objects.filter(status='SENDING', error='CLAIM:replacement').exists()
    assert mail.AlertDelivery.objects.filter(status='PENDING').count() == 1


def test_v4_frozen_purchase_notices_override_baseline(v4_env, monkeypatch):
    from tests.assessment_fixtures import fund
    from tests.collector.test_purchase_constraints import publish as publish_constraints
    from pam.calculation.publication import calculate

    _, _, _, rows = publish_constraints(v4_env)
    fact = next(row for row in rows if row.status == 'LIMITED')
    fund(v4_env, code=fact.share_code)
    monkeypatch.setattr('pam.accounts.purchase_notices.dca_notices',
                        lambda *args: [dict(effect='SUSPENDED', channel='ALL')])
    captured = capture(v4_env, constraint_ids=(fact.pk,))
    monkeypatch.setattr('pam.accounts.purchase_notices.dca_notices', lambda *args: ())
    constraints = json.loads(calculate(captured).rebalance_manifest)['execution_constraints']
    assert constraints[0]['state'] == 'SUSPENDED'
    assert constraints[0]['restriction'] == 'DCA_PURCHASE_SUSPENDED'
    assert constraints[0]['purchase_channel'] == 'OTHER'


def test_chinese_email_uses_public_scope_and_local_date(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from pam.core import email_alerts as mail

    smtp = MagicMock()
    send = smtp.return_value.__enter__.return_value.send_message
    send.return_value = {}
    monkeypatch.setattr(mail.smtplib, 'SMTP_SSL', smtp)
    for key in ('PAM_SMTP_USER', 'PAM_SMTP_PASS', 'PAM_ALERT_TO'):
        monkeypatch.setenv(key, 'private@example.invalid')
    for rule, (title, action) in mail.RULES.items():
        mail._send([SimpleNamespace(rule_key=rule + ':private-scope',
                    created_at=datetime(2026, 1, 1, 16, tzinfo=timezone.utc))])
        message = send.call_args.args[0]
        body = message.get_content()
        assert '资产管理' in message['Subject'] and title in body and action in body
        assert '2026-01-02' in body and 'private' not in body + message['Subject']


def test_handoff_largest_remainders_are_exact_and_bounded():
    from pam.calculation.asymmetric_capital import InvalidHandoff, scale_handoff_legs

    buys = dict(gold=1, bond=1, china_low_vol_dividend=1, nasdaq100=1, sp500=1)
    assert scale_handoff_legs(buys, 2) == dict(cash=-2, gold=0, bond=0, china_low_vol_dividend=0,
                                             nasdaq100=1, sp500=1)
    for invalid in (0, -1, True, 6, D('1.1')):
        with pytest.raises(InvalidHandoff):
            scale_handoff_legs(buys, invalid)
    buys['bond'] = 2**60 + 5
    for amount in (1, 13, 2**59, sum(buys.values())):
        legs = scale_handoff_legs(buys, amount, 2**61)
        assert sum(legs.values()) == 2**61
        assert legs['cash'] == 2**61 - amount
        assert all(0 <= legs[k] <= v for k, v in buys.items())


def test_marginal_plan_floor_freeze_conflicts_disabled_and_parity():
    from pam.calculation.asymmetric_capital import explain_allocation_plan

    config = preset('BALANCED')
    config['parameters']['settings.bond.enabled']['value'] = False
    state = dict(reserved_minor=300, spent={}, queue={}, plan_buckets={'A': 'sp500', 'B': 'nasdaq100'})
    p = dict(strategy_configuration=config, capital_ruleset='ROUND_3_7', capital_state=state,
             accounts=[], data_status='FRESH')
    captured = dict(floor=survival_floor(100, 0, 100, [], DAY), plan={}, phase='ACTIVE')
    amounts = dict(cash_total=100, equity=0, bond=0, gold=0)
    buckets = dict(sp500=0, nasdaq100=0, china_low_vol_dividend=0)
    constraints = [dict(code='A', aggregation_codes=['B'], state='NORMAL')]

    def explain(inflow):
        return explain_allocation_plan(p, captured, amounts, buckets, constraints, hypothetical_inflow_minor=inflow)

    assert explain(0)['reason'] == 'CAPITAL_PLAN_MISMATCH'
    tiny = explain(100)
    assert tiny['executable_minor'] == 0 and tiny['handoff_legs_minor']['cash'] == 100
    marginal = explain(10500)
    steps = marginal['steps']
    assert steps['free_cash_minor'] == 0 and steps['tier1_gap_minor'] == 100
    assert steps['disabled_groups'] == ['bond'] and marginal['plan']['buy_minor']['bond'] == 0
    assert steps['limit_conflicts'][0]['codes'] == ['A', 'B']
    split = steps['savings_split']
    assert split['top_up_minor'] == 500 and split['tactical_minor'] > 0
    assert marginal['executable_minor'] + sum(marginal['plan']['q1_minor'].values()) + (
        marginal['plan']['unallocated_minor']) == split['strategic_minor']
    captured['drawdown_alert'] = True
    assert explain(10500)['steps']['savings_split']['tactical_minor'] == 0
    assert captured['plan'] == {} and state['reserved_minor'] == 300


def test_trial_coverage_partial_reserves_and_bond_sale(monkeypatch):
    from pam.calculation import liabilities
    from pam.calculation.portfolio_trial import simulate_coverage
    from tests.unit.test_liabilities import debt, state

    day = date(2026, 11, 8)
    p = dict(financial_state=dict(payload=state(salary_minor=0, include_bonds=False,
             liabilities=[debt(count=2)])), cash_bridge=dict(available_minor=16000),
             cashflow=dict(events=[]), settled_bond_coupons=[], liability_forecast_policy=liabilities.POLICY,
             dca_budget=dict(months={'2026-11': dict(application_minor=5000, remaining_minor=3000)}))
    financial = dict(cash_budget=dict(total_minor=6000, remaining_fixed_minor=2000))
    timeline = dict(state='PARTIAL', first_unknown_month='2026-12', reason='DCA_CALENDAR_BUDGET_UNKNOWN',
                    include_cash=True, include_bonds=False,
                    steps=[dict(shortfall_minor=0, intraday_after_payment_minor=0)])
    monkeypatch.setattr(liabilities, 'coverage_timeline', lambda *args: timeline)
    after = simulate_coverage(p, financial, day, dict(cash=D('-0.01'), gold=D('10')))['after']
    assert after['state'] == 'PARTIAL' and after['first_unknown_month'] == '2026-12'
    assert after['earliest_shortfall_date'] == '2026-11-15'
    assert after['lowest_intraday_minor'] == -1 and after['max_shortfall_minor'] == 1
    sale = simulate_coverage(p, financial, day, dict(cash=D('1'), bond=D('-1')))
    assert sale['baseline']['state'] == 'PARTIAL'
    assert sale['after']['state'] == 'UNAVAILABLE'
    assert sale['after']['reason'] == 'BOND_SELL_CONTRACTS_UNSPECIFIED'
    assert sale['after']['max_shortfall_minor'] is None
    assert p['cash_bridge']['available_minor'] == 16000
