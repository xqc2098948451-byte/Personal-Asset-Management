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
    assert set(data(system_browser)['collectors']) == {'jobs', 'sources'}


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
