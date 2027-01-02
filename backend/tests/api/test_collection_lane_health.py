from types import SimpleNamespace
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from pam.api.collection_lane_health import read_lanes


def test_fx_closed_run_projection_retains_real_faults(strategy_disk, tmp_path):
    from datetime import datetime, timedelta, timezone
    from pam.api.collection_lane_health import _lane_faults
    from pam.api.system_health import _jobs
    from pam.jobs.formal_collection_scope import FormalMarketProfile
    from pam.jobs.models import JobDefinition, JobRun

    slot = datetime(2026, 10, 1, 1, 30, tzinfo=timezone.utc)
    key = 'fx-rate-refresh'
    definition = JobDefinition.objects.create(job_key=key, handler_key=key, enabled=True,
        start_at=slot, interval_seconds=86400)
    profile = FormalMarketProfile(slot, tmp_path, fx_enabled=True)
    for i, (status, reason) in enumerate([('FAILED', 'FX_NOT_PUBLISHED_TODAY'),
                                           ('SUCCEEDED', ''), ('FAILED', 'FX_SOURCE_FAILED')]):
        start = slot + timedelta(days=i)
        at = start + timedelta(minutes=1)
        run = JobRun.objects.create(definition=definition, scheduled_slot=start, status=status,
            error_category=reason, config_version=1, started_at=start, finished_at=at)
        row, = read_lanes(profile, at=at, active_from=slot, reports={}, job_lanes={key: 'fx-rate'})
        job = next(item for item in _jobs() if item['job_id'] == str(definition.pk))
        assert row['today']['status'] == ('NOT_DUE' if i < 2 else 'FAILED')
        if i < 2:
            assert row['status'] == 'UNCHANGED' and not row['today']['unresolved']
            assert job['last_outcome'] == 'SUCCEEDED' and not job['error_category']
            assert not _lane_faults(JobRun.objects.all(), {definition.pk: 'fx-rate'})
        else:
            assert row['status'] == job['last_outcome'] == 'FAILED'
        run.refresh_from_db()
        assert run.status == status
    row, = read_lanes(profile, at=datetime(2027, 1, 1, 3, tzinfo=timezone.utc),
                      active_from=slot, reports={}, job_lanes={key: 'fx-rate'})
    assert row['today']['reason'] == 'TODAY_CALENDAR_UNAVAILABLE'


@pytest.mark.parametrize('reason,covered', [
    ('EID_COMPREHENSIVE_NOT_DISCLOSED', True),
    ('EID_COMPREHENSIVE_NOT_MEASURED', True),
    ('LATEST_SUMMARY_CHECK_FAILED', False),
    ('EID_COMPREHENSIVE_VALUE_AMBIGUOUS', False),
    (None, False),
])
def test_official_fee_coverage_requires_a_value_or_explicit_reason(monkeypatch, reason, covered):
    from datetime import datetime, timezone
    from unittest.mock import patch
    from pam.api.collection_lane_health import _gold_result, _dividend_fee_month_complete
    from pam.market import gold_store, fee_monthly_policy
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.gold_data_models import GoldFundDataRevision

    at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    payload = dict(comprehensive_rate=None, reason=reason)
    monkeypatch.setattr(fee_monthly_policy, 'active', lambda _: False)
    assert _dividend_fee_month_complete({'023614': payload}, at) is covered
    monkeypatch.setattr(gold_store, 'pool', lambda *args, **kwargs: dict(rows=[
        dict(fees=payload, fee_reason=reason, verified_fee_month='2026-12')]))
    row = dict(lane='gold-fees', checked_at=None)
    run = SimpleNamespace(scheduled_slot=at, started_at=at, finished_at=at, status='SUCCEEDED')
    with patch.object(FundReturnResult.objects, 'filter', return_value=FundReturnResult.objects.none()), \
            patch.object(GoldFundDataRevision.objects, 'filter', return_value=GoldFundDataRevision.objects.none()):
        _gold_result(row, run)
    assert row['status'] == ('UNCHANGED' if covered else 'PENDING')
    assert ('verified_fee_month' in row) is covered


def test_active_monitor_splits_fund_groups_and_reads_added_notice_lanes(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime, timezone
    from pam.jobs import collection_scope, weekly_fund_policy
    from pam.jobs.models import JobDefinition, JobRun, SystemSetting
    from pam.market.fund_return_contracts import share_scope
    from pam.market.purchase_monitor_collection import ACTIVATION_KEY

    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(weekly_fund_policy,'active_at',lambda *_:True)
    jobs={'fund-nav-refresh':'fund-nav','fund-universe-refresh':'fund-metadata',
          'fund-product-summary-refresh':'fund-fees','fund-return-refresh':'fund-returns',
          'purchase-constraint-refresh':'fund-announcements','dividend-nav-refresh':'dividend-nav',
          'gold-nav-refresh':'gold-nav','dividend-fee-refresh':'dividend-fees','gold-fee-refresh':'gold-fees'}
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:jobs)
    slot=datetime(2026,11,23,10,tzinfo=timezone.utc)
    runs={}
    for job in jobs:
        definition=JobDefinition.objects.create(job_key=job,handler_key=job,start_at=slot,interval_seconds=3600)
        runs[job]=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,
            status='SUCCEEDED',started_at=slot,finished_at=slot)
    sp=share_scope('SP500')
    nd=share_scope('NASDAQ100')
    SystemSetting.objects.create(key=ACTIVATION_KEY,value=True,version=1)
    SystemSetting.objects.create(key='scheduled-nav-union-v1',version=1,value=dict(
        slot=slot.isoformat(),codes=[],closed=[next(iter(sp))],unknown=[next(iter(nd))]))
    items=[dict(code=code,status='PUBLISHED',business_date=None,reason='') for code in sp]
    items.append(dict(code=next(iter(nd)),status='FAILED',business_date=None,reason='CURRENT_METADATA_VALIDATION_FAILED'))
    reports={'SOURCE02':dict(run_id=str(runs['fund-universe-refresh'].pk),checked_at=slot.isoformat(),
        items=items,status='FAILED',business_dates=[],counts={'published':len(sp)})}
    rows={row['lane']:row for row in read_lanes(SimpleNamespace(data_root=tmp_path),reports=reports,at=slot)}
    for lane in ('fund-nav','fund-metadata','fund-fees','fund-returns','fund-announcements'):
        assert lane not in rows
        for group in ('SP500','NASDAQ100'):
            assert rows[f'{lane}-{group}']['groups']==[group]
    assert rows['fund-nav-SP500']['reason']=='NAV_MARKET_CLOSED'
    assert rows['fund-nav-NASDAQ100']['reason']=='NAV_CALENDAR_UNKNOWN'
    for lane in ('dividend-nav','dividend-fees','gold-nav','gold-fees'):
        prefix, category=lane.split('-')
        group={'gold':'GOLD','dividend':'DIVIDEND'}[prefix]
        shared=f'fund-{category}-{group}'
        assert shared not in rows
        assert rows[lane]['groups']==[group]
        assert [check['lane'] for check in rows[lane]['source_checks']]==[lane,shared]
    assert rows['fund-metadata-SP500']['status']=='CHANGED'
    assert rows['fund-metadata-NASDAQ100']['reason']=='CURRENT_METADATA_VALIDATION_FAILED'
    for lane, group in (('dividend-announcements','DIVIDEND'),('gold-announcements','GOLD')):
        assert rows[lane]['groups']==[group]
        assert rows[lane]['round_checked']==0
        assert rows[lane]['checked_at'] is None
        assert rows[lane]['reason']=='PURCHASE_MONITOR_NOT_YET_CHECKED'


def test_merging_fund_monitor_rows_retains_failures_and_their_exact_windows():
    from pam.api.fund_collection_monitor import combine_shared_rows

    base=dict(lane='gold-nav',name='黄金基金净值',groups=['GOLD'],frequency='DAILY',
        status='CHANGED',checked_at='2026-11-23T11:04:00+00:00',business_date='2026-11-23',
        scheduled_slot='2026-11-23T11:00:00+00:00',next_slot=None,reason=None,
        round_checked=4,round_expected=4,today=dict(status='COMPLETED',phase='WITHIN'))
    shared={**base,'lane':'fund-nav-GOLD','status':'FAILED','business_date':None,
            'checked_at':'2026-11-23T10:02:00+00:00','scheduled_slot':'2026-11-23T10:00:00+00:00',
            'reason':'EXACT_CNY_NAV_VALIDATION_FAILED','today':dict(status='FAILED',phase='BETWEEN'),
            'round_checked':1,'round_expected':1}
    row,=combine_shared_rows([shared,base])
    assert row['lane']=='gold-nav'
    assert row['status']=='FAILED' and row['reason']==shared['reason']
    assert row['checked_at']==shared['checked_at'] and row['today']==shared['today']
    assert row['business_date'] is None
    assert row['source_checks'][0]['business_date']=='2026-11-23'
    assert 'round_expected' not in row
    assert row['source_checks'][0]['round_checked']==4 and row['source_checks'][1]['round_checked']==1
    base.update(status='PENDING',reason=None,today={'status':'WAITING','phase':'WITHIN'})
    shared.update(status='PENDING',reason='NAV_CALENDAR_UNKNOWN',today={'status':'UNKNOWN','phase':'WITHIN'})
    row,=combine_shared_rows([base,shared])
    assert row['reason']=='NAV_CALENDAR_UNKNOWN' and row['today']['status']=='UNKNOWN'

def test_merged_monitor_uses_only_proven_skips_for_their_own_job():
    from datetime import datetime, timezone
    from pam.api.fund_collection_monitor import apply_component_skip, combine_shared_rows

    slot=datetime(2026,11,23,10,tzinfo=timezone.utc)
    base=dict(lane='gold-fees',status='UNCHANGED',reason=None,checked_at=None,business_date=None,
        scheduled_slot=slot,next_slot=None,today=dict(status='OVERDUE',phase='BETWEEN',window_start=slot,reason='TODAY_WINDOW_MISSED'))
    shared={**base,'lane':'fund-fees-GOLD','today':dict(base['today'])}
    apply_component_skip(base, SimpleNamespace(status='SKIPPED',scheduled_slot=slot,error_category='SKIPPED_BUDGET'))
    apply_component_skip(shared, SimpleNamespace(status='SKIPPED',scheduled_slot=slot,error_category='MISSED_SLOT'))
    row,=combine_shared_rows([shared,base])
    assert row['today']['status']=='OVERDUE'
    assert row['source_checks'][0]['today']['status']=='NOT_DUE'
    assert row['source_checks'][1]['today']['status']=='OVERDUE'

def test_scoped_nav_distinguishes_budget_skip_from_incomplete_archived_receipt():
    from datetime import datetime, timezone
    from pam.api.fund_collection_monitor import _nav_state, _window

    slot=datetime(2026,11,23,10,tzinfo=timezone.utc)
    run=SimpleNamespace(pk='round',scheduled_slot=slot,status='SUCCEEDED',finished_at=slot)
    report=dict(run_id='round',status='PUBLISHED',checked_at=slot.isoformat(),
        items=[dict(code='000001',status='PUBLISHED',business_date='2026-11-20',reason='')])
    facts=_nav_state(run,report,{'000001','000002'},None)
    assert facts['status']=='PENDING' and facts['business_date']=='2026-11-20'
    assert 'round_expected' not in facts
    report.update(status='SKIPPED',reason='SOURCE_BUDGET_UNAVAILABLE',items=[])
    facts=_nav_state(run,report,{'000001','000002'},None)
    assert facts==dict(status='UNCHANGED',reason='SOURCE_BUDGET_UNAVAILABLE')
    row=dict(lane='fund-nav',checked_at=None,scheduled_slot=slot,**facts)
    today=_window(row,SimpleNamespace(enabled=True,start_at=slot),run,slot)
    assert today['status']=='NOT_DUE'


@pytest.mark.parametrize('outstanding,items,status,reason', [
    (set(), [], 'UNCHANGED', 'NAV_CATCHUP_ALREADY_COVERED'),
    ({'000002'}, [], 'PENDING', 'FUND_GROUP_COVERAGE_INCOMPLETE'),
    (set(), [dict(code='000001', status='FAILED', reason='EXACT_CNY_NAV_VALIDATION_FAILED')],
     'FAILED', 'EXACT_CNY_NAV_VALIDATION_FAILED'),
])
def test_catchup_uses_pre_slot_evidence_without_hiding_actual_failures(
        monkeypatch, outstanding, items, status, reason):
    from datetime import datetime, timezone
    from pam.api.fund_collection_monitor import _nav_state, _window
    from pam.api import fund_collection_monitor
    from pam.market import nav_collection_scope

    slot = datetime(2026, 12, 1, 1, 5, tzinfo=timezone.utc)
    run = SimpleNamespace(pk='round', scheduled_slot=slot, status='SUCCEEDED', finished_at=slot)
    frozen = dict(slot=slot.isoformat(), codes=['000001', '000002'], closed=[], unknown=[])
    report = dict(run_id='round', status='UNCHANGED_RECONFIRMED', checked_at=slot.isoformat(), items=items)
    monkeypatch.setattr(fund_collection_monitor, 'nav_catchup_slot', lambda _: True)

    def check(lane, codes, at, *, captured_by):
        assert (lane, at, captured_by) == ('fund-nav', slot, slot)
        return codes & outstanding

    monkeypatch.setattr(nav_collection_scope, 'catchup_nav_codes', check)
    facts = _nav_state(run, report, set(frozen['codes']), frozen)
    assert (facts['status'], facts['reason']) == (status, reason)
    if not outstanding and not items:
        from pam.jobs import collection_schedule

        monkeypatch.setattr(collection_schedule, 'slots',
                            lambda lane, day: (slot,) if day == slot.date() else ())
        row = dict(lane='fund-nav', scheduled_slot=slot, **facts)
        today = _window(row, SimpleNamespace(enabled=True, start_at=slot), run, slot, active_from=slot)
        assert (today['status'], today['reason']) == ('NOT_DUE', reason)
        shared = {**row, 'lane': 'fund-nav-GOLD', 'today': {'status': 'NOT_DUE', 'reason': reason}}
        dedicated = {**shared, 'lane': 'gold-nav', 'reason': 'NO_ACTIVE_NAV_TARGETS',
                     'today': {'status': 'NOT_DUE', 'reason': 'NO_ACTIVE_NAV_TARGETS'}}
        merged, = fund_collection_monitor.combine_shared_rows([dedicated, shared])
        assert merged['reason'] == reason

def test_scoped_returns_do_not_treat_old_comparisons_as_a_successful_failed_round(strategy_disk,monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.api.fund_collection_monitor import _return_state
    from pam.market.fund_return_contracts import share_scope
    from pam.market.fund_return_models import FundReturnComparison

    slot=datetime(2026,11,22,12,tzinfo=timezone.utc)
    monkeypatch.setattr(FundReturnComparison,'clean',lambda self:None)
    for period, day in (('2026Q3','2026-09-30'),('2025Y','2025-12-31')):
        FundReturnComparison.objects.create(index='SP500',period=period,payload_hash=period.zfill(64),
            observed_at=slot-timedelta(days=7),payload=dict(bounds={'end':day},rows=[
                dict(status='AVAILABLE',deviation_pp='0.5',reason=None),
                dict(status='PENDING',deviation_pp=None,reason='REPORT_PERIOD_NOT_COVERED')]))
    run=SimpleNamespace(scheduled_slot=slot,started_at=slot,
        finished_at=slot+timedelta(minutes=1),status='FAILED')
    row=_return_state('SP500',run,share_scope('SP500'),run.finished_at)
    assert row==dict(status='PENDING',reason='FUND_GROUP_RECEIPT_UNAVAILABLE',
                    business_date='2026-09-30',checked_at=None)

def test_abc_missing_diagnostic_or_no_accepted_sides_cannot_claim_changed(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime,timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition,JobRun
    from pam.api import quote_diagnostic
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:{'bond-quote-refresh':'abc-bond'})
    slot=datetime(2026,11,10,3,30,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='bond-quote-refresh',handler_key='bond-quote-refresh',start_at=slot,interval_seconds=3600)
    run=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='SUCCEEDED',attempt=1,started_at=slot,finished_at=slot)
    report=dict(run_id=str(run.pk),checked_at=slot.isoformat(),business_dates=['2026-11-10'],status='PUBLISHED',counts={'published':1})
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={'SOURCE05':report},at=slot)[0]
    assert row['status']=='UNKNOWN' and row['reason']=='SOURCE05_NOT_OBSERVED'
    monkeypatch.setattr(quote_diagnostic,'for_run',lambda *a:dict(checked_at=slot.isoformat(),outcome='SUCCEEDED',update_state='UNKNOWN',reason='SOURCE05_NO_ACCEPTED_SIDES'))
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={'SOURCE05':report},at=slot)[0]
    assert row['status']=='PENDING' and row['reason']=='SOURCE05_NO_ACCEPTED_SIDES'


def test_pending_lanes_are_read_only_and_do_not_claim_source_success(strategy_disk,tmp_path,monkeypatch):
    from pam.jobs import collection_scope
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    with CaptureQueriesContext(connection)as queries:
        rows=read_lanes(SimpleNamespace(data_root=tmp_path))
    assert len(rows) == 7
    assert {'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'}.isdisjoint(row['lane'] for row in rows)
    assert all(row['status']=='PENDING'and row['checked_at']is None for row in rows)
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE'))for q in queries)


def test_today_missing_unstarted_run_has_real_deadline_and_no_writes(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime, timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda: {'fund-nav-refresh':'fund-nav'})
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='fund-nav-refresh',handler_key='fund-nav-refresh',
        start_at=slot,interval_seconds=3600)
    JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='QUEUED')
    with CaptureQueriesContext(connection) as queries:
        rows=read_lanes(SimpleNamespace(data_root=tmp_path),at=slot.replace(minute=16))
    assert rows[0]['today']['status']=='OVERDUE'
    assert rows[0]['today']['window_end']==slot.replace(minute=15)
    assert rows[0]['checked_at'] is None
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE')) for q in queries)


def test_new_running_round_retains_last_failed_result_until_success(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda: {'fund-nav-refresh':'fund-nav'})
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='fund-nav-refresh',handler_key='fund-nav-refresh',start_at=slot-timedelta(days=1),interval_seconds=3600)
    old=slot-timedelta(days=1)
    failed = JobRun.objects.create(definition=definition,scheduled_slot=old,config_version=1,status='FAILED',
        started_at=old,finished_at=old+timedelta(minutes=1),error_category='SOURCE_FETCH_FAILED')
    JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='RUNNING',started_at=slot)
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=1))[0]
    assert row['today']['status']=='RUNNING'
    assert row['today']['unresolved']==dict(run_id=str(failed.pk),job_key=definition.job_key,checked_at=old+timedelta(minutes=1),scheduled_slot=old,reason='SOURCE_FETCH_FAILED')
    assert row['today']['continuing'] is True
    # A fresh failure is still part of the uninterrupted fault chain.
    current=JobRun.objects.get(definition=definition,scheduled_slot=slot)
    current.status='FAILED';current.finished_at=slot+timedelta(minutes=1);current.error_category='SOURCE_FETCH_FAILED';current.save()
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['today']['continuing'] is True
    current.status='SUCCEEDED';current.error_category='';current.save()
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['today']['unresolved'] is None


def test_source_receipt_iso_times_are_read_without_conversion_errors(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition,JobRun
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:{'fund-nav-refresh':'fund-nav'})
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='fund-nav-refresh',handler_key='fund-nav-refresh',start_at=slot-timedelta(days=1),interval_seconds=3600)
    old=slot-timedelta(days=1)
    failed=JobRun.objects.create(definition=definition,scheduled_slot=old,config_version=1,status='FAILED',started_at=old,finished_at=old+timedelta(minutes=1),error_category='SOURCE_FETCH_FAILED')
    reports={'SOURCE01':dict(run_id=str(failed.pk),checked_at=failed.finished_at.isoformat(),business_dates=['2026-11-06'],status='FAILED',counts={'published':0})}
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports=reports,at=slot)[0]
    assert row['today']['status']=='FAILED' and row['today']['continuing'] is True
    current=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='RUNNING',started_at=slot)
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports=reports,at=slot+timedelta(minutes=1))[0]
    assert row['today']['continuing'] is True and row['today']['unresolved']['checked_at']==failed.finished_at.isoformat()
    current.status='SUCCEEDED';current.finished_at=slot+timedelta(minutes=2);current.save()
    reports['SOURCE01'].update(run_id=str(current.pk),checked_at=current.finished_at.isoformat(),status='PUBLISHED',counts={'published':1})
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports=reports,at=slot+timedelta(minutes=3))[0]
    assert row['today']['status']=='COMPLETED'
    assert row['checked_at']==current.finished_at.isoformat()


def test_retired_reference_failures_are_excluded(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from uuid import uuid4
    from pam.jobs import collection_scope
    from pam.market import intraday_reference_scope
    from pam.market.intraday_reference_models import IntradayReferenceAttempt,IntradayReferenceResult
    from pam.api import collection_day_health
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:{})
    monkeypatch.setattr(intraday_reference_scope,'enabled',lambda:True)
    monkeypatch.setattr(collection_day_health,'_calendar_known',lambda *_:True)
    slot=datetime(2026,11,10,15,tzinfo=timezone.utc)
    for day in (-1,0):
        when=slot+timedelta(days=day)
        from pam.market.intraday_reference_contracts import request_url,source_spec
        attempt=IntradayReferenceAttempt.objects.create(feed_key='SP500',slot_at=when,claimed_at=when,
            token=uuid4(),host=source_spec('SP500').host,request_url=request_url('SP500'))
        IntradayReferenceResult.objects.create(attempt=attempt,status='FAILED',reason='INTRADAY_NETWORK_FAILED',completed_at=when+timedelta(seconds=1))
    rows = read_lanes(SimpleNamespace(data_root=tmp_path), reports={}, at=slot+timedelta(seconds=2))
    assert rows == []


def test_successful_fee_noop_uses_committed_job_proof_without_claiming_new_source_data(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun, JobBatch
    from pam.api import fund_product_summary_health
    monkeypatch.setattr(fund_product_summary_health,'product_summary_health',lambda **_: {
        'status':'HEALTHY','reason':None,'failed_attempt_count':0})
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda: {'fund-product-summary-refresh':'fund-fees'})
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='fund-product-summary-refresh',handler_key='fund-product-summary-refresh',start_at=slot,interval_seconds=3600)
    run=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='SUCCEEDED',started_at=slot,finished_at=slot+timedelta(minutes=1))
    JobBatch.objects.create(run=run,batch_key='official-product-summary-daily',committed_at=run.finished_at,
        checkpoint=dict(source='EID_PRODUCT_SUMMARIES',attempted=0,succeeded=0),result={})
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['status']=='UNCHANGED'
    assert row['checked_at']==run.finished_at
    assert row['business_date'] is None
    monkeypatch.setattr(fund_product_summary_health,'product_summary_health',lambda **_: {
        'status':'PARTIAL','reason':'EID_SUMMARY_COLLECTION_FAILED','failed_attempt_count':1})
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['status']=='FAILED'
    assert row['reason']=='EID_SUMMARY_COLLECTION_FAILED'
    # Even a real per-share result is not complete lane recovery.
    from unittest.mock import MagicMock, patch
    from pam.market.fund_product_summary_models import FundProductSummaryResult
    with patch.object(FundProductSummaryResult.objects,'filter') as results:
        successful=MagicMock()
        successful.order_by.return_value.first.return_value=SimpleNamespace(completed_at=run.finished_at)
        successful.order_by.return_value.values.return_value=[dict(status='SUCCEEDED',reason='EID_SUMMARY_PUBLISHED',
                                                                   completed_at=run.finished_at)]
        failed=MagicMock()
        failed.order_by.return_value.first.return_value=None
        results.side_effect=lambda **kwargs: failed if kwargs.get('status')=='FAILED' else successful
        row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['status']=='FAILED' and row['reason']=='EID_SUMMARY_COLLECTION_FAILED'


def test_dividend_fee_noop_reuses_accepted_coverage_not_unknown(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market import dividend_data_store,fee_monthly_policy as monthly
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda: {'dividend-fee-refresh':'dividend-fees'})
    monkeypatch.setattr(dividend_data_store,'current_fee_payloads',lambda *_: {
        str(i): {'comprehensive_rate':'0.50'} for i in range(149)})
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='dividend-fee-refresh',handler_key='dividend-fee-refresh',start_at=slot,interval_seconds=3600)
    run=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='SUCCEEDED',started_at=slot,finished_at=slot+timedelta(minutes=1))
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['status']=='UNCHANGED'
    assert row['checked_at']==run.finished_at
    assert row['business_date'] is None
    monkeypatch.setattr(monthly,'active',lambda *_:True)
    progress={str(i):{'month':'2026-11','debt':False} for i in range(149)}
    monkeypatch.setattr(monthly.Progress,'read',lambda *_:{'schema':1,'items':progress})
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['status']=='UNCHANGED'
    progress['0']['debt']=True
    old=slot-timedelta(days=1)
    JobRun.objects.create(definition=definition,scheduled_slot=old,config_version=1,status='FAILED',started_at=old,
        finished_at=old+timedelta(minutes=1),error_category='SOURCE_FETCH_FAILED')
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]
    assert row['status']=='FAILED' and row['reason']=='SOURCE_FETCH_FAILED'
    assert row['today']['continuing'] is True
    for hour in (1,2):
        next_slot=slot+timedelta(hours=hour)
        JobRun.objects.create(definition=definition,scheduled_slot=next_slot,config_version=1,status='SUCCEEDED',
            started_at=next_slot,finished_at=next_slot+timedelta(minutes=1))
        if hour==1:
            from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
            attempt=FundReturnAttempt.objects.create(request_key='dividend-fee/document/other/fixture',slot_at=next_slot,claimed_at=next_slot)
            FundReturnResult.objects.create(attempt=attempt,status='SUCCEEDED',reason='FUND_RETURN_DIVIDEND_FEE_PARSED',
                completed_at=next_slot+timedelta(seconds=1))
        row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=2))[0]
        assert row['status']=='FAILED' and row['today']['continuing'] is True
    progress['0']['debt']=False
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=2))[0]
    assert row['status']=='UNCHANGED' and row['today']['unresolved'] is None


@pytest.mark.parametrize('lane,job', [('fund-fees','fund-product-summary-refresh'),('dividend-fees','dividend-fee-refresh')])
def test_full_fee_recovery_survives_next_running_round_but_new_failure_remains(strategy_disk,tmp_path,monkeypatch,lane,job):
    from datetime import datetime,timedelta,timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition,JobRun,JobBatch
    from pam.api import fund_product_summary_health,collection_lane_health
    from pam.market import dividend_data_store
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:{job:lane})
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key=job,handler_key=job,
        start_at=slot-timedelta(days=1),interval_seconds=3600)
    old=slot-timedelta(days=1)
    JobRun.objects.create(definition=definition,scheduled_slot=old,config_version=1,status='FAILED',
        started_at=old,finished_at=old+timedelta(minutes=1),error_category='OLD_SOURCE_FAILED')
    recovered=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='SUCCEEDED',
        started_at=slot,finished_at=slot+timedelta(minutes=1))
    JobBatch.objects.create(run=recovered,batch_key='official-product-summary-daily',committed_at=recovered.finished_at,
        checkpoint=dict(source='EID_PRODUCT_SUMMARIES',attempted=0,succeeded=0),result={})
    calls=[]
    def coverage(*,at,read_progress=True):
        calls.append((at,read_progress))
        return dict(status='HEALTHY',reason=None) if at==recovered.finished_at else dict(
            status='PARTIAL',reason='EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE')
    monkeypatch.setattr(collection_lane_health, '_first_possible_fund_fee_recovery', lambda: recovered.finished_at)
    monkeypatch.setattr(fund_product_summary_health,'product_summary_health',coverage)
    monkeypatch.setattr(fund_product_summary_health, 'recovered_summary', lambda candidates: next(
        (row for row in candidates if coverage(at=row.finished_at, read_progress=False)['status']=='HEALTHY'), None))
    monkeypatch.setattr(dividend_data_store,'current_fee_payloads',lambda *_:{str(i):{'comprehensive_rate':'0.50'} for i in range(149)})
    monkeypatch.setattr(collection_lane_health,'_dividend_fee_month_complete',lambda current,at,read_progress=True,**kwargs:
        coverage(at=at,read_progress=read_progress)['status']=='HEALTHY')
    assert read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=2))[0]['status']=='UNCHANGED'
    next_slot=slot+timedelta(hours=1)
    current=JobRun.objects.create(definition=definition,scheduled_slot=next_slot,config_version=1,status='RUNNING',started_at=next_slot)
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=1))[0]
    assert row['today']['status']=='RUNNING' and row['today']['unresolved'] is None
    assert (recovered.finished_at,False) in calls
    current.status='FAILED';current.finished_at=next_slot+timedelta(minutes=2);current.error_category='NEW_SOURCE_FAILED';current.save()
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=3))[0]
    assert row['today']['unresolved']['scheduled_slot']==next_slot
    assert row['today']['unresolved']['reason']=='NEW_SOURCE_FAILED'


def test_forward_unchanged_document_is_uncertain_share_recovery_not_continuing_failure(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition,JobRun
    from pam.market import dividend_data_store,fee_monthly_policy as monthly
    from pam.market.models import RawBody
    from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult,FundReturnEvidence
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:{'dividend-fee-refresh':'dividend-fees'})
    monkeypatch.setattr(monthly,'active',lambda *_:True)
    monkeypatch.setattr(monthly.calendar,'active_at',lambda *_:True)
    slot=datetime(2026,11,10,10,tzinfo=timezone.utc)
    old=slot-timedelta(days=1)
    definition=JobDefinition.objects.create(job_key='dividend-fee-refresh',handler_key='dividend-fee-refresh',start_at=old,interval_seconds=3600)
    JobRun.objects.create(definition=definition,scheduled_slot=old,config_version=1,status='FAILED',started_at=old,
        finished_at=old+timedelta(minutes=1),error_category='SOURCE_FETCH_FAILED')
    recovered=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='SUCCEEDED',started_at=slot,finished_at=slot+timedelta(minutes=1))
    # Accepted old share payloads are provided by the existing store adapter.
    # The real immutable document result has no processed-share list.
    body=RawBody.objects.create(content_hash='a'*64,size=1)
    url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=9001'
    evidence=FundReturnEvidence.objects.create(request_url=url,body=body,captured_at=old-timedelta(days=12))
    attempt=FundReturnAttempt.objects.create(request_key='dividend-fee/document/009051/fixture',slot_at=slot,claimed_at=slot)
    FundReturnResult.objects.create(attempt=attempt,status='UNCHANGED',reason='FUND_RETURN_DIVIDEND_FEE_PARSED',
        completed_at=slot+timedelta(seconds=1),evidence=evidence)
    current={str(i):dict(comprehensive_rate='0.50',catalog_row={'fundCode':'009051'},document_url=url,document_sha256=body.pk) for i in range(149)}
    monkeypatch.setattr(dividend_data_store,'current_fee_payloads',lambda *_:current)
    current['1'].update(comprehensive_rate=None, reason='EID_COMPREHENSIVE_NOT_DISCLOSED')
    current['2'].update(comprehensive_rate=None, reason='EID_COMPREHENSIVE_NOT_MEASURED')
    progress={code:{'month':'2026-11','debt':False} for code in current}
    monkeypatch.setattr(monthly.Progress,'read',lambda *_:{'schema':1,'items':progress})
    assert read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=recovered.finished_at)[0]['status']=='UNCHANGED'
    next_slot=slot+timedelta(hours=1)
    JobRun.objects.create(definition=definition,scheduled_slot=next_slot,config_version=1,status='RUNNING',started_at=next_slot)
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=1))[0]
    assert row['today']['unresolved']['recovery_status']=='UNKNOWN'
    assert row['today']['continuing'] is False
    assert row['today']['unresolved']['checked_at']==old+timedelta(minutes=1)
    current['0']['document_sha256']='b'*64
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=1))[0]
    assert row['today']['continuing'] is True
    assert 'recovery_status' not in row['today']['unresolved']
    current['0']['document_sha256']=body.pk
    failed=FundReturnAttempt.objects.create(request_key='dividend-fee/document/009051/new',slot_at=next_slot,claimed_at=next_slot)
    FundReturnResult.objects.create(attempt=failed,status='FAILED',reason='FUND_RETURN_DIVIDEND_FEE_FETCH_FAILED',
        completed_at=next_slot+timedelta(seconds=1))
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=next_slot+timedelta(minutes=1))[0]
    assert row['status']=='FAILED' and row['today']['unresolved']['scheduled_slot']==next_slot
    assert row['today']['unresolved'].get('recovery_status') is None


def test_announcement_groups_use_only_their_own_receipts_and_business_dates(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.market import announcement_checks as checks
    at = datetime(2026,11,23,12,tzinfo=timezone.utc)
    monkeypatch.setattr(checks,'share_scope',lambda group: {'A':{}} if group=='SP500' else {'C':{}})
    receipts = {'A': dict(result='UNCHANGED_RECONFIRMED', date='2026-11-01', identity='fact-a', state='OPEN',
                           checked_at=at, reason=None),
                'C': dict(result='FAILED', date=None, identity=None,state=None,checked_at=at-timedelta(minutes=2),
                          reason='EID_NOTICE_FAILED')}
    first, second = [checks.group_state(group,receipts,at) for group in ('SP500','NASDAQ100')]
    assert (first['status'],first['business_date'],first['checked_at']) == ('UNCHANGED','2026-11-01',at)
    assert (second['status'],second['business_date'],second['checked_at']) == ('FAILED',None,at-timedelta(minutes=2))
    assert checks.group_state('SP500',{},at)['status'] == 'UNKNOWN'
    assert checks.usable(receipts,'A','fact-a',at)
    assert not checks.usable(receipts,'A','fact-a',at+timedelta(days=1))
    assert not checks.usable(receipts,'A','old-fact',at) and not checks.usable(receipts,'C','fact-a',at)


def test_rolling_announcement_monitor_attributes_zero_request_skip_to_its_group(strategy_disk, tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.jobs import formal_collection_scope
    from pam.jobs.models import JobBatch, JobDefinition, JobRun
    from pam.market import purchase_monitor_collection, purchase_monitor_scope

    slot = datetime(2026, 12, 2, 3, 8, tzinfo=timezone.utc)
    start = slot.replace(hour=0, minute=0)
    at = slot + timedelta(minutes=2)
    monkeypatch.setattr(formal_collection_scope, 'rolling_announcement_activation', lambda: start)
    monkeypatch.setattr(formal_collection_scope, 'formal_policy_active', lambda: True)
    monkeypatch.setattr(purchase_monitor_scope, 'universe', lambda: {
        '000307': {'pool': 'GOLD', 'shares': {'000307': 'A'}},
        '021707': {'pool': 'DIVIDEND', 'shares': {'021707': 'A'}},
    })
    monkeypatch.setattr(purchase_monitor_collection, 'checks_state', lambda **_: {
        '000307': dict(status='CHECKED', reviewed_on='2026-12-02', checked_at=start.isoformat()),
        '021707': dict(status='CHECK_FAILED', reason='CATALOGUE_CHANGED',
                       attempt_on='2026-12-02', attempt_at=start.isoformat()),
    })
    jobs = {'purchase-constraint-gold-refresh': 'gold-announcements',
            'purchase-constraint-dividend-refresh': 'dividend-announcements'}
    for key in jobs:
        definition = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=start, interval_seconds=3600)
        if key == 'purchase-constraint-gold-refresh':
            run = JobRun.objects.create(definition=definition, scheduled_slot=slot, started_at=slot,
                finished_at=at, config_version=1, status='SUCCEEDED')
            JobBatch.objects.create(run=run, batch_key=purchase_monitor_collection.ROUND_BATCH,
                checkpoint={'reason': purchase_monitor_collection.ALREADY_COMPLETE, 'requests': 0},
                result={}, committed_at=at)
    rows = {row['lane']: row for row in read_lanes(
        SimpleNamespace(data_root=tmp_path), reports={}, at=at, job_lanes=jobs, active_from=start)}
    gold = rows['gold-announcements']
    assert (gold['status'], gold['round_requests'], gold['parents_checked']) == ('UNCHANGED', 0, 1)
    assert gold['today']['status'] == 'NOT_DUE'
    assert gold['today']['reason'] == purchase_monitor_collection.ALREADY_COMPLETE
    assert rows['dividend-announcements']['failed_items'][0]['code'] == '021707'


def test_independent_announcement_monitor_projects_each_run_and_its_retry(strategy_disk, tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.jobs import formal_collection_scope
    from pam.jobs.models import JobBatch, JobDefinition, JobRun
    from pam.market.announcement_checks import PREFIX
    from pam.market.fund_return_contracts import share_scope

    active_from = datetime(2026, 12, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(formal_collection_scope, 'announcement_split_activation', lambda: active_from)
    nasdaq_slot = active_from + timedelta(hours=10, minutes=20)
    sp500_slot = nasdaq_slot + timedelta(hours=1)
    rolling_slot = nasdaq_slot + timedelta(hours=4)
    jobs = {
        'purchase-constraint-refresh': 'fund-announcements',
        'purchase-constraint-nasdaq100-refresh': 'fund-announcements-nasdaq100',
        'purchase-constraint-sp500-refresh': 'fund-announcements-sp500',
    }
    definitions = {lane: JobDefinition.objects.create(job_key=job, handler_key=job,
        start_at=active_from, interval_seconds=3600) for job, lane in jobs.items()}

    def run(lane, slot, items=None, *, error=''):
        stamp = slot + timedelta(minutes=1)
        receipt = JobRun.objects.create(definition=definitions[lane], scheduled_slot=slot, started_at=slot,
            finished_at=stamp, config_version=1, status='FAILED' if error else 'SUCCEEDED', error_category=error)
        if items:
            JobBatch.objects.create(run=receipt, batch_key=PREFIX+'fixture', result={}, committed_at=stamp,
                checkpoint={'shares': items, 'checked_at': stamp.isoformat()})

    def covered(group, date):
        return {code: dict(result='UNCHANGED_RECONFIRMED', date=date, identity=code, state='OPEN', reason=None)
                for code in share_scope(group)}

    def rows_at(at):
        return {row['lane']: row for row in read_lanes(SimpleNamespace(data_root=tmp_path), reports={},
            at=at, job_lanes=jobs, active_from=active_from)}

    nasdaq = covered('NASDAQ100', '2026-12-01')
    sp500 = covered('SP500', '2026-11-30')
    failed_code = next(iter(nasdaq))
    missing_code = next(code for code in nasdaq if code != failed_code)
    failed_item = dict(result='FAILED', date=None, identity=None, state=None, reason='EID_NOTICE_SOURCE_BACKOFF')
    run('fund-announcements-nasdaq100', nasdaq_slot,
        {**{code: fact for code, fact in nasdaq.items() if code != missing_code}, failed_code: failed_item},
        error='SOURCE_FAILED')
    run('fund-announcements-sp500', sp500_slot, sp500)

    rows = rows_at(sp500_slot + timedelta(minutes=2))
    assert set(rows) == {'fund-announcements-SP500', 'fund-announcements-NASDAQ100',
                         'dividend-announcements', 'gold-announcements'}
    sp = rows['fund-announcements-SP500']
    nd = rows['fund-announcements-NASDAQ100']
    assert (sp['status'], sp['business_date'], sp['succeeded_count'], sp['failed_count']) == (
        'UNCHANGED', '2026-11-30', len(sp500), 0)
    assert (nd['status'], nd['business_date'], nd['succeeded_count'], nd['failed_count']) == (
        'PARTIAL', '2026-12-01', len(nasdaq)-2, 1)
    assert nd['round_checked'] == len(nasdaq)-1 and nd['round_expected'] == len(nasdaq)
    assert [(item['code'], item['reason']) for item in nd['failed_items']] == [
        (failed_code, 'EID_NOTICE_SOURCE_BACKOFF')]
    assert (sp['scheduled_slot'], nd['scheduled_slot']) == (sp500_slot, nasdaq_slot)
    assert sp['today']['window_start'] == sp500_slot
    assert nd['today']['window_start'] == nasdaq_slot
    assert rows['gold-announcements']['today']['window_start'] == rolling_slot

    nasdaq_retry = nasdaq_slot + timedelta(hours=2)
    sp500_retry = sp500_slot + timedelta(hours=2)
    run('fund-announcements-nasdaq100', nasdaq_retry, {code: nasdaq[code] for code in (failed_code, missing_code)})
    run('fund-announcements-sp500', sp500_retry)
    rows = rows_at(sp500_retry + timedelta(minutes=2))
    nd = rows['fund-announcements-NASDAQ100']
    sp = rows['fund-announcements-SP500']
    assert (nd['scheduled_slot'], nd['status'], nd['round_checked'], nd['succeeded_count'], nd['failed_items']) == (
        nasdaq_retry, 'UNCHANGED', 2, len(nasdaq), [])
    assert (sp['scheduled_slot'], sp['status'], sp['round_checked'], sp['succeeded_count']) == (
        sp500_retry, 'UNCHANGED', 0, len(sp500))


def test_running_partial_round_only_replaces_its_own_share_check(strategy_disk,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from pam.jobs.models import JobDefinition,JobRun,JobBatch
    from pam.market import announcement_checks as checks
    at=datetime(2026,11,23,11,tzinfo=timezone.utc)
    monkeypatch.setattr(checks,'share_scope',lambda group=None: {'A':{},'B':{}})
    definition=JobDefinition.objects.create(job_key='purchase-constraint-refresh',handler_key='purchase-constraint-refresh',
                                            start_at=at,interval_seconds=3600)
    earlier=JobRun.objects.create(definition=definition,scheduled_slot=at,started_at=at,config_version=1,status='SUCCEEDED')
    current=JobRun.objects.create(definition=definition,scheduled_slot=at+timedelta(hours=1),
                                  started_at=at+timedelta(hours=1),config_version=1,status='RUNNING')
    def receipt(run,code,status):
        stamp=run.scheduled_slot+timedelta(minutes=1)
        item=dict(result=status,identity=code,state='OPEN',date='2026-11-01',reason=None)
        JobBatch.objects.create(run=run,batch_key=checks.PREFIX+code,
            checkpoint=dict(shares={code:item},checked_at=stamp.isoformat()),result={},committed_at=stamp)
    for code in ('A','B'):
        receipt(earlier,code,'UNCHANGED_RECONFIRMED')
    middle=current.scheduled_slot
    assert checks.usable(checks.latest(middle),'A','A',middle)
    receipt(current,'A','FAILED')
    after=middle+timedelta(minutes=2)
    evidence=checks.latest(after)
    assert not checks.usable(evidence,'A','A',after) and checks.usable(evidence,'B','B',after)
    assert checks.for_run(current,after).keys()=={'A'}


def test_unknown_gold_calendar_and_unmapped_demand_do_not_hide_index_failure(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition,JobRun,JobBatch
    from pam.api import collection_lane_health as health
    at=datetime(2026,11,23,11,tzinfo=timezone.utc)
    lanes={'fund-nav-refresh':'fund-nav','gold-nav-refresh':'gold-nav'}
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda:lanes)
    for key,lane in lanes.items():
        definition=JobDefinition.objects.create(job_key=key,handler_key=key,start_at=at,interval_seconds=3600)
        gold = lane=='gold-nav'
        run=JobRun.objects.create(definition=definition,scheduled_slot=at,started_at=at,finished_at=at+timedelta(minutes=1),
            config_version=1,status='SUCCEEDED' if gold else 'FAILED',error_category='' if gold else 'SOURCE_FAILED')
        JobBatch.objects.create(run=run,batch_key='scheduled-nav-demand',result={},committed_at=at,
            checkpoint=dict(unmapped=0 if gold else 2,calendar_unknown=1 if gold else 0,closed=0))
        if gold:
            JobBatch.objects.create(run=run,batch_key='scheduled-nav-scope',result={},committed_at=at,
                checkpoint=dict(target_count=0,profile_count=0,accepted_count=0))
    rows={r['lane']:r for r in health.read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=at+timedelta(minutes=2))}
    assert rows['fund-nav']['status']=='FAILED'
    assert rows['gold-nav']['reason']=='NAV_CALENDAR_UNKNOWN'
    assert rows['nav-unmapped']['reason']=='NAV_SOURCE_UNMAPPED'

def test_fee_recovery_skips_rounds_before_any_possible_full_coverage(strategy_disk, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from pam.api import collection_lane_health, fund_product_summary_health
    from pam.jobs.models import JobDefinition, JobRun

    at = datetime(2026, 11, 10, 10, tzinfo=timezone.utc)
    job = JobDefinition.objects.create(job_key='fund-product-summary-refresh', handler_key='fund-product-summary-refresh',
                                       start_at=at, interval_seconds=3600)
    fault = JobRun.objects.create(definition=job, scheduled_slot=at, config_version=1, status='FAILED',
                                  started_at=at, finished_at=at, error_category='SOURCE_FETCH_FAILED')
    for hour in range(1, 5):
        slot = at + timedelta(hours=hour)
        JobRun.objects.create(definition=job, scheduled_slot=slot, config_version=1, status='SUCCEEDED',
                              started_at=slot, finished_at=slot + timedelta(minutes=1))
    def cannot_recover(**kwargs):
        pytest.fail('Repeated full historical check without any stored successful fund summaries')
    monkeypatch.setattr(fund_product_summary_health, 'product_summary_health', cannot_recover)
    assert collection_lane_health._fee_recovery('fund-fees', JobRun.objects.filter(definition=job), fault) == (None, None)
