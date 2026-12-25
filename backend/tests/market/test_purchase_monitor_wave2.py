from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pam.api import fund_collection_monitor
from pam.jobs import collection_context, scheduler
from pam.jobs.models import JobBatch, JobDefinition, JobRun, SystemSetting
from pam.market import purchase_monitor_collection as monitor, purchase_monitor_scope
from pam.market.collection_reports import BudgetUnavailable
from pam.market.eid_transport import CatalogueBusy


AT = datetime(2026, 12, 22, 15, 8, tzinfo=timezone.utc)
DAY = AT.date()
PARENT = '000218'
PARENTS = {code: dict(pool='GOLD', shares={code: 'A'}) for code in (PARENT, '000307')}


def test_compact_receipt_and_retried_run_projection(strategy_disk, monkeypatch):
    definition = JobDefinition.objects.create(job_key='gold', handler_key='gold', start_at=AT,
                                              interval_seconds=3600)
    run = JobRun.objects.create(definition=definition, scheduled_slot=AT, started_at=AT,
                                config_version=1, status='RUNNING')
    monkeypatch.setattr(scheduler, '_check_context', lambda _: run)
    monkeypatch.setattr(scheduler.timezone, 'now', lambda: AT)
    context = SimpleNamespace(ref=scheduler.JobRunRef(run.pk, 1))
    state = dict(status='IN_PROGRESS', reason='REQUEST_BUDGET', attempt_at=AT.isoformat(),
                 pages={str(i): 'a' * 36 for i in range(200)},
                 cursor=dict(offset=100, excluded=[str(i) for i in range(1000)]),
                 pending_documents={'1': {'title': 'x' * 5000}})
    monitor._save_check(context, PARENT, {}, state)
    monitor._save_check(context, PARENT, {}, dict(state, attempt_at='different'))
    receipt = JobBatch.objects.get(run=run).checkpoint
    assert len(json.dumps(receipt).encode()) < 1024
    assert receipt == dict(status='IN_PROGRESS', reason='REQUEST_BUDGET', pages_count=200,
                           pending_count=1, cursor={'offset': 100})
    assert SystemSetting.objects.get(pk=monitor.CHECK_PREFIX + PARENT).value == state
    scheduler.commit_batch(context, monitor.ROUND_BATCH,
                           dict(reason='SOURCE_BUDGET_UNAVAILABLE', requests=1), scheduler.BatchResult)
    context.ref = scheduler.JobRunRef(run.pk, 2)
    done = dict(status='CHECKED', reviewed_on=str(DAY), attempt_at=AT.isoformat())
    monitor._save_check(context, PARENT, state, done)
    scheduler.commit_batch(context, monitor._attempt_key(context, monitor.ROUND_BATCH),
                           dict(reason=None, requests=3), scheduler.BatchResult)
    assert SystemSetting.objects.get(pk=monitor.CHECK_PREFIX + PARENT).value == done
    monkeypatch.setattr(purchase_monitor_scope, 'universe', lambda: {PARENT: PARENTS[PARENT]})
    monkeypatch.setattr(fund_collection_monitor, '_window', lambda *a, **kw: {})
    row, = fund_collection_monitor.additional_notice_rows(
        {'name': 'test'}, definition, run, None, AT, active_from=AT, groups=['GOLD'], dedicated=True)
    assert (row['round_checked'], row['round_requests'], row['reason']) == (1, 3, None)


def test_pending_rewind_only_for_legacy_state():
    previous = dict(checked_on=str(DAY), pending_from='2024-12-01')
    assert monitor.review_window(DAY, previous)[0] == DAY - timedelta(days=365)
    for pending in ({}, {'1': {'published': previous['pending_from']}}):
        assert monitor.review_window(DAY, dict(previous, pending_documents=pending)) == (
            DAY - timedelta(days=7), DAY, 0)


@pytest.fixture
def final_slot(settings, monkeypatch):
    settings.ENVIRONMENT = 'formal'
    monkeypatch.setattr(collection_context, 'utc_now', lambda: AT)
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: SimpleNamespace(pk=1))
    monkeypatch.setattr('pam.market.nav_collection_scope.collection_nav_codes', lambda **kw: {PARENT})
    monkeypatch.setattr(monitor, 'universe', lambda: PARENTS)
    monkeypatch.setattr(monitor, 'latest_overrides', lambda _: {})
    monkeypatch.setattr(monitor, '_retained', lambda *_: (None, None))
    saved, receipts = [], []
    monkeypatch.setattr(monitor, '_save_check', lambda *args: saved.append(args[-1]))
    monkeypatch.setattr(monitor, 'commit_batch', lambda _, key, value, op: receipts.append((key, value)))
    client = SimpleNamespace(get=Mock(), blocked=False)
    collector = SimpleNamespace(clock=lambda: AT, client=client, scope_checker=Mock())
    with collection_context.worker_context('gold-announcements', AT, AT + timedelta(minutes=15), lambda: None):
        yield collector, saved, receipts


@pytest.mark.parametrize('error,reason', [
    (BudgetUnavailable('BUDGET_DENIED'), 'SOURCE_BUDGET_UNAVAILABLE'),
    (CatalogueBusy('EID_CATALOGUE_BACKOFF'), 'EID_CATALOGUE_BACKOFF'),
])
def test_final_recheck_pauses_without_overwriting_healthy_state(monkeypatch, final_slot, error, reason):
    collector, saved, receipts = final_slot
    previous = dict(status='CHECKED_WITH_PENDING_DOCUMENTS', checked_on=str(DAY), reviewed_on=str(DAY),
                    parser_version=monitor.PARSER_VERSION, baseline_days=monitor.BASELINE_DAYS,
                    pending_from='2024-12-01', pending_documents={'1': dict(
                        published='2024-12-01', reason='UNRESOLVED_SHARE_SCOPE',
                        parser_version=monitor.PARSER_VERSION, day=str(DAY))})
    monkeypatch.setattr(monitor, 'checks_state', lambda: {PARENT: previous})
    collector.client.get.side_effect = error
    monitor.run_monitor(collector, None, group='GOLD')
    collector.client.get.assert_called_once()
    request = collector.client.get.call_args.args[0]
    assert (request.code, request.start, request.end) == (PARENT, DAY - timedelta(days=7), DAY)
    assert not saved
    assert receipts == [(monitor.ROUND_BATCH, dict(reason=reason, requests=1))]


def test_budget_pause_saves_last_complete_window(monkeypatch, final_slot):
    collector, saved, receipts = final_slot
    monkeypatch.setattr(monitor, 'checks_state', dict)
    partial = dict(status='IN_PROGRESS', reason='MORE_CATALOGUE_WINDOWS',
                   cursor={'offset': 0, 'start': '2025-01-01'}, pages={'0': 'retained'})
    collect = Mock(side_effect=[partial, BudgetUnavailable('BUDGET_DENIED')])
    monkeypatch.setattr(monitor, '_collect_page', collect)
    monitor.run_monitor(collector, None, group='GOLD')
    assert collect.call_count == 2
    assert saved == [dict(partial, attempt_on=str(DAY), attempt_at=AT.isoformat())]
    assert receipts == [(monitor.ROUND_BATCH, dict(reason='SOURCE_BUDGET_UNAVAILABLE', requests=0))]


def test_document_retry_backoff_keeps_retained_pending_entry(monkeypatch, final_slot):
    collector, saved, receipts = final_slot
    monkeypatch.setattr('pam.market.nav_collection_scope.collection_nav_codes', lambda **kw: set())
    previous = dict(status='CHECKED_WITH_PENDING_DOCUMENTS', reviewed_on=str(DAY),
                    pending_documents={'123': dict(catalogue='page', reason='NOTICE_DOWNLOAD_FAILED')})
    monkeypatch.setattr(monitor, 'checks_state', lambda: {PARENT: previous})
    monkeypatch.setattr(monitor, 'universe', lambda: {PARENT: PARENTS[PARENT]})
    monkeypatch.setattr(monitor, '_retained', lambda _, pk: (
        (b'catalogue', SimpleNamespace(pk=pk)) if pk else (None, None)))
    monkeypatch.setattr(monitor, 'decode_catalogue', lambda _: (1, [{'uploadInfoId': 123}]))
    collector.client.get.side_effect = CatalogueBusy('EID_CATALOGUE_BACKOFF')
    monitor.run_monitor(collector, None, group='GOLD')
    collector.client.get.assert_called_once()
    assert not saved
    assert receipts == [(monitor.ROUND_BATCH, dict(reason='EID_CATALOGUE_BACKOFF', requests=1))]
