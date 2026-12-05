from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest

from pam.jobs import collection_context
from pam.jobs.collection_context import worker_context
from pam.market import gold_catalog, gold_collectors, pipeline, purchase_monitor_collection


def test_purchase_monitor_uses_managed_account_union_without_single_owner():
    now = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    collector = SimpleNamespace(clock=lambda: now)
    with (worker_context('fund-announcements', now, now + timedelta(minutes=15), lambda: None),
          patch('pam.authentication.owner.get_owner', return_value=None),
          patch('pam.authentication.managed_accounts.investor_ids', return_value=(1, 2)),
          patch('pam.market.nav_collection_scope.collection_nav_codes', return_value={'017641', '021707'}) as demand,
          patch.object(purchase_monitor_collection.SystemSetting.objects, 'filter') as activation,
          patch.object(purchase_monitor_collection, 'universe', return_value={}),
          patch.object(purchase_monitor_collection, 'checks_state', return_value={})):
        activation.return_value.exists.return_value = True
        purchase_monitor_collection.run_monitor(collector, None)
    demand.assert_called_once_with(owner_ids=(1, 2), at=now)


@pytest.mark.parametrize(('environment', 'expected'), [('formal', True), ('trial', False)])
def test_purchase_monitor_without_legacy_flag_only_runs_in_formal_mode(monkeypatch, environment, expected):
    from django.conf import settings

    now = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(collection_context, 'utc_now', lambda: now)
    collector = SimpleNamespace(clock=lambda: now, client=SimpleNamespace(blocked=False))
    monkeypatch.setattr(settings, 'ENVIRONMENT', environment)
    activation = Mock()
    activation.return_value.exists.return_value = False
    monkeypatch.setattr(purchase_monitor_collection.SystemSetting.objects, 'filter', activation)
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: None)
    monkeypatch.setattr('pam.authentication.managed_accounts.investor_ids', lambda: ())
    monkeypatch.setattr(purchase_monitor_collection, 'universe', lambda: {
        '000001': {'pool': 'DIVIDEND', 'shares': ['000001']}, '000002': {'pool': 'GOLD', 'shares': ['000002']},
    })
    monkeypatch.setattr(purchase_monitor_collection, 'checks_state', lambda: {})
    monkeypatch.setattr(purchase_monitor_collection, 'latest_overrides', lambda _: {})
    collect = Mock(return_value={'status': 'CHECKED'})
    save = Mock()
    monkeypatch.setattr(purchase_monitor_collection, '_collect_page', collect)
    monkeypatch.setattr(purchase_monitor_collection, '_save_check', save)
    collector.scope_checker = Mock()
    with worker_context('fund-announcements', now, now + timedelta(minutes=15), lambda: None):
        purchase_monitor_collection.run_monitor(collector, None)
    assert [call.args[1] for call in save.call_args_list] == (['000001', '000002'] if expected else [])
    assert collect.call_count == (2 if expected else 0)
    assert activation.called is not expected


@pytest.mark.parametrize(('limit', 'blocked', 'statuses'), [
    (3, False, ['CHECKED', 'CHECKED']),
    (1, False, ['CHECK_FAILED']),
    (3, True, ['CHECK_FAILED']),
])
def test_monitor_retry_respects_round_quota_and_host_backoff(monkeypatch, settings, limit, blocked, statuses):
    monitor = purchase_monitor_collection
    now = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    client = SimpleNamespace(blocked=False)
    calls = []
    saved = []

    def get(request, *, guard):
        guard()
        calls.append(request.code)
        if len(calls) == 1:
            client.blocked = blocked
            raise httpx.ReadTimeout('temporary')
        return SimpleNamespace(url=request.url, fetched_at=now, body=b'{}', headers={'content-type': 'application/json'})

    def collect(_collector, _context, parent, _previous, _day, read, _has_capacity, _overrides):
        read(SimpleNamespace(code=parent, url='https://example.test/', path='/'), 'CATALOG')
        return {'status': 'CHECKED'}

    client.get = get
    collector = SimpleNamespace(clock=lambda: now, client=client, scope_checker=Mock(), store=None)
    settings.ENVIRONMENT = 'formal'
    monkeypatch.setattr(collection_context, 'utc_now', lambda: now)
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: None)
    monkeypatch.setattr('pam.authentication.managed_accounts.investor_ids', lambda: ())
    monkeypatch.setattr(monitor, 'REQUEST_LIMIT', limit)
    monkeypatch.setattr(monitor, 'universe', lambda: {'000001': {'shares': []}, '000002': {'shares': []}})
    monkeypatch.setattr(monitor, 'checks_state', dict)
    monkeypatch.setattr(monitor, 'latest_overrides', lambda _: {})
    monkeypatch.setattr(monitor, '_collect_page', collect)
    monkeypatch.setattr(monitor, '_save_check', lambda _context, _parent, _previous, result: saved.append(result['status']))
    monkeypatch.setattr(monitor, 'monitor_spec', Mock())
    monkeypatch.setattr(monitor, '_check_context', Mock())
    monkeypatch.setattr(monitor, 'register_source', Mock())
    monkeypatch.setattr(monitor, 'run_short_write', lambda operation: operation())
    monkeypatch.setattr(monitor, 'archive', Mock())
    retry = pipeline.retry_transient
    monkeypatch.setattr(pipeline, 'retry_transient', lambda operation, **kwargs:
                        retry(operation, sleep=lambda _: None, **kwargs))

    with worker_context('fund-announcements', now, now + timedelta(minutes=15), lambda: None):
        monitor.run_monitor(collector, None)

    assert saved == statuses
    assert calls == (['000001', '000001', '000002'] if len(statuses) == 2 else ['000001'])


def test_gold_host_block_records_remaining_active_share_without_requesting_it(strategy_disk):
    from pam.market.retention import OwnerRegistry

    shares = gold_catalog.catalog()['shares']
    first = next(code for code in shares if code != '000307')
    next_code = next(code for code, share in shares.items()
                     if code != '000307' and share['parent_code'] != shares[first]['parent_code'])
    parents = [shares[code]['parent_code'] for code in (first, next_code)]
    run = SimpleNamespace(reader=SimpleNamespace(blocked=False), initial=None, totals={},
                          ordered=lambda: parents)

    def block(_request):
        run.reader.blocked = True
        return None

    run.get = Mock(side_effect=block)
    now = datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
    with (patch.object(gold_collectors, '_Run', return_value=run),
          patch('pam.jobs.collection_diagnostics.source_result') as diagnostic):
        result = gold_collectors.run_nav(slot=now, store=None, owners=OwnerRegistry(),
                                         guard=lambda: None, write_guard=lambda: None,
                                         selected_codes={first, next_code}, work='nav')
    assert run.get.call_count == 1
    assert result['unattempted'] == 1
    assert result['host_deferred']
    diagnostic.assert_called_once_with(next_code, 'update', 'SKIPPED',
                                       'FUND_RETURN_GOLD_NAV_UNATTEMPTED_HOST_BLOCK')
