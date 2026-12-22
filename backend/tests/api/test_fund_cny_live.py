from datetime import datetime, timedelta, timezone
from tests.api.test_asset_sources import accepted_pool
from tests.api.test_asset_contracts import url
from tests.collector.test_fund_disclosure_store import metadata
from tests.collector.test_fund_disclosures import detail


def test_pool_excludes_every_usd_share_before_pagination(accepted_pool,asset_browser):
    body=asset_browser.get(url('equity/fund-pool')+'?limit=100').json()
    assert body['pagination']['count']==55
    shares = {r['share_code']: r for r in body['data']['members']}
    for code, direct, agent in [('539001', '50', '10'), ('000834', '100', '10'), ('022523', '100', '100')]:
        channels = shares[code]['channels']
        assert channels['direct']['limit_text'] == shares[code]['limit_text'] == direct
        assert channels['agent']['limit_text'] == agent
        assert channels['agent']['aggregation_codes'] == [code]
        assert channels['agent']['threshold_inclusive'] is (code != '022523')
    assert len(body['data']['members'])==55
    assert all(row['currency']=='CNY'for row in body['data']['members'])


def test_pool_includes_batch_fee_rates_and_reuses_versioned_response(accepted_pool, asset_browser, monkeypatch):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from pam.api import equity
    from pam.market.fund_product_summary_store import read_product_summary
    from django.utils import timezone as django_timezone

    path = url('equity/fund-pool') + '?limit=100'
    with CaptureQueriesContext(connection) as sql:
        first = asset_browser.get(path)
    assert first.status_code == 200
    members = first.json()['data']['members']
    assert all('comprehensive_rate' in row for row in members)
    fee_queries = [row['sql'] for row in sql if 'ROW_NUMBER' in row['sql'] and 'fundproductsummaryresult' in row['sql']]
    assert len(fee_queries) == 1
    admitted = next(row for row in members if row['comprehensive_rate'] is not None)
    summary = read_product_summary(admitted['share_code'], at=django_timezone.now())['summary']
    assert admitted['comprehensive_rate'] == summary['comprehensive_rate']
    monkeypatch.setattr(equity, 'pool_fee_rates', lambda *args: (_ for _ in ()).throw(AssertionError('cache missed')))
    second = asset_browser.get(path)
    assert second.json()['data'] == first.json()['data']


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


def test_pool_reads_reparsed_management_company_and_old_original_still_replays(
    accepted_pool, asset_browser, asset_publication, monkeypatch,
):
    from pam.backup.split_all_sources_contract import validate_metadata_original
    from pam.market import fund_disclosure_store, fund_disclosures
    from tests.collector.test_fund_disclosure_store import NOW

    body = detail() + ('<table><tr><td>基金管理人</td><td>示例基金管理有限公司</td>'
        '<td>基金托管人</td><td>示例银行</td></tr></table>').encode()
    with monkeypatch.context() as old_parser:
        old_parser.setattr(fund_disclosure_store, 'parse_metadata',
            lambda parent, raw: fund_disclosures.parse_metadata(parent, raw, legacy_manager=True))
        previous = metadata(asset_publication, body)
    assert previous.payload['manager_name'] is None
    current = metadata(asset_publication, body, NOW + timedelta(seconds=1))
    assert current.pk != previous.pk
    validate_metadata_original(previous, body)
    validate_metadata_original(current, body)
    after = asset_browser.get(url('equity/fund-pool') + '?limit=100').json()
    assert next(r for r in after['data']['members'] if r['share_code'] == '000834')['manager_name'] == '示例基金管理有限公司'


def test_pool_page_sql_is_bounded(accepted_pool, asset_browser):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def queries(limit):
        with CaptureQueriesContext(connection) as sql:
            body = asset_browser.get(url('equity/fund-pool') + f'?limit={limit}').json()
        assert len(body['data']['members']) == limit
        return len(sql)

    small = queries(2)
    assert queries(55) <= small + 2
