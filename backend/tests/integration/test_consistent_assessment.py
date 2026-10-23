"""Cross-contract WU021 tests, synthetic persisted facts and isolated SQLite only."""
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from uuid import uuid4

import pytest
from django.db import connection

from tests.collector.test_retention_foundation import env, market_template, add, NOW
from tests.calculation.test_publication import publication_env, capture, calculate_publish
from tests.assessment_fixtures import controlled_strategy, fund


@pytest.fixture(autouse=True)
def no_source_requests(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError('Real source IO forbidden')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


@pytest.mark.parametrize('kind', ['account', 'strategy', 'valuation'])
def test_context_rebinding_is_rejected(publication_env, kind):
    from pam.calculation.publication import calculate, publish
    from pam.core.references import EntityRef
    e = publication_env
    result = calculate(capture(e))
    changed = {'account': dict(account_revision_refs=()),
        'strategy': dict(strategy_version_ref=EntityRef('strategy_version', uuid4(), 1)),
        'valuation': dict(valuation_date=date(2026, 10, 11))}[kind]
    with pytest.raises(ValueError, match='CAPTURE_CONTEXT_MISMATCH'):
        publish(replace(result, context=replace(result.context, **changed)), owners=e['owners'])


def test_capture_registers_protection_in_same_transaction_and_rolls_back_failure(publication_env, monkeypatch):
    import pam.calculation.inputs as inputs
    from pam.calculation.models import InputCapture
    from pam.market.models import RetentionPin
    e = publication_env
    row = add(e)
    original = inputs.pin_inputs
    observed = []
    def checked(*args, **kwargs):
        assert connection.in_atomic_block
        observed.append(True)
        return original(*args, **kwargs)
    monkeypatch.setattr(inputs, 'pin_inputs', checked)
    def fail(*a, **k):
        raise RuntimeError('CAPTURE_PERSISTENCE_FAILURE')
    monkeypatch.setattr(InputCapture.objects, 'create', fail)
    with pytest.raises(RuntimeError, match='CAPTURE_PERSISTENCE'):
        capture(e, observation_ids=(row.pk,))
    assert observed and not InputCapture.objects.exists() and not RetentionPin.objects.filter(owner_id=inputs.OWNER).exists()


def test_release_follows_committed_publication_and_failure_overretains(publication_env, monkeypatch):
    import pam.calculation.publication as publication
    from pam.calculation.models import ValuationRun, CurrentAssessment
    from pam.market.models import PinRelease
    from pam.core.transactions import bump_generation
    e = publication_env
    row = add(e)
    old, _, first = calculate_publish(e, observation_ids=(row.pk,))
    bump_generation()
    checked = []
    def fail_release(identity, owners):
        assert not connection.in_atomic_block
        assert ValuationRun.objects.count() == 2
        assert CurrentAssessment.objects.get().assessment.run_id != first.run_id
        checked.append(identity)
        raise RuntimeError('RELEASE_FAILED_RETAIN_PINS')
    monkeypatch.setattr(publication, 'release_superseded', fail_release)
    _, _, result = calculate_publish(e)
    assert checked == [old.pk] and result.protection_release_pending
    assert not PinRelease.objects.filter(group__in=old.pin_groups).exists()
    assert not e['service'].candidate(row.pk, NOW).eligible


def test_other_owner_still_protects_after_wu021_release(publication_env):
    from pam.market.retention import pin_inputs, release_pin_group
    from pam.core.transactions import bump_generation
    e = publication_env
    row = add(e)
    calculate_publish(e, observation_ids=(row.pk,))
    e['owners'].register('another-consumer', lambda reference: False)
    group = pin_inputs('another-consumer', 'retained-input', (row.pk,), pin_class='CURRENT_CALCULATION',
        reason='independent consumer', durable=False)
    bump_generation()
    calculate_publish(e)
    assert not e['service'].candidate(row.pk, NOW).eligible
    release_pin_group(group, 'another-consumer', 'explicit other consumer release', e['owners'])
    assert e['service'].candidate(row.pk, NOW).eligible


@pytest.mark.parametrize('calendar_known', [True, False])
def test_history_calculation_requires_actual_calendar_completeness(publication_env, calendar_known):
    from pam.calculation.inputs import HistoryWindow
    from pam.calculation.publication import calculate
    e = publication_env
    fund(e)
    first = add(e, date(2020, 1, 1), '100')
    last = add(e, date(2020, 1, 2), '90')
    window = HistoryWindow(first.source_id, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (first.pk, last.pk), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL',
        calendar_version='synthetic-calendar-v1' if calendar_known else None,
        calendar_dates=(first.as_of_date, last.as_of_date) if calendar_known else ())
    captured = capture(e, observation_ids=(last.pk,), windows=(window,))
    result = calculate(captured)
    metrics = dict(result.metrics)
    assert metrics['allocation.personal_total'].value == Decimal('10000')
    drawdown = next(m for name, m in result.metrics if name.startswith('drawdown.'))
    if calendar_known:
        assert drawdown.value == Decimal('0.1')
    else:
        assert drawdown.value is None and drawdown.not_evaluated_reason == 'HISTORY_INCOMPLETE'


def test_freshness_and_policy_configuration_are_context_bound(publication_env):
    e = publication_env
    fresh = capture(e)
    stale = capture(e, data_status='STALE')
    policy = capture(e, execution_policy=(('NORMAL', 'GREEN'), ('CONSTRAINED', 'YELLOW')))
    assert len({fresh.context_hash, stale.context_hash, policy.context_hash}) == 3


def test_market_generation_is_bound_to_context_and_publication_identity(publication_env):
    from pam.calculation.models import ValuationRun
    from pam.calculation.publication import calculate, publish
    e = publication_env
    first = capture(e)
    initial = publish(calculate(first), owners=e['owners'])
    add(e)
    second = capture(e)
    assert first.generation == second.generation
    assert first.context_hash != second.context_hash
    final = publish(calculate(second), owners=e['owners'])
    assert initial.run_id != final.run_id and ValuationRun.objects.count() == 2
    assert json.loads(ValuationRun.objects.get(pk=final.run_id).compact_manifest)['market_generation'] == \
        json.loads(second.manifest)['market_generation']


def test_fact_generation_changes_inside_calculation_discards_publication(publication_env, monkeypatch):
    import pam.calculation.assessment as assessment
    from pam.calculation.publication import publish, StaleGenerationRetryable
    from pam.calculation.models import ValuationRun
    from pam.core.transactions import bump_generation
    e = publication_env
    fund(e)
    nav = add(e, date(2020, 1, 1), '10')
    captured = capture(e, observation_ids=(nav.pk,))
    original = assessment.value_fund
    called = []
    def racing_calculation(*args, **kwargs):
        assert not connection.in_atomic_block
        result = original(*args, **kwargs)
        bump_generation()
        called.append(True)
        return result
    monkeypatch.setattr(assessment, 'value_fund', racing_calculation)
    result = assessment.calculate(captured)
    with pytest.raises(StaleGenerationRetryable):
        publish(result, owners=e['owners'])
    assert called and not ValuationRun.objects.exists()


def test_capture_invalidates_previously_eligible_gc_decision(publication_env):
    from pam.market.models import Observation
    e = publication_env
    row = add(e)
    decision = e['service'].candidate(row.pk, NOW)
    assert decision.eligible
    capture(e, observation_ids=(row.pk,))
    assert not e['service'].delete_observation(decision)
    assert Observation.objects.filter(pk=row.pk).exists()


def test_conflicting_observation_cannot_be_promoted_by_explicit_fresh_status(publication_env):
    from pam.calculation.publication import calculate
    e = publication_env
    e['strategy'] = controlled_strategy(e)
    fund(e)
    first = add(e, date(2020, 1, 1), '10')
    add(e, date(2020, 1, 1), '100')
    result = calculate(capture(e, observation_ids=(first.pk,), data_status='FRESH'))
    assert result.risk.data_evaluation.data_status == 'CONFLICT'
    assert dict(result.metrics)['allocation.personal_total'].value is None
    assert result.risk.investment_risk_status == 'NOT_EVALUATED'


@pytest.mark.parametrize('forgery', ['dependency_value', 'rule_target', 'published_metric'])
def test_same_context_forged_result_cannot_override_captured_inputs(publication_env, forgery):
    from pam.calculation.publication import calculate, publish
    from pam.calculation.models import ValuationRun
    from pam.risk.rules import evaluate_interval, IntervalTarget
    from pam.risk.aggregate import aggregate_risk
    e = publication_env
    e['strategy'] = controlled_strategy(e)
    fund(e)
    nav = add(e, date(2020, 1, 1), '100')
    result = calculate(capture(e, observation_ids=(nav.pk,)))
    original = next(r for r in result.rules if r.rule_id == 'allocation_equity')
    assert original.status == 'RED'
    source, dependencies = original.source_rule, original.dependencies
    metric = replace(dependencies[0].metric, value=Decimal('0.5'))
    changed_metrics = result.metrics
    if forgery == 'rule_target':
        source = replace(source, target=IntervalTarget(Decimal('0'), Decimal('1'), Decimal('0'), Decimal('0'), 'fraction'))
    else:
        dependencies = (replace(dependencies[0], metric=metric),)
        if forgery == 'published_metric':
            changed_metrics = tuple((k, metric if k == 'weight.equity' else m) for k, m in result.metrics)
    changed_rule = evaluate_interval(source, strategy_version_ref=result.context.strategy_version_ref, dependencies=dependencies)
    assert changed_rule.status == 'GREEN'
    rules = tuple(changed_rule if r == original else r for r in result.rules)
    risk = aggregate_risk(rules, strategy_version_ref=result.context.strategy_version_ref,
        data_evaluation=result.risk.data_evaluation)
    forged = replace(result, metrics=changed_metrics, rules=rules, risk=risk)
    with pytest.raises(ValueError, match='INTEGRITY|CONTEXT'):
        publish(forged, owners=e['owners'])
    assert not ValuationRun.objects.exists()


def test_market_fact_generation_change_discards_captured_calculation(publication_env):
    from pam.calculation.publication import calculate, publish, StaleGenerationRetryable
    from pam.calculation.models import ValuationRun
    from pam.core.transactions import read_generation
    e = publication_env
    row = add(e, date(2020, 1, 1), '10')
    result = calculate(capture(e, observation_ids=(row.pk,)))
    core = read_generation()
    add(e, date(2020, 1, 2), '11')
    assert read_generation() == core  # Market facts have an independent counter.
    with pytest.raises(StaleGenerationRetryable):
        publish(result, owners=e['owners'])
    assert not ValuationRun.objects.exists()


def test_exact_replay_cannot_be_created_after_gc(publication_env):
    from pam.core.transactions import bump_generation
    from pam.calculation.inputs import pin_exact_replay, exact_replay_available
    from pam.calculation.models import ExactReplayEvidence
    from pam.market.models import Observation
    e = publication_env
    row = add(e)
    _, _, first = calculate_publish(e, observation_ids=(row.pk,))
    bump_generation()
    calculate_publish(e)
    assert e['service'].delete_observation(e['service'].candidate(row.pk, NOW))
    assert not exact_replay_available(first.run_id)
    with pytest.raises(Observation.DoesNotExist):
        pin_exact_replay(first.run_id, e['owners'], authorization_reference='fixture late replay request')
    assert not ExactReplayEvidence.objects.exists()


def test_bond_price_valuation_survive_missing_conventions_without_quantlib(publication_env, monkeypatch):
    from tests.integration.test_wu017_bond_quotes import publish as publish_quotes
    from pam.accounts.models import BondInstrument, BondHolding, BondHoldingRevision, AccountConfirmation
    from pam.core.transactions import run_short_write, bump_generation
    import pam.calculation.bonds.quantlib_adapter as quantlib
    e = publication_env
    quote = publish_quotes(e).snapshot.sides.get(side='CLIENT_SELL')
    def seed():
        instrument = BondInstrument.objects.create(bond_code=quote.instrument_code)
        holding = BondHolding.objects.create(owner=e['owner'], instrument=instrument)
        accepted = AccountConfirmation.objects.filter(owner=e['owner'], module='bond').first()
        revision = BondHoldingRevision.objects.create(holding=holding, confirmation=accepted,
            logical_entity_type='bond_holding', logical_entity_id=holding.pk, created_at=NOW,
            as_of_date=NOW.date(), source_timezone='Asia/Shanghai', face_amount_minor=100000,
            quantity_basis='DIRECT_FACE_AMOUNT', total_cost_minor=100000, operation='CREATE')
        bump_generation()
        return revision
    revision = run_short_write(seed)
    def forbidden(*a, **k):
        raise AssertionError('Missing conventions must not invoke QuantLib')
    monkeypatch.setattr(quantlib, '_settings_scope', forbidden)
    _, result, published = calculate_publish(e, bond_quote_ids=(quote.pk,))
    metrics = dict(result.metrics)
    prefix = 'bond.' + str(revision.pk)
    assert metrics[prefix + '.price'].value == Decimal('99.125')
    assert metrics[prefix + '.market_value'].value == Decimal('991.25')
    assert metrics['allocation.bond'].value == Decimal('991.25')
    for name in ('ytm', 'duration', 'dv01'):
        assert metrics[prefix + '.' + name].value is None
        assert metrics[prefix + '.' + name].not_evaluated_reason is not None


@pytest.mark.parametrize('face,price', [('200', '100'), ('1250', '99.125'), ('0.01', '101.25')])
def test_quote_only_shared_primitive_matches_existing_single_bond(face, price):
    from pam.calculation.bonds.price import dirty_market_value
    from pam.calculation.bonds.single import calculate_single_bond
    from tests.calculation.test_bond_portfolio import position
    calculation = position(1).calculation
    calculation = replace(calculation, face_amount=Decimal(face), quote=replace(calculation.quote, price_per_100=Decimal(price)))
    assert dirty_market_value(Decimal(face), Decimal(price)) == calculate_single_bond(calculation).market_value.value


def test_execution_constraint_is_separate_and_does_not_waive_deviation(publication_env):
    from tests.collector.test_purchase_constraints import publish as publish_constraints
    from pam.calculation.publication import calculate, publish
    e = publication_env
    _, _, _, rows = publish_constraints(e)
    constraint = next(r for r in rows if r.status == 'LIMITED')
    e['strategy'] = controlled_strategy(e)
    fund(e, code=constraint.share_code)
    when = date(2026, 10, 20)
    evidence = e['e'].archive(e['source'], e['store'], b'wu021 official synthetic NAV', fetched_at=NOW,
        mime_type='text/xml', request_path='/fixture', parser_version='fixture-v1', as_of_date=when)
    nav = e['o'].accept(e['source'], evidence, e['c'].NAV(constraint.share_code, 'A', 'CNY', when, Decimal('100')),
        observed_on=date(2026, 10, 23))
    captured = capture(e, observation_ids=(nav.pk,), constraint_ids=(constraint.pk,),
        valuation_date=date(2026, 10, 23), valuation_at=datetime(2026, 10, 23, tzinfo=timezone.utc),
        execution_policy=(('NORMAL', 'GREEN'), ('CONSTRAINED', 'YELLOW'), ('SUSPENDED', 'RED')))
    result = calculate(captured)
    publish(result, owners=e['owners'])
    execution = [r for r in result.rules if r.module == 'EXECUTION']
    assert len(execution) == 1 and execution[0].status == 'YELLOW'
    assert any(r.status == 'RED' for r in result.rules if r.module == 'ALLOCATION')
    assert dict(result.metrics)['allocation.pending_cash'].value == Decimal('1000')
    rebalance = json.loads(result.rebalance_manifest)
    assert rebalance['assessment_only'] is True and rebalance['funding_order'] == [
        'NEW_CASH', 'COUPON_OR_MATURITY', 'EXISTING_ASSETS']


def test_existing_database_upgrade_fresh_apply_and_irreversible_rollback(tmp_path):
    from django.conf import settings
    backend = Path(__file__).resolve().parents[2]
    database = tmp_path / 'wu021-upgrade.scratch.sqlite3'
    process_env = dict(os.environ, PAM_DB_PATH=str(database), DJANGO_SETTINGS_MODULE='pam.config.settings')
    process_env.pop('PAM_AUTH_DB_PATH', None)
    code = '''
import django
django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.exceptions import IrreversibleError
from django.contrib.auth import get_user_model
executor=MigrationExecutor(connection)
targets=[t for t in executor.loader.graph.leaf_nodes() if t[0]!='calculation']
executor.migrate(targets)
user=get_user_model().objects.create(username='existing-wu020-owner')
executor=MigrationExecutor(connection)
executor.migrate(executor.loader.graph.leaf_nodes())
assert get_user_model().objects.get(pk=user.pk).username=='existing-wu020-owner'
try:
    MigrationExecutor(connection).migrate([('calculation',None)])
except IrreversibleError:
    pass
else:
    raise AssertionError('Rollback must fail closed')
with connection.cursor() as cursor:
    cursor.execute('PRAGMA foreign_key_check')
    assert not cursor.fetchall()
print('FRESH_UPGRADE_ROLLBACK_GUARDS_PASS')
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=backend, env=process_env,
        text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'FRESH_UPGRADE_ROLLBACK_GUARDS_PASS' in result.stdout
