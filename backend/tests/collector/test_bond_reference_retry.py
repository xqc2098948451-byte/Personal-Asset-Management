"""Bounded missing-reference retry; original attempts and normal hours survive."""
from datetime import datetime,timedelta,timezone
import pytest
from tests.collector.test_retention_foundation import env,market_template
from tests.collector.test_bond_reference import raw


def test_failed_unpublished_code_has_one_later_hour_retry_without_erasing_attempts(env):
    from pam.market.bond_reference import ReferenceHTTP
    from pam.market.source_policy import ClockSample,SourceCoordinator
    from pam.market.models import SourceRefreshAttempt
    sample=ClockSample(datetime(2026,11,1,1,tzinfo=timezone.utc),1000.0)
    def sleep(seconds):
        nonlocal sample
        sample=ClockSample(sample.utc+timedelta(seconds=seconds),sample.mono+seconds)
    def exchange(code,guard,mark_sent):
        guard();mark_sent();return 200,raw(code),'application/json',(),sample.utc
    client=ReferenceHTTP(guard=lambda:None,coordinator=SourceCoordinator(clock=lambda:sample),exchange=exchange,sleep=sleep,monotonic=lambda:sample.mono)
    client.fetch('250003')  # HTTP success is deliberately not a stored reference.
    assert not client.eligible('250003')
    sample=ClockSample(sample.utc+timedelta(seconds=3601),sample.mono+3601)
    client.ready();assert client.eligible('250003')
    client.fetch('250003')
    sample=ClockSample(sample.utc+timedelta(seconds=3601),sample.mono+3601)
    client.ready();assert not client.eligible('250003')
    assert SourceRefreshAttempt.objects.filter(policy_id='bond_reference_250003').count()==2


def test_exact_repair_window_allows_only_bound_reference_policy_and_expires(env):
    from pam.market.bond_reference import register_reference_policy
    from pam.market.source_policy import ClockSample,SourceCoordinator,_policy
    start=datetime(2026,11,1,12,tzinfo=timezone.utc)
    permit=dict(operation_id='11111111-1111-4111-8111-111111111111',codes=['250003'],starts_at=start,expires_at=start+timedelta(minutes=10))
    register_reference_policy('250003');register_reference_policy('180027')
    sample=ClockSample(start,1000.0)
    assert SourceCoordinator(clock=lambda:sample)._time_conditions(_policy('bond_reference_250003'),sample)=='WINDOW'
    coordinator=SourceCoordinator(clock=lambda:sample,approved_repair=permit)
    assert coordinator._time_conditions(_policy('bond_reference_250003'),sample)is None
    assert coordinator._time_conditions(_policy('bond_reference_180027'),sample)=='REPAIR_SCOPE'
    assert coordinator._time_conditions(_policy('bond_refresh'),sample)=='REPAIR_SCOPE'
    later=ClockSample(start+timedelta(minutes=11),1660.0)
    assert coordinator._time_conditions(_policy('bond_reference_250003'),later)=='WINDOW'


@pytest.mark.parametrize('delta',[dict(codes=['250003']*4),dict(codes=['x']),dict(expires_at=datetime(2026,11,2,tzinfo=timezone.utc))])
def test_repair_window_is_small_explicit_and_cannot_expand_normal_source(delta):
    from pam.market.source_policy import SourceCoordinator
    start=datetime(2026,11,1,12,tzinfo=timezone.utc)
    permit=dict(operation_id='11111111-1111-4111-8111-111111111111',codes=['250003'],starts_at=start,expires_at=start+timedelta(minutes=10));permit.update(delta)
    with pytest.raises(ValueError):SourceCoordinator(approved_repair=permit)


def test_repair_window_is_rechecked_immediately_before_wire(env):
    from pam.market.bond_reference import ReferenceHTTP
    from pam.market.source_policy import ClockSample,SourceCoordinator,PolicyRejected
    start=datetime(2026,11,1,12,tzinfo=timezone.utc);sample=ClockSample(start,1000.0);sent=[]
    permit=dict(operation_id='11111111-1111-4111-8111-111111111111',codes=['250003'],starts_at=start,expires_at=start+timedelta(seconds=30))
    def sleep(seconds):
        nonlocal sample
        sample=ClockSample(sample.utc+timedelta(seconds=seconds),sample.mono+seconds)
    def exchange(code,guard,mark_sent):
        sleep(31);guard();mark_sent();sent.append(code)
        return 200,raw(code),'application/json',(),sample.utc
    client=ReferenceHTTP(guard=lambda:None,coordinator=SourceCoordinator(clock=lambda:sample,approved_repair=permit),exchange=exchange,sleep=sleep,monotonic=lambda:sample.mono)
    with pytest.raises(PolicyRejected,match='SLOT'):client.fetch('250003')
    assert sent==[]


def test_old_one_attempt_policy_moves_forward_without_erasing_history(env):
    from pam.market.bond_reference import register_reference_policy
    from pam.market.models import SourceRefreshPolicy,SourceRefreshState
    from pam.market.source_policy import initial_payload
    SourceRefreshPolicy.objects.create(policy_id='bond_reference_250003',version=1,enabled=True,timezone='Asia/Shanghai',active_start='08:00:00',active_end='19:00:00',min_interval_seconds=3600,max_opportunities_per_day=1)
    payload=initial_payload()
    SourceRefreshState.objects.create(key='policy:bond_reference_250003',scope='policy',identifier='bond_reference_250003',payload=payload)
    register_reference_policy('250003')
    policy=SourceRefreshPolicy.objects.get(pk='bond_reference_250003')
    assert(policy.version,policy.max_opportunities_per_day)==(2,2)
    assert SourceRefreshState.objects.get(pk='policy:bond_reference_250003').payload==payload


def test_repair_of_prior_failed_response_has_short_explicit_code_floor_but_keeps_server_backoff(env):
    from pam.market.bond_reference import ReferenceHTTP
    from pam.market.source_policy import ClockSample,SourceCoordinator,_policy,_state
    sample=ClockSample(datetime(2026,11,1,1,tzinfo=timezone.utc),1000.0)
    def sleep(seconds):
        nonlocal sample
        sample=ClockSample(sample.utc+timedelta(seconds=seconds),sample.mono+seconds)
    def exchange(code,guard,mark_sent):
        guard();mark_sent();return 200,raw(code),'application/json',(),sample.utc
    ReferenceHTTP(guard=lambda:None,coordinator=SourceCoordinator(clock=lambda:sample),exchange=exchange,sleep=sleep,monotonic=lambda:sample.mono).fetch('250003')
    start=datetime(2026,11,1,12,tzinfo=timezone.utc);sample=ClockSample(start,40600.0)
    permit=dict(operation_id='11111111-1111-4111-8111-111111111111',codes=['250003'],starts_at=start,expires_at=start+timedelta(minutes=10))
    coordinator=SourceCoordinator(clock=lambda:sample,approved_repair=permit)
    client=ReferenceHTTP(guard=lambda:None,coordinator=coordinator,exchange=exchange,sleep=sleep,monotonic=lambda:sample.mono)
    client.ready();assert not client.eligible('250003')  # Prime conservative code anchors.
    sleep(5);assert client.eligible('250003')
    client.fetch('250003')
    # Server backoff never inherits the repair exception for internal code cooldown.
    state=_state('source','SOURCE06_REFERENCE_250003');state.payload['retry_seconds']=120
    _,mono=SourceCoordinator(clock=lambda:sample,approved_repair=permit)._debts(state,_policy('bond_reference_250003'),sample)
    assert mono>=sample.mono+120
