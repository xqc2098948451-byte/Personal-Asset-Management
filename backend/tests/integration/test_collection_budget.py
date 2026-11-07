from datetime import datetime,timedelta,timezone
import pytest
from pam.jobs.collection_context import worker_context
from pam.market.collection_reports import claim_collection_batch,BudgetUnavailable
from pam.market.source_policy import SourceCoordinator

AT=datetime(2026,11,6,10,tzinfo=timezone.utc)


def test_evening_slots_no_jitter_cooldown_and_old_spend_carried(strategy_disk):
    claim_collection_batch(None,'SOURCE02','old',AT-timedelta(hours=1))
    for n in range(4):
        slot=AT+timedelta(hours=n)
        with worker_context('fund-metadata',slot,slot+timedelta(minutes=15),lambda:None):
            claim_collection_batch(None,'SOURCE02','new'+str(n),slot+timedelta(seconds=10-n))
            with pytest.raises(BudgetUnavailable):
                claim_collection_batch(None,'SOURCE02','duplicate'+str(n),slot+timedelta(seconds=11))
    slot=AT+timedelta(hours=4)
    with worker_context('fund-metadata',slot,slot+timedelta(minutes=15),lambda:None):
        with pytest.raises(BudgetUnavailable):claim_collection_batch(None,'SOURCE02','exhausted',slot)


def test_abc_half_hour_scope_does_not_relax_other_lanes():
    slot=AT-timedelta(minutes=30)
    with worker_context('abc-bond',slot,slot+timedelta(minutes=15),lambda:None):
        coordinator=SourceCoordinator(approved_slot=slot)
        assert coordinator._approved_slot==slot
    with pytest.raises(ValueError):SourceCoordinator(approved_slot=slot)


@pytest.mark.parametrize('forward',[False,True])
def test_short_windows_have_send_priority_only_under_forward_policy(strategy_disk,monkeypatch,forward):
    from pam.jobs import calendar_collection_policy as policy
    from pam.jobs.models import SystemSetting
    from pam.market.host_admission import acquire
    monkeypatch.setattr(policy,'_value',None)
    policy.install_policy(policy.expected_manifest('2026-11-08T00:00:00+00:00'))
    at=datetime(2026,11,9 if forward else 7,10,tzinfo=timezone.utc)
    SystemSetting.objects.create(key='collection-host:eid.csrc.gov.cn',value=dict(schema=1,highest=None,
        next=(at+timedelta(seconds=5.1)).isoformat(),until=None,
        queue=[dict(id='heavy',deadline=(at+timedelta(minutes=50)).isoformat())]))
    with worker_context('fund-nav',at,at+timedelta(minutes=15),lambda:None):
        assert not acquire('eid.csrc.gov.cn','short',at+timedelta(minutes=15),at=at)
        assert acquire('eid.csrc.gov.cn','short',at+timedelta(minutes=15),at=at+timedelta(seconds=6)) is forward
