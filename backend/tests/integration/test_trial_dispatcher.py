"""Closed trial dispatch and current, bounded calculation inputs on disk SQLite."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.db import connection

from tests.collector.test_retention_foundation import env, market_template, NOW  # noqa: F401
from tests.calculation.test_publication import publication_env  # noqa: F401


@pytest.fixture
def trial(publication_env, monkeypatch):
    from pam.jobs import trial_runtime as module
    from pam.jobs.scheduler import set_setting
    e = publication_env
    set_setting('trial-runtime', {'scope_sha256': 'a' * 64})
    p = SimpleNamespace(scope_sha256='a' * 64, synthetic_owner_id=e['owner'].pk,
        db_path=e['db'], data_root=e['db'].parent, config_root=e['db'].parent,
        test_root=e['db'].parent, sources={'source01_codes': ['000307'],
            'nav_max_runs_per_local_day': 2}, jobs=(
            dict(key='fund-nav-refresh', handler='fund-nav-refresh', interval_seconds=86400,
                max_attempts=1, config_version=2, version_bindings={'trial-runtime': 1},
                config={'codes': ['000307']}, required_for_trial=True),
            dict(key='valuation-risk-refresh', handler='valuation-risk-refresh', interval_seconds=300,
                max_attempts=1, config_version=2, version_bindings={'trial-runtime': 1},
                config={'synthetic_owner_id':e['owner'].pk,'trigger_mode':'ON_INPUT_GENERATION_CHANGE'},
                required_for_trial=True)))
    checks = []
    def check(profile, *, operation, now=None):
        assert profile is p and not connection.in_atomic_block
        checks.append(operation)
    monkeypatch.setattr(module, 'assert_trial_operation_allowed', check)
    return e, p, checks


def test_registration_is_disabled_and_activation_is_exact_and_idempotent(trial):
    from pam.jobs.trial_runtime import configure_trial_jobs, validate_trial_definitions
    from pam.jobs.models import JobDefinition, JobRun
    e, p, checks = trial
    configure_trial_jobs(p, start_at=NOW)
    assert JobDefinition.objects.count() == 2
    assert not JobDefinition.objects.filter(enabled=True).exists()
    assert not JobRun.objects.exists()
    configure_trial_jobs(p, start_at=NOW, activate=True)
    assert JobDefinition.objects.filter(enabled=True).count() == 2
    validate_trial_definitions(p)
    configure_trial_jobs(p, start_at=NOW, activate=True)
    assert 'start' in checks
    JobDefinition.objects.filter(job_key='fund-nav-refresh').update(config={'codes':['999999']}, config_version=3)
    with pytest.raises(ValueError, match='definition'):
        validate_trial_definitions(p)


def test_unknown_enabled_job_blocks_before_scheduler_lease(trial):
    from pam.jobs.trial_runtime import configure_trial_jobs, TrialSchedulerRuntime
    from pam.jobs.models import JobDefinition, SchedulerLease
    e, p, _ = trial
    configure_trial_jobs(p, start_at=NOW, activate=True)
    JobDefinition.objects.create(job_key='unreviewed', handler_key='unreviewed', enabled=True,
        start_at=NOW, interval_seconds=1)
    runtime = TrialSchedulerRuntime(p, handlers={})
    with pytest.raises(ValueError, match='enabled'):
        runtime.prepare()
    assert not SchedulerLease.objects.exists()


def test_trial_registration_refuses_extra_optional_handler_without_implementation(trial):
    from pam.jobs.trial_runtime import configure_trial_jobs
    from pam.jobs.models import JobDefinition
    e, p, _ = trial
    p.jobs += (dict(p.jobs[0], key='bond-quote-refresh', handler='bond-quote-refresh'),)
    with pytest.raises(ValueError, match='handler'):
        configure_trial_jobs(p, start_at=NOW)
    assert not JobDefinition.objects.exists()


def test_provider_uses_actual_slot_date_current_strategy_and_missing_calendar(trial):
    from pam.jobs.trial_runtime import accepted_input_config
    e, p, _ = trial
    context = SimpleNamespace()
    later = NOW + timedelta(days=2)
    config = accepted_input_config(p, context, at=later)
    assert config['valuation_date'] == later.astimezone(__import__('zoneinfo').ZoneInfo('Asia/Shanghai')).date()
    assert config['valuation_at'] == later
    assert config['owner_id'] == e['owner'].pk
    assert config['strategy_version_id'] == e['strategy'].pk
    assert config['data_status'] == 'MISSING'
    assert config['data_status_reason'] == 'NO_ACCEPTED_OBSERVATION'
    assert config['observation_ids'] == ()


def test_provider_configured_account_freshness_does_not_promote_absent_nav(trial):
    from pam.jobs.trial_runtime import accepted_input_config
    e, profile, _ = trial
    config = accepted_input_config(profile, None, at=NOW + timedelta(days=45))
    assert config['data_status'] == 'MISSING'
    assert config['data_status_reason'] == 'NO_ACCEPTED_OBSERVATION'


def add_provider_nav(e, day, value):
    # This read-selection test needs synthetic persisted provenance, not a body
    # filesystem or a source fetch. Observation.accept validates its typed date.
    from decimal import Decimal
    from hashlib import sha256
    from pam.market.contracts import NAV
    from pam.market.funds import NAV_CONTRACTS
    from pam.market.models import RawBody, RawMarketEvidence
    from pam.market.observations import accept
    from pam.market.registry import register_source
    contract = NAV_CONTRACTS['000307']
    source = register_source(contract.spec)
    body, _ = RawBody.objects.get_or_create(content_hash=sha256(b'synthetic-nav').hexdigest(), defaults={'size': 13})
    evidence = RawMarketEvidence.objects.create(source=source, body=body, content_hash=body.pk,
        size=body.size, request_path=contract.spec.paths[0], fetched_at=NOW, as_of_date=day,
        mime_type=contract.spec.mime_types[0], parser_version=contract.parser)
    return accept(source, evidence, NAV('000307', contract.share_class, 'CNY', day, Decimal(value)), observed_on=day)


@pytest.mark.parametrize('future,conflict,want_status,want_reason', [
    (False, False, 'FRESH', 'NAV_DISCLOSURE_NOT_ASSESSED'),
    (True, False, 'MISSING', 'FUTURE_INPUT_DATE'),
    (False, True, 'CONFLICT', 'UNRESOLVED_CONFLICT'),
])
def test_provider_available_nav_omits_deadlines_but_retains_future_and_conflict_states(trial, future, conflict, want_status, want_reason):
    from pam.jobs.trial_runtime import accepted_input_config
    e, profile, _ = trial
    day = (NOW + timedelta(days=1 if future else 0)).date()
    first = add_provider_nav(e, day, '1')
    if conflict:
        add_provider_nav(e, day, '2')
    config = accepted_input_config(profile, None, at=NOW)
    assert first.pk in config['observation_ids']
    assert (config['data_status'], config['data_status_reason']) == (want_status, want_reason)
    assert config['nav_disclosure_policy'] == 'nav-disclosure-not-assessed-v1'



@pytest.mark.parametrize('required', [True, False])
def test_independent_provider_checks_only_active_fund_navs(trial, monkeypatch, required):
    from pam.config import trial_sources
    from pam.jobs import collection_scope
    from pam.jobs.trial_runtime import accepted_input_config
    from pam.market import fund_live_nav, fund_live_scope, nav_collection_scope
    from pam.market.funds import NAV_CONTRACTS

    _, profile, _ = trial
    monkeypatch.setattr(collection_scope, 'enabled', lambda *_: True)
    monkeypatch.setattr(fund_live_scope, 'enabled', lambda *_: True)
    monkeypatch.setattr(trial_sources, 'is_all_confirmed', lambda *_: True)
    monkeypatch.setattr(fund_live_scope, 'effective_nav_codes', lambda *_: ('000307', '017641'))
    monkeypatch.setattr(fund_live_nav, 'resolve_live_nav_contract', NAV_CONTRACTS.__getitem__)
    monkeypatch.setattr(nav_collection_scope, 'active_nav_codes',
                        lambda *, owner_id=None, at=None: {'000307'} if required else set())
    monkeypatch.setattr('pam.calculation.inputs.account_inputs', lambda *_: [])
    first = add_provider_nav(None, NOW.date(), '1')
    if not required:
        add_provider_nav(None, NOW.date(), '2')

    config = accepted_input_config(profile, None, at=NOW)

    assert config['observation_ids'] == ((first.pk,) if required else ())
    assert config['data_status'] == ('FRESH' if required else 'MISSING')
    assert config['data_status_reason'] == ('NAV_DISCLOSURE_NOT_ASSESSED' if required else 'NO_ACCEPTED_OBSERVATION')


def test_provider_old_nav_retains_date_without_guessing_a_disclosure_deadline(trial):
    from pam.jobs.trial_runtime import accepted_input_config
    e, profile, _ = trial
    row = add_provider_nav(e, (NOW - timedelta(days=14)).date(), '1')
    config = accepted_input_config(profile, None, at=NOW)
    assert config['data_status'] == 'FRESH'
    assert config['data_status_reason'] == 'NAV_DISCLOSURE_NOT_ASSESSED'
    assert config['observation_ids'] == (row.pk,)
    row.refresh_from_db()
    assert row.as_of_date == (NOW - timedelta(days=14)).date()


def test_held_dividend_share_enters_immutable_valuation_input(trial, monkeypatch):
    from datetime import datetime, timezone
    from decimal import Decimal
    from pam.accounts.models import AccountConfirmation, FundInstrument, Holding, HoldingRevision
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate
    from pam.core.transactions import bump_generation
    from pam.market.adapters.fund_nav import FundNAVAdapter
    from pam.market.dividend_live_collection import publish_nav
    from pam.market.dividend_live_nav import exact_navs
    from pam.market.http import PublicResponse
    from pam.config import trial_sources
    from pam.market import fund_live_scope
    from tests.collector.test_dividend_live_collection import detail

    e, profile, _ = trial
    at = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)
    instrument = FundInstrument.objects.create(fund_code='009051')
    holding = Holding.objects.create(owner=e['owner'], fund=instrument, module='equity',
                                     bucket='china_low_vol_dividend')
    confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='equity')
    HoldingRevision.objects.create(holding=holding, confirmation=confirmation,
        logical_entity_type='holding', logical_entity_id=holding.pk,
        as_of_date=NOW.date(), created_at=NOW, source_timezone='Asia/Shanghai',
        units_scaled=10_000_000, total_cost_minor=1000,
        conflict_status='CLEAR', operation='CREATE', pending_kind='NONE')
    bump_generation()
    raw = detail('009051')
    nav = exact_navs('009051', raw, observed_on=at.date())['009051']
    response = PublicResponse(raw, {'content-type': 'text/html'},
        'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=7756', at)
    row, status = publish_nav('009051', nav, raw, response, store=e['store'],
        manager=FundNAVAdapter(e['store'], e['owners'], validation_mode='NORMAL_V2'),
        write_guard=lambda: None)
    assert status == 'ACCEPTED'
    monkeypatch.setattr(trial_sources, 'is_all_confirmed', lambda profile: True)
    monkeypatch.setattr(fund_live_scope, 'effective_nav_codes', lambda profile: ())
    config = __import__('pam.jobs.trial_runtime', fromlist=['accepted_input_config']).accepted_input_config(
        profile, None, at=at)
    assert row.pk in config['observation_ids']
    saved = capture_inputs(owners=e['owners'], **config)
    result = calculate(saved)
    assert dict(result.metrics)['equity.total_cost'].value == Decimal('10')
    assert dict(result.metrics)['equity.unrealized_pl'].value == Decimal('2.345')


def test_deadline_policy_change_republishes_once_with_other_inputs_unchanged(trial):
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate, publish
    from pam.jobs.trial_runtime import accepted_input_config, _same_inputs
    e, profile, _ = trial
    config = accepted_input_config(profile, None, at=NOW)
    legacy = {k: v for k, v in config.items() if k != 'nav_disclosure_policy'}
    saved = capture_inputs(owners=e['owners'], **legacy)
    publish(calculate(saved), owners=e['owners'])
    assert _same_inputs(profile.synthetic_owner_id, legacy)
    assert not _same_inputs(profile.synthetic_owner_id, config)
    saved = capture_inputs(owners=e['owners'], **config)
    publish(calculate(saved), owners=e['owners'])
    assert _same_inputs(profile.synthetic_owner_id, config)


def test_execution_prompt_policy_is_frozen_and_republishes_a_legacy_run(trial):
    import json
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.publication import calculate, publish
    from pam.jobs.trial_runtime import accepted_input_config, _same_inputs

    e, profile, _ = trial
    config = accepted_input_config(profile, None, at=NOW)
    expected = {'NORMAL': 'GREEN', 'CONSTRAINED': 'YELLOW', 'SUSPENDED': 'RED'}
    assert dict(config['execution_policy']) == expected
    legacy = {k: v for k, v in config.items() if k != 'execution_policy'}
    saved = capture_inputs(owners=e['owners'], **legacy)
    publish(calculate(saved), owners=e['owners'])
    assert _same_inputs(profile.synthetic_owner_id, legacy)
    assert not _same_inputs(profile.synthetic_owner_id, config)

    saved = capture_inputs(owners=e['owners'], **config)
    assert dict(json.loads(saved.manifest)['execution_policy']) == expected
    publish(calculate(saved), owners=e['owners'])
    assert _same_inputs(profile.synthetic_owner_id, config)


def test_unchanged_inputs_do_not_republish_but_new_local_day_does(trial):
    from pam.jobs.trial_runtime import configure_trial_jobs, trial_valuation_handler
    from pam.jobs.scheduler import begin_run, finish_run
    from pam.jobs.lease import acquire
    from pam.calculation.models import ValuationRun
    e, p, checks = trial
    definitions = configure_trial_jobs(p, start_at=NOW, activate=True)
    definition = definitions['valuation-risk-refresh']
    token = acquire('trial-dispatcher-fixture', ttl_seconds=300)
    actual = [NOW]
    handler = trial_valuation_handler(p, e['owners'], clock=lambda: actual[0])
    for offset, expected in ((0, 1), (300, 1), (86400, 2)):
        actual[0] = NOW + timedelta(seconds=offset)
        context = begin_run(definition.pk, NOW + timedelta(seconds=offset), token)
        outcome = handler(context)
        assert outcome.complete
        finish_run(context, succeeded=True, last_success_data_date=outcome.last_success_data_date)
        assert ValuationRun.objects.count() == expected
    assert checks.count('publication') >= 2


def test_trial_expiry_before_calculation_publication_preserves_previous(trial, monkeypatch):
    from pam.jobs.trial_runtime import configure_trial_jobs, trial_valuation_handler
    from pam.jobs import trial_runtime
    from pam.jobs.scheduler import begin_run
    from pam.jobs.lease import acquire
    from pam.calculation.models import ValuationRun, CurrentAssessment
    e, p, _ = trial
    definitions = configure_trial_jobs(p, start_at=NOW, activate=True)
    context = begin_run(definitions['valuation-risk-refresh'].pk, NOW,
        acquire('trial-expiry-fixture', ttl_seconds=300))
    handler = trial_valuation_handler(p, e['owners'])
    calls = []
    def revoke(profile, *, operation, now=None):
        calls.append(operation)
        if calls.count('publication') == 2:
            raise ValueError('expired trial')
    monkeypatch.setattr(trial_runtime, 'assert_trial_operation_allowed', revoke)
    with pytest.raises(ValueError, match='expired trial'):
        handler(context)
    assert not ValuationRun.objects.exists() and not CurrentAssessment.objects.exists()


@pytest.mark.parametrize('market_change', [False, True])
def test_selected_input_generation_change_is_rejected_at_capture(trial, market_change):
    from pam.jobs.trial_runtime import accepted_input_config
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.models import InputCapture
    from pam.core.transactions import bump_generation
    from pam.market.models import MarketState
    e, p, _ = trial
    config = accepted_input_config(p, None, at=NOW)
    if market_change:
        from django.db.models import F
        MarketState.objects.filter(pk=1).update(data_generation=F('data_generation') + 1)
    else:
        bump_generation()
    with pytest.raises(ValueError, match='TRIAL_INPUT_GENERATION_CHANGED'):
        capture_inputs(owners=e['owners'], **config)
    assert not InputCapture.objects.exists()
