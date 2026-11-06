from datetime import datetime,timezone
import pytest
from pam.market import fund_return_scope as scope
from pam.market.fund_return_collection import run_fund_return_collection
from tests.collector.test_retention_foundation import env,market_template

SUNDAY=datetime(2026,11,8,12,tzinfo=timezone.utc)


def test_disabled_scope_does_not_touch_network():
    assert run_fund_return_collection(at=SUNDAY,slot_at=SUNDAY,store=None,guard=lambda:None,write_guard=lambda:None)['status']=='DISABLED'


def test_request_attempt_is_spent_before_wire_and_not_replayed(env,monkeypatch):
    from pam.jobs.models import SystemSetting
    from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
    from pam.market import fund_return_collection as collector
    monkeypatch.setattr(scope,'_value',None);scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.KEY,version=1,value=scope.expected_manifest())
    monkeypatch.setattr(collector,'utc_now',lambda:SUNDAY)
    calls=[]
    def wire(url,guard):
        guard();assert FundReturnAttempt.objects.filter(slot_at=SUNDAY).count()>len(calls)
        calls.append(url);raise ValueError('FUND_RETURN_NETWORK')
    result=run_fund_return_collection(at=SUNDAY,slot_at=SUNDAY,store=env['store'],guard=lambda:None,write_guard=lambda:None,fetch=wire)
    assert result['failed']>0 and result['failed']==len(calls)
    count=len(calls)
    run_fund_return_collection(at=SUNDAY,slot_at=SUNDAY,store=env['store'],guard=lambda:None,write_guard=lambda:None,fetch=wire)
    assert len(calls)==count and FundReturnResult.objects.count()==count
    monkeypatch.setattr(scope,'_value',None)


def test_lane_health_remains_readable_before_and_after_optional_enable(env,monkeypatch):
    from types import SimpleNamespace
    from pam.jobs import collection_scope
    from pam.api.collection_lane_health import read_lanes
    monkeypatch.setattr(scope,'_value',None)
    monkeypatch.setattr(collection_scope,'enabled',lambda profile:True)
    profile=SimpleNamespace(data_root=env['db'].parent)
    before=read_lanes(profile,reports={})
    assert len(before)==11 and all(r['lane']!='fund-returns' for r in before)
    scope.install_scope(scope.expected_manifest())
    after=read_lanes(profile,reports={})
    assert len(after)==12
    assert next(r for r in after if r['lane']=='fund-returns')['status']=='PENDING'
