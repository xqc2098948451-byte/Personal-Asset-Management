"""Phase1 operational policy; isolated real file DB, never an official-source request."""
import copy
from datetime import datetime, timedelta, timezone
import importlib.util

import pytest


PROFILE = 'CHINABOND_ABC_0002'
NOW = datetime(2026, 10, 19, 1, 0, tzinfo=timezone.utc)  # Shanghai09:00


def feature():
    assert importlib.util.find_spec('pam.market.source_policy') is not None, 'SourceRefreshPolicy foundation is not implemented'
    from pam.market import source_policy
    return source_policy


class Clock:
    def __init__(self):
        self.utc, self.mono = NOW, 1000.0

    def __call__(self):
        return feature().ClockSample(self.utc, self.mono)

    def advance(self, seconds):
        self.utc += timedelta(seconds=seconds)
        self.mono += seconds


@pytest.fixture
def policy(strategy_disk):
    p = feature()
    from pam.market.models import SourceRefreshPolicy
    p.configure_policy('bond_refresh', expected_version=1, enabled=True)
    clock = Clock()
    return p, p.SourceCoordinator(clock=clock), clock, SourceRefreshPolicy


def test_equal_disabled_defaults_have_independent_policy_rows(strategy_disk):
    feature()
    from pam.market.models import SourceRefreshPolicy
    rows = {p.policy_id: p for p in SourceRefreshPolicy.objects.all()}
    assert set(rows) == {'fund_refresh', 'bond_refresh'}
    for p in rows.values():
        assert (p.timezone, p.active_start, p.active_end, p.min_interval_seconds,
                p.max_opportunities_per_day, p.enabled, p.version) == (
                    'Asia/Shanghai', '08:00:00', '19:00:00', 3600, 12, False, 1)
    assert rows['fund_refresh'].pk != rows['bond_refresh'].pk


def test_disabled_policy_cannot_reserve(strategy_disk):
    p = feature()
    with pytest.raises(p.PolicyRejected, match='DISABLED'):
        p.SourceCoordinator(clock=Clock()).acquire_one_shot(PROFILE)


def test_reserve_is_durable_spent_before_return_and_locks_all_scopes(policy):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    attempt = coordinator.acquire_one_shot(PROFILE)
    row = SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id)
    assert row.phase == 'RESERVED'
    assert (row.policy_id, row.local_date.isoformat(), row.local_hour) == ('bond_refresh', '2026-10-19', 9)
    states = list(SourceRefreshState.objects.filter(pending_id=attempt.opportunity_id))
    assert len(states) == 3
    assert {s.scope for s in states} == {'policy', 'source', 'host'}
    assert SourceRefreshState.objects.get(pk='policy:bond_refresh').payload['consumed_count'] == 1
    assert SourceRefreshState.objects.get(pk='policy:fund_refresh').payload['consumed_count'] == 0
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        p.SourceCoordinator(clock=clock).acquire_one_shot(PROFILE)


def test_copy_and_reconstructed_attempt_lose_durable_send_claim(policy):
    p, coordinator, clock, model = policy
    attempt = coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    for value in [copy.copy(attempt), type(attempt)(attempt.opportunity_id)]:
        with pytest.raises(p.PolicyRejected, match='CLAIM'):
            p.SourceCoordinator(clock=clock)._claim_send(value)


def test_pending_never_recovers_from_elapsed_time_restart_or_missing_pid(policy):
    p, coordinator, clock, model = policy
    coordinator.acquire_one_shot(PROFILE)
    clock.advance(86400 * 7)
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        p.SourceCoordinator(clock=clock).acquire_one_shot(PROFILE)


@pytest.mark.parametrize('seconds', [-3601, 3600 * 10 + 1, 3600 * 11, 3600 * 15])
def test_active_window_denies_outside_08_through_exact19(policy, seconds):
    p, coordinator, clock, model = policy
    clock.utc += timedelta(seconds=seconds)
    with pytest.raises(p.PolicyRejected, match='WINDOW'):
        coordinator.acquire_one_shot(PROFILE)


@pytest.mark.parametrize('hour', [8, 19])
def test_active_window_includes_exact_endpoints(policy, hour):
    p, coordinator, clock, model = policy
    clock.utc = NOW.replace(hour=hour - 8)
    assert coordinator.acquire_one_shot(PROFILE).opportunity_id


def test_versioned_config_is_independent_and_cannot_relax_safety(policy):
    p, coordinator, clock, model = policy
    p.configure_policy('fund_refresh', expected_version=1, min_interval_seconds=21600)
    assert model.objects.get(pk='fund_refresh').min_interval_seconds == 21600
    assert model.objects.get(pk='bond_refresh').min_interval_seconds == 3600
    with pytest.raises(p.PolicyRejected, match='VERSION'):
        p.configure_policy('fund_refresh', expected_version=1, enabled=True)
    for changes in [{'min_interval_seconds': 3599}, {'max_opportunities_per_day': 13}, {'enabled': 1}]:
        with pytest.raises(p.PolicyRejected):
            p.configure_policy('bond_refresh', expected_version=2, **changes)


@pytest.mark.parametrize('change', ['missing', 'unknown_payload_key', 'corrupt_counter', 'status'])
def test_missing_or_corrupt_state_fails_closed_without_bootstrap(policy, change):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    row = SourceRefreshState.objects.get(pk='policy:bond_refresh')
    if change == 'missing':
        row.delete()
    elif change == 'status':
        SourceRefreshState.objects.filter(pk=row.pk).update(status='UNKNOWN')
    else:
        payload = dict(row.payload)
        payload['unexpected' if change == 'unknown_payload_key' else 'consumed_count'] = 'broken'
        SourceRefreshState.objects.filter(pk=row.pk).update(payload=payload)
    with pytest.raises(p.PolicyRejected):
        coordinator.acquire_one_shot(PROFILE)


def test_inflight_config_update_is_rejected(policy):
    p, coordinator, clock, model = policy
    coordinator.acquire_one_shot(PROFILE)
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        p.configure_policy('bond_refresh', expected_version=2, min_interval_seconds=7200)


def add_fund_profile(monkeypatch, p, *, shared_host=False):
    from dataclasses import replace
    from pam.market import official_profiles
    from pam.market.models import SourceRefreshState
    original = official_profiles.CHINABOND_ABC_0002
    fund = replace(original, profile_id='SYNTHETIC_FUND', source_id='SYNTHETIC_FUND',
        policy_id='fund_refresh', host=original.host if shared_host else 'fund.example.org', method='GET', path='/fixture',
        trader_code=None, bank_names=())
    monkeypatch.setattr(official_profiles, '_PROFILES', {PROFILE: original, fund.profile_id: fund})
    for scope, identifier in [('source', fund.source_id), ('host', fund.host_id)]:
        if not SourceRefreshState.objects.filter(pk=f'{scope}:{identifier}').exists():
            SourceRefreshState.objects.create(key=f'{scope}:{identifier}', scope=scope,
                identifier=identifier, payload=p.initial_payload())
    p.configure_policy('fund_refresh', expected_version=1, enabled=True)
    return fund


def test_fund_bond_sources_have_independent_durable_budgets(policy, monkeypatch):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    fund = add_fund_profile(monkeypatch, p)
    coordinator.acquire_one_shot(PROFILE)
    coordinator.acquire_one_shot(fund.profile_id)
    for identifier in ['fund_refresh', 'bond_refresh']:
        state = SourceRefreshState.objects.get(pk='policy:' + identifier)
        assert state.payload['consumed_count'] == 1
        assert state.payload['metrics'] == {'reserved': 1, 'claimed': 0, 'completed': 0}


def test_same_host_safety_is_shared_without_consuming_other_policy(policy, monkeypatch):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    fund = add_fund_profile(monkeypatch, p, shared_host=True)
    coordinator.acquire_one_shot(PROFILE)
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        coordinator.acquire_one_shot(fund.profile_id)
    assert SourceRefreshState.objects.get(pk='policy:fund_refresh').payload['consumed_count'] == 0


def completed(p, coordinator, clock):
    attempt = coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    coordinator._complete(attempt, outcome='OK', feedback=(), wire=clock())
    return attempt


def test_completion_persists_full_debts_history_and_last_success(policy):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    attempt = completed(p, coordinator, clock)
    assert SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id).phase == 'COMPLETED'
    for state in SourceRefreshState.objects.exclude(pk='policy:fund_refresh'):
        assert state.status == 'READY' and state.pending_id is None
        assert state.payload['last_success'] == NOW.isoformat()
        assert state.payload['closed_at'] == NOW.isoformat()
        expected = 5 if state.scope == 'host' else 3600
        assert state.payload['interval_seconds'] == expected
        assert datetime.fromisoformat(state.payload['interval_until']) == NOW + timedelta(seconds=expected)
    with pytest.raises(p.PolicyRejected, match='DEBT'):
        coordinator.acquire_one_shot(PROFILE)
    clock.advance(3600)
    assert coordinator.acquire_one_shot(PROFILE).opportunity_id != attempt.opportunity_id


def test_restart_reanchors_full_monotonic_debt_even_when_wall_deadline_passed(policy):
    p, coordinator, clock, model = policy
    completed(p, coordinator, clock)
    clock.advance(7200)
    fresh = p.SourceCoordinator(clock=clock)
    with pytest.raises(p.PolicyRejected, match='DEBT'):
        fresh.acquire_one_shot(PROFILE)
    clock.advance(3600)
    assert fresh.acquire_one_shot(PROFILE)


def test_wall_forward_cannot_shorten_monotonic_debt_and_backwards_is_rejected(policy):
    p, coordinator, clock, model = policy
    completed(p, coordinator, clock)
    clock.utc += timedelta(hours=3)
    clock.mono += 1
    with pytest.raises(p.PolicyRejected, match='DEBT'):
        coordinator.acquire_one_shot(PROFILE)
    clock.utc -= timedelta(hours=2)
    clock.mono += 1
    with pytest.raises(p.PolicyRejected, match='CLOCK'):
        coordinator.acquire_one_shot(PROFILE)


def test_twelve_real_spent_hour_slots_and_no_thirteenth(policy):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    clock.utc = NOW.replace(hour=0)  #08:00
    for _ in range(12):
        completed(p, coordinator, clock)
        clock.advance(3600)
    assert SourceRefreshAttempt.objects.count() == 12
    assert SourceRefreshState.objects.get(pk='policy:bond_refresh').payload['consumed_count'] == 12
    with pytest.raises(p.PolicyRejected, match='WINDOW'):
        coordinator.acquire_one_shot(PROFILE)


def test_reduced_daily_limit_is_enforced_independently(policy):
    p, coordinator, clock, model = policy
    p.configure_policy('bond_refresh', expected_version=2, max_opportunities_per_day=2)
    for _ in range(2):
        completed(p, coordinator, clock)
        clock.advance(3600)
    with pytest.raises(p.PolicyRejected, match='DAILY'):
        coordinator.acquire_one_shot(PROFILE)


def test_bond_quote_banks_keep_separate_hourly_daily_quota_and_shared_host(policy):
    from pam.api.system_settings import read_settings
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    from pam.market.official_profiles import CHINABOND_ABC_0002, QUOTE_SOURCE_PROFILES

    p, coordinator, clock, _ = policy
    p.configure_policy('bond_refresh', expected_version=2, max_opportunities_per_day=9)
    profiles = [CHINABOND_ABC_0002, *(profile for profile in QUOTE_SOURCE_PROFILES.values()
                                       if profile != CHINABOND_ABC_0002)]

    def complete(profile):
        attempt = coordinator.acquire_one_shot(profile.profile_id)
        coordinator._claim_send(attempt)
        coordinator._complete(attempt, outcome='OK', feedback=(), wire=clock())

    for index, profile in enumerate(profiles):
        if index:
            clock.advance(4)
            with pytest.raises(p.PolicyRejected, match='DEBT'):
                coordinator.acquire_one_shot(profile.profile_id)
            coordinator.wait_for_quote_host(profile.profile_id, sleep=clock.advance)
        complete(profile)

    clock.advance(5)
    with pytest.raises(p.PolicyRejected, match='DEBT'):
        coordinator.acquire_one_shot(PROFILE)
    for _ in range(8):
        clock.advance(3600)
        complete(profiles[0])
    clock.advance(3600)
    with pytest.raises(p.PolicyRejected, match='DAILY'):
        coordinator.acquire_one_shot(PROFILE)
    complete(profiles[-1])

    assert SourceRefreshAttempt.objects.filter(local_hour=9).count() == 6
    assert SourceRefreshAttempt.objects.filter(source_id='SOURCE05').count() == 9
    assert SourceRefreshAttempt.objects.filter(source_id='SOURCE05_CMB').count() == 2
    assert SourceRefreshState.objects.get(pk='host:www.chinabond.com.cn:443').payload['interval_seconds'] == 5
    rows = read_settings()['source_refresh_policies']
    assert {row['policy_id'] for row in rows if row['enabled']} == {'bond_refresh'}
    assert len(rows) == 7


def test_bond_quote_sibling_inflight_blocks_policy_change_and_host(policy):
    from django.db import IntegrityError, connection
    from pam.market.models import SourceRefreshPolicy
    from pam.market.official_profiles import BANK_PROFILES

    p, coordinator, clock, _ = policy
    profile = BANK_PROFILES['ICBC']
    attempt = coordinator.acquire_one_shot(profile.profile_id)
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        p.configure_policy('bond_refresh', expected_version=2, enabled=False)
    with pytest.raises(IntegrityError, match='in-flight attempt'):
        SourceRefreshPolicy.objects.filter(pk='bond_refresh').update(enabled=False, version=3)
    with pytest.raises(IntegrityError, match='bank attempts'), connection.cursor() as cursor:
        cursor.execute("DELETE FROM market_sourcerefreshpolicy WHERE policy_id='bond_refresh'")
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    coordinator._complete(attempt, outcome='OK', feedback=('120',), wire=clock())
    with pytest.raises(IntegrityError, match='Invalid source policy revision'):
        SourceRefreshPolicy.objects.filter(pk='bond_refresh:SOURCE05_ICBC').update(version=2)
    coordinator.wait_for_quote_host(PROFILE, sleep=lambda _: pytest.fail('Cannot wait out Retry-After'))
    clock.advance(5)
    with pytest.raises(p.PolicyRejected, match='DEBT'):
        coordinator.acquire_one_shot(PROFILE)
    p.configure_policy('bond_refresh', expected_version=2, enabled=False)
    clock.advance(120)
    with pytest.raises(p.PolicyRejected, match='DISABLED'):
        coordinator.acquire_one_shot(BANK_PROFILES['BOC'].profile_id)


def test_reserve_commit_ambiguity_never_returns_capability_and_remains_spent(policy, monkeypatch):
    from django.db import connection
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshAttempt
    original = p.run_short_write
    def publish_then_raise(callback):
        original(callback)
        raise OSError('synthetic lost commit acknowledgement')
    monkeypatch.setattr(p, 'run_short_write', publish_then_raise)
    with pytest.raises(p.PolicyRejected, match='PERSISTENCE'):
        coordinator.acquire_one_shot(PROFILE)
    assert connection.connection is None, 'Uncertain connection must be discarded'
    monkeypatch.setattr(p, 'run_short_write', original)
    assert SourceRefreshAttempt.objects.count() == 1
    with pytest.raises(p.PolicyRejected, match='PENDING'):
        p.SourceCoordinator(clock=clock).acquire_one_shot(PROFILE)


@pytest.mark.parametrize('publish', [False, True])
def test_uncertain_completion_exposes_pending_or_complete_debt_never_free_without_debt(policy, monkeypatch, publish):
    from django.db import connection
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    attempt = coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    original = p.run_short_write
    def uncertain(callback):
        if publish:
            original(callback)
        raise OSError('synthetic completion commit uncertainty')
    monkeypatch.setattr(p, 'run_short_write', uncertain)
    with pytest.raises(p.PolicyRejected, match='PERSISTENCE'):
        coordinator._complete(attempt, outcome='OK', feedback=(), wire=clock())
    assert connection.connection is None, 'Uncertain connection must be discarded'
    monkeypatch.setattr(p, 'run_short_write', original)
    state = SourceRefreshState.objects.get(pk='policy:bond_refresh')
    assert state.status == ('READY' if publish else 'PENDING')
    if publish:
        assert state.payload['interval_seconds'] == 3600
    with pytest.raises(p.PolicyRejected, match='DEBT' if publish else 'PENDING'):
        p.SourceCoordinator(clock=clock).acquire_one_shot(PROFILE)


def test_http_date_wall_forward_counterexample_preserves7199_seconds(policy):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    attempt = coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    wire = clock()
    clock.utc += timedelta(hours=3)
    clock.mono += 1
    deadline = (NOW + timedelta(hours=2)).strftime('%a, %d %b %Y %H:%M:%S GMT')
    coordinator._complete(attempt, outcome='OK', feedback=(deadline, '10'), wire=wire)
    for state in SourceRefreshState.objects.exclude(pk='policy:fund_refresh'):
        assert state.payload['retry_seconds'] >= 7199
    with pytest.raises(p.PolicyRejected, match='DEBT'):
        p.SourceCoordinator(clock=clock).acquire_one_shot(PROFILE)


@pytest.mark.parametrize('feedback', [None, ('invalid',), ('-1',), ('999999999999999999999999',), ('1', 'invalid')])
def test_unknown_invalid_overflow_feedback_persistently_blocks(policy, feedback):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    attempt = coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    with pytest.raises(p.PolicyRejected, match='BLOCKED'):
        coordinator._complete(attempt, outcome='NETWORK', feedback=feedback, wire=clock())
    assert SourceRefreshState.objects.get(pk='policy:bond_refresh').status == 'BLOCKED'
    clock.advance(86400)
    with pytest.raises(p.PolicyRejected, match='BLOCKED'):
        p.SourceCoordinator(clock=clock).acquire_one_shot(PROFILE)


@pytest.mark.parametrize('delta', [3600, 86400, 36000 + 0.001])
def test_final_authorization_refuses_boundary_crossing_reserved_attempt(policy, delta):
    p, coordinator, clock, model = policy
    attempt = coordinator.acquire_one_shot(PROFILE)
    claim = coordinator._claim_send(attempt)
    clock.advance(delta)
    with pytest.raises(p.PolicyRejected, match='SLOT'):
        coordinator._authorize(claim, clock())


def test_ready_state_with_outstanding_attempt_is_corrupt_not_a_new_budget(policy):
    p, coordinator, clock, model = policy
    from pam.market.models import SourceRefreshState
    attempt = coordinator.acquire_one_shot(PROFILE)
    SourceRefreshState.objects.filter(pending_id=attempt.opportunity_id).update(status='READY', pending_id=None)
    clock.advance(3600)
    with pytest.raises(p.PolicyRejected, match='STATE'):
        coordinator.acquire_one_shot(PROFILE)


def test_policy_database_guard_prevents_mutating_captured_conditions_while_pending(policy):
    from django.db import DatabaseError
    p, coordinator, clock, model = policy
    coordinator.acquire_one_shot(PROFILE)
    with pytest.raises(DatabaseError):
        model.objects.filter(pk='bond_refresh').update(version=3, enabled=False)


@pytest.mark.parametrize('suffix', [', 0', ' junk', '; ignored', ' GMT'])
def test_retry_after_ambiguous_http_date_must_not_be_partially_parsed(policy, suffix):
    p, coordinator, clock, model = policy
    attempt = coordinator.acquire_one_shot(PROFILE)
    coordinator._claim_send(attempt)
    value = (NOW + timedelta(hours=2)).strftime('%a, %d %b %Y %H:%M:%S GMT') + suffix
    with pytest.raises(p.PolicyRejected, match='BLOCKED'):
        coordinator._complete(attempt, outcome='OK', feedback=(value,), wire=clock())


@pytest.mark.parametrize('scope', ['policy:bond_refresh', 'source:SOURCE05', 'host:www.chinabond.com.cn:443'])
def test_boolean_schema_version_is_corrupt_state(policy, scope):
    from pam.market.models import SourceRefreshState
    p, coordinator, clock, model = policy
    state = SourceRefreshState.objects.get(pk=scope)
    state.payload['schema'] = True
    state.save(update_fields=['payload'])
    with pytest.raises(p.PolicyRejected, match='STATE'):
        coordinator.acquire_one_shot(PROFILE)


def test_every_reserve_claim_and_completion_sql_write_failure_keeps_atomic_state(policy):
    from django.db import connection
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    p, coordinator, clock, model = policy
    attempt = None
    for phase in ['reserve', 'claim', 'completion']:
        for fail_at in range(1, 20):
            writes = 0
            injected = False
            def fault(execute, sql, params, many, context):
                nonlocal writes, injected
                if sql.lstrip().upper().startswith(('INSERT ', 'UPDATE ')) and 'market_sourcerefresh' in sql.lower():
                    writes += 1
                    if writes == fail_at:
                        injected = True
                        raise OSError('Synthetic disk-full/IOERR at one SQL write')
                return execute(sql, params, many, context)
            try:
                with connection.execute_wrapper(fault):
                    if phase == 'reserve':
                        result = coordinator.acquire_one_shot(PROFILE)
                    elif phase == 'claim':
                        result = coordinator._claim_send(attempt)
                    else:
                        result = coordinator._complete(attempt, outcome='OK', feedback=(), wire=clock())
            except p.PolicyRejected as error:
                assert injected and str(error) == 'PERSISTENCE'
                assert connection.connection is None
                states = list(SourceRefreshState.objects.exclude(pk='policy:fund_refresh'))
                if phase == 'reserve':
                    assert not SourceRefreshAttempt.objects.exists()
                    assert all(s.status == 'READY' for s in states)
                else:
                    assert all(s.status == 'PENDING' and s.pending_id == attempt.opportunity_id for s in states)
                    assert SourceRefreshAttempt.objects.get().phase == ('RESERVED' if phase == 'claim' else 'CLAIMED')
                continue
            assert not injected and writes == fail_at - 1 and writes >= 4
            if phase == 'reserve':
                attempt = result
            break
        else:
            pytest.fail('SQL failure matrix did not reach a healthy transaction')
    assert SourceRefreshAttempt.objects.get().phase == 'COMPLETED'
    for state in SourceRefreshState.objects.exclude(pk='policy:fund_refresh'):
        assert state.status == 'READY' and state.payload['interval_seconds'] >= 5


def test_rollback_failure_discards_connection_and_fresh_reader_sees_no_partial_reserve(policy, monkeypatch):
    from django.db import connection, OperationalError
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    p, coordinator, clock, model = policy
    original_save = p._save
    def save_then_fail(state):
        original_save(state)
        raise OSError('Synthetic interrupted reserve')
    def rollback_fails():
        raise OperationalError('Synthetic rollback IOERR')
    with monkeypatch.context() as patch:
        patch.setattr(p, '_save', save_then_fail)
        patch.setattr(connection, '_rollback', rollback_fails)
        with pytest.raises(p.PolicyRejected, match='PERSISTENCE'):
            coordinator.acquire_one_shot(PROFILE)
        assert connection.connection is None
    assert not SourceRefreshAttempt.objects.exists()
    assert all(s.status == 'READY' and s.pending_id is None for s in SourceRefreshState.objects.all())
