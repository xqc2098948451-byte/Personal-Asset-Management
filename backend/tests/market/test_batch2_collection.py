from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from pam.jobs.collection_context import worker_context
from pam.market import gold_catalog, gold_collectors, purchase_monitor_collection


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
