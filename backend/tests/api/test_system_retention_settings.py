"""Run-bound retention accounting and non-secret typed settings."""
from dataclasses import asdict
from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from .test_system_contracts import (system_env, system_browser, data, url, assert_error, job, run,
    market_template, env)
from pam.jobs.models import JobBatch, SystemSetting
from pam.market.models import (RawBody, MarketSource, SourceRefreshPolicy, SourceRefreshAttempt,
    SourceRefreshState, BondQuoteRefreshState)
from pam.market.retention import Policy, configure_policy
from tests.collector.test_retention_foundation import add


def checkpoint(policy, **extra):
    return dict(policy_id=str(policy.pk), policy_version=policy.version,
        run_started_at=timezone.now().isoformat(), cutoffs={'nav': '2024-10-25', 'body': '2026-04-28'},
        phase='body', reasons={'LATEST_ACCEPTED_FALLBACK': 2, 'ACTIVE_WINDOW': 3}, **extra)


def test_never_run_counts_are_unknown(system_env, system_browser):
    result = data(system_browser)['retention_maintenance']
    assert result['status'] == 'UNKNOWN' and result['last_run'] is None
    assert set(result['counts'].values()) == {None}


@pytest.mark.parametrize('status', ['SUCCEEDED', 'FAILED', 'RUNNING'])
def test_actual_counts_and_partial_failure_keep_historical_binding(system_env, system_browser, status):
    definition = job('market-data-retention')
    fixed = checkpoint(system_env['policy'])
    counts = dict(candidates=13, deleted_observations=4, pruned_bodies=1,
        pruned_bytes=52, protected=5, skipped=2)
    record = run(definition, status=status, checkpoint=fixed, result=counts,
        error_category='RETENTION_PENDING_PRUNE' if status == 'FAILED' else '')
    JobBatch.objects.create(run=record, batch_key='retention-start', checkpoint=fixed, result={}, committed_at=timezone.now())
    new = configure_policy(Policy(version='new-v2', observation_days=1000))
    result = data(system_browser)['retention_maintenance']
    assert result['status'] == status and result['counts'] == counts
    last = result['last_run']
    assert last['policy_id'] == str(system_env['policy'].pk)
    assert last['policy_version'] == system_env['policy'].version
    assert last['cutoffs'] == fixed['cutoffs']
    assert last['protected_skipped_reasons'] == fixed['reasons']
    assert result['current_policy']['policy_id'] == str(new.pk)
    if status == 'FAILED':
        assert last['failure_reason'] == 'RETENTION_PENDING_PRUNE'
    else:
        assert last['failure_reason'] is None


def test_disabled_cleanup_is_skipped_with_real_count(system_env, system_browser):
    definition = job('market-data-retention', config={'cleanup_enabled': False})
    run(definition, status='SUCCEEDED', checkpoint={'reason': 'CLEANUP_DISABLED'}, result={'skipped': 1})
    result = data(system_browser)['retention_maintenance']
    assert result['status'] == 'SKIPPED' and result['reason'] == 'CLEANUP_DISABLED'
    assert result['last_run']['enabled'] is False
    assert result['counts']['skipped'] == 1 and result['counts']['deleted_observations'] is None


def test_missing_counts_never_use_plans_or_candidates(system_env, system_browser):
    definition = job('market-data-retention')
    run(definition, status='FAILED', checkpoint={'planned_delete_count': 999}, result={'candidates': 50})
    result = data(system_browser)['retention_maintenance']
    assert result['counts']['candidates'] == 50
    assert result['counts']['deleted_observations'] is None


def test_checkpoint_does_not_expose_internal_fields(system_env, system_browser):
    definition = job('market-data-retention')
    fixed = checkpoint(system_env['policy'], pending_body={'path': 'SENSITIVE_PATH'},
        raw_headers={'authorization': 'SENSITIVE_HEADER'})
    run(definition, status='RUNNING', checkpoint=fixed, result={'candidates': 1, 'raw': 'SENSITIVE_RAW'})
    result = data(system_browser)
    assert 'SENSITIVE' not in str(result)
    assert result['retention_maintenance']['last_run']['checkpoint_summary']['pending_body'] is True


def test_storage_uses_retained_rows_and_persisted_managed_states(system_env, system_browser):
    old = add(system_env, date(2020, 1, 2))
    RawBody.objects.create(content_hash='a'*64, size=10, availability='PRESENT')
    from pam.market.guards import _permit
    for key, size, availability in [('b', 20, 'PRUNING'), ('c', 100, 'PRUNED')]:
        body = RawBody.objects.create(content_hash=key*64, size=size)
        with _permit(('body', body.pk)):
            RawBody.objects.filter(pk=body.pk).update(availability='PRUNING', prune_intent=uuid4())
            if availability == 'PRUNED':
                RawBody.objects.filter(pk=body.pk).update(availability='PRUNED')
    result = data(system_browser)['storage']
    # add() persists another PRESENT body; bytes are recorded, never filesystem claims.
    assert result['managed_body_bytes'] == old.evidence.body.size + 30
    assert result['managed_body_count'] == 3
    assert result['body_states']['PRUNED'] == {'count': 1, 'recorded_bytes': 100}
    assert result['oldest_retained_dates']['nav']['oldest_retained_date'] == '2020-01-02'
    assert result['oldest_retained_dates']['metadata_status']['status'] == 'UNKNOWN'


def test_settings_allowlist_and_secret_sentinels(system_env, system_browser):
    definition = job('market-data-retention', config=dict(cleanup_enabled=False, batch_size=23,
        runtime_budget_seconds=11, url='SENSITIVE_URL', path='SENSITIVE_PATH', secret='SENSITIVE_SETTING'),
        version_bindings={'SECRET_KEY': 1})
    SystemSetting.objects.create(key='SECRET_KEY', value={'anything': 'SENSITIVE_GENERIC'})
    assert SourceRefreshPolicy.objects.filter(policy_id='fund_refresh').exists()
    result = data(system_browser, 'settings')
    assert result['retention_policy']['config'] == asdict(Policy(**system_env['policy'].payload))
    assert result['retention_job']['config'] == dict(cleanup_enabled=False, batch_size=23, runtime_budget_seconds=11)
    assert result['retention_job']['config_version'] == definition.config_version
    assert set(result['source_refresh_policies'][0]) == {'policy_id', 'version', 'timezone', 'active_start',
        'active_end', 'min_interval_seconds', 'max_opportunities_per_day', 'enabled'}
    assert result['source_validation'][0]['validation_status'] == 'NOT_VALIDATED'
    assert 'SENSITIVE' not in str(result) and 'SECRET_KEY' not in str(result)
    assert not {'strategy', 'risk_tolerance', 'goals', 'freshness', 'value'} & result.keys()
    assert result['software_release']['status'] == 'UNKNOWN'
    assert result['data_versions']['market_data_generation'] is not None
    assert result['data_versions']['applied_migrations']['core'] == '0002_api_mutation_receipt'


@pytest.mark.parametrize('value', [True, '23', -1, 0, 1001])
def test_job_config_rejects_invalid_typed_value(system_env, system_browser, value):
    job('market-data-retention', config={'batch_size': value})
    assert_error(system_browser.get(url('settings')), 503, 'SYSTEM_SETTINGS_UNAVAILABLE')


def test_retention_policy_version_cannot_leak_path(system_env, system_browser):
    configure_policy(Policy(version='D:/SENSITIVE_PATH'))
    for route in ('health', 'settings'):
        response = system_browser.get(url(route))
        assert_error(response, 503, 'SYSTEM_' + route.upper() + '_UNAVAILABLE')
        assert b'SENSITIVE' not in response.content


def test_market_refresh_excludes_non_market_job_dates(system_env, system_browser):
    job('valuation-risk-refresh', last_success_data_date=date(2026, 10, 25))
    assert data(system_browser)['market_refresh']['last_success_data_date'] is None


def test_market_job_run_date_is_valid_evidence_without_definition_date(system_env, system_browser):
    definition = job()
    run(definition, status='SUCCEEDED', last_success_data_date=date(2026, 9, 15))
    assert data(system_browser)['market_refresh']['last_success_data_date'] == '2026-09-15'


@pytest.mark.parametrize('phase,outcome,status', [('CLAIMED', '', 'PARTIAL'),
    ('COMPLETED', 'OK', 'HEALTHY'), ('COMPLETED', 'NETWORK', 'DEGRADED'),
    ('BLOCKED', 'VALIDATION', 'DEGRADED')])
def test_source_attempt_and_refresh_state_are_not_business_dates(system_env, system_browser, phase, outcome, status):
    policy = SourceRefreshPolicy.objects.get(policy_id='fund_refresh')
    now = timezone.now()
    SourceRefreshAttempt.objects.create(policy=policy, policy_version=1,
        profile_id='synthetic-v1', profile_version='v1', source_id=system_env['source'].identifier,
        host_id='PRIVATE_HOST', local_date=now.date(), local_hour=9, reserved_at=now,
        claimed_at=now, phase=phase, outcome=outcome)
    result = data(system_browser)['collectors']['sources'][0]
    assert result['status'] == status and result['last_success_data_date'] is None
    assert result['enabled'] is False and 'PRIVATE_HOST' not in str(result)


def test_source_state_fallback_and_quote_failure_are_visible(system_env, system_browser):
    source = system_env['source']
    now = timezone.now()
    SourceRefreshState.objects.create(key='source:' + source.identifier, scope='source',
        identifier=source.identifier, status='READY', payload={'last_attempt': now.isoformat(), 'error': 'NETWORK',
            'raw_headers': 'SENSITIVE_HEADER'})
    result = data(system_browser)['collectors']['sources'][0]
    assert result['error_category'] == 'NETWORK'
    assert 'SENSITIVE' not in str(result)


def test_unknown_refresh_policy_fails_safely(system_env, system_browser):
    SourceRefreshPolicy.objects.create(policy_id='unknown-policy')
    assert_error(system_browser.get(url('settings')), 503, 'SYSTEM_SETTINGS_UNAVAILABLE')


def test_bond_failed_refresh_uses_existing_persisted_ledger(system_env, system_browser):
    from pam.market.registry import source05_raw_evidence_spec
    from pam.market.bond_quote_store import BondQuoteStore
    spec = source05_raw_evidence_spec()
    MarketSource.objects.create(identifier=spec['identifier'], version=spec['version'], spec=spec)
    store = BondQuoteStore(system_env['store'], system_env['owners'])
    store.failed_refresh(attempted_at=timezone.now())
    result = next(s for s in data(system_browser)['collectors']['sources'] if s['identifier'] == 'SOURCE05')
    assert result['status'] == 'DEGRADED' and result['last_outcome'] == 'FETCH_FAILED_NO_NEW_QUOTE'
    assert result['last_success_data_date'] is None


def test_known_source_policy_enabled_without_attempt(system_env, system_browser):
    from pam.market.registry import source05_raw_evidence_spec
    spec = source05_raw_evidence_spec()
    MarketSource.objects.create(identifier=spec['identifier'], version=spec['version'], spec=spec)
    source = next(s for s in data(system_browser)['collectors']['sources'] if s['identifier'] == 'SOURCE05')
    assert source['enabled'] is False and source['status'] == 'UNKNOWN'


def test_retention_start_checkpoint_binding_mismatch_is_safe_failure(system_env, system_browser):
    definition = job('market-data-retention')
    initial = checkpoint(system_env['policy'])
    record = run(definition, status='FAILED', checkpoint={**initial, 'policy_version': 'wrong-v2'})
    JobBatch.objects.create(run=record, batch_key='retention-start', checkpoint=initial, result={}, committed_at=timezone.now())
    assert_error(system_browser.get(url('health')), 503, 'SYSTEM_HEALTH_UNAVAILABLE')


@pytest.mark.parametrize('value', [True, -1, '10'])
def test_corrupt_counts_are_not_reported_as_actual(system_env, system_browser, value):
    run(job('market-data-retention'), status='FAILED', result={'deleted_observations': value})
    assert_error(system_browser.get(url('health')), 503, 'SYSTEM_HEALTH_UNAVAILABLE')


def test_quote_publication_business_date_and_retained_storage(system_env, system_browser):
    from tests.integration.test_wu017_bond_quotes import publish, DAY
    published = publish(system_env)
    result = data(system_browser)
    source = next(s for s in result['collectors']['sources'] if s['identifier'] == 'SOURCE05')
    assert source['status'] == 'HEALTHY' and source['last_outcome'] == 'PUBLISHED'
    assert source['last_success_data_date'] == DAY.isoformat()
    assert result['storage']['oldest_retained_dates']['quote']['oldest_retained_date'] == DAY.isoformat()
    assert published.snapshot.quote_date == DAY


@pytest.mark.parametrize('bad_uuid', [23, {}, []], ids=['integer', 'mapping', 'list'])
@pytest.mark.parametrize('location', ['run', 'start-batch'])
def test_malformed_checkpoint_uuid_has_safe_503(system_env, system_browser, bad_uuid, location):
    record = run(job('market-data-retention'), status='FAILED',
        checkpoint={'policy_id': bad_uuid} if location == 'run' else {})
    if location == 'start-batch':
        JobBatch.objects.create(run=record, batch_key='retention-start', checkpoint={'policy_id': bad_uuid},
            result={}, committed_at=timezone.now())
    system_browser.raise_request_exception = False
    assert_error(system_browser.get(url('health')), 503, 'SYSTEM_HEALTH_UNAVAILABLE')


@pytest.mark.parametrize('access,parsed,status,reason', [
    (False, False, 'DEGRADED', 'ACCESS_FAILED'),
    (True, False, 'DEGRADED', 'PARSE_FAILED'),
    (True, True, 'HEALTHY', 'PARSED_NO_NEW_DATA_DATE')])
def test_source_validation_attempt_ledger_is_truthful(system_env, system_browser, access, parsed, status, reason):
    from pam.market.models import SourceValidationRecord
    record = SourceValidationRecord.objects.create(source=system_env['source'], access_success=access, parse_success=parsed)
    source = data(system_browser)['collectors']['sources'][0]
    assert source['last_attempt_at'] == record.recorded_at.isoformat()
    assert (source['status'], source['reason']) == (status, reason)
    assert source['error_category'] is None  # this ledger stores flags, not an HTTP category
    assert source['schema_validation_status'] == 'NOT_VALIDATED'
    assert source['evidence_scope'] == 'MARKET_SOURCE_REVISION'
    assert source['validation_record']['record_id'] == str(record.pk)


def test_validation_business_date_survives_without_retained_observations(system_env, system_browser):
    from pam.market.models import SourceValidationRecord
    record = SourceValidationRecord.objects.create(source=system_env['source'], access_success=True,
        parse_success=True, new_data_date=date(2026, 9, 15))
    result = data(system_browser)
    source = result['collectors']['sources'][0]
    assert source['status'] == 'HEALTHY'
    assert source['last_attempt_at'] == record.recorded_at.isoformat()
    assert source['last_success_data_date'] == '2026-09-15'
    assert result['market_refresh']['last_success_data_date'] == '2026-09-15'


def test_parse_failure_wins_transport_success_at_same_recorded_time(system_env, system_browser):
    from pam.market.models import SourceValidationRecord
    record = SourceValidationRecord.objects.create(source=system_env['source'], access_success=True, parse_success=False)
    policy = SourceRefreshPolicy.objects.get(pk='fund_refresh')
    SourceRefreshAttempt.objects.create(policy=policy, policy_version=1,
        profile_id='synthetic-v1', profile_version='v1', source_id=system_env['source'].identifier,
        host_id='PRIVATE_HOST', local_date=record.recorded_at.date(), local_hour=9,
        reserved_at=record.recorded_at, claimed_at=record.recorded_at, phase='COMPLETED', outcome='OK')
    source = data(system_browser)['collectors']['sources'][0]
    assert source['status'] == 'DEGRADED' and source['reason'] == 'PARSE_FAILED'
    assert source['evidence_kind'] == 'SourceValidationRecord'
