from types import SimpleNamespace
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from pam.api.collection_lane_health import read_lanes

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
    assert len(rows)==11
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
    JobRun.objects.create(definition=definition,scheduled_slot=old,config_version=1,status='FAILED',
        started_at=old,finished_at=old+timedelta(minutes=1),error_category='SOURCE_FETCH_FAILED')
    JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1,status='RUNNING',started_at=slot)
    row=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(minutes=1))[0]
    assert row['today']['status']=='RUNNING'
    assert row['today']['unresolved']==dict(checked_at=old+timedelta(minutes=1),scheduled_slot=old,reason='SOURCE_FETCH_FAILED')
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


def test_reference_scope_not_enabled_cannot_become_overdue(strategy_disk,tmp_path,monkeypatch):
    from datetime import datetime, timezone
    from pam.jobs import collection_scope
    from pam.market import intraday_reference_scope
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    monkeypatch.setattr(collection_scope,'active_lanes',lambda: {})
    monkeypatch.setattr(intraday_reference_scope,'enabled',lambda:False)
    rows=read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=datetime(2026,11,10,4,tzinfo=timezone.utc))
    assert all(row['today']['status']=='DISABLED' for row in rows)


def test_reference_consecutive_failures_keep_cross_day_continuity(strategy_disk,tmp_path,monkeypatch):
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
    row=next(r for r in read_lanes(SimpleNamespace(data_root=tmp_path),reports={},at=slot+timedelta(seconds=2)) if r['lane']=='SP500')
    assert row['today']['continuing'] is True
    assert row['today']['unresolved']['checked_at']==slot-timedelta(days=1)+timedelta(seconds=1)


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
        successful.order_by.return_value.values.return_value=[dict(status='SUCCEEDED',reason='EID_SUMMARY_PUBLISHED')]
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


def test_running_partial_round_only_replaces_its_own_share_check(strategy_disk,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from pam.jobs.models import JobDefinition,JobRun,JobBatch
    from pam.market import announcement_checks as checks
    at=datetime(2026,11,23,11,tzinfo=timezone.utc)
    monkeypatch.setattr(checks,'share_scope',lambda: {'A':{},'B':{}})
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
