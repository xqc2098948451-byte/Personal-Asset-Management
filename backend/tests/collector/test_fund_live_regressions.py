from datetime import date, timedelta
from collections import defaultdict
import json
import pytest
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_confirmed_funds import collection_context
from tests.collector.test_fund_live_collectors import AnnClient, NOW
from tests.collector.test_fund_announcements import parse
from tests.api.conftest import asset_env, asset_publication, asset_browser, publication_env
from tests.api.test_asset_sources import accepted_pool
from tests.api.test_asset_contracts import url


def test_review_c_share_resumption_cannot_open_a_share():
    result = parse('019441', 'C类份额恢复申购业务的公告',
        '公告送出日期2026年10月21日 基金主代码019441 下属分级基金的交易代码019441 019442。'
        '本公司决定自2026年10月21日起恢复本基金C类份额（019442）的申购业务，不再限制申购金额；A类份额仍按原公告执行。')
    actual = [(e['share_code'], e['status']) for e in result['events']]
    print('C_ONLY_RESUMPTION=' + json.dumps(actual))
    assert not any(e['share_code'] == '019441' and e['status'] == 'OPEN' for e in result['events'])


def test_review_subscription_only_cannot_suspend_dca():
    result = parse('040046', '暂停申购业务的公告',
        '公告送出日期2026年10月21日 基金主代码040046 下属分级基金的交易代码040046 014978。'
        '本基金自2026年10月21日起暂停申购业务，不影响定期定额投资业务。')
    actual = [(e['share_code'], e['status'], e['scope']) for e in result['events']]
    print('SUBSCRIPTION_ONLY=' + json.dumps(actual))
    assert not any(e['status'] == 'SUSPENDED' and e['scope'] == 'SUBSCRIPTION_AND_DCA' for e in result['events'])


class TwoPageClient(AnnClient):
    def get(self, request, *, guard):
        if request.kind != 'fc' or request.code != '019441':
            return super().get(request, guard=guard)
        from pam.market.http import PublicResponse
        from pam.market.confirmed_funds import catalog
        guard(); self.calls.append(request)
        row = dict(fundCode='019441', fundId=int(catalog()['parents']['019441']['fund_id']),
            reportName='调整大额申购（含定期定额投资）业务金额限制的公告', reportSendDate='2026-10-21',
            uploadInfoId=1595894, tableName='PDF')
        notices = [row] + [dict(row, uploadInfoId=9000000 + i, reportName='季度报告') for i in range(20)]
        body = json.dumps(dict(aaData=notices[request.offset:request.offset+20], iTotalRecords=21, iTotalDisplayRecords=21)).encode()
        return PublicResponse(body, {'content-type':'application/json'}, request.url, NOW)


def test_review_catalog_evidence_matches_the_page_containing_announcement(env, monkeypatch):
    from pam.market.fund_live_collectors import LiveFundCollectors
    from pam.market.models import FundDisclosure
    from pam.market.collection_reports import _validate
    collector = LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_:None,
        clock=lambda:NOW, client=TwoPageClient(), reporter=lambda c,r:_validate(r, context=c))
    collector.constraints(collection_context(env, 'purchase-constraint-refresh'))
    row = FundDisclosure.objects.get(kind='ANNOUNCEMENT')
    actual_ids = [str(v['uploadInfoId']) for v in json.loads(env['store'].read(row.catalog_evidence.body_id))['aaData']]
    print('CATALOG_PAGE=' + json.dumps(dict(document=row.document_id, bound_page_ids=actual_ids)))
    from pam.backup import split_all_sources_contract as backup
    from pam.backup.restore import RestoreInvalid
    monkeypatch.setattr(backup.legacy, 'validate_body_provenance', lambda *_:None)
    monkeypatch.setattr(backup, '_nav_tables', lambda _: {})
    monkeypatch.setattr(backup, '_objects', lambda _: defaultdict(dict,{'market_funddisclosure':{row.pk:row}}))
    try:
        backup.validate_body_provenance({}, env['store'].read, NOW.isoformat())
    except RestoreInvalid as exc:
        print('BACKUP_VALIDATION=' + str(exc))
    assert row.document_id in actual_ids


def test_review_conflicting_notices_cannot_keep_currently_available_label(accepted_pool, asset_browser, asset_publication):
    from tests.collector.test_fund_disclosure_store import announcement, NOW as ANN_NOW
    announcement(asset_publication, amount='80')
    announcement(asset_publication, amount='60', at=ANN_NOW + timedelta(minutes=1))
    data = asset_browser.get(url('equity/fund-pool') + '?limit=100').json()['data']
    target = next(v for v in data['members'] if v['share_code'] == '019441')
    fields = ('purchase_status','purchase_status_reason','business_state','availability_evidence_basis')
    print('CONFLICT_API=' + json.dumps({k:target[k] for k in fields}))
    assert target['purchase_status'] == 'UNKNOWN'
    assert target['business_state'] == 'UNRESOLVED'
    assert target['availability_evidence_basis'] == 'CURRENT_NOTICE_UNRESOLVED'

class EmptyCatalogClient(AnnClient):
    def get(self, request, *, guard):
        from pam.market.http import PublicResponse
        assert request.kind == 'fc'
        guard(); self.calls.append(request)
        return PublicResponse(json.dumps(dict(aaData=[],iTotalRecords=0,iTotalDisplayRecords=0)).encode(),
            {'content-type':'application/json'},request.url,NOW)


def test_review_no_new_announcement_still_produces_a_valid_unchanged_report(env):
    from pam.market.fund_live_collectors import LiveFundCollectors
    from pam.market.collection_reports import _validate
    collector = LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=EmptyCatalogClient(),reporter=lambda c,r:_validate(r,context=c))
    result = collector.constraints(collection_context(env,'purchase-constraint-refresh'))
    assert result.complete

def test_review_usd_only_announcement_cannot_suspend_cny():
    result = parse('040046', '美元份额暂停申购业务的公告',
        '公告送出日期2026年10月21日 基金主代码040046 下属美元份额代码040047 040048。'
        '本基金美元份额自2026年10月21日起暂停申购业务，人民币份额不受影响。')
    actual = [(e['share_code'], e['currency'], e['status']) for e in result['events']]
    print('USD_ONLY=' + json.dumps(actual))
    assert not any(e['currency'] == 'CNY' and e['status'] == 'SUSPENDED' for e in result['events'])


def test_review_api_preserves_exact_published_limit_semantics(accepted_pool, asset_browser, asset_publication):
    from tests.collector.test_fund_disclosure_store import announcement
    announcement(asset_publication)
    data = asset_browser.get(url('equity/fund-pool') + '?limit=100').json()['data']
    target = next(v for v in data['members'] if v['share_code'] == '019441')
    required = {'channel','scope','threshold_inclusive','aggregation_codes'}
    print('LIMIT_API=' + json.dumps(dict(limit_text=target['limit_text'],
        missing=sorted(required-set(target)))))
    assert required <= set(target)
    assert target['threshold_inclusive'] is False
    assert target['scope'] == 'DAILY_SINGLE_ACCOUNT_AGGREGATE'
    assert target['aggregation_codes'] == ['019441']
