from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
import json

import pytest


def response(day='2026-11-27', price='6.7075'):
    return {'data': {'lastDate': f'{day} 9:15'}, 'records': [
        {'vrtEName': 'EUR/CNY', 'price': '7.3319'}, {'vrtEName': 'USD/CNY', 'price': price}]}


def test_cfets_parser_and_exact_conversion():
    from pam.market.fx_rates import parse_cfets_midpoint, convert_minor_to_cny

    quote = parse_cfets_midpoint(response())
    assert quote.as_of_date == date(2026, 11, 27)
    assert quote.rate == Decimal('6.7075')
    assert quote.published_at == '2026-11-27 9:15'
    with localcontext() as ctx:
        ctx.prec = 3
        assert convert_minor_to_cny(10_000_000_000_000_000_001, 'USD', Decimal('6.5')) == 65_000_000_000_000_000_007
    assert convert_minor_to_cny(1, 'USD', Decimal('6.5')) == 7
    assert convert_minor_to_cny(123, 'CNY', None) == 123


@pytest.mark.parametrize('value', [response(price='NaN'), response(price=6.7075),
    response(day='2026-02-30'), {'data': {'lastDate': '2026-11-27 9:15'}, 'records': []}])
def test_invalid_cfets_response(value):
    from pam.market.fx_rates import parse_cfets_midpoint

    with pytest.raises(ValueError):
        parse_cfets_midpoint(value)


def test_fx_lane_beijing_slots_are_independent():
    from pam.jobs.collection_schedule import deadline, slots

    day = date(2026, 11, 27)
    primary, retry = slots('fx-rate', day)
    assert primary == datetime(2026, 11, 27, 1, 30, tzinfo=timezone.utc)
    assert retry == datetime(2026, 11, 27, 2, tzinfo=timezone.utc)
    assert deadline('fx-rate', primary, retry) < retry
    assert slots('fx-rate', date(2026, 11, 28)) == ()


def test_cfets_keeps_immutable_evidence_and_weekend_fallback(strategy_disk, tmp_path):
    from pam.api.collection_lane_health import read_lanes
    from pam.core.errors import ImmutableRecord
    from pam.jobs.formal_collection_scope import FormalMarketProfile
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market.evidence import BodyStore
    from pam.market.fx_rates import SOURCE_URL, captured_fx_rate, collect_fx_rate, latest_fx_rate, retry_is_due
    from pam.market.models import Observation, RawMarketEvidence

    day = date(2026, 11, 27)
    slot = datetime(2026, 11, 27, 1, 30, tzinfo=timezone.utc)
    store = BodyStore(tmp_path / 'cfets-evidence')
    assert retry_is_due(slot)
    requests = []

    def wire(key, url):
        requests.append((key, url))
        return dict(status=200, body=json.dumps(response()).encode(), mime='application/json; charset=utf-8')

    options = dict(day=day, guard=lambda: None, write_guard=lambda: None, transport=wire, clock=lambda: slot)
    assert collect_fx_rate(store, **options) == (day, True)
    assert collect_fx_rate(store, **options) == (day, False)
    assert not retry_is_due(slot)
    assert retry_is_due(datetime(2026, 11, 30, 2, tzinfo=timezone.utc))
    assert requests == [('USD/CNY', SOURCE_URL)] * 2
    evidence = RawMarketEvidence.objects.get(source__identifier='cfets-usd-cny-midpoint')
    assert json.loads(store.read(evidence.body_id)) == response()
    record = Observation.objects.get(evidence=evidence)
    with pytest.raises(ImmutableRecord):
        record.save()
    assert captured_fx_rate(day, captured_by=min(record.created_at, slot) - timedelta(microseconds=1)) is None
    assert captured_fx_rate(day, captured_by=max(record.created_at, slot))['observation_id'] == str(record.pk)
    assert latest_fx_rate(as_of=date(2026, 11, 26)) is None
    assert latest_fx_rate(as_of=day)['stale'] is False
    assert latest_fx_rate(as_of=date(2026, 11, 28)) == dict(pair='USD/CNY', rate='6.7075',
        published_at='2026-11-27 9:15', as_of_date='2026-11-27', stale=True)
    definition = JobDefinition.objects.create(job_key='fx-rate-refresh', handler_key='fx-rate-refresh',
        start_at=slot, interval_seconds=86400)
    finished = max(slot, record.created_at) + timedelta(seconds=1)
    JobRun.objects.create(definition=definition, scheduled_slot=slot, status='SUCCEEDED',
        config_version=1, started_at=record.created_at - timedelta(seconds=1), finished_at=finished)
    profile = FormalMarketProfile(slot, tmp_path, fx_enabled=True)
    assert 'fx-rate-refresh' in profile.job_keys
    row, = read_lanes(profile, at=finished, active_from=slot, reports={}, job_lanes={'fx-rate-refresh': 'fx-rate'})
    assert (row['lane'], row['status'], row['business_date']) == ('fx-rate', 'CHANGED', day.isoformat())


def test_cfets_transport_pins_endpoint_and_referer(monkeypatch):
    from pam.market import daily_reference_runtime, fx_rates

    monkeypatch.setattr(daily_reference_runtime, 'BoundedReferenceTransport', lambda **kwargs: kwargs)
    transport = fx_rates._transport(lambda: None)
    spec = transport['spec_for']('USD/CNY')
    assert f'https://{spec.host}{spec.paths[0]}' == fx_rates.SOURCE_URL
    assert transport['referer_for']('USD/CNY') == 'https://www.chinamoney.com.cn/chinese/bkccpr/'


def test_dispatch_retries_only_when_current_rate_has_not_been_collected(strategy_disk, monkeypatch):
    from pam.jobs.collection_worker import IndependentSchedulerRuntime
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market import fx_rates

    retry = datetime(2026, 11, 27, 2, tzinfo=timezone.utc)
    key = 'fx-rate-refresh'
    definition = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=retry,
        interval_seconds=86400, next_slot=retry)
    runtime = IndependentSchedulerRuntime(object(), handlers={})
    runtime.guard = lambda: None
    runtime._worker_command = lambda: ['test-worker']
    runtime.token = acquire('fx-test')
    runtime.due[key] = retry
    launched = []
    monkeypatch.setattr(runtime.supervisor, 'launch', lambda *args, **kwargs: launched.append(args[0]) or True)
    monkeypatch.setattr(fx_rates, 'retry_is_due', lambda slot: False)
    assert runtime.dispatch_due(retry) == ()
    assert not launched and not JobRun.objects.filter(definition=definition).exists()
    definition.refresh_from_db()
    assert definition.next_slot == datetime(2026, 11, 30, 1, 30, tzinfo=timezone.utc)
    following_retry = datetime(2026, 11, 30, 2, tzinfo=timezone.utc)
    definition.next_slot = runtime.due[key] = following_retry
    definition.save(update_fields=['next_slot'])
    monkeypatch.setattr(fx_rates, 'retry_is_due', lambda slot: True)
    assert runtime.dispatch_due(following_retry) == ('fx-rate',)
    assert launched == ['fx-rate'] and JobRun.objects.get(definition=definition).scheduled_slot == following_retry
