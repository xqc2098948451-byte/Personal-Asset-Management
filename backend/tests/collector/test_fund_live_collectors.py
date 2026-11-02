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
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=client,reporter=lambda c,r:reports.append(r))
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
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=client,reporter=lambda c,r:reports.append(r))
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
