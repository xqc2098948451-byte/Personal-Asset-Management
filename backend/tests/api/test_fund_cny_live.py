from datetime import datetime, timezone
from tests.api.test_asset_sources import accepted_pool
from tests.api.test_asset_contracts import url
from tests.collector.test_fund_disclosure_store import metadata
from tests.collector.test_fund_disclosures import detail


def test_pool_excludes_every_usd_share_before_pagination(accepted_pool,asset_browser):
    body=asset_browser.get(url('equity/fund-pool')+'?limit=100').json()
    assert body['pagination']['count']==55
    assert len(body['data']['members'])==55
    assert all(row['currency']=='CNY'for row in body['data']['members'])


def test_pool_current_metadata_name_comes_from_persisted_source_not_build_time(accepted_pool,asset_browser,asset_publication):
    row=metadata(asset_publication,detail(name='大成纳斯达克100指数联接基金新简称'))
    body=asset_browser.get(url('equity/fund-pool')+'?limit=100').json()
    target=next(r for r in body['data']['members']if r['share_code']=='000834')
    assert target['fund_name']=='大成纳斯达克100指数联接基金新简称'
    assert target['share_name'].endswith('A')
    assert target['metadata_identity']==str(row.pk)
    assert target['metadata_observed_at']==row.observed_at.isoformat()


def test_pool_new_notice_body_overrides_old_limit_with_actual_source_dates(accepted_pool,asset_browser,asset_publication):
    from tests.collector.test_fund_disclosure_store import announcement
    row=announcement(asset_publication,amount='80')
    data=asset_browser.get(url('equity/fund-pool')+'?limit=100').json()['data']
    targets=[r for r in data['members']if r['share_code']in('019441','019442')]
    assert len(targets)==2
    assert all(r['purchase_status']=='LIMITED'and r['limit_text']=='80'and r['source_date']=='2026-10-21'for r in targets)
    assert all(r['constraint_observation_id']==str(row.pk)for r in targets)
    assert data['constraint_source']['snapshot_version']=='FUND_LIVE_CNY_V3'


def test_latest_missing_manager_stays_unknown_despite_archived_manager(accepted_pool,asset_browser,asset_publication):
    before=asset_browser.get(url('equity/fund-pool')+'?limit=100').json()
    assert next(r for r in before['data']['members'] if r['share_code']=='000834')['manager_name']
    metadata(asset_publication,detail())
    after=asset_browser.get(url('equity/fund-pool')+'?limit=100').json()
    assert next(r for r in after['data']['members'] if r['share_code']=='000834')['manager_name'] is None
