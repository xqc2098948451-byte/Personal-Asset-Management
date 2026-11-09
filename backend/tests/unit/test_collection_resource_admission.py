from datetime import datetime,timezone

import pytest

from pam.jobs import calendar_collection_policy as policy


@pytest.fixture
def active(monkeypatch):
    monkeypatch.setattr(policy,'_value',None)
    policy.install_policy(policy.expected_manifest('2026-11-08T00:00:00+00:00'))
    return datetime(2026,11,9,10,tzinfo=timezone.utc)


def test_pool_reserves_actual_per_child_caps(active):
    from pam.jobs.collection_resources import can_start,limits
    assert limits('fund-fees',active)['memory_mib']==512
    assert limits('fund-nav',active)['memory_mib']==192
    assert limits('fund-announcements',active)['memory_mib']==384
    assert can_start('fund-nav',active,{'fund-fees':active,'dividend-fees':active})
    assert not can_start('fund-metadata',active,{'fund-fees':active,'dividend-fees':active,'fund-nav':active})


def test_abc_renderer_has_headroom_without_expanding_collection_pool(active):
    # Native offline renderer proof: 48 tasks exhausts pids and Page.enable
    # times out; 96 passes with a 73-task peak and no pids/memory rejections.
    from pam.jobs.collection_resources import limits, POOL_MIB
    bound = limits('abc-bond', active)
    assert 73 < bound['tasks_max'] <= 96
    assert bound['memory_mib'] == 512 and POOL_MIB == 1280
    # The largest memory-admissible ordinary combination still fits the
    # unchanged 160-task parent (ABC plus four 192MiB / 16-task workers).
    ordinary = limits('fund-nav', active)
    assert bound['memory_mib'] + 4 * ordinary['memory_mib'] == POOL_MIB
    assert bound['tasks_max'] + 4 * ordinary['tasks_max'] <= 160


def test_disabled_or_old_slot_keeps_original_launch(monkeypatch,active):
    from pam.jobs.collection_resources import can_start,limits
    old=datetime(2026,11,7,10,tzinfo=timezone.utc)
    assert limits('fund-fees',old) is None
    assert can_start('fund-fees',old,{str(i):old for i in range(20)})
    monkeypatch.setattr(policy,'_value',None)
    assert limits('fund-fees',active) is None


def test_backup_active_or_unknown_blocks_forward_reference(active):
    from pam.jobs.collection_resources import maintenance_clear
    assert not maintenance_clear(run=lambda *a,**k: type('R',(),{'returncode':0,'stdout':'active\ninactive\n'})())
    assert maintenance_clear(run=lambda *a,**k: type('R',(),{'returncode':3,'stdout':'inactive\ninactive\n'})())
    assert not maintenance_clear(run=lambda *a,**k: type('R',(),{'returncode':1,'stdout':''})())


def test_guard_forward_overlay_does_not_rewrite_legacy_manifest(active,monkeypatch):
    from pam.config import trial_resource_policy as resource
    monkeypatch.setattr(resource,'_sealed',None)
    resource.install_policy(resource.expected_manifest())
    assert resource.expected_manifest()['processes']['storage_guard']['cpu_percent']==5
    assert resource.process_limits('storage_guard')['cpu_percent']==20
    assert resource.business_limits()['cpu_percent']==160


def test_backup_waits_reference_naturally_without_restarting_it(active,monkeypatch):
    from pam.config import trial_backup_bridge as bridge
    states=iter(['active','active','inactive'])
    monkeypatch.setattr(bridge,'show',lambda name:{'ActiveState':next(states)})
    calls=[]
    monkeypatch.setattr(bridge,'alive',lambda *args:calls.append('guard'))
    monkeypatch.setattr(bridge.time,'sleep',lambda seconds:calls.append(seconds))
    bridge.reference_drain(object(),active)
    assert calls==['guard',.5,'guard',.5]


def test_launch_priority_keeps_old_positions_and_equal_deadline_fifo(active):
    from pam.jobs.collection_resources import ordered_due
    old=datetime(2026,11,7,10,tzinfo=timezone.utc)
    pending=(('fund-product-summary-refresh',active),('fund-universe-refresh',old),
        ('purchase-constraint-refresh',active),('fund-nav-refresh',active))
    assert ordered_due(pending)==(pending[2],pending[1],pending[3],pending[0])
    assert ordered_due((('fund-product-summary-refresh',old),('fund-nav-refresh',old)))==(
        ('fund-product-summary-refresh',old),('fund-nav-refresh',old))
