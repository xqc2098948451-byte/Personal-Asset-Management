from datetime import date, datetime, timedelta, timezone

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from pam.jobs import formal_collection_scope
from pam.jobs.models import JobBatch, JobDefinition, JobRun, SystemSetting
from tests.collector.test_retention_foundation import env, market_template

ACTIVE = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _root: None)
    return formal_collection_scope.FormalMarketProfile(ACTIVE, tmp_path)


def _calendar_definition():
    return JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                        enabled=True, start_at=ACTIVE, interval_seconds=3600)


def test_latest_job_trace_metadata_without_additional_reads(strategy_disk):
    from pam.api.system_health import _jobs
    definition = _calendar_definition()
    with CaptureQueriesContext(connection) as before:
        _jobs()
    run = JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE, config_version=7,
        status='SUCCEEDED', started_at=ACTIVE, finished_at=ACTIVE, attempt=2, fencing_generation=4, coalesced_slots=3)
    with CaptureQueriesContext(connection) as after:
        job = next(row for row in _jobs() if row['job_key'] == definition.job_key)
    assert len(after) == len(before)
    assert dict(run_id=str(run.pk), attempt=2, finished_at=ACTIVE, config_version=7,
                fencing_generation=4, coalesced_slots=3).items() <= job.items()


def test_formal_lane_summary_uses_its_own_failed_run(strategy_disk, profile):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    definition = _calendar_definition()
    finished = ACTIVE + timedelta(minutes=1)
    JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE, config_version=1, status='FAILED',
        started_at=ACTIVE, finished_at=finished, error_category='SOURCE_HTTP',
        checkpoint={'last_error_summary': 'HTTP 502 from https://example.invalid/?token=synthetic-secret'})
    at = finished + timedelta(minutes=1)
    rows = {row['lane']: row for row in read_formal_collection_lanes(profile, at=at)}
    assert rows['calendar']['error_summary'] == 'HTTP 502 from [redacted]'
    assert all('error_summary' not in row for lane, row in rows.items() if lane != 'calendar')


def _archive_notice(env, spec, body, mime, parser, *, at=ACTIVE):
    from pam.market.registry import register_source

    return env['e'].archive(register_source(spec), env['store'], body, fetched_at=at,
                            mime_type=mime, request_path=spec.paths[0], parser_version=parser)


@pytest.mark.parametrize('pool', ['DIVIDEND', 'GOLD'])
def test_rolling_failed_item_projects_only_bound_notice_detail(env, profile, pool):
    from dataclasses import replace
    from pam.api.formal_collection_health import read_formal_collection_lanes
    from pam.market.purchase_monitor_collection import CHECK_PREFIX
    from pam.market.purchase_monitor_scope import universe
    from pam.market.purchase_monitor_store import RAW_PARSER, monitor_spec, publish_notice

    profile = replace(profile, rolling_announcement_from=ACTIVE)
    parent, entry = next((parent, entry) for parent, entry in universe().items() if entry['pool'] == pool)
    title = '关于暂停大额申购业务的公告'
    catalogue = dict(fundCode=parent, fundId=entry['fund_id'], uploadInfoId=123,
        reportSendDate='2026-12-01', tableName='HTML', reportName=title + ' password=synthetic-secret')
    cat = _archive_notice(env, monitor_spec('CATALOG', parent), b'{}', 'application/json', RAW_PARSER)
    raw = '<html>无法识别的公告内容</html>'.encode()
    doc = _archive_notice(env, monitor_spec('DOCUMENT', parent), raw, 'text/html', RAW_PARSER)
    saved = publish_notice(parent, raw, catalogue, evidence=doc, catalog_evidence=cat, owners=env['owners'])
    assert saved.payload['disposition'] == 'PENDING'
    checked = ACTIVE + timedelta(minutes=1)
    SystemSetting.objects.create(key=CHECK_PREFIX + parent,
        value=dict(status='CHECKED_WITH_PENDING_DOCUMENTS', reviewed_on='2026-12-01',
            attempt_at=checked.isoformat(), pending_documents={
                '123': {'reason': saved.payload['reason'], 'published': '2026-12-01', 'document': str(doc.pk),
                        'catalogue': str(cat.pk)},
            }))

    rows = {row['lane']: row for row in read_formal_collection_lanes(profile, at=checked)}
    failures = rows[pool.lower() + '-announcements']['failed_items']
    assert {item['code'] for item in failures} == set(entry['shares'])
    assert {item['detail'] for item in failures} == {title + ' [redacted] · 2026-12-01'}


def test_us_failed_item_uses_the_notice_witnessed_by_its_receipt(env, profile):
    from dataclasses import replace
    from pam.api.formal_collection_health import read_formal_collection_lanes
    from pam.market.announcement_checks import PREFIX
    from pam.market.fund_disclosure_store import VERSION, live_spec, publish_announcement
    from pam.market.fund_return_contracts import share_scope

    profile = replace(profile, announcement_split_from=ACTIVE)
    key = 'purchase-constraint-nasdaq100-refresh'
    definition = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=ACTIVE, interval_seconds=3600)
    parent = '000834'
    code = next(code for code, entry in share_scope('NASDAQ100').items() if entry['parent_code'] == parent)
    title = '大成纳斯达克100指数基金调整大额申购业务的公告'
    catalogue = dict(fundCode=parent, reportName=title, reportSendDate='2026-12-01', uploadInfoId=123)
    cat = _archive_notice(env, live_spec('CATALOG', parent), b'{}', 'application/json', VERSION)
    raw = '<html>无法识别的公告内容</html>'.encode()
    doc = _archive_notice(env, live_spec('ANNOUNCEMENT', parent), raw, 'text/html', VERSION)
    saved = publish_announcement(parent, raw, catalogue, evidence=doc, catalog_evidence=cat, owners=env['owners'])
    assert saved.payload['parse_status'] == 'PENDING'
    checked = ACTIVE + timedelta(minutes=1)
    run = JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE, config_version=1,
        status='FAILED', error_category='SOURCE_FAILED', started_at=ACTIVE, finished_at=checked)
    reason = 'RELATED_NOTICE_PARSE_PENDING'
    JobBatch.objects.create(run=run, batch_key=PREFIX + parent, result={}, committed_at=checked,
        checkpoint={'checked_at': checked.isoformat(), 'shares': {
            code: dict(result='FAILED', date=None, reason=reason, identity=None, state=None),
        }})

    def failed_item():
        rows = {row['lane']: row for row in read_formal_collection_lanes(profile, at=checked)}
        return rows['fund-announcements-NASDAQ100']['failed_items'][0]

    assert 'detail' not in failed_item()
    JobBatch.objects.create(run=run, batch_key='witness:SOURCE04:0', result={}, committed_at=checked,
        checkpoint={'publication_refs': [{'kind': 'fund_disclosure', 'id': str(saved.pk)}]})
    assert failed_item() == dict(code=code, reason=reason, checked_at=checked.isoformat(),
                                 detail=title + ' · 2026-12-01')

    resolved_catalogue = dict(catalogue, reportName='产品资料概要更新')
    resolved_doc = _archive_notice(env, live_spec('ANNOUNCEMENT', parent), raw, 'text/html', VERSION,
                                   at=ACTIVE + timedelta(seconds=30))
    resolved = publish_announcement(parent, raw, resolved_catalogue, evidence=resolved_doc,
                                    catalog_evidence=cat, owners=env['owners'])
    assert resolved.payload['parse_status'] == 'IRRELEVANT'
    JobBatch.objects.create(run=run, batch_key='witness:SOURCE04:1', result={}, committed_at=checked,
        checkpoint={'publication_refs': [{'kind': 'fund_disclosure', 'id': str(resolved.pk)}]})
    assert 'detail' not in failed_item()


def test_first_formal_round_provides_all_rows_without_historical_results(strategy_disk, profile):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    definition = _calendar_definition()
    JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE - timedelta(minutes=45), config_version=1,
                          status='FAILED', started_at=ACTIVE - timedelta(minutes=43),
                          finished_at=ACTIVE - timedelta(minutes=42), error_category='SOURCE_FAILED')
    with CaptureQueriesContext(connection) as queries:
        rows = {row['lane']: row for row in read_formal_collection_lanes(profile, at=ACTIVE)}

    assert len(rows) == 23
    assert 'SP500' not in rows and 'valuation' not in rows
    assert all(row['status'] == 'PENDING' and row['checked_at'] is None and row['business_date'] is None
               for row in rows.values())
    assert rows['calendar']['today']['status'] == 'WAITING'
    assert rows['calendar']['scheduled_slot'] is None
    assert rows['calendar']['today']['unresolved'] is None
    checks = rows['gold-fees']['source_checks']
    assert [check['producer_job_key'] for check in checks] == ['gold-fee-refresh', 'fund-product-summary-refresh']
    assert all(check['evidence_run_id'] is None for check in checks)
    assert [component['lane'] for component in rows['gold-fees']['source_checks']] == ['gold-fees', 'fund-fees-GOLD']
    assert not any(query['sql'].startswith(('INSERT', 'UPDATE', 'DELETE')) for query in queries)


def test_formal_calendar_missing_slot_and_proven_noop_have_different_statuses(strategy_disk, profile):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    definition = _calendar_definition()
    slot = ACTIVE + timedelta(minutes=15)
    at = ACTIVE + timedelta(minutes=30)

    def calendar_row():
        return next(row for row in read_formal_collection_lanes(profile, at=at) if row['lane'] == 'calendar')

    missing = calendar_row()
    assert missing['today']['status'] == 'OVERDUE'
    assert missing['checked_at'] is None and missing['business_date'] is None
    run = JobRun.objects.create(definition=definition, scheduled_slot=slot, config_version=1, status='SUCCEEDED',
                                started_at=slot, finished_at=slot + timedelta(seconds=10))
    unverified = calendar_row()
    assert unverified['status'] == 'PENDING'
    assert unverified['today']['status'] == 'UNKNOWN'
    JobBatch.objects.create(run=run, batch_key='calendar-cadence', checkpoint={'reason': 'CALENDAR_NO_CHECK_DUE'},
                            result={}, committed_at=run.finished_at)
    noop = calendar_row()
    assert noop['status'] == 'UNCHANGED'
    assert noop['today']['status'] == 'NOT_DUE'
    assert noop['reason'] == 'CALENDAR_NO_CHECK_DUE'
    assert noop['checked_at'] is None and noop['business_date'] is None


@pytest.mark.parametrize('delay, status, business_date', [
    (0, 'CHANGED', date(2026, 11, 2)),
    (2, 'PENDING', None),
])
def test_formal_yield_business_date_requires_a_result_from_the_current_run(strategy_disk, profile, delay,
                                                                           status, business_date):
    from pam.api.formal_collection_health import read_formal_collection_lanes

    from tests.api.test_yield_health import attempt, success

    definition = JobDefinition.objects.create(job_key='yield-curve-refresh', handler_key='yield-curve-refresh',
                                              enabled=True, start_at=ACTIVE, interval_seconds=86400)
    JobRun.objects.create(definition=definition, scheduled_slot=ACTIVE, config_version=1, status='SUCCEEDED',
                          started_at=ACTIVE, finished_at=ACTIVE + timedelta(minutes=1))
    receipt = attempt(ACTIVE + timedelta(minutes=delay))
    success(receipt)

    at = ACTIVE + timedelta(minutes=3)
    row = next(row for row in read_formal_collection_lanes(profile, at=at) if row['lane'] == 'yield-curve')
    assert row['status'] == status and row['business_date'] == business_date
    assert row['checked_at'] == (ACTIVE + timedelta(seconds=32) if business_date else None)


def test_formal_yield_today_remains_completed_after_the_conditional_retry_window(strategy_disk, profile, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace
    from pam.api import collection_day_health as health
    from pam.api.formal_collection_health import read_formal_collection_lanes
    from tests.api.test_yield_health import attempt, success

    slot = datetime(2026, 11, 2, 10, tzinfo=timezone.utc)
    profile = replace(profile, active_from=slot)
    open_day = lambda *_: SimpleNamespace(status='OPEN')
    monkeypatch.setattr(health, 'evaluate_calendar', open_day)
    monkeypatch.setattr(health.schedule, 'evaluate_calendar', open_day)
    definition = JobDefinition.objects.create(job_key='yield-curve-refresh', handler_key='yield-curve-refresh',
                                              enabled=True, start_at=slot, interval_seconds=86400)
    JobRun.objects.create(definition=definition, scheduled_slot=slot, config_version=1, status='SUCCEEDED',
                          started_at=slot, finished_at=slot + timedelta(minutes=1))
    success(attempt(slot))

    rows = read_formal_collection_lanes(profile, at=slot + timedelta(hours=2))
    row = next(row for row in rows if row['lane'] == 'yield-curve')
    assert (row['status'], row['business_date']) == ('CHANGED', slot.date())
    assert row['today']['window_start'] == slot + timedelta(minutes=30)
    assert (row['today']['status'], row['today']['reason']) == ('COMPLETED', None)


def test_calendar_unresolved_revision_reason_is_normalized_for_contract(db, monkeypatch):
    from types import SimpleNamespace
    from pam.api.collection_lane_health import _calendar_result
    from pam.market.calendar_models import CalendarCheck

    slot = datetime(2026, 12, 7, 0, 15, tzinfo=timezone.utc)
    definition = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
                                              enabled=True, start_at=slot, interval_seconds=86400)
    run = JobRun.objects.create(definition=definition, scheduled_slot=slot, config_version=1, status='FAILED',
                                started_at=slot, finished_at=slot + timedelta(seconds=5),
                                error_category='SOURCE_FAILED')
    fake_check = SimpleNamespace(
        pk='check-1',
        source_key='sse',
        request_url='https://www.sse.com.cn/disclosure/dealinstruc/closed/list/',
        request_key='req-1',
        status='FAILED',
        checked_at=slot + timedelta(seconds=3),
        reason='CALENDAR_REVISION_UNRESOLVED:cn_sse@2027',
    )

    class _FakeChecks:
        def order_by(self, *args):
            return [fake_check]

    monkeypatch.setattr(CalendarCheck.objects, 'filter', lambda **kwargs: _FakeChecks())
    row = {'lane': 'calendar'}
    _calendar_result(row, run)
    assert row['status'] == 'FAILED'
    assert row['reason'] == 'CALENDAR_REVISION_UNRESOLVED'
    assert row['error_summary'] == 'CALENDAR_REVISION_UNRESOLVED:cn_sse@2027'


def test_purchase_monitor_sources_share_announcement_channel():
    from pam.api.system_health import _collection_source_ids
    from pam.market.purchase_monitor_scope import universe

    mapping = _collection_source_ids()
    assert universe()
    for parent in universe():
        for kind in ('catalog', 'document'):
            assert mapping[f'eid-purchase-monitor-{kind}-{parent}'] == 'SOURCE04'
    assert 'eid-purchase-monitor-catalog-unknown' not in mapping
