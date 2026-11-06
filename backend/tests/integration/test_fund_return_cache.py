from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from pam.market import fund_return_collection as collector,fund_return_scope as scope
from pam.market.fund_return_store import archive_evidence
from tests.collector.test_retention_foundation import env,market_template


def test_failed_document_body_is_retried_at_next_slot(env,monkeypatch):
    from pam.jobs.models import SystemSetting
    from pam.market.fund_return_models import FundReturnInput
    at=datetime(2026,11,8,12,tzinfo=timezone.utc);clock=[at]
    monkeypatch.setattr(scope,'_value',None);scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.KEY,version=1,value=scope.expected_manifest())
    monkeypatch.setattr(collector,'utc_now',lambda:clock[0])
    monkeypatch.setattr(collector,'share_scope',lambda:{'017641':{'parent_code':'017641'}})
    monkeypatch.setattr(collector,'catalog_data',lambda:{'parents':{'017641':{'fund_id':'13137'}}})
    monkeypatch.setattr(collector,'period_complete',lambda period,at:False)
    url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1471330'
    catalog='<tr><td>2026-10-26</td><td><a href="instance_show_pdf_id.do?instanceid=1471330">2026年第三季度报告</a></td></tr>'.encode()
    calls=[]
    def wire(target,guard):
        guard()
        if 'fund_detail' in target:return SimpleNamespace(body=catalog,url=target,fetched_at=clock[0])
        if target==url:calls.append(target);return SimpleNamespace(body=b'temporary HTML instead of PDF',url=target,fetched_at=clock[0])
        raise ValueError('FUND_RETURN_NETWORK')
    for day in (0,7):
        clock[0]=at+timedelta(days=day)
        result=collector.run_fund_return_collection(at=clock[0],slot_at=clock[0],store=env['store'],guard=lambda:None,write_guard=lambda:None,fetch=wire)
        assert result['failed']>0
    assert len(calls)==2
    assert not FundReturnInput.objects.filter(kind='DOMESTIC').exists()
