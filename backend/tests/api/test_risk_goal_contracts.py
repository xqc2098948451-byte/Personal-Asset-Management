"""WU025 observable HTTP contracts, using isolated published synthetic inputs."""
import pytest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from time import time
from uuid import uuid4

from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from tests.calculation.test_publication import capture, calculate_publish


def new_strategy(e, **goal):
    from pam.core.transactions import read_generation
    from pam.strategy.service import configuration, current_activation, preview, create_version
    version = current_activation().strategy_version
    candidate = configuration(version)
    candidate['goal'].update(goal)
    values = dict(candidate=candidate, base_version=str(version.pk), base_generation=read_generation(),
                  actor=e['owner'], session_key='synthetic-wu025-test-session')
    prepared = preview(**values)
    return create_version(**values, **{k: prepared[k] for k in ('preview_id', 'content_hash', 'challenge')},
                          idempotency_key='wu025-' + str(uuid4())).version


def persist_synthetic_risk(e, values, data_status='FRESH', drop_metrics=()):
    """Use WU021's persisted representation with controlled RC02 rule inputs."""
    from pam.calculation.assessment import calculate
    from pam.calculation.context import InputDate, Reason, make_metric
    from pam.calculation.publication import _prepare
    from pam.calculation.models import ValuationRun, CalculatedMetric, RiskAssessment, CurrentAssessment
    from pam.risk.aggregate import aggregate_risk
    from pam.risk.lifecycle import append_findings
    from pam.risk.rules import (DataStatus, DataEvaluation, DependencyInput, IntervalRule,
                                evaluate_interval, InfoItem)
    from tests.risk.helpers import definition, target
    captured = capture(e)
    computed = calculate(captured)
    ctx = computed.context
    rules = []
    for index, value in enumerate(values):
        metric = make_metric(ctx, None if value is None else Decimal(value), 'fraction',
            (InputDate('valuation_reference', ctx.strategy_version_ref, ctx.valuation_date),), (),
            inputs={'synthetic': index}, reason=Reason.INPUT_MISSING if value is None else None)
        dep = DependencyInput('metric', metric, DataStatus(data_status), value is not None,
            None if value is not None else 'INPUT_MISSING', (), ())
        rules.append(evaluate_interval(IntervalRule(definition('rule_' + str(index)), target(), 'metric', 'parameters'),
                     strategy_version_ref=ctx.strategy_version_ref, dependencies=(dep,)))
    risk = aggregate_risk(tuple(rules), strategy_version_ref=ctx.strategy_version_ref,
        data_evaluation=DataEvaluation(DataStatus(data_status), ()),
        info_items=(InfoItem('goal_path', 'BEHIND', (), ()),))
    computed = replace(computed, rules=tuple(rules), risk=risk)
    identity, _, compact, compact_hash, metric_rows, assessment_row, payloads = _prepare(computed, captured)
    run = ValuationRun.objects.create(id=identity, owner=e['owner'], strategy_version=e['strategy'], capture=captured,
        valuation_date=captured.valuation_date, valuation_at=captured.valuation_at, data_generation=captured.generation,
        calculator_name=ctx.calculator_name, calculator_version=ctx.calculator_version,
        context_manifest=captured.context_manifest, context_hash=captured.context_hash,
        input_manifest=captured.manifest, input_hash=captured.input_hash, compact_manifest=compact, compact_hash=compact_hash)
    for row in metric_rows:
        if row['metric_key'] not in drop_metrics:
            CalculatedMetric.objects.create(run=run, **row)
    assessment = RiskAssessment.objects.create(run=run, **assessment_row)
    append_findings(assessment, tuple(rules), payloads=payloads)
    CurrentAssessment.objects.update_or_create(owner=e['owner'], defaults={'assessment': assessment})
    return risk, assessment


@pytest.mark.parametrize('values,want,worst,status', [
    (('0.6',), 'RED', 'RED', 'FRESH'),
    (('0.6', None), 'RED', 'RED', 'MISSING'),
    (('0.45', None), 'NOT_EVALUATED', 'YELLOW', 'MISSING'),
    (('0.45',), 'YELLOW', 'YELLOW', 'FRESH'),
    (('0.3',), 'GREEN', 'GREEN', 'FRESH'),
    ((None,), 'NOT_EVALUATED', None, 'MISSING'),
    (('0.3',), 'GREEN', 'GREEN', 'STALE'),
])
def test_rc02_domain_persisted_api_exact_match(asset_env, asset_browser, monkeypatch, values, want, worst, status):
    from pam.calculation.assessment import packed
    from pam.api.metrics import public_value
    domain, stored = persist_synthetic_risk(asset_env, values, status)
    def forbidden(*args, **kwargs):
        raise AssertionError('API must never aggregate risk')
    monkeypatch.setattr('pam.risk.aggregate.aggregate_risk', forbidden)
    response = asset_browser.get('/api/v1/risk/')
    assert response.status_code == 200
    data = response.json()['data']
    assert data['investment_risk_status'] == stored.investment_risk_status == domain.investment_risk_status == want
    assert data['worst_known_risk'] == worst
    assert data['data_status'] == stored.data_status == status
    assert data['evaluation_coverage'] == public_value(stored.coverage)
    assert data['data_issues'] == public_value(packed(domain.data_evaluation.data_issues))
    assert data['info_items'][0]['reason'] == 'BEHIND'
    for key in ('unknown_rules', 'known_findings'):
        expected = public_value(getattr(stored, key))
        assert len(data[key]) == len(expected)
        for item, source in zip(data[key], expected, strict=True):
            for field in ('definition', 'current', 'target', 'reason', 'input_dates', 'provenance', 'missing_dependency_ids'):
                assert item[field] == source[field]
            assert {'level', 'module', 'current', 'target_or_threshold', 'reason', 'data_date',
                    'rule_id', 'rule_version', 'scope', 'critical'} <= item.keys()
            assert item['rule_id'] == source['definition']['rule_id']
            assert item['level'] in ('RED', 'YELLOW', 'GREEN', None)
            assert 'input_manifest' not in item


@pytest.mark.parametrize('route', ['risk', 'goals'])
@pytest.mark.parametrize('method', ['post', 'put', 'patch', 'delete', 'head', 'options'])
def test_read_only(asset_publication, asset_browser, route, method):
    token = asset_browser.cookies['csrftoken'].value
    response = getattr(asset_browser, method)('/api/v1/' + route + '/', HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 405
    assert response['Allow'] == 'GET' and response['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('route', ['risk', 'goals'])
@pytest.mark.parametrize('identity,code', [('anonymous', 'AUTH_REQUIRED'), ('other', 'OWNER_REQUIRED'), ('expired', 'SESSION_EXPIRED')])
def test_owner_session_boundary(asset_env, asset_browser, route, identity, code):
    from django.contrib.auth import get_user_model
    browser = Client()
    if identity == 'other':
        browser.force_login(get_user_model().objects.create(username='other'))
    elif identity == 'expired':
        browser = asset_browser
        session = browser.session
        session['_pam_started_at'] = session['_pam_last_seen'] = time() - 86400 * 90
        session.save()
    response = browser.get('/api/v1/' + route + '/')
    assert response.status_code == 403
    assert response.json()['code'] == code
    assert set(response.json()) == {'code', 'message', 'field_errors', 'request_id'}
    assert response['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('path', ['risk/?current_or_resolved=bad', 'risk/?current_or_resolved=current&current_or_resolved=resolved',
    'risk/?current_or_resolved=resolved&limit=0', 'risk/?current_or_resolved=resolved&limit=101',
    'risk/?current_or_resolved=resolved&offset=-1', 'risk/?current_or_resolved=resolved&limit=1&limit=2',
    'risk/?limit=1', 'goals/?strategy_version_id=bad', 'goals/?strategy_version_id=00000000-0000-0000-0000-000000000000',
    'goals/?strategy_version_id=a&strategy_version_id=b', 'goals/?owner_id=1', 'risk/?source=x'])
def test_invalid_queries_rejected_before_context(asset_env, asset_browser, path):
    response = asset_browser.get('/api/v1/' + path)
    assert response.status_code == 400
    assert response.json()['code'] == 'INVALID_REQUEST'


@pytest.mark.parametrize('route', ['risk', 'goals'])
def test_missing_current_is_503(asset_env, asset_browser, route):
    response = asset_browser.get('/api/v1/' + route + '/')
    assert response.status_code == 503
    assert response.json()['code'] == 'CURRENT_ASSESSMENT_UNAVAILABLE'


def test_resolved_history_is_owner_scoped_stable_and_separate(asset_env, asset_browser, monkeypatch):
    from pam.calculation.models import ResolvedRiskEvent, CurrentAssessment
    from pam.core.transactions import bump_generation
    domain, first = persist_synthetic_risk(asset_env, ('0.6',))
    old = first.findings.get()
    bump_generation()
    _, second = persist_synthetic_risk(asset_env, ('0.3',))
    events = [ResolvedRiskEvent.objects.create(previous_finding=old, new_assessment=second, reason=r)
              for r in ('MARKET_RECOVERED', 'ACCOUNT_UPDATED', 'STRATEGY_SUPERSEDED')]
    from django.contrib.auth import get_user_model
    foreign_owner = get_user_model().objects.create(username='foreign')
    # Real owner auth deliberately fails closed with two users. Hold authenticated
    # identity fixed only to exercise the additional query ownership boundary.
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: asset_env['owner'])
    foreign = dict(asset_env, owner=foreign_owner)
    _, other = persist_synthetic_risk(foreign, ('0.6',))
    ResolvedRiskEvent.objects.create(previous_finding=other.findings.get(), new_assessment=other, reason='ACCOUNT_UPDATED')
    # Malformed cross-owner event at either FK is never exposed.
    ResolvedRiskEvent.objects.create(previous_finding=other.findings.get(), new_assessment=second, reason='MARKET_RECOVERED')
    ResolvedRiskEvent.objects.create(previous_finding=old, new_assessment=other, reason='MARKET_RECOVERED')
    before = asset_browser.get('/api/v1/risk/').json()['data']
    assert before['investment_risk_status'] == 'GREEN'
    full = asset_browser.get('/api/v1/risk/?current_or_resolved=resolved').json()
    assert full['pagination'] == {'limit': 50, 'offset': 0, 'count': 3}
    ids = [str(e.pk) for e in sorted(events, key=lambda e: (e.created_at, e.pk))]
    assert [r['id'] for r in full['data']['resolved_findings']] == ids
    for i, identity in enumerate(ids):
        body = asset_browser.get('/api/v1/risk/?current_or_resolved=resolved&limit=1&offset=' + str(i)).json()
        item, = body['data']['resolved_findings']
        assert item['id'] == identity and item['previous_finding_id'] == str(old.pk)
        assert item['finding']['level'] == 'RED'
        assert item['resolution_reason'] in ('MARKET_RECOVERED', 'ACCOUNT_UPDATED', 'STRATEGY_SUPERSEDED')
        assert item['new_run_id'] == str(second.run_id) and item['new_assessment_id'] == str(second.pk)
        assert item['resolved_at'] == item['created_at']
    assert asset_browser.get('/api/v1/risk/').json()['data'] == before
    CurrentAssessment.objects.filter(owner=asset_env['owner']).delete()
    assert asset_browser.get('/api/v1/risk/?current_or_resolved=resolved').status_code == 200


@pytest.fixture
def goal_env(publication_env, settings, monkeypatch):
    import socket
    settings.ALLOWED_HOSTS = ['testserver', 'localhost']
    e = publication_env
    e['owner'].username = 'owner'
    e['owner'].save(update_fields=['username'])
    def forbidden(*args, **kwargs):
        raise AssertionError('No network in goal read tests')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    return e


@pytest.fixture
def goal_browser(goal_env):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(goal_env['owner'])
    session = browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    browser.get('/auth/csrf/')
    return browser


COMPLETE_GOAL = dict(enabled=True, target_assets='2000', monthly_living_expense='100',
    planning_return='0', annual_contribution='100', target_date='2027-10-12',
    target_age=None, age_reference_age=None, age_reference_date=None)


@pytest.mark.parametrize('changes,status,reason', [
    ({}, 'BEHIND', None),
    ({'enabled': False}, 'NOT_EVALUATED', 'GOAL_DISABLED'),
    ({'target_assets': None}, 'NOT_EVALUATED', 'TARGET_MISSING'),
    ({'planning_return': None}, 'NOT_EVALUATED', 'RETURN_MISSING'),
    ({'target_date': '2026-10-12', 'planning_return': None, 'annual_contribution': None}, 'BEHIND', None),
    ({'target_date': '2026-10-12', 'target_assets': '1000'}, 'ON_TRACK', None),
    ({'target_date': '2026-10-12', 'target_assets': '999'}, 'AHEAD', None),
    ({'target_age': 40, 'age_reference_age': 30, 'age_reference_date': '2026-10-12'}, 'NOT_EVALUATED', 'TIME_CONFLICT'),
])
def test_goal_domain_matches_persisted_metrics_and_path(goal_env, goal_browser, changes, status, reason):
    from dataclasses import fields
    from pam.api.metrics import metric_dto, public_value
    from pam.calculation.goals import GoalDefinition, assess_goal
    from pam.calculation.allocation import AllocationResult
    from pam.calculation.models import ValuationRun
    goal = COMPLETE_GOAL | changes
    goal_env['strategy'] = new_strategy(goal_env, **goal)
    captured, computed, result = calculate_publish(goal_env)
    metrics = dict(computed.metrics)
    values = {f.name: metrics['allocation.' + f.name] for f in fields(AllocationResult)
              if 'allocation.' + f.name in metrics}
    allocation = AllocationResult(**values, top_level_weights=(), equity_bucket_weights=(),
        coverage_complete=True, unavailable_revisions=(), intended_attributions=())
    typed = dict(goal, currency='CNY')
    for name in ('target_assets', 'monthly_living_expense', 'planning_return', 'annual_contribution'):
        typed[name] = None if typed[name] is None else Decimal(typed[name])
    for name in ('target_date', 'age_reference_date'):
        typed[name] = None if typed[name] is None else date.fromisoformat(typed[name])
    domain = assess_goal(computed.context, allocation, GoalDefinition(computed.context.strategy_version_ref, **typed))
    response = goal_browser.get('/api/v1/goals/')
    assert response.status_code == 200
    body = response.json()
    data = body['data']
    assert body['run_id'] == str(result.run_id)
    assert data['path_status'] == domain.path_status == status
    assert data['not_evaluated_reason'] == domain.not_evaluated_reason == reason
    assert data['planning_basis'] == 'YEAR_END_CONTINUOUS_PLANNING_APPROXIMATION'
    assert data['assumptions'] == public_value(dict(goal, currency='CNY'))
    run = ValuationRun.objects.get(pk=result.run_id)
    for key in ('current_assets', 'target_assets', 'completion', 'emergency_coverage_months', 'remaining_years', 'projected_assets'):
        stored = run.metrics.filter(metric_key='goal.' + key).values().get()
        assert data[key] == metric_dto(stored)
        assert data[key]['value'] == public_value(getattr(domain, key).value)
    assert len(data['path_points']) == len(domain.path_points)
    for item, point in zip(data['path_points'], domain.path_points, strict=True):
        assert item['years'] == public_value(point.years)
        assert item['assets']['value'] == public_value(point.assets.value)
        assert item['assets']['input_dates'] and item['assets']['provenance']
    assert data['path_status'] in ('BEHIND', 'AHEAD', 'ON_TRACK', 'NOT_EVALUATED')


def test_default_goal_ignores_new_current_strategy_and_historical_is_immutable(goal_env, goal_browser):
    from pam.calculation.models import ValuationRun
    old = new_strategy(goal_env, **COMPLETE_GOAL)
    goal_env['strategy'] = old
    _, _, first = calculate_publish(goal_env)
    before = goal_browser.get('/api/v1/goals/').json()
    new = new_strategy(goal_env, **(COMPLETE_GOAL | {'target_assets': '9000'}))
    current = goal_browser.get('/api/v1/goals/').json()
    assert current['strategy_version_id'] == str(old.pk) and current['run_id'] == str(first.run_id)
    assert current['data'] == before['data']
    assert current['run_id'] == goal_browser.get('/api/v1/overview/').json()['run_id']
    goal_env['strategy'] = new
    _, _, second = calculate_publish(goal_env, valuation_at=capture_time(1))
    historical = goal_browser.get('/api/v1/goals/?strategy_version_id=' + str(old.pk)).json()
    assert historical['strategy_version_id'] == str(old.pk) and historical['run_id'] == str(first.run_id)
    assert historical['data'] == before['data']
    assert historical['data']['strategy_hash'] == old.content_hash
    assert goal_browser.get('/api/v1/goals/').json()['run_id'] == str(second.run_id)
    assert ValuationRun.objects.count() == 2


def capture_time(days):
    from tests.collector.test_retention_foundation import NOW
    return NOW + timedelta(days=days)


def test_historical_selects_latest_exact_strategy_published_run(goal_env, goal_browser):
    from pam.core.transactions import bump_generation
    old = new_strategy(goal_env, **COMPLETE_GOAL)
    goal_env['strategy'] = old
    calculate_publish(goal_env)
    bump_generation()
    _, _, latest = calculate_publish(goal_env, valuation_at=capture_time(1), valuation_date=capture_time(1).date())
    goal_env['strategy'] = new_strategy(goal_env, **(COMPLETE_GOAL | {'target_assets': '9000'}))
    calculate_publish(goal_env, valuation_at=capture_time(2), valuation_date=capture_time(2).date())
    body = goal_browser.get('/api/v1/goals/?strategy_version_id=' + str(old.pk)).json()
    assert body['run_id'] == str(latest.run_id)
    assert body['valuation_date'] == '2026-10-13'
    assert body['data']['assumptions']['target_assets'] == '2000'


def test_explicit_strategy_no_run_200_definition_without_current_backfill(goal_env, goal_browser):
    version = new_strategy(goal_env, **COMPLETE_GOAL)
    response = goal_browser.get('/api/v1/goals/?strategy_version_id=' + str(version.pk))
    assert response.status_code == 200
    body = response.json()
    assert body['run_id'] is None and body['valuation_date'] is None and body['calculated_at'] is None
    data = body['data']
    assert data['strategy_hash'] == version.content_hash
    assert data['assumptions']['target_assets'] == '2000'
    for key in ('current_assets', 'completion', 'emergency_coverage_months', 'projected_assets'):
        assert data[key]['value'] is None and data[key]['state'] == 'NOT_EVALUATED'
        assert data[key]['not_evaluated_reason'] == 'VALUATION_CONTEXT_UNAVAILABLE'
    assert data['path_status'] == 'NOT_EVALUATED' and data['path_points'] == []
    assert data['not_evaluated_reason'] == 'VALUATION_CONTEXT_UNAVAILABLE'


@pytest.mark.parametrize('missing', [True, False])
def test_unknown_or_foreign_strategy_is_404(goal_env, goal_browser, monkeypatch, missing):
    from django.contrib.auth import get_user_model
    if missing:
        identity = uuid4()
    else:
        other = get_user_model().objects.create(username='other')
        # The owner scope is deliberately fixed while constructing a foreign
        # immutable strategy, exercising the query boundary independently.
        # Build a genuinely foreign version through its normal service actor.
        monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: other)
        e = dict(goal_env, owner=other)
        version = new_strategy(e, **(COMPLETE_GOAL | {'target_assets': '3000'}))
        monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: goal_env['owner'])
        identity = version.pk
    response = goal_browser.get('/api/v1/goals/?strategy_version_id=' + str(identity))
    assert response.status_code == 404 and response.json()['code'] == 'NOT_FOUND'


def test_goal_behind_never_changes_green_risk_and_gets_never_write(goal_env, goal_browser):
    goal_env['strategy'] = new_strategy(goal_env, **COMPLETE_GOAL)
    persist_synthetic_risk(goal_env, ('0.3',))
    with CaptureQueriesContext(connection) as queries:
        risk = goal_browser.get('/api/v1/risk/').json()['data']
        goal = goal_browser.get('/api/v1/goals/').json()['data']
        assert goal_browser.get('/api/v1/risk/?current_or_resolved=resolved').status_code == 200
        assert goal_browser.get('/api/v1/goals/?strategy_version_id=' + str(goal_env['strategy'].pk)).status_code == 200
    assert risk['investment_risk_status'] == 'GREEN' and goal['path_status'] == 'BEHIND'
    writes = [q['sql'] for q in queries if q['sql'].lstrip().upper().startswith(('INSERT ', 'UPDATE ', 'DELETE ', 'REPLACE '))]
    assert all('django_session' in sql for sql in writes)
    assert goal_browser.get('/api/v1/risk/').json()['data'] == risk
    for forbidden in ('increase_risk', 'buy_more_equity', 'sell_bonds', 'trade_recommendation'):
        assert forbidden not in goal


@pytest.mark.parametrize('expense,reason', [(None, 'EXPENSE_MISSING'), ('0', 'EXPENSE_NONPOSITIVE')])
def test_emergency_expense_unavailable_exact_reason(goal_env, goal_browser, expense, reason):
    goal_env['strategy'] = new_strategy(goal_env, **(COMPLETE_GOAL | {'monthly_living_expense': expense}))
    calculate_publish(goal_env)
    metric = goal_browser.get('/api/v1/goals/').json()['data']['emergency_coverage_months']
    assert metric['value'] is None and metric['state'] == 'NOT_EVALUATED'
    assert metric['not_evaluated_reason'] == reason


def test_goal_missing_persisted_completion_stays_null(goal_env, goal_browser):
    goal_env['strategy'] = new_strategy(goal_env, **COMPLETE_GOAL)
    persist_synthetic_risk(goal_env, ('0.3',), drop_metrics=('goal.completion',))
    data = goal_browser.get('/api/v1/goals/').json()['data']
    assert data['completion']['value'] is None
    assert data['completion']['not_evaluated_reason'] == 'METRIC_NOT_PERSISTED_IN_RUN'
    assert data['current_assets']['value'] == '1000'


def test_goal_historical_never_reads_current_accounts_or_market(goal_env, goal_browser):
    from pam.accounts.models import AccountConfirmation, CashPositionRevision
    from pam.core.transactions import bump_generation
    goal_env['strategy'] = new_strategy(goal_env, **COMPLETE_GOAL)
    _, _, old = calculate_publish(goal_env)
    path = '/api/v1/goals/?strategy_version_id=' + str(goal_env['strategy'].pk)
    before = goal_browser.get(path).json()
    latest_strategy = new_strategy(goal_env, **(COMPLETE_GOAL | {'target_assets': '9000'}))
    original = CashPositionRevision.objects.first()
    confirmation = AccountConfirmation.objects.create(owner=goal_env['owner'], module='cash', period='2026-10',
        as_of_date=capture_time(1).date(), confirmed_at=capture_time(1), source_kind='USER_MANUAL',
        content_hash='3' * 64, preview_id=uuid4(), idempotency_key='wu025-cash-revision', request_hash='4' * 64,
        published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')
    CashPositionRevision.objects.create(position=original.position, confirmation=confirmation,
        logical_entity_type='cash_position', logical_entity_id=original.logical_entity_id,
        as_of_date=capture_time(1).date(), created_at=capture_time(1), source_timezone='Asia/Shanghai',
        amount_minor=900000, currency='CNY', cash_kind='PENDING_ALLOCATION', intended_asset_class='bond', operation='REVISE',
        previous_revision=original)
    bump_generation()
    goal_env['strategy'] = latest_strategy
    calculate_publish(goal_env, valuation_at=capture_time(2), valuation_date=capture_time(2).date())
    after = goal_browser.get(path).json()
    assert after['run_id'] == before['run_id'] == str(old.run_id)
    assert after['data'] == before['data']


@pytest.mark.parametrize('route', ['risk', 'goals'])
def test_snapshot_transaction_and_private_fields(goal_env, goal_browser, monkeypatch, route):
    goal_env['strategy'] = new_strategy(goal_env, **COMPLETE_GOAL)
    persist_synthetic_risk(goal_env, ('0.6', None))
    from pam.calculation.models import RiskAssessment
    original = RiskAssessment.clean
    def checked(self):
        assert connection.in_atomic_block
        return original(self)
    monkeypatch.setattr(RiskAssessment, 'clean', checked)
    response = goal_browser.get('/api/v1/' + route + '/')
    assert response.status_code == 200
    def inspect(value):
        assert not isinstance(value, float)
        if isinstance(value, dict):
            assert not {'input_manifest', 'canonical_manifest', 'aggregate_manifest', 'context_manifest',
                'session_key', 'csrf_secret', 'password', 'raw_body', 'disk_path'} & value.keys()
            for child in value.values():
                inspect(child)
        elif isinstance(value, list):
            for child in value:
                inspect(child)
    inspect(response.json())
    assert 'private-bodies' not in response.content.decode()


@pytest.mark.parametrize('route', ['risk', 'goals'])
def test_integrity_failure_is_sanitized_503(goal_env, goal_browser, monkeypatch, route):
    calculate_publish(goal_env)
    def failed(*args):
        raise ValueError('password secret SELECT D:/private/raw-body')
    monkeypatch.setattr('pam.calculation.models.RiskAssessment.clean', failed)
    response = goal_browser.get('/api/v1/' + route + '/')
    assert response.status_code == 503
    body = response.json()
    assert body['code'] == 'CURRENT_ASSESSMENT_UNAVAILABLE'
    assert set(body) == {'code', 'message', 'field_errors', 'request_id'}
    assert all(s not in response.content.decode() for s in ('password', 'SELECT', 'D:/', 'raw-body'))


def test_historical_initial_version_is_allowed_without_current(goal_env, goal_browser):
    identity = str(goal_env['strategy'].pk)
    response = goal_browser.get('/api/v1/goals/?strategy_version_id=' + identity)
    assert response.status_code == 200 and response.json()['strategy_version_id'] == identity
    assert response.json()['data']['source'] == 'INITIAL'


def test_historical_other_owner_run_is_never_selected(goal_env, goal_browser, monkeypatch):
    from django.contrib.auth import get_user_model
    from pam.calculation.models import CurrentAssessment
    calculate_publish(goal_env)
    initial = goal_env['strategy']
    other = get_user_model().objects.create(username='foreign')
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: goal_env['owner'])
    foreign = dict(goal_env, owner=other)
    _, _, foreign_result = calculate_publish(foreign, valuation_at=capture_time(10))
    CurrentAssessment.objects.filter(owner=goal_env['owner']).delete()
    body = goal_browser.get('/api/v1/goals/?strategy_version_id=' + str(initial.pk)).json()
    assert body['run_id'] != str(foreign_result.run_id)
    assert body['valuation_date'] == '2026-10-12'


def test_resolved_empty_is_200_without_current(goal_env, goal_browser):
    response = goal_browser.get('/api/v1/risk/?current_or_resolved=resolved')
    assert response.status_code == 200
    assert response.json()['data']['resolved_findings'] == []
    assert response.json()['pagination']['count'] == 0


@pytest.mark.parametrize('route', ['risk', 'goals'])
def test_read_resource_exists_with_shared_envelope(asset_publication, goal_browser, route):
    response = goal_browser.get('/api/v1/' + route + '/')
    assert response.status_code == 200
    body = response.json()
    assert body['schema_version'] == 'risk-goal-read-v1'
    assert body['run_id'] == str(asset_publication['result'].run_id)
    assert body['strategy_version_id'] == str(asset_publication['strategy'].pk)
    assert body['request_id'] and response['Cache-Control'] == 'no-store'
