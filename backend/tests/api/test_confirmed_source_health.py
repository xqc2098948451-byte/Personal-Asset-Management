"""Read-only confirmed-source summaries keep live checks separate from fact dates."""
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from tests.api.test_system_contracts import system_env, system_browser, data
from tests.history.helpers import market_template, env


@pytest.fixture
def confirmed_profile(system_env, monkeypatch):
    from pam.api import system_health
    root = system_env['db'].parent / 'reports'
    (root / 'source-collection').mkdir(parents=True)
    profile = SimpleNamespace(admission={'policy': 'NON_PRODUCTION_ALL_CONFIRMED_V1'}, data_root=root)
    monkeypatch.setattr(system_health, '_collection_profile', lambda: profile)
    monkeypatch.setattr('pam.config.trial_sources.validate_source_database', lambda _: {
        'sources_enabled_at': dict.fromkeys(('SOURCE01', 'SOURCE02', 'SOURCE04', 'SOURCE05', 'SOURCE06'),
            '2026-10-30T00:00:00+00:00')})
    return profile


def receipt(status='UNCHANGED_RECONFIRMED'):
    return dict(source_id='SOURCE02', status=status, attempted_at='2026-10-30T01:00:00+00:00',
        checked_at='2026-10-30T01:02:00+00:00', captured_at=None, business_dates=['2026-10-18'],
        counts=dict(requested=23, received=23, published=0, failed=0),
        items=[dict(status=status)] * 79, publication_refs=[dict(kind='universe', id='private-id')],
        reason='ORIGINAL_FACT_DATES_RETAINED', requests=['PRIVATE_REQUEST'], evidence_refs=['PRIVATE_PATH'])


@pytest.mark.parametrize('outcome,expected', [('UNCHANGED_RECONFIRMED', 'HEALTHY'),
    ('PUBLISHED', 'HEALTHY'), ('ARCHIVED_ACCEPTED', 'PARTIAL'), ('PARTIAL', 'PARTIAL'),
    ('FAILED', 'DEGRADED'), ('SKIPPED', 'SKIPPED')])
def test_confirmed_reports_are_whitelisted_and_independently_dated(confirmed_profile, system_browser, monkeypatch, outcome, expected):
    from tests.api.test_system_contracts import job
    job('fund-universe-refresh', enabled=True, last_success_at=datetime(2026, 10, 30, 2, tzinfo=timezone.utc),
        last_success_data_date=date(2026, 10, 30))
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: {'SOURCE02': receipt(outcome)})
    summary = data(system_browser)['collectors']['confirmed_collection']
    source = next(row for row in summary['sources'] if row['source_id'] == 'SOURCE02')
    assert source['status'] == expected and source['last_outcome'] == outcome
    assert source['checked_at'] == '2026-10-30T01:02:00+00:00'
    assert source['business_dates'] == ['2026-10-18']
    assert source['expected_count'] == source['item_count'] == 79
    assert source['counts']['requested'] == 23
    assert source['enabled_at'] == '2026-10-30T00:00:00+00:00'
    assert source['enabled'] is True
    assert 'PRIVATE' not in str(summary) and 'private-id' not in str(summary)
    assert next(row for row in summary['sources'] if row['source_id'] == 'SOURCE03')['reason'] == 'CLOSED_AS_ALLOWED'
    missing = next(row for row in summary['sources'] if row['source_id'] == 'SOURCE01')
    assert missing['status'] == 'UNKNOWN' and missing['counts'] is None and missing['item_count'] is None
    assert missing['max_opportunities_per_day'] == 12
    assert next(row for row in summary['sources'] if row['source_id'] == 'SOURCE06')['max_opportunities_per_day'] == 1


def test_corrupt_receipt_does_not_hide_other_health_or_claim_success(confirmed_profile, system_browser):
    directory = confirmed_profile.data_root / 'source-collection' / 'SOURCE01'
    directory.mkdir()
    (directory / 'latest.json').write_text('{"PRIVATE_PATH":"C:/PRIVATE/token"}', encoding='utf-8')
    body = data(system_browser)
    assert body['database']['status'] == 'HEALTHY'
    summary = body['collectors']['confirmed_collection']
    assert summary['status'] == 'UNKNOWN' and summary['reason'] == 'COLLECTION_REPORTS_UNVERIFIED'
    assert all(row['status'] != 'HEALTHY' for row in summary['sources'])
    assert 'PRIVATE' not in str(summary)


def test_legacy_profile_keeps_original_collectors_contract(system_env, system_browser, monkeypatch):
    monkeypatch.setattr('pam.api.system_health._collection_profile', lambda: None)
    assert set(data(system_browser)['collectors']) == {'jobs', 'sources', 'weighted_yield'}


@pytest.mark.parametrize('outcome,expected_reason', [('PUBLISHED', 'NAV_DISCLOSURE_NOT_ASSESSED'),
    ('FAILED', 'CALENDAR_UNKNOWN'), ('SKIPPED', 'CALENDAR_UNKNOWN')])
def test_trial_disclosure_omission_only_projects_successful_legacy_nav_reason(
        confirmed_profile, system_browser, monkeypatch, outcome, expected_reason):
    report = dict(receipt(outcome), source_id='SOURCE01', reason='CALENDAR_UNKNOWN')
    monkeypatch.setattr('pam.market.nav_disclosure_policy.active', lambda: True)
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: {'SOURCE01': report})
    source = next(row for row in data(system_browser)['collectors']['confirmed_collection']['sources']
        if row['source_id'] == 'SOURCE01')
    assert source['reason'] == expected_reason
    assert source['last_outcome'] == outcome
    assert source['business_dates'] == report['business_dates']
    assert report['reason'] == 'CALENDAR_UNKNOWN'


def test_curve_failure_is_independent_of_source06_success_and_source03_admission(confirmed_profile, system_browser, monkeypatch):
    from tests.api.test_system_contracts import job
    from tests.api.test_yield_health import AT, attempt, receipts
    from pam.market.yield_models import YieldCollectionResult
    job('bond-contract-refresh', enabled=True)
    report = receipt()
    report['source_id'] = 'SOURCE06'
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: {'SOURCE06': report})
    row = attempt()
    receipts(row)
    YieldCollectionResult.objects.create(attempt=row, status='FAILED', reason='YIELD_COLLECTION_FAILED',
        request_count=1, snapshot=None, completed_at=AT)
    collectors = data(system_browser)['collectors']
    assert collectors['weighted_yield']['status'] == 'DEGRADED'
    sources = collectors['confirmed_collection']['sources']
    assert next(source for source in sources if source['source_id'] == 'SOURCE06')['status'] == 'HEALTHY'
    assert next(source for source in sources if source['source_id'] == 'SOURCE03')['reason'] == 'CLOSED_AS_ALLOWED'


def test_health_does_not_initialize_missing_collection_directory(confirmed_profile, system_browser):
    confirmed_profile.data_root = confirmed_profile.data_root / 'missing'
    body = data(system_browser)
    assert body['collectors']['confirmed_collection']['status'] == 'PARTIAL'
    assert not confirmed_profile.data_root.exists()


def test_activation_sqlite_read_failure_is_sanitized(confirmed_profile, system_browser, monkeypatch):
    import sqlite3
    def unavailable(_):
        raise sqlite3.OperationalError('PRIVATE_DATABASE_PATH')
    monkeypatch.setattr('pam.config.trial_sources.validate_source_database', unavailable)
    body = data(system_browser)
    assert body['database']['status'] == 'HEALTHY'
    summary = body['collectors']['confirmed_collection']
    assert summary['status'] == 'UNKNOWN' and summary['reason'] == 'SOURCE_ACTIVATION_UNVERIFIED'
    assert 'PRIVATE' not in str(summary)


def test_deeply_nested_bounded_receipt_keeps_existing_health_readable(confirmed_profile, system_browser):
    from pam.market.collection_reports import MAX_REPORT
    directory = confirmed_profile.data_root / 'source-collection' / 'SOURCE01'
    directory.mkdir()
    payload = b'[' * 20000 + b']' * 20000
    assert len(payload) == 40000 < MAX_REPORT
    (directory / 'latest.json').write_bytes(payload)
    body = data(system_browser)
    assert body['database']['status'] == 'HEALTHY'
    summary = body['collectors']['confirmed_collection']
    assert summary['status'] == 'UNKNOWN' and summary['reason'] == 'COLLECTION_REPORTS_UNVERIFIED'
    assert all(source['status'] != 'HEALTHY' for source in summary['sources'])


def test_receipt_orm_failure_keeps_existing_health_readable(confirmed_profile, system_browser, monkeypatch):
    from hashlib import sha256
    from uuid import uuid4
    from django.db import OperationalError
    from pam.market.collection_reports import make_collection_report
    from pam.market.contracts import canonical
    from pam.market.models import RawMarketEvidence
    context = SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=1))
    report = make_collection_report(context, 'SOURCE01', 'FAILED', attempted_at=datetime.now(timezone.utc),
        evidence_refs=[uuid4()])
    payload = canonical(report).encode()
    directory = confirmed_profile.data_root / 'source-collection' / 'SOURCE01'
    directory.mkdir()
    filename = report['run_id'] + '-1.json'
    (directory / filename).write_bytes(payload)
    (directory / 'latest.json').write_text(canonical(dict(file=filename, sha256=sha256(payload).hexdigest())), encoding='utf-8')
    def unavailable(*args, **kwargs):
        raise OperationalError('PRIVATE_RECEIPT_DATABASE_DIAGNOSTIC')
    monkeypatch.setattr(RawMarketEvidence.objects, 'select_related', unavailable)
    body = data(system_browser)
    assert body['database']['status'] == 'HEALTHY'
    summary = body['collectors']['confirmed_collection']
    assert summary['status'] == 'UNKNOWN' and summary['reason'] == 'COLLECTION_REPORTS_UNVERIFIED'
    assert all(source['status'] != 'HEALTHY' for source in summary['sources'])
    assert 'PRIVATE' not in str(body)


def test_candidate_nav_uses_generic_accepted_observation_not_six_only_metadata(env):
    from pam.api.equity import candidate_nav
    from pam.market.confirmed_funds import resolve_confirmed_nav_contract
    from pam.market.registry import register_source
    from pam.market.contracts import NAV
    from decimal import Decimal
    contract = resolve_confirmed_nav_contract('000834')
    source = register_source(contract.spec)
    ev = env['e'].archive(source, env['store'], b'synthetic-nav', fetched_at=datetime(2026, 10, 29, tzinfo=timezone.utc),
        mime_type='application/json', request_path=contract.spec.paths[0], parser_version='fixture', as_of_date=date(2026, 10, 28))
    typed = NAV('000834', contract.share_class, 'CNY', date(2026, 10, 28), Decimal('1.234'))
    row = env['o'].accept(source, ev, typed, observed_on=date(2026, 10, 30))
    ctx = SimpleNamespace(manifest={'selected_observation_ids': []})
    result = candidate_nav(ctx, '000834', contract.share_class, 'CNY')
    assert result['value'] == '1.234' and result['as_of_date'] == date(2026, 10, 28)
    assert result['fetched_at'] == ev.fetched_at and result['used_in_current_run'] is False
    ctx.manifest['selected_observation_ids'] = [str(row.pk)]
    assert candidate_nav(ctx, '000834', contract.share_class, 'CNY')['used_in_current_run'] is True
    assert candidate_nav(ctx, '000834', contract.share_class, 'USD')['value'] is None
    assert candidate_nav(ctx, '012751', 'A', 'USD')['status'] == 'NOT_AVAILABLE'
    ev2 = env['e'].archive(source, env['store'], b'synthetic-conflict', fetched_at=ev.fetched_at,
        mime_type='application/json', request_path=contract.spec.paths[0], parser_version='fixture', as_of_date=date(2026, 10, 28))
    env['o'].accept(source, ev2, NAV('000834', contract.share_class, 'CNY', date(2026, 10, 28), Decimal('9')), observed_on=date(2026, 10, 30))
    assert candidate_nav(ctx, '000834', contract.share_class, 'CNY')['status'] == 'CONFLICT'
    assert candidate_nav(ctx, '000834', contract.share_class, 'CNY')['value'] is None


def test_new_failed_job_supersedes_old_receipt_without_erasing_business_facts(confirmed_profile, system_browser, monkeypatch):
    from tests.api.test_system_contracts import job, run
    definition = job('purchase-constraint-refresh')
    latest = run(definition, status='FAILED', error_category='JOB_ERROR',
        started_at=datetime(2026, 11, 3, 4, 15, tzinfo=timezone.utc))
    report = dict(receipt('PUBLISHED'), source_id='SOURCE04')
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: {'SOURCE04': report})
    summary = data(system_browser)['collectors']['confirmed_collection']
    source = next(row for row in summary['sources'] if row['source_id'] == 'SOURCE04')
    assert (source['status'], source['reason'], source['last_outcome']) == ('DEGRADED', 'JOB_ERROR', 'PUBLISHED')
    assert source['last_attempt_at'] == latest.started_at.isoformat()
    assert source['latest_job_status'] == 'FAILED'
    assert source['business_dates'] == ['2026-10-18'] and source['counts']['received'] == 23
    assert source['checked_at'] == report['checked_at']


def test_expected_skips_do_not_make_complete_live_collection_partial(confirmed_profile, system_browser, monkeypatch):
    from tests.api.test_system_contracts import job
    for key in ('fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh',
                'bond-quote-refresh', 'bond-contract-refresh'):
        job(key)
    reports = {source: dict(receipt('PUBLISHED'), source_id=source)
        for source in ('SOURCE01', 'SOURCE02', 'SOURCE04')}
    reports['SOURCE05'] = dict(receipt('SKIPPED'), source_id='SOURCE05', reason='SOURCE05_BUDGET_UNAVAILABLE')
    reports['SOURCE06'] = dict(receipt('SKIPPED'), source_id='SOURCE06', reason='SOURCE06_REFERENCES_ALREADY_PRESENT')
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: reports)
    summary = data(system_browser)['collectors']['confirmed_collection']
    assert summary['status'] == 'HEALTHY'
    assert {row['last_outcome'] for row in summary['sources'] if row['source_id'] in ('SOURCE05', 'SOURCE06')} == {'SKIPPED'}


def test_revision_maps_to_collection_without_inventing_policy_activation(system_env, system_browser):
    from pam.market.confirmed_funds import resolve_confirmed_nav_contract
    from pam.market.registry import register_source
    registered = register_source(resolve_confirmed_nav_contract('000834').spec)
    sources = data(system_browser)['collectors']['sources']
    source = next(row for row in sources if row['source_id'] == str(registered.pk))
    assert source['collection_source_id'] == 'SOURCE01'
    assert source['enabled'] is None and source['enabled_reason'] == 'NO_BOUND_POLICY'
    unknown = next(row for row in sources if row['source_id'] == str(system_env['source'].pk))
    assert unknown['collection_source_id'] is None


def test_all_explicitly_disabled_collection_is_skipped_not_a_failure(confirmed_profile, system_browser):
    from tests.api.test_system_contracts import job
    for key in ('fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh',
                'bond-quote-refresh', 'bond-contract-refresh'):
        job(key, enabled=False)
    summary = data(system_browser)['collectors']['confirmed_collection']
    assert (summary['status'], summary['reason']) == ('SKIPPED', 'COLLECTION_DISABLED')


@pytest.mark.parametrize('outcome', ['RUNNING', 'SUCCEEDED', 'FAILED'])
@pytest.mark.parametrize('has_report', [False, True])
def test_latest_job_never_becomes_a_collection_receipt_outcome(confirmed_profile, system_browser, monkeypatch, outcome, has_report):
    from tests.api.test_system_contracts import job, run
    definition = job('fund-nav-refresh')
    run(definition, status=outcome, started_at=datetime(2026, 11, 3, 4, 15, tzinfo=timezone.utc))
    reports = {'SOURCE01': dict(receipt('PUBLISHED'), source_id='SOURCE01')} if has_report else {}
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: reports)
    source = next(row for row in data(system_browser)['collectors']['confirmed_collection']['sources'] if row['source_id'] == 'SOURCE01')
    assert source['last_outcome'] == ('PUBLISHED' if has_report else None)
    assert source['latest_job_status'] == outcome
    if outcome == 'RUNNING':
        assert (source['status'], source['reason']) == ('RUNNING', 'COLLECTION_RUNNING')
    elif outcome == 'SUCCEEDED':
        assert (source['status'], source['reason']) == ('UNKNOWN', 'LATEST_COLLECTION_REPORT_UNAVAILABLE')


def test_collection_running_is_not_an_aggregate_failure(confirmed_profile, system_browser, monkeypatch):
    from tests.api.test_system_contracts import job, run
    definitions = {key: job(key) for key in ('fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh',
        'bond-quote-refresh', 'bond-contract-refresh')}
    run(definitions['fund-nav-refresh'], status='RUNNING', started_at=datetime(2026, 11, 3, 4, 15, tzinfo=timezone.utc))
    reports = {source: dict(receipt('PUBLISHED'), source_id=source) for source in ('SOURCE01', 'SOURCE02', 'SOURCE04')}
    reports['SOURCE05'] = dict(receipt('SKIPPED'), source_id='SOURCE05', reason='SOURCE05_BUDGET_UNAVAILABLE')
    reports['SOURCE06'] = dict(receipt('SKIPPED'), source_id='SOURCE06', reason='SOURCE06_REFERENCES_ALREADY_PRESENT')
    monkeypatch.setattr('pam.market.collection_reports.read_collection_reports', lambda _: reports)
    summary = data(system_browser)['collectors']['confirmed_collection']
    assert (summary['status'], summary['reason']) == ('RUNNING', 'COLLECTION_RUNNING')


def test_unrecognized_future_job_state_stays_readable_and_unverified(confirmed_profile, monkeypatch):
    from uuid import uuid4
    from tests.api.test_system_contracts import job
    from pam.api import system_health
    from pam.jobs.models import JobRun
    job('fund-nav-refresh')
    latest = SimpleNamespace(pk=uuid4(), status='RETRY_PENDING', error_category='',
        started_at=datetime(2026, 11, 3, 4, 15, tzinfo=timezone.utc), finished_at=None)
    class FutureRows:
        def exclude(self, **kwargs): return self
        def order_by(self, *args): return self
        def first(self): return latest
    monkeypatch.setattr(JobRun.objects, 'filter', lambda **kwargs: FutureRows())
    summary = system_health._confirmed_collection()
    source = next(row for row in summary['sources'] if row['source_id'] == 'SOURCE01')
    assert source['status'] == 'UNKNOWN'
    assert source['reason'] == 'COLLECTION_JOB_STATE_UNVERIFIED'
    assert source['latest_job_status'] == 'UNKNOWN'
    assert source['last_outcome'] is None
