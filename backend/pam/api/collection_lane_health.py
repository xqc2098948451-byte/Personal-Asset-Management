"""Read-only per-lane observations; checks never manufacture business dates."""
from django.utils import timezone
from pam.jobs.collection_schedule import JOB_LANES,REFERENCE_LANES

LABELS={'fund-nav':'基金净值','fund-metadata':'基金基础资料','fund-announcements':'申购状态、限额及公告',
    'fund-fees':'基金交易费率','abc-bond':'农行报价与资料补齐','yield-curve':'收盘收益率曲线',
    'valuation':'持仓估值','SP500':'标普500参考行情','NASDAQ100':'纳斯达克100参考行情',
    'SGE_AU9999':'国内黄金参考行情','XAU_CFD':'国际黄金CFD参考行情'}
LABELS['fund-returns']='基金季度与年度收益对比'


def read_lanes(profile,*,reports=None):
    from pam.jobs import collection_scope
    if not collection_scope.enabled(profile):return None
    from pam.jobs.models import JobDefinition,JobRun
    from pam.market.collection_reports import read_collection_reports
    from pam.market.intraday_reference_models import IntradayReferenceAttempt,IntradayReferenceResult
    from pam.market.fund_product_summary_models import FundProductSummaryResult
    from pam.market.yield_models import YieldCollectionResult
    root=profile.data_root/'source-collection'
    if reports is None:reports=read_collection_reports(profile)if root.exists()else{}
    sources={'fund-nav':'SOURCE01','fund-metadata':'SOURCE02','fund-announcements':'SOURCE04','abc-bond':'SOURCE05'}
    rows=[]
    for job,lane in collection_scope.active_lanes().items():
        definition=JobDefinition.objects.filter(job_key=job).first()
        run=JobRun.objects.filter(definition=definition,started_at__isnull=False).order_by('-started_at','-id').first()if definition else None
        row=dict(lane=lane,name=LABELS[lane],status='PENDING',scheduled_slot=run.scheduled_slot if run else None,
            next_slot=definition.next_slot if definition else None,checked_at=None,business_date=None,reason=None)
        if run:
            row.update(status={'RUNNING':'RUNNING','FAILED':'FAILED'}.get(run.status,'UNKNOWN'),
                business_date=run.last_success_data_date,reason=run.error_category or None)
            report=reports.get(sources.get(lane))
            if report and report['run_id']==str(run.pk):
                row.update(checked_at=report['checked_at'],business_date=max(report['business_dates'],default=None))
                if run.status=='SUCCEEDED' and report['status'] in ('PUBLISHED','UNCHANGED_RECONFIRMED'):
                    row['status']='CHANGED'if report['counts']['published']else'UNCHANGED'
                if lane=='abc-bond':
                    reference=reports.get('SOURCE06')
                    if not reference or reference['run_id']!=str(run.pk):row['reason']='REFERENCE_PHASE_NOT_OBSERVED'
            if lane=='fund-fees' and run.status=='SUCCEEDED':
                results=FundProductSummaryResult.objects.filter(attempt__slot_at=run.scheduled_slot)
                latest=results.order_by('-completed_at').first()
                if latest:
                    row.update(checked_at=latest.completed_at,
                        status='CHANGED'if results.filter(reason='EID_SUMMARY_PUBLISHED').exists()else'UNCHANGED')
            if lane=='yield-curve' and run.status=='SUCCEEDED':
                result=YieldCollectionResult.objects.filter(completed_at__gte=run.started_at).select_related('snapshot').order_by('-completed_at').first()
                if result:row.update(status='CHANGED'if result.status=='SUCCEEDED'else'UNCHANGED',
                    checked_at=result.completed_at,business_date=result.snapshot.business_date if result.snapshot else None)
            if lane=='valuation' and run.status=='SUCCEEDED':
                from pam.jobs.models import JobBatch
                batches=JobBatch.objects.filter(run=run)
                if batches.filter(checkpoint__reason='NO_INPUT_GENERATION_CHANGE').exists():
                    row.update(status='UNCHANGED',checked_at=run.finished_at)
                elif batches.exists():row.update(status='CHANGED',checked_at=run.finished_at)
            if lane=='fund-returns' and run.status=='SUCCEEDED':
                from pam.market.fund_return_models import FundReturnComparison
                snapshot=FundReturnComparison.objects.order_by('-observed_at','-id').first()
                row.update(status='PENDING' if snapshot is None or any(r['status']=='PENDING' for r in snapshot.payload['rows']) else
                    'CHANGED' if snapshot.observed_at>=run.started_at else 'UNCHANGED',checked_at=run.finished_at)
                if snapshot and any(r['domestic_return_pct'] is not None for r in snapshot.payload['rows']):
                    from datetime import date
                    row['business_date']=date.fromisoformat(snapshot.payload['bounds']['end'])
        rows.append(row)
    for lane in REFERENCE_LANES:
        attempt=IntradayReferenceAttempt.objects.filter(feed_key=lane).order_by('-claimed_at').first()
        result=IntradayReferenceResult.objects.filter(attempt=attempt).select_related('snapshot').first()if attempt else None
        rows.append(dict(lane=lane,name=LABELS[lane],status=(('UNCHANGED'if result.reason=='INTRADAY_UNCHANGED'else'CHANGED')if result.status=='SUCCEEDED'else'FAILED')if result else'UNKNOWN'if attempt else'PENDING',
            scheduled_slot=attempt.slot_at if attempt else None,next_slot=None,checked_at=result.completed_at if result else None,
            business_date=result.snapshot.payload['parsed']['source_date']if result and result.snapshot else None,
            reason=result.reason if result and result.status=='FAILED'else None))
    return rows
