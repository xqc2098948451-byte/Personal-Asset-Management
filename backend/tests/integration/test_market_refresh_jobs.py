"""WU020 handlers over admitted contracts, synthetic clients and packaged artifacts."""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import socket

import httpx
import pytest
from django.db import connection

from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_fund_nav import Client, NOW, html


@pytest.fixture(autouse=True)
def no_external_source(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Real source network is forbidden')
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


def api(env, **kwargs):
    from pam.jobs.market_refresh import MarketRefreshJobs, register_market_jobs
    from pam.jobs.scheduler import set_setting
    set_setting('wu020-runtime', {'contract': 'WU020_V1'})
    definitions = register_market_jobs(start_at=NOW, version_bindings={'wu020-runtime': 1})
    return MarketRefreshJobs(env['store'], env['owners'], clock=lambda: NOW, **kwargs), definitions


def execute(jobs, definitions, key, *, config=None, slot=None):
    from pam.jobs.lease import acquire
    from pam.jobs.scheduler import begin_run, finish_run
    definition = definitions[key]
    definition.refresh_from_db()
    if not definition.enabled or (config is not None and config != definition.config):
        definition.config_version += 1
    definition.enabled = True  # Isolated test DB only; never a production registration.
    if config is not None:
        definition.config = config
    definition.save(update_fields=['enabled', 'config', 'config_version'])
    context = begin_run(definition.pk, slot or NOW, acquire('fixture-refresh', ttl_seconds=300))
    try:
        outcome = jobs.handlers()[key](context)
        finish_run(context, succeeded=outcome.complete, latest_source_as_of=outcome.latest_source_as_of,
            last_success_data_date=outcome.last_success_data_date)
        return context, outcome
    except Exception as error:
        from pam.jobs.health import StorageHealth
        from pam.jobs.lease import release
        try:
            finish_run(context, succeeded=False, error_category=StorageHealth().classify(error))
        finally:
            release(context.token)
        raise


def test_registration_is_disabled_idempotent_and_mismatch_fails_closed(env):
    from pam.jobs.market_refresh import register_market_jobs
    from pam.jobs.models import JobDefinition, JobRun
    jobs, definitions = api(env)
    assert set(definitions) == {'market-reference-refresh', 'fund-nav-refresh', 'fund-universe-refresh',
        'purchase-constraint-refresh', 'bond-quote-refresh', 'bond-contract-refresh',
        'freshness-evaluation', 'market-data-retention'}
    assert JobDefinition.objects.count() == 8 and not JobDefinition.objects.filter(enabled=True).exists()
    assert not JobRun.objects.exists()
    again = register_market_jobs(start_at=NOW, version_bindings={'wu020-runtime': 1})
    assert {k:v.pk for k,v in definitions.items()} == {k:v.pk for k,v in again.items()}
    definitions['fund-nav-refresh'].config_version = 2
    definitions['fund-nav-refresh'].save()
    with pytest.raises(ValueError):
        register_market_jobs(start_at=NOW, version_bindings={'wu020-runtime': 1})
    assert JobDefinition.objects.get(pk=definitions['fund-nav-refresh'].pk).config_version == 2


def test_registration_and_handler_construction_cannot_start_scheduler_or_thread(env, monkeypatch):
    import threading
    from pam.jobs.scheduler import SchedulerRuntime
    from apscheduler.schedulers.blocking import BlockingScheduler
    def forbidden(*args, **kwargs):
        pytest.fail('Registration/handler construction activated background execution')
    monkeypatch.setattr(threading.Thread, 'start', forbidden)
    monkeypatch.setattr(SchedulerRuntime, 'run', forbidden)
    monkeypatch.setattr(BlockingScheduler, 'start', forbidden)
    jobs, definitions = api(env)
    assert len(jobs.handlers()) == len(definitions) == 8


def test_nav_fetch_is_outside_transaction_same_date_is_preserved_and_calendar_unknown(env):
    from pam.jobs.models import JobRun
    class CheckedClient(Client):
        def get(self, identifier, path):
            assert not connection.in_atomic_block
            return super().get(identifier, path)
    client = CheckedClient()
    jobs, definitions = api(env, nav_client=client)
    context, outcome = execute(jobs, definitions, 'fund-nav-refresh', config={'codes': ['000307']})
    assert outcome.complete and outcome.last_success_data_date.isoformat() == '2026-10-12'
    assert JobRun.objects.get(pk=context.ref.run_id).result['accepted'] == 1
    row = env['m'].Observation.objects.get(kind='nav')
    assert row.as_of_date.isoformat() == '2026-10-12'
    assert jobs.nav.current('000307', now=NOW).reason == 'CALENDAR_UNKNOWN'
    from pam.jobs.lease import release
    release(context.token)
    execute(jobs, definitions, 'fund-nav-refresh', slot=NOW+timedelta(hours=1), config={'codes':['000307']})
    assert env['m'].Observation.objects.filter(kind='nav').count() == 1
    assert row.as_of_date.isoformat() == '2026-10-12'
    assert len(client.calls) == 2


@pytest.mark.parametrize('failure,category', [(httpx.TimeoutException('synthetic timeout'), 'SOURCE_TIMEOUT'),
    (ValueError('synthetic schema rejection'), 'SOURCE_SCHEMA'),
    (PermissionError('synthetic permission'), 'SOURCE_PERMISSION'),
    (httpx.HTTPStatusError('synthetic 429', request=httpx.Request('GET', 'https://fixture.invalid/'),
        response=httpx.Response(429)), 'SOURCE_HTTP_429')])
def test_failed_nav_job_preserves_last_accepted_value_date_and_success_date(env, failure, category):
    from pam.jobs.lease import release
    from pam.jobs.models import JobRun
    client = Client()
    jobs, definitions = api(env, nav_client=client)
    context, _ = execute(jobs, definitions, 'fund-nav-refresh', config={'codes':['000307']})
    release(context.token)
    row = env['m'].Observation.objects.get(kind='nav')
    before = (row.pk, row.as_of_date, row.payload_hash)
    definition = definitions['fund-nav-refresh']
    definition.refresh_from_db()
    old_success = definition.last_success_data_date
    client.failure = failure
    with pytest.raises(Exception):
        execute(jobs, definitions, 'fund-nav-refresh', slot=NOW+timedelta(hours=1), config={'codes':['000307']})
    row.refresh_from_db(); definition.refresh_from_db()
    assert (row.pk, row.as_of_date, row.payload_hash) == before
    assert definition.last_success_data_date == old_success
    failed = JobRun.objects.order_by('-scheduled_slot').first()
    assert failed.status == 'FAILED' and failed.error_category == category


def test_packaged_universe_and_constraints_publish_exact_complete_scope(env):
    from collections import Counter
    from pam.jobs.lease import release
    jobs, definitions = api(env)
    jobs.clock = lambda: NOW + timedelta(days=7)  # Accepted SOURCE02/04 artifacts postdate the NAV fixture.
    from pam.market.adapters.fund_universe import load_packaged
    jobs.universe.publish(load_packaged(), reader=jobs.reader, created_at=jobs.clock())
    snapshot = jobs.universe.current()
    assert snapshot.members.count() == 79
    assert snapshot.members.values('parent_code').distinct().count() == 23
    assert Counter(snapshot.members.values_list('business_state', flat=True)) == {
        'CURRENTLY_AVAILABLE':29, 'TEMPORARY_CURRENT_EXCLUSION':48, 'INELIGIBLE':2}
    execute(jobs, definitions, 'purchase-constraint-refresh')
    assert env['m'].PurchaseConstraintObservation.objects.count() == 79
    assert jobs.constraints.current().upstream_manifest_hash == snapshot.manifest_hash


def test_unadmitted_reference_and_conditional_fx_are_explicit_skips(env):
    from pam.jobs.models import JobRun
    jobs, definitions = api(env)
    context, outcome = execute(jobs, definitions, 'market-reference-refresh')
    assert outcome.complete and outcome.last_success_data_date is None
    run = JobRun.objects.get(pk=context.ref.run_id)
    assert run.checkpoint['reason'] == 'SKIPPED_SOURCE_NOT_ADMITTED'


def test_direct_sales_refresh_is_owner_disabled_without_creating_qualification_facts(env):
    from pam.jobs.models import JobRun
    jobs,definitions=api(env)
    context,outcome=execute(jobs,definitions,'fund-universe-refresh')
    assert outcome.complete
    assert jobs.universe.current() is None
    run=JobRun.objects.get(pk=context.ref.run_id)
    assert run.checkpoint['reason']=='OWNER_DISABLED_DIRECT_SALES_COLLECTION'
    assert run.result['accepted'] == 0 and run.result['skipped'] == 1
    assert not env['m'].Observation.objects.exists()


def test_quote_job_uses_exact_adapter_publisher_mapping_and_failed_refresh_keeps_current(env, monkeypatch):
    from tests.integration.test_wu017_bond_quotes import admitted, DAY
    from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter, ChinaBondAdapterRejected
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.jobs.lease import release
    from pam.jobs.models import JobRun
    candidate, binding = admitted(env, newissue=True)
    adapter = ChinaBondABCAdapter(GenericOfficialSourceTransport(object()), env['store'])
    calls = []
    def fetch(*, quotation_date):
        assert not connection.in_atomic_block and quotation_date == DAY.isoformat()
        calls.append(quotation_date)
        return candidate
    monkeypatch.setattr(adapter, 'fetch', fetch)
    jobs, definitions = api(env, quote_adapter=adapter, date_binding_provider=lambda c: binding)
    context, outcome = execute(jobs, definitions, 'bond-quote-refresh', config={'quotation_date': DAY.isoformat()})
    assert outcome.last_success_data_date == DAY
    assert JobRun.objects.get(pk=context.ref.run_id).result['accepted'] == 2
    current = list(env['m'].BondQuoteCurrent.objects.select_related('quote__snapshot').order_by('side'))
    assert [(p.side, p.quote.price) for p in current] == [('CLIENT_BUY', '101.25'), ('CLIENT_SELL', '99.125')]
    assert all(p.quote.ytm_status == 'NOT_EVALUATED' for p in current)
    from pam.market.retention import OwnerRegistry
    from pam.jobs.market_refresh import MarketRefreshJobs
    fresh_owners = OwnerRegistry()
    fresh_owners.register('test-owner', lambda reference: False)
    restarted = MarketRefreshJobs(env['store'], fresh_owners, clock=lambda: NOW)
    protected = restarted.retention.service.body_candidate(candidate.raw_sha256, NOW+timedelta(days=2000))
    assert not protected.eligible and protected.reason != 'UNKNOWN_OWNER'
    before = [(p.pk, p.quote_id, p.quote.price, p.quote.snapshot.quote_date) for p in current]
    # Same invocation/checkpoint must not re-fetch or re-publish.
    from pam.jobs.scheduler import RunUnavailable
    with pytest.raises(RunUnavailable):
        jobs.bond_quotes(context)
    assert len(calls) == 1
    release(context.token)
    def fail(**kwargs):
        raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_FAILED')
    monkeypatch.setattr(adapter, 'fetch', fail)
    from pam.jobs.market_refresh import MarketJobFailure
    with pytest.raises(MarketJobFailure):
        execute(jobs, definitions, 'bond-quote-refresh', slot=NOW+timedelta(hours=1))
    after = list(env['m'].BondQuoteCurrent.objects.select_related('quote__snapshot').order_by('side'))
    assert [(p.pk, p.quote_id, p.quote.price, p.quote.snapshot.quote_date) for p in after] == before
    assert env['m'].BondQuoteRefreshState.objects.get().outcome == 'FETCH_FAILED_NO_NEW_QUOTE'
    assert JobRun.objects.order_by('-scheduled_slot').first().error_category == 'SOURCE_ADAPTER_REJECTED'
    assert not env['m'].Observation.objects.exists()


def test_quote_without_independent_date_binding_skips_before_request(env):
    jobs, definitions = api(env)
    context, outcome = execute(jobs, definitions, 'bond-quote-refresh')
    from pam.jobs.models import JobRun
    assert outcome.complete and outcome.last_success_data_date is None
    assert JobRun.objects.get(pk=context.ref.run_id).checkpoint['reason'] == 'ACCEPTED_QUOTE_INPUT_UNAVAILABLE'


def test_contract_job_uses_existing_dated_adapter_without_quote_endpoint(env):
    from tests.collector.test_bond_contracts import DOCUMENTS, body
    from pam.market.http import PublicResponse
    contract = next(iter(DOCUMENTS.values()))
    calls = []
    class LocalClient:
        def get(self, identifier, path):
            assert not connection.in_atomic_block
            assert identifier == contract.spec.identifier and path == contract.spec.paths[0]
            calls.append((identifier, path))
            return PublicResponse(body(contract), {'content-type':'text/html'}, contract.url, NOW)
    jobs, definitions = api(env, contract_client=LocalClient())
    jobs.contracts.enrich_codes([contract.code], protected_codes=[], origin='PROTECTED',
        reference='fixture-holding', as_of=NOW.date(), collect=False)
    context, outcome = execute(jobs, definitions, 'bond-contract-refresh')
    assert outcome.complete and calls == [(contract.spec.identifier, contract.spec.paths[0])]
    assert env['m'].BondInstrumentRevision.objects.count() == 1
    assert not env['m'].BondQuoteSnapshot.objects.exists()
    from pam.jobs.models import JobRun
    assert JobRun.objects.get(pk=context.ref.run_id).result['accepted'] == 1


@pytest.mark.parametrize('invalidated', ['fence', 'version'])
def test_nav_context_invalidated_during_fetch_never_publishes_business_data(env, invalidated):
    from pam.jobs.models import SchedulerLease
    from pam.jobs.scheduler import set_setting
    class InvalidatingClient(Client):
        def get(self, identifier, path):
            response = super().get(identifier, path)
            if invalidated == 'fence':
                from django.utils import timezone
                SchedulerLease.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
            else:
                set_setting('wu020-runtime', {'contract':'changed'}, expected_version=1)
            return response
    jobs, definitions = api(env, nav_client=InvalidatingClient())
    from pam.jobs.lease import FenceLost
    from pam.jobs.scheduler import VersionChanged
    with pytest.raises(FenceLost if invalidated == 'fence' else VersionChanged):
        execute(jobs, definitions, 'fund-nav-refresh', config={'codes':['000307']})
    assert not env['m'].Observation.objects.exists()
    assert not env['m'].FundMetadataRevision.objects.exists()


def test_freshness_evaluation_leaves_fact_date_payload_and_identity_unchanged(env):
    from tests.collector.test_retention_foundation import add
    row = add(env)
    before = (row.pk, row.as_of_date, row.payload_hash)
    jobs, definitions = api(env)
    context, outcome = execute(jobs, definitions, 'freshness-evaluation')
    row.refresh_from_db()
    assert outcome.complete and outcome.last_success_data_date is None
    assert (row.pk, row.as_of_date, row.payload_hash) == before
    assert env['m'].Observation.objects.count() == 1


def test_partial_nav_retry_skips_already_committed_independent_batch(env):
    from pam.jobs.models import JobRun
    client = Client()  # Valid only for 000307; the other exact share is rejected.
    jobs, definitions = api(env, nav_client=client)
    config = {'codes':['000307', '020602']}
    for attempt, expected_calls in [(1, 2), (2, 3)]:
        with pytest.raises(Exception):
            execute(jobs, definitions, 'fund-nav-refresh', config=config)
        run = JobRun.objects.get()
        assert run.attempt == attempt and run.status == 'FAILED'
        assert run.result['accepted'] == 1 and run.last_success_data_date is None
        assert len(client.calls) == expected_calls
    assert env['m'].Observation.objects.filter(kind='nav').count() == 1


def test_job_publication_callback_cannot_execute_without_root_transaction(env):
    from pam.market.adapters.fund_nav import FundNAVAdapter
    adapter = FundNAVAdapter(env['store'], env['owners'], client=Client())
    with pytest.raises(ValueError, match='transaction'):
        adapter.refresh('000307', now=NOW, _commit=lambda operation, **kwargs: operation())
    assert not env['m'].Observation.objects.exists()


def test_quote_adapter_failure_records_fenced_refresh_failure_category(env, monkeypatch):
    from pam.market.registry import source05_raw_evidence_spec
    from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter, ChinaBondAdapterRejected
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.jobs.models import JobRun
    spec = source05_raw_evidence_spec()
    env['m'].MarketSource.objects.create(identifier=spec['identifier'], version=spec['version'], spec=spec)
    adapter = ChinaBondABCAdapter(GenericOfficialSourceTransport(object()), env['store'])
    def fail(**kwargs):
        raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_FAILED')
    monkeypatch.setattr(adapter, 'fetch', fail)
    jobs, definitions = api(env, quote_adapter=adapter, date_binding_provider=lambda c: None)
    with pytest.raises(MarketJobFailure):
        execute(jobs, definitions, 'bond-quote-refresh', config={'quotation_date':'2026-10-12'})
    assert env['m'].BondQuoteRefreshState.objects.get().outcome == 'FETCH_FAILED_NO_NEW_QUOTE'
    run = JobRun.objects.get()
    assert run.status == 'FAILED' and run.error_category == 'SOURCE_ADAPTER_REJECTED'
    # An adapter failure produced no typed candidate. Attempt failure is recorded
    # by JobAttempt/refresh state, rather than inventing a rejected business row.
    assert run.result['accepted'] == run.result['rejected'] == run.result['candidates'] == 0
    assert not env['m'].BondQuoteCurrent.objects.exists()


def test_conflicted_nav_run_and_retry_never_claim_success(env):
    from pam.jobs.lease import release
    from pam.jobs.models import JobRun
    client = Client()
    jobs, definitions = api(env, nav_client=client)
    first, _ = execute(jobs, definitions, 'fund-nav-refresh', config={'codes':['000307']})
    release(first.token)
    client.body = html(unit='1.3')
    slot = NOW+timedelta(hours=1)
    for attempt in (1, 2):
        with pytest.raises(Exception):
            execute(jobs, definitions, 'fund-nav-refresh', slot=slot)
        run = JobRun.objects.get(scheduled_slot=slot)
        assert run.status == 'FAILED' and run.error_category == 'SOURCE_CONFLICT'
        assert run.attempt == attempt
    assert len(client.calls) == 2  # A retry only rechecks the committed conflict.


def test_incomplete_offline_candidates_preserve_both_complete_publications(env, monkeypatch):
    from pam.jobs import market_refresh
    from pam.jobs.lease import release
    from pam.jobs.models import SchedulerLease
    jobs, definitions = api(env)
    jobs.clock = lambda: NOW+timedelta(days=7)
    from pam.market.adapters.fund_universe import load_packaged
    jobs.universe.publish(load_packaged(), reader=jobs.reader, created_at=jobs.clock())
    context, _ = execute(jobs, definitions, 'purchase-constraint-refresh')
    release(context.token)
    snapshot = jobs.universe.current()
    constraints = jobs.constraints.current()
    complete_u = market_refresh.universe_candidate()
    complete_c = market_refresh.constraint_candidate()
    monkeypatch.setattr(market_refresh, 'universe_candidate', lambda: replace(complete_u, members=complete_u.members[:-1]))
    monkeypatch.setattr(market_refresh, 'constraint_candidate', lambda: replace(complete_c, facts=complete_c.facts[:-1]))
    context, outcome = execute(jobs, definitions, 'fund-universe-refresh', slot=NOW+timedelta(hours=1))
    assert outcome.complete  # Disabled even when a changed legacy candidate is offered.
    release(context.token)
    with pytest.raises(ValueError):
        execute(jobs, definitions, 'purchase-constraint-refresh', slot=NOW+timedelta(hours=1))
    assert jobs.universe.current().pk == snapshot.pk
    assert jobs.constraints.current().manifest_hash == constraints.manifest_hash
    assert env['m'].PurchaseConstraintObservation.objects.count() == 79


def test_quote_failed_attempt_can_retry_successfully_without_recounting_failure_as_data(env, monkeypatch):
    from tests.integration.test_wu017_bond_quotes import admitted, DAY
    from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter, ChinaBondAdapterRejected
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.jobs.models import JobRun
    from pam.jobs.market_refresh import MarketJobFailure
    candidate, binding = admitted(env)
    adapter = ChinaBondABCAdapter(GenericOfficialSourceTransport(object()), env['store'])
    calls = []
    def fetch(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_FAILED')
        return candidate
    monkeypatch.setattr(adapter, 'fetch', fetch)
    jobs, definitions = api(env, quote_adapter=adapter, date_binding_provider=lambda c: binding)
    with pytest.raises(MarketJobFailure):
        execute(jobs, definitions, 'bond-quote-refresh', config={'quotation_date':DAY.isoformat()})
    execute(jobs, definitions, 'bond-quote-refresh')
    run = JobRun.objects.get()
    assert run.status == 'SUCCEEDED' and run.attempt == 2
    assert run.result['accepted'] == 2 and run.result['rejected'] == 0
    assert run.last_success_data_date == DAY and len(calls) == 2
