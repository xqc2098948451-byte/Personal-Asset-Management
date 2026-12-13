"""WU021 publication boundary checks, isolated persisted facts only."""
from dataclasses import replace
from datetime import date, timedelta
from uuid import uuid4
import json

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, IntegrityError

from tests.collector.test_retention_foundation import env, market_template, add, NOW


@pytest.fixture
def publication_env(env):
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.core.transactions import bump_generation, run_short_write
    from pam.strategy.models import StrategyVersion
    from pam.calculation.inputs import register_owners
    owner = get_user_model().objects.create(username='wu021-synthetic-owner')
    def seed():
        confirmations = []
        for module in ('equity', 'bond', 'gold', 'cash'):
            confirmations.append(AccountConfirmation.objects.create(owner=owner, module=module, period='2026-10',
                as_of_date=NOW.date(), confirmed_at=NOW, source_kind='USER_MANUAL', content_hash='1'*64,
                preview_id=uuid4(), idempotency_key='synthetic-' + module, request_hash='2'*64,
                published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1'))
        position = CashPosition.objects.create(owner=owner, cash_kind='PENDING_ALLOCATION')
        CashPositionRevision.objects.create(position=position, confirmation=confirmations[-1],
            logical_entity_type='cash_position', logical_entity_id=position.pk, created_at=NOW,
            as_of_date=NOW.date(), source_timezone='Asia/Shanghai', amount_minor=100000,
            currency='CNY', cash_kind='PENDING_ALLOCATION', intended_asset_class='bond', operation='CREATE')
        register_owners(env['owners'])
    run_short_write(seed)
    return dict(env, owner=owner, strategy=StrategyVersion.objects.get(source='INITIAL'))


def capture(e, **overrides):
    from pam.calculation.publication import capture_inputs
    overrides.setdefault('data_status', 'FRESH')
    values = dict(owner_id=e['owner'].pk, strategy_version_id=e['strategy'].pk,
        valuation_date=NOW.date(), valuation_at=NOW, owners=e['owners'])
    return capture_inputs(**(values | overrides))


def calculate_publish(e, **overrides):
    from pam.calculation.publication import calculate, publish
    captured = capture(e, **overrides)
    result = calculate(captured)
    return captured, result, publish(result, owners=e['owners'])

def test_publication_contract_is_available():
    from pam.calculation.publication import capture_inputs, calculate, publish, CurrentAssessmentView
    assert all(callable(x) for x in (capture_inputs, calculate, publish, CurrentAssessmentView))


def test_same_inputs_context_hash_and_atomic_idempotent_publication(publication_env):
    from pam.calculation.publication import calculate, publish, CurrentAssessmentView
    from pam.calculation.models import ValuationRun, RiskAssessment, CurrentAssessment, CalculatedMetric
    e = publication_env
    first, second = capture(e), capture(e)
    assert first.context_hash == second.context_hash and first.input_hash == second.input_hash
    computed = calculate(first)
    assert not connection.in_atomic_block
    result = publish(computed, owners=e['owners'])
    again = publish(calculate(second), owners=e['owners'])
    assert again.replayed and result.run_id == again.run_id
    assert ValuationRun.objects.count() == RiskAssessment.objects.count() == CurrentAssessment.objects.count() == 1
    assert CalculatedMetric.objects.count() == len(computed.metrics)
    view = CurrentAssessmentView(e['owner'].pk).get()
    assert view['run_id'] == str(result.run_id)
    assert view['risk_evaluation']['input_hash'] == computed.risk.input_hash
    assert view['risk_evaluation']['reason'] == computed.risk.reason
    assert view['rebalance_assessment']['funding_order'] == ['NEW_CASH', 'COUPON_OR_MATURITY', 'EXISTING_ASSETS']
    metrics = {m['metric_key']: m for m in view['metrics']}
    from django.core.exceptions import ValidationError
    from pam.calculation.models import digest, json_text
    originals = dict(computed.metrics)
    for row in CalculatedMetric.objects.select_related('run'):
        original = originals[row.metric_key]
        assert 'context' not in json.loads(row.input_manifest)
        assert row.resolved_input_manifest() == original.input_manifest
        assert metrics[row.metric_key]['input_hash'] == original.input_hash
        modified = json.loads(row.input_manifest)
        modified['original_hash'] = '0' * 64
        row.input_manifest = json_text(modified)
        row.input_hash = digest(row.input_manifest)
        with pytest.raises(ValidationError, match='Reconstructed'):
            row.resolved_input_manifest()
        row.input_manifest, row.input_hash = original.input_manifest, original.input_hash
        assert row.resolved_input_manifest() == original.input_manifest
    assert metrics['allocation.pending_cash']['value'] == '1000'
    assert metrics['allocation.bond']['value'] == '0'
    assert metrics['weight.cash']['value'] == '1'


def test_cash_and_rebalance_switches_preserve_denominator_but_pause_checks(publication_env, monkeypatch):
    from copy import deepcopy
    from django.conf import settings
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.core.transactions import read_generation
    from pam.strategy.schema import GROUP_SWITCHES
    from pam.strategy.service import configuration, create_version, preview
    from pam.calculation.publication import calculate

    e = publication_env
    monkeypatch.setattr(settings, 'PAM_AUTH_KEY_CONFIGURED', True)
    owner = e['owner']
    owner.username = 'owner'
    owner.save(update_fields=['username'])
    confirmation = AccountConfirmation.objects.get(owner=owner, module='cash')
    emergency = CashPosition.objects.create(owner=owner, cash_kind='EMERGENCY')
    CashPositionRevision.objects.create(position=emergency, confirmation=confirmation,
        logical_entity_type='cash_position', logical_entity_id=emergency.pk, created_at=NOW,
        as_of_date=NOW.date(), source_timezone='Asia/Shanghai', amount_minor=200000,
        currency='CNY', cash_kind='EMERGENCY', operation='CREATE')

    def version_with(candidate, base, key):
        proposed = preview(candidate=candidate, base_version=str(base.pk),
            base_generation=read_generation(), actor=owner, session_key='switch-test')
        result = create_version(candidate=proposed['candidate'], base_version=proposed['base_version'],
            base_generation=proposed['base_generation'], preview_id=proposed['preview_id'],
            content_hash=proposed['content_hash'], challenge=proposed['challenge'],
            idempotency_key=key, actor=owner, session_key='switch-test')
        return result.version

    enabled = deepcopy(configuration(e['strategy']))
    enabled['schema_version'] = 2
    enabled['parameters'].update({name: {'type': 'boolean', 'unit': 'boolean', 'value': True}
                                  for name in GROUP_SWITCHES})
    enabled['parameters']['cash.emergency.include_in_strategic_denominator']['value'] = True
    e['strategy'] = version_with(enabled, e['strategy'], 'cash-enabled')
    active = calculate(capture(e))

    disabled = deepcopy(configuration(e['strategy']))
    disabled['parameters']['settings.cash.enabled']['value'] = False
    disabled['parameters']['settings.rebalance.enabled']['value'] = False
    e['strategy'] = version_with(disabled, e['strategy'], 'cash-disabled')
    paused = calculate(capture(e))

    active_metrics = dict(active.metrics)
    paused_metrics = dict(paused.metrics)
    assert active_metrics['weight.cash'].value == paused_metrics['weight.cash'].value
    cash_rule = next(rule for rule in paused.rules if rule.definition.rule_id == 'allocation_cash')
    assert cash_rule.definition.applicability == 'DISABLED'
    rebalance = json.loads(paused.rebalance_manifest)
    assert rebalance['enabled'] is False and rebalance['deviations'] == []


def test_cash_entries_in_same_category_sum_without_collapsing_positions(publication_env):
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.calculation.publication import calculate

    owner = publication_env['owner']
    confirmation = AccountConfirmation.objects.get(owner=owner, module='cash')
    position = CashPosition.objects.create(owner=owner, cash_kind='PENDING_ALLOCATION')
    CashPositionRevision.objects.create(position=position, confirmation=confirmation,
        logical_entity_type='cash_position', logical_entity_id=position.pk, created_at=NOW,
        as_of_date=NOW.date(), source_timezone='Asia/Shanghai', amount_minor=25000,
        currency='CNY', cash_kind='PENDING_ALLOCATION', storage_label='招商银行活期', operation='CREATE')

    result = calculate(capture(publication_env))
    assert str(dict(result.metrics)['allocation.pending_cash'].value) == '1250'


def test_generation_changes_during_calculation_publish_nothing(publication_env):
    from pam.core.transactions import bump_generation
    from pam.calculation.publication import calculate, publish, StaleGenerationRetryable
    from pam.calculation.models import ValuationRun, CurrentAssessment
    e = publication_env
    computed = calculate(capture(e))
    bump_generation()
    with pytest.raises(StaleGenerationRetryable, match='STALE_GENERATION_RETRYABLE'):
        publish(computed, owners=e['owners'])
    assert not ValuationRun.objects.exists() and not CurrentAssessment.objects.exists()


@pytest.mark.parametrize('stage', ['metric', 'assessment', 'finding', 'pointer'])
def test_partial_failure_preserves_previous_current(publication_env, monkeypatch, stage):
    from pam.calculation.publication import calculate, publish
    from pam.calculation.models import ValuationRun, CalculatedMetric, RiskAssessment, Finding, CurrentAssessment
    from pam.core.transactions import bump_generation
    e = publication_env
    _, _, first = calculate_publish(e)
    bump_generation()
    computed = calculate(capture(e))
    model = {'metric': CalculatedMetric, 'assessment': RiskAssessment, 'finding': Finding, 'pointer': CurrentAssessment}[stage]
    method = 'update_or_create' if stage == 'pointer' else 'create'
    def fail(*args, **kwargs):
        raise RuntimeError('INJECTED_PERSISTENCE_FAILURE')
    monkeypatch.setattr(model.objects, method, fail)
    with pytest.raises(RuntimeError, match='INJECTED'):
        publish(computed, owners=e['owners'])
    assert ValuationRun.objects.count() == RiskAssessment.objects.count() == 1
    assert CurrentAssessment.objects.get().assessment.run_id == first.run_id


def test_foreign_context_metric_is_rejected(publication_env):
    from pam.calculation.publication import calculate, publish
    from pam.calculation.context import make_metric, Reason
    from pam.core.references import EntityRef
    from pam.calculation.models import ValuationRun
    e = publication_env
    result = calculate(capture(e))
    foreign = replace(result.context, strategy_version_ref=EntityRef('strategy_version', uuid4(), 1))
    metric = make_metric(foreign, None, 'CNY', (), (), inputs={}, reason=Reason.INPUT_MISSING)
    with pytest.raises(ValueError, match='METRIC_CONTEXT_MISMATCH'):
        publish(replace(result, metrics=(('bad', metric),)), owners=e['owners'])
    assert not ValuationRun.objects.exists()


def test_db_rejects_two_current_versions_of_one_rule_scope(publication_env):
    from pam.calculation.models import Finding
    e = publication_env
    calculate_publish(e)
    finding = Finding.objects.filter(lifecycle='CURRENT').first()
    with connection.cursor() as cursor:
        with pytest.raises(IntegrityError):
            cursor.execute('INSERT INTO calculation_finding '
                '(id,assessment_id,rule_id,rule_version,module,scope,lifecycle,status,payload,input_hash) '
                'SELECT %s,assessment_id,rule_id,%s,module,scope,lifecycle,status,payload,input_hash '
                'FROM calculation_finding WHERE id=%s', [uuid4().hex, 'different-version', finding.pk.hex])


def test_current_inflight_window_boundary_protection_and_gc(publication_env):
    from pam.calculation.inputs import HistoryWindow, resolve_owner, release_capture, release_superseded
    from pam.calculation.publication import calculate, publish
    from pam.market.retention import Policy, configure_policy
    from pam.core.transactions import bump_generation
    e = publication_env
    old = add(e, date(2020, 1, 1), '100')
    first = add(e, date(2020, 1, 2), '90')
    last = add(e, date(2020, 1, 3), '95')
    configure_policy(Policy('wu021-aggressive', observation_days=1))
    window = HistoryWindow(e['source'].pk, first.semantic_key, first.as_of_date, last.as_of_date,
        first.calendar_id, (old.pk, first.pk, last.pk), adjustment_basis='SPLIT_DIVIDEND_ADJUSTED', return_basis='ADJUSTED_LEVEL')
    captured = capture(e, windows=(window,))
    assert resolve_owner(str(captured.pk)) is True and resolve_owner(str(uuid4())) is None
    for row in (old, first, last):
        decision = e['service'].candidate(row.pk, NOW)
        assert not decision.eligible and decision.reason in ('CURRENT_CALCULATION', 'REQUIRED_HISTORY_WINDOW')
    result = publish(calculate(captured), owners=e['owners'])
    assert resolve_owner(str(captured.pk)) is True
    with pytest.raises(ValueError, match='CURRENT_CAPTURE'):
        release_capture(captured.pk, e['owners'], reason='bad early release')
    bump_generation()
    calculate_publish(e)
    assert resolve_owner(str(captured.pk)) is False and release_superseded(captured.pk, e['owners'])
    from pam.calculation.models import ValuationRun
    before = ValuationRun.objects.get(pk=result.run_id)
    original = before.compact_manifest, before.compact_hash, before.input_hash
    for row in (old, first, last):
        decision = e['service'].candidate(row.pk, NOW)
        assert decision.eligible, decision.reason
        assert e['service'].delete_observation(decision)
    before.refresh_from_db()
    assert original == (before.compact_manifest, before.compact_hash, before.input_hash)
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA foreign_key_check')
        assert cursor.fetchall() == []


def test_other_owner_and_explicit_replay_survive_release(publication_env):
    from pam.calculation.inputs import pin_exact_replay, exact_replay_available
    from pam.core.transactions import bump_generation
    e = publication_env
    row = add(e)
    captured, computed, result = calculate_publish(e, observation_ids=(row.pk,))
    assert not exact_replay_available(result.run_id)
    pin_exact_replay(result.run_id, e['owners'], authorization_reference='Owner exact replay request fixture')
    assert exact_replay_available(result.run_id)
    bump_generation()
    calculate_publish(e)
    assert not e['service'].candidate(row.pk, NOW).eligible


@pytest.mark.parametrize('model_name', ['ValuationRun', 'CalculatedMetric', 'RiskAssessment', 'Finding'])
def test_history_update_delete_and_replace_are_db_guarded(publication_env, model_name):
    from pam.calculation import models
    e = publication_env
    calculate_publish(e)
    model = getattr(models, model_name)
    row = model.objects.first()
    with connection.cursor() as cursor:
        for sql in (f'UPDATE {model._meta.db_table} SET id=id', f'DELETE FROM {model._meta.db_table}',
                    f'INSERT OR REPLACE INTO {model._meta.db_table} SELECT * FROM {model._meta.db_table}'):
            with pytest.raises(IntegrityError, match='IMMUTABLE_RECORD'):
                cursor.execute(sql)
