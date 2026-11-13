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


@pytest.mark.parametrize(('backup_state', 'restore_state', 'main_pid', 'control_pid', 'expected'), [
    ('inactive', 'inactive', 0, 0, True),
    ('failed', 'inactive', 0, 0, True),
    ('inactive', 'failed', 0, 0, True),
    ('active', 'inactive', 41, 0, False),
    ('inactive', 'activating', 0, 0, False),
    ('deactivating', 'inactive', 0, 0, False),
    ('failed', 'inactive', 41, 0, False),
    ('failed', 'inactive', 0, 41, False),
])
def test_reference_admission_checks_live_maintenance(backup_state, restore_state, main_pid, control_pid, expected):
    from subprocess import CompletedProcess
    from pam.jobs.collection_resources import maintenance_clear

    def show(command, **kwargs):
        assert command[2] == 'show'
        rows = [f'Id={unit}\nLoadState=loaded\nActiveState={state}\nMainPID={pid}\nControlPID={control}\n'
                for unit, state, pid, control in (
                    ('pam-trial-backup-check.service', backup_state, main_pid, control_pid),
                    ('pam-trial-restore-check.service', restore_state, 0, 0),
                )]
        return CompletedProcess(command, 0, '\n'.join(rows))

    assert maintenance_clear(run=show) is expected


@pytest.mark.parametrize(('code', 'stdout'), [(1, ''), (0, ''), (0, 'ActiveState=inactive\n')])
def test_reference_admission_defers_if_live_state_cannot_be_read(code, stdout):
    from subprocess import CompletedProcess
    from pam.jobs.collection_resources import maintenance_clear

    assert not maintenance_clear(run=lambda command, **kwargs: CompletedProcess(command, code, stdout))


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
