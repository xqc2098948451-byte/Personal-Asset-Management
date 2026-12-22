from datetime import datetime,timedelta,timezone
import json
from types import SimpleNamespace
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


def test_sunday_qqqm_refresh_publishes_before_slow_fund_catalogues(env, monkeypatch):
    from pam.jobs.collection_context import worker_context
    from pam.jobs.models import SystemSetting
    from pam.market import fund_return_collection as collector
    from pam.market.fund_return_contracts import share_scope
    from pam.market.fund_return_models import FundReturnInput, FundReturnResult
    from pam.market.fund_return_store import QQQM_GROWTH_URL, accept_input, archive_evidence, read_comparisons

    monkeypatch.setattr(scope, '_value', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.KEY, version=1, value=scope.expected_manifest())
    monkeypatch.setattr(collector, 'utc_now', lambda: SUNDAY)
    store = env['store']
    earlier = SUNDAY - timedelta(days=1)

    def proof(url, body):
        return archive_evidence(body=body, url=url, captured_at=earlier, store=store, write_guard=lambda: None)

    def growth(end, pct):
        return json.dumps(dict(cusip='46138G649', currency='USD', performanceName='growthOf10K',
            baseline=10000, timePeriod='10Y', inceptionDate='2020-10-13', effectiveDate='2026-10-31',
            lineChartData=[dict(type='Shareclass', label='Invesco NASDAQ 100 ETF', data=[
                dict(date='2026-06-30', value=10000, returnPercent=0),
                dict(date='2026-09-30', value=end, returnPercent=pct)])])).encode()

    benchmark = proof(QQQM_GROWTH_URL, growth(10100, 1))
    accept_input('BENCHMARK', 'QQQM', '2026Q3',
        dict(nav_return_pct='1', as_of_date='2026-09-30', reason=None), benchmark, observed_at=earlier)
    report = proof('http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123', b'report')
    for code in share_scope('NASDAQ100'):
        accept_input('DOMESTIC', code, '2026Q3',
            dict(nav_return_pct='3', publication_date='2026-10-26'), report, observed_at=earlier)
    rates = proof('https://www.safe.gov.cn/AppStructured/hlw/RMBQuery.do', b'fx')
    for endpoint, rate in (('2026-06-30', '7'), ('2026-09-30', '6.93')):
        accept_input('FX', endpoint, '2026Q3', dict(date=endpoint, cny_per_usd=rate), rates, observed_at=earlier)

    calls = []

    def wire(url, guard):
        guard()
        calls.append(url)
        if url != QQQM_GROWTH_URL:
            raise RuntimeError('fixture collected benchmark before interruption')
        return SimpleNamespace(body=growth(10200, 2), url=url, fetched_at=SUNDAY)

    with worker_context('fund-returns', SUNDAY, SUNDAY + timedelta(minutes=15), lambda: None):
        with pytest.raises(RuntimeError, match='fixture collected benchmark before interruption'):
            run_fund_return_collection(at=SUNDAY, slot_at=SUNDAY, store=store,
                guard=lambda: None, write_guard=lambda: None, fetch=wire)

    assert calls[0] == QQQM_GROWTH_URL
    assert calls.count(QQQM_GROWTH_URL) == 1
    assert FundReturnInput.objects.filter(identity='QQQM', period='2026Q3').count() == 2
    official_results = FundReturnResult.objects.filter(attempt__request_key__startswith='dng-api.invesco.com/')
    assert set(official_results.values_list('reason', flat=True)) == {
        'FUND_RETURN_RAW_CAPTURED', 'FUND_RETURN_PARSE_ACCEPTED',
    }
    comparison = read_comparisons('NASDAQ100', '2026Q3', at=SUNDAY)
    assert comparison['benchmark_usd_return_pct'] == '2'
    assert len(comparison['rows']) == 41
    assert all(row['status'] == 'AVAILABLE' and row['benchmark_cny_return_pct'] == '0.98'
        and row['deviation_pp'] == '2.02' for row in comparison['rows'])


def test_lane_health_remains_readable_before_and_after_optional_enable(env,monkeypatch):
    from types import SimpleNamespace
    from pam.jobs import collection_scope
    from pam.api.collection_lane_health import read_lanes
    monkeypatch.setattr(scope,'_value',None)
    monkeypatch.setattr(collection_scope,'enabled',lambda profile:True)
    profile=SimpleNamespace(data_root=env['db'].parent)
    before=read_lanes(profile,reports={})
    baseline = {r['lane'] for r in before}
    assert baseline == set(collection_scope.active_lanes().values())
    assert 'fund-returns' not in baseline
    scope.install_scope(scope.expected_manifest())
    after=read_lanes(profile,reports={})
    assert len(after) == len(before) + 1
    assert {r['lane'] for r in after} == baseline | {'fund-returns'}
    assert next(r for r in after if r['lane']=='fund-returns')['status']=='PENDING'


@pytest.mark.parametrize('lane',('fund-returns','fund-fees'))
def test_failed_handler_retains_specific_input_failure_in_monitor(env,monkeypatch,lane):
    from types import SimpleNamespace
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition,JobRun
    from pam.api.collection_lane_health import read_lanes
    monkeypatch.setattr(collection_scope,'enabled',lambda profile:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:{'fixture-job':lane})
    definition=JobDefinition.objects.create(job_key='fixture-job',handler_key='fixture-job',start_at=SUNDAY,interval_seconds=3600)
    JobRun.objects.create(definition=definition,scheduled_slot=SUNDAY,status='FAILED',started_at=SUNDAY,finished_at=SUNDAY,
        config_version=1,error_category='SOURCE_FAILED')
    if lane=='fund-returns':
        from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
        attempt=FundReturnAttempt.objects.create(request_key='www.invesco.com/proof/x',slot_at=SUNDAY,claimed_at=SUNDAY)
        FundReturnResult.objects.create(attempt=attempt,status='FAILED',reason='FUND_RETURN_NETWORK_TIMEOUT',completed_at=SUNDAY)
        reason='FUND_RETURN_NETWORK_TIMEOUT'
    else:
        from pam.market.fund_product_summary_models import FundProductSummaryAttempt,FundProductSummaryResult
        attempt=FundProductSummaryAttempt.objects.create(code='017641',local_date=SUNDAY.date(),slot_at=SUNDAY,claimed_at=SUNDAY)
        FundProductSummaryResult.objects.create(attempt=attempt,status='FAILED',reason='EID_SUMMARY_HTTP_403',completed_at=SUNDAY)
        reason='EID_SUMMARY_HTTP_403'
    row=read_lanes(SimpleNamespace(data_root=env['db'].parent),reports={})[0]
    assert row['status']=='FAILED' and row['reason']==reason
