"""Calendar lane status derives from immutable attempts and actual activations."""
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from pam.api import collection_lane_health
from tests.collector.test_retention_foundation import env, market_template


AT = datetime(2026, 11, 7, 4, tzinfo=timezone.utc)
URL = 'https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml'


@pytest.fixture
def lane(env, tmp_path, monkeypatch):
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market import calendar_store
    monkeypatch.setattr(collection_scope, 'enabled', lambda *_: True)
    monkeypatch.setattr(collection_scope, 'active_lanes', lambda: {'calendar-refresh': 'calendar'})
    monkeypatch.setattr(calendar_store, '_parse_document', lambda source_key, url, body, at, request=None: json.loads(body))
    def read(status='SUCCEEDED', *, started_at=AT, finished_at=AT + timedelta(seconds=10), reason=''):
        run = SimpleNamespace(pk=uuid4(), scheduled_slot=AT, started_at=started_at,
            finished_at=finished_at, status=status, last_success_data_date=None, error_category=reason)
        with patch.object(JobDefinition.objects, 'filter') as definitions, patch.object(JobRun.objects, 'filter') as runs:
            definitions.return_value.first.return_value = SimpleNamespace(next_slot=AT + timedelta(hours=1))
            # Both the latest attempt and the scheduled slot are filtered as of the read.
            terminals = runs.return_value.filter.return_value
            terminals.order_by.return_value.first.return_value = run
            runs.return_value.values_list.return_value.first.return_value = run.pk
            terminals.filter.return_value.order_by.return_value.first.return_value = None
            terminals.filter.return_value.order_by.return_value.exclude.return_value.first.return_value = None
            with CaptureQueriesContext(connection) as queries:
                rows = collection_lane_health.read_lanes(SimpleNamespace(data_root=tmp_path), reports={})
        assert not any(q['sql'].lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE', 'REPLACE')) for q in queries)
        return next(row for row in rows if row['lane'] == 'calendar')
    return dict(env=env, store=calendar_store, read=read)


def proof(lane, *, publish=False, observed_at=AT + timedelta(seconds=2)):
    metadata = dict(calendar_id='cn_sse', year=2026, timezone='Asia/Shanghai', kind='ANNUAL',
        published_on='2025-12-22', complete=True, coverage_start='2026-01-01',
        coverage_end='2026-12-31', closed_dates=['2026-01-01'], open_dates=[], early_closes={})
    body = json.dumps([metadata]).encode()
    document = lane['store'].archive_document('sse', URL, body, AT + timedelta(seconds=1),
        lane['env']['store'], lambda: None, {'calendar': [metadata]})
    if publish:
        lane['store'].publish_revision('cn_sse', 2026,
            lane['store'].make_payload('cn_sse', 2026, [document]), observed_at, lambda: None,
            store=lane['env']['store'])
    return document


def check(lane, status, *, document=None, url=URL, reason='', checked_at=AT + timedelta(seconds=3), slot=AT):
    return lane['store'].record_check(slot_at=slot, source_key='sse', url=url, status=status,
        checked_at=checked_at, reason=reason, document=document, write_guard=lambda: None)


def test_calendar_lane_with_no_checks_remains_pending_and_is_read_only(lane):
    row = lane['read']()
    assert row['name'] == '官方交易日历'
    assert row['status'] == 'PENDING' and row['checked_at'] is None
    assert row['business_date'] is None
    assert row['reason'] == 'CALENDAR_NOT_CHECKED'


def test_calendar_failed_notice_cannot_be_hidden_by_successful_http_or_activation(lane):
    document = proof(lane, publish=True)
    check(lane, 'SUCCESS', document=document)
    failed = check(lane, 'FAILED', url=URL.replace('10802507', '10802508'),
        reason='CALENDAR_NOTICE_UNRESOLVED', checked_at=AT + timedelta(seconds=4))
    row = lane['read']()
    assert row['status'] == 'FAILED' and row['reason'] == 'CALENDAR_NOTICE_UNRESOLVED'
    assert row['checked_at'] == failed.checked_at
    assert row['today']['unresolved']['job_key'] == 'calendar-refresh'
    assert row['today']['unresolved']['run_id'] == row['evidence_run_id'] is not None
    assert row['business_date'] is None


@pytest.mark.parametrize(('status', 'wanted'), [('RUNNING', 'RUNNING'), ('SUCCEEDED', 'PENDING')])
def test_calendar_unfinished_request_never_becomes_success(lane, status, wanted):
    proof(lane, publish=True)
    check(lane, 'ATTEMPT')
    row = lane['read'](status)
    assert row['status'] == wanted and row['reason'] == 'CALENDAR_CHECK_INCOMPLETE'


def test_calendar_successful_response_without_published_revision_is_pending(lane):
    document = proof(lane)
    check(lane, 'SUCCESS', document=document)
    row = lane['read']()
    assert row['status'] == 'PENDING' and row['reason'] == 'CALENDAR_NOT_PUBLISHED'


def test_calendar_activated_revision_marks_changed_without_manufacturing_business_date(lane):
    document = proof(lane, publish=True)
    check(lane, 'SUCCESS', document=document)
    row = lane['read']()
    assert row['status'] == 'CHANGED'
    assert row['checked_at'] == AT + timedelta(seconds=3)
    assert row['business_date'] is None and row['reason'] is None


def test_calendar_verified_existing_revision_marks_unchanged(lane):
    document = proof(lane, publish=True)
    check(lane, 'NOT_MODIFIED', document=document, checked_at=AT + timedelta(seconds=4))
    row = lane['read'](started_at=AT + timedelta(seconds=3))
    assert row['status'] == 'UNCHANGED' and row['business_date'] is None


def test_calendar_run_failure_cannot_be_overwritten_by_successful_checks(lane):
    document = proof(lane, publish=True)
    check(lane, 'SUCCESS', document=document)
    row = lane['read']('FAILED', reason='SOURCE_FAILED')
    assert row['status'] == 'FAILED' and row['reason'] == 'SOURCE_FAILED'


def test_calendar_checks_after_run_finished_do_not_retroactively_change_result(lane):
    document = proof(lane, publish=True, observed_at=AT + timedelta(seconds=12))
    check(lane, 'SUCCESS', document=document, checked_at=AT + timedelta(seconds=13))
    row = lane['read']()
    assert row['status'] == 'PENDING' and row['checked_at'] is None


def test_calendar_cadence_skip_does_not_forge_a_source_check(lane):
    from pam.jobs.models import JobBatch

    with patch.object(JobBatch.objects, 'filter') as batches:
        batches.return_value.exists.return_value = True
        row = lane['read']()
    assert row['status'] == 'UNCHANGED' and row['reason'] == 'CALENDAR_NO_CHECK_DUE'
    assert row['checked_at'] is None


def test_calendar_continues_failure_across_other_successful_checks(lane):
    document = proof(lane, publish=True)
    failed = check(lane, 'FAILED', reason='CALENDAR_NOTICE_UNRESOLVED')
    check(lane, 'ATTEMPT', url=URL.replace('10802507', '10802508'), checked_at=AT + timedelta(seconds=4))
    result = collection_lane_health._unresolved_calendar_check(AT + timedelta(seconds=5))
    assert result['checked_at'] == failed.checked_at
    assert result['reason'] == failed.reason
    next_slot = AT + timedelta(hours=1)
    check(lane, 'NOT_MODIFIED', document=document, slot=next_slot, checked_at=next_slot)
    assert collection_lane_health._unresolved_calendar_check(next_slot) is None
