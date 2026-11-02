from datetime import datetime, timezone
from hashlib import sha256
import importlib
import json

import pytest
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_confirmed_funds import collection_context, DetailFixtureClient
from tests.collector.test_fund_announcements import WJ

NOW=datetime(2026,11,2,0,tzinfo=timezone.utc)


def api():return importlib.import_module('pam.market.fund_live_collectors')


def test_metadata_job_publishes_changed_document_lists_for_only_55_cny_shares(env):
    client=DetailFixtureClient(changed=True); reports=[]
    from pam.market.collection_reports import _validate
    def reporter(context,report):
        _validate(report,context=context);reports.append(report)
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=client,reporter=reporter)
    # Fixture responses have an earlier actual capture; this test fixes that
    # clock explicitly rather than accepting historical captures as a live fetch.
    original=client.get
    def get(request,*,guard):
        from dataclasses import replace
        return replace(original(request,guard=guard),fetched_at=NOW)
    client.get=get
    result=collector.universe(collection_context(env,'fund-universe-refresh'))
    assert result.complete
    from pam.market.models import FundDisclosure
    assert FundDisclosure.objects.filter(kind='METADATA').count()==23
    assert len(reports[0]['items'])==55 and reports[0]['counts']['failed']==0
    assert len(client.calls)==23


class AnnClient:
    def __init__(self):self.calls=[]
    def get(self,request,*,guard):
        from pam.market.http import PublicResponse
        from pam.market.confirmed_funds import catalog
        guard();self.calls.append(request)
        if request.kind=='document':
            assert request.code=='019441' and request.offset==1595894
            return PublicResponse(('<html>'+WJ+'</html>').encode(),{'content-type':'text/html'},request.url,NOW)
        row=dict(fundCode='019441',fundId=int(catalog()['parents']['019441']['fund_id']),
            reportName='调整大额申购（含定期定额投资）业务金额限制的公告',reportSendDate='2026-10-21',
            uploadInfoId=1595894,tableName='PDF')
        rows=[row]if request.code=='019441'else[]
        return PublicResponse(json.dumps(dict(aaData=rows,iTotalRecords=len(rows),iTotalDisplayRecords=len(rows))).encode(),
            {'content-type':'application/json'},request.url,NOW)


def test_new_announcement_is_downloaded_once_parsed_and_committed_after_catalog_validation(env):
    reports=[];client=AnnClient()
    from pam.market.collection_reports import _validate
    def reporter(context,report):
        _validate(report,context=context);reports.append(report)
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=client,reporter=reporter)
    result=collector.constraints(collection_context(env,'purchase-constraint-refresh'))
    assert result.complete
    from pam.market.models import FundDisclosure
    row=FundDisclosure.objects.get(kind='ANNOUNCEMENT')
    assert row.document_id=='1595894' and row.catalog_evidence_id
    assert {e['limit']for e in row.payload['events']}=={'100'}
    assert len([r for r in client.calls if r.kind=='document'])==1
    assert reports[0]['counts']['failed']==0
    assert len(reports[0]['items'])==55


def test_document_request_is_exact_parent_and_id_with_no_foreign_target():
    api()
    from pam.market.eid_transport import LiveEIDRequest
    req=LiveEIDRequest.document('019441','1595894')
    assert req.path.endswith('instance_show_pdf_id.do') and req.query=='instanceid=1595894'
    with pytest.raises(ValueError):LiveEIDRequest.document('000055','1595894')
    with pytest.raises(ValueError):LiveEIDRequest.document('019441','https://example.com')


def test_nav_expansion_persists_52_eid_targets_and_keeps_manager_failures_honest(env,monkeypatch):
    from pam.market.confirmed_funds import catalog,confirmed_nav_codes
    from pam.market.fund_live_nav import nav_targets,_resource
    from pam.market.http import PublicResponse
    from pam.market.collection_reports import _validate
    from pam.jobs.market_refresh import MarketJobFailure
    data=catalog();reports=[];calls=[]
    class Client:
        def get(self,request,*,guard):
            guard();calls.append(request)
            if request.kind=='detail':
                raw=f"<td id='sp_fundCode'>{request.code}</td><td id='sp_fundName'>官方母基金</td>"
                for i,code in enumerate(data['parents'][request.code]['share_codes']):
                    row=data['shares'][code]
                    if row['currency']!='CNY':continue
                    binding=_resource['bindings'].get(code)
                    if not binding:continue
                    nav=row.get('nav')or{}
                    title=nav.get('eid_exact_title',binding['title']).removesuffix('更多').strip()
                    section=nav.get('eid_section_locator',binding['section']).removeprefix('#')
                    classification=nav.get('eid_classification',binding['classification'])
                    raw+=(f"<div id='{section}'><h3><span>{title}"
                        f"<a href='../disclose/list_net_classification.do?fundCode={request.code}&amp;classification={classification}'>更多</a>"
                        "</span></h3><table><tr><th>估值日期</th><th>单位净值</th><th>累计净值</th></tr>"
                        "<tr><td>2026-10-29</td><td>1.2</td><td>2.3</td></tr></table></div>")
                body=raw.encode();mime='text/html'
            else:
                code=request.code;row=data['shares'][code]
                binding=row.get('nav')or _resource['query_bindings'][code]
                body=json.dumps(dict(aaData=[dict(code=code,shortName=binding.get('eid_raw_share_name',binding.get('short_name')),
                    fund={'idStr':row['fund_id']},classification={'code':binding.get('eid_classification',binding.get('classification'))},
                    valuationDate='2026-10-29',shareNetValue='1.2',totalNetValue='2.3')])).encode();mime='application/json'
            return PublicResponse(body,{'content-type':mime},request.url,NOW)
    def reporter(context,report):_validate(report,context=context);reports.append(report)
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=Client(),reporter=reporter)
    def manager_unavailable(*args,**kwargs):raise ValueError('Synthetic test deliberately omits manager HTTP.')
    monkeypatch.setattr(collector.manager,'refresh',manager_unavailable)
    context=collection_context(env,'fund-nav-refresh',{'codes':[c.code for c in nav_targets()]})
    with pytest.raises(MarketJobFailure):collector.nav(context)
    expected={c.code for c in nav_targets()}-set(__import__('pam.market.funds',fromlist=['NAV_CONTRACTS']).NAV_CONTRACTS)
    accepted={r.payload['instrument']for r in env['m'].Observation.objects.filter(kind='nav')}
    assert accepted==expected
    assert len(accepted)==52 and len(reports[0]['items'])==58 and reports[0]['counts']['failed']==6
    details=[r.code for r in calls if r.kind=='detail']
    assert len(details)==len(set(details))
    assert all(r.kind!='nav'or data['shares'][r.code]['currency']=='CNY'for r in calls)
