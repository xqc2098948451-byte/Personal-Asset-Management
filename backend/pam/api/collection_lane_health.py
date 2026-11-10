"""Read-only per-lane observations; checks never manufacture business dates."""
from django.utils import timezone
from pam.jobs.collection_schedule import JOB_LANES,REFERENCE_LANES

LABELS={'fund-nav':'基金净值','fund-metadata':'基金基础资料','fund-announcements':'申购状态、限额及公告',
    'fund-fees':'基金交易费率','abc-bond':'农行报价与资料补齐','yield-curve':'收盘收益率曲线',
    'valuation':'持仓估值','SP500':'标普500参考行情','NASDAQ100':'纳斯达克100参考行情',
    'SGE_AU9999':'国内黄金参考行情','XAU_CFD':'国际黄金CFD参考行情'}
LABELS['fund-returns']='基金季度与年度收益对比'
LABELS.update({'dividend-nav':'红利基金净值与资料', 'dividend-returns':'红利季度与年度收益对比',
               'dividend-fees':'红利基金交易费率', 'calendar':'官方交易日历'})
LABELS.update({'gold-nav':'黄金基金净值与资料','gold-fees':'黄金基金费率','gold-returns':'黄金报告与Au99.99比较'})


def _gold_result(row,run):
    from django.db.models import Q
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.gold_store import pool
    prefixes={'gold-nav':('gold-nav/',),'gold-fees':('gold-fee/',),
              'gold-returns':('gold-report/','gold-benchmark/')}[row['lane']]
    query=Q()
    for prefix in prefixes:query|=Q(attempt__request_key__startswith=prefix)
    results=FundReturnResult.objects.filter(query,attempt__slot_at=run.scheduled_slot)
    latest=results.order_by('-completed_at','-id').first()
    if latest:row['checked_at']=latest.completed_at
    failed=results.filter(status='FAILED').order_by('-completed_at','-id').first()
    if failed:
        row.update(status='FAILED',reason=failed.reason);return
    if run.status!='SUCCEEDED':return
    at=run.finished_at
    values=pool('quarter',at=at)['rows']
    if row['lane']=='gold-nav':
        complete=all(r['nav'] is not None and r['identity_status']=='VERIFIED'for r in values)
        from pam.market.models import Observation
        changed=Observation.objects.filter(source__identifier__startswith='official-gold-nav-',
            evidence__fetched_at__gte=run.started_at,evidence__fetched_at__lte=at).exists()
    elif row['lane']=='gold-fees':
        complete=all(r['fees'] is not None and r['fee_reason']is None for r in values)
        changed=GoldFundDataRevision.objects.filter(kind='FEE',observed_at__gte=run.started_at,observed_at__lte=at).exists()
    else:
        values+=pool('annual',at=at)['rows']
        complete=all(all(r['comparison'][kind]['status']=='AVAILABLE'for kind in ('report','common'))for r in values)
        changed=GoldFundDataRevision.objects.filter(kind__in=('RETURN','BENCHMARK'),
            observed_at__gte=run.started_at,observed_at__lte=at).exists()
    row.update(status=('CHANGED'if changed else'UNCHANGED')if complete else'PENDING',
        reason=None if complete else 'GOLD_'+row['lane'].removeprefix('gold-').upper()+'_COVERAGE_INCOMPLETE',
        checked_at=row['checked_at']or run.finished_at)


def _calendar_result(row, run):
    """An HTTP response, a completed check and a published year are distinct."""
    from django.db import DatabaseError
    from pam.market.calendar_contracts import CALENDAR_SPECS
    from pam.market.calendar_models import CalendarCheck, CalendarRevision
    row['business_date'] = None
    try:
        end = run.finished_at or timezone.now()
        checks = list(CalendarCheck.objects.filter(slot_at=run.scheduled_slot,
            checked_at__gte=run.started_at, checked_at__lte=end).order_by('-checked_at', '-id'))
        if checks:
            row['checked_at'] = checks[0].checked_at
        requests = {}
        for check in checks:
            key = (check.source_key, check.request_url, check.request_key)
            previous = requests.get(key)
            if previous is None or previous.status == 'ATTEMPT' and check.status != 'ATTEMPT':
                requests[key] = check
        failed = sorted((check for check in requests.values() if check.status == 'FAILED'),
            key=lambda check: (check.checked_at, str(check.pk)), reverse=True)
        if failed:
            row.update(status='FAILED', reason=failed[0].reason)
        elif run.status == 'FAILED':
            row.update(status='FAILED', reason=run.error_category or 'CALENDAR_COLLECTION_FAILED')
        elif not checks:
            row.update(status='RUNNING' if run.status == 'RUNNING' else 'PENDING', reason='CALENDAR_NOT_CHECKED')
        elif any(check.status == 'ATTEMPT' for check in requests.values()):
            row.update(status='RUNNING' if run.status == 'RUNNING' else 'PENDING', reason='CALENDAR_CHECK_INCOMPLETE')
        elif run.status == 'RUNNING':
            row.update(status='RUNNING', reason=None)
        elif run.status == 'SUCCEEDED':
            sources = {check.source_key for check in requests.values()}
            identifiers = [identifier for identifier, (source, _) in CALENDAR_SPECS.items() if source in sources]
            revisions = CalendarRevision.objects.filter(calendar_id__in=identifiers, observed_at__lte=end)
            if not revisions.exists():
                row.update(status='PENDING', reason='CALENDAR_NOT_PUBLISHED')
            else:
                row.update(status='CHANGED' if revisions.filter(observed_at__gte=run.started_at).exists()
                    else 'UNCHANGED', reason=None)
    except (DatabaseError, ValueError, TypeError, KeyError):
        row.update(status='UNKNOWN', reason='CALENDAR_CHECKS_UNAVAILABLE', checked_at=None)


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
                    if run.status=='SUCCEEDED'and not row['reason']and(not reference or reference['run_id']!=str(run.pk)):
                        row['reason']='REFERENCE_PHASE_NOT_OBSERVED'
            if lane=='calendar':
                _calendar_result(row, run)
            if lane.startswith('gold-'):
                _gold_result(row,run)
            if lane=='fund-fees' and run.status=='SUCCEEDED':
                results=FundProductSummaryResult.objects.filter(attempt__slot_at=run.scheduled_slot)
                latest=results.order_by('-completed_at').first()
                if latest:
                    from pam.market.fund_data_status import outcome_health
                    row.update(checked_at=latest.completed_at,**outcome_health(list(results.order_by('-completed_at').values('status','reason'))))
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
                from pam.market.fund_return_models import FundReturnComparison,FundReturnResult
                snapshot=FundReturnComparison.objects.order_by('-observed_at','-id').first()
                row.update(status='PENDING' if snapshot is None or any(r['status']=='PENDING' for r in snapshot.payload['rows']) else
                    'CHANGED' if snapshot.observed_at>=run.started_at else 'UNCHANGED',checked_at=run.finished_at)
                if snapshot and any(r['domestic_return_pct'] is not None for r in snapshot.payload['rows']):
                    from datetime import date
                    row['business_date']=date.fromisoformat(snapshot.payload['bounds']['end'])
                failure=FundReturnResult.objects.filter(attempt__slot_at=run.scheduled_slot,status='FAILED',
                    attempt__request_key__regex=r'^(eid\.csrc\.gov\.cn|workplace\.vanguard\.com|personal1\.vanguard\.com|www\.invesco\.com|dng-api\.invesco\.com|www\.safe\.gov\.cn)/').order_by('-completed_at').first()
                if failure:row.update(status='FAILED',reason=failure.reason,checked_at=failure.completed_at)
            if lane in ('dividend-nav','dividend-fees','dividend-returns'):
                from django.db.models import Max
                from pam.market.fund_return_models import FundReturnResult
                from pam.market.dividend_data_models import DividendDataRevision
                prefixes={'dividend-nav':('dividend-nav/',),'dividend-fees':('dividend-fee/',),
                          'dividend-returns':('dividend-report/','dividend-parse/','dividend-benchmark/')}
                from django.db.models import Q
                query=Q()
                for prefix in prefixes[lane]:query|=Q(attempt__request_key__startswith=prefix)
                results=FundReturnResult.objects.filter(query,attempt__slot_at=run.scheduled_slot)
                checked=results.aggregate(last=Max('completed_at'))['last']
                if checked:row['checked_at']=checked
                if results.filter(status='FAILED').exists():
                    row.update(status='FAILED',reason=results.filter(status='FAILED').order_by('-completed_at').first().reason)
                elif run.status=='SUCCEEDED' and checked:
                    changed=False
                    if lane=='dividend-nav':
                        from datetime import date
                        from pam.market.dividend_live_nav import new_codes
                        from pam.market.dividend_research import live_research_snapshot
                        members=[s for p in live_research_snapshot()['records'] for s in p['shares']if s['code']in new_codes()]
                        complete=len(members)==147 and all(s['live_nav']['status']=='ACCEPTED'for s in members)
                        row['business_date']=max((date.fromisoformat(s['live_nav']['as_of_date'])
                            for s in members if s['live_nav']['as_of_date']),default=None)
                        from pam.market.models import Observation
                        changed=Observation.objects.filter(source__identifier__startswith='official-dividend-nav-',
                            evidence__fetched_at__gte=run.started_at).exists()
                    elif lane=='dividend-fees':
                        from pam.market.dividend_data_store import current_fee_payloads
                        current=current_fee_payloads(run.finished_at)
                        complete=len(current)==149 and all(r['comprehensive_rate']is not None for r in current.values())
                        changed=DividendDataRevision.objects.filter(kind='FEE',observed_at__gte=run.started_at).exists()
                    else:
                        from pam.market.dividend_return_store import build_comparisons
                        from pam.market.fund_return_collection import target_periods
                        comparisons=[build_comparisons(p,'TRACKED_TOTAL_RETURN',at=run.finished_at)
                                     for p in target_periods(run.scheduled_slot)]
                        complete=all(all(r['status']=='AVAILABLE'for r in c['rows'])for c in comparisons)
                        from pam.market.dividend_return_models import DividendReturnObservation
                        changed=(DividendDataRevision.objects.filter(kind='BENCHMARK',observed_at__gte=run.started_at).exists()
                            or DividendReturnObservation.objects.filter(observed_at__gte=run.started_at).exists())
                    row.update(status=('CHANGED'if changed else'UNCHANGED')if complete else'PENDING',
                        reason=None if complete else{'dividend-nav':'DIVIDEND_NAV_COVERAGE_INCOMPLETE',
                            'dividend-fees':'DIVIDEND_FEE_COVERAGE_INCOMPLETE',
                            'dividend-returns':'DIVIDEND_COMPARISON_COVERAGE_INCOMPLETE'}[lane])
            # Handler SOURCE_FAILED still has durable per-input results. Read
            # them even when the parent job failed, rather than hide the cause.
            if run.status in ('FAILED','SUCCEEDED') and lane in ('fund-fees','fund-returns'):
                if lane=='fund-fees':
                    detailed=FundProductSummaryResult.objects.filter(attempt__slot_at=run.scheduled_slot,status='FAILED').order_by('-completed_at').first()
                else:
                    from pam.market.fund_return_models import FundReturnResult
                    detailed=FundReturnResult.objects.filter(attempt__slot_at=run.scheduled_slot,status='FAILED',
                        attempt__request_key__regex=r'^(eid\.csrc\.gov\.cn|workplace\.vanguard\.com|personal1\.vanguard\.com|www\.invesco\.com|dng-api\.invesco\.com|www\.safe\.gov\.cn)/').order_by('-completed_at').first()
                if detailed:row.update(status='FAILED',reason=detailed.reason,checked_at=detailed.completed_at)
            if lane=='abc-bond':
                from .quote_diagnostic import for_run
                diagnostic=for_run(profile.data_root,run)
                if diagnostic['checked_at']:
                    row.update(checked_at=diagnostic['checked_at'])
                    if diagnostic['outcome']in('FAILED','PARTIAL'):row.update(status='FAILED',reason=diagnostic['reason'])
                    elif diagnostic['outcome']=='SUCCEEDED':
                        row.update(status='UNCHANGED'if diagnostic['update_state']in('NO_RECORDS','UNCHANGED')else'CHANGED',
                            reason=diagnostic['reason'])
                elif diagnostic['reason']=='SOURCE05_DIAGNOSTIC_INVALID':row.update(status='UNKNOWN',reason=diagnostic['reason'])
        rows.append(row)
    for lane in REFERENCE_LANES:
        attempt=IntradayReferenceAttempt.objects.filter(feed_key=lane).order_by('-claimed_at').first()
        result=IntradayReferenceResult.objects.filter(attempt=attempt).select_related('snapshot').first()if attempt else None
        rows.append(dict(lane=lane,name=LABELS[lane],status=(('UNCHANGED'if result.reason=='INTRADAY_UNCHANGED'else'CHANGED')if result.status=='SUCCEEDED'else'FAILED')if result else'UNKNOWN'if attempt else'PENDING',
            scheduled_slot=attempt.slot_at if attempt else None,next_slot=None,checked_at=result.completed_at if result else None,
            business_date=result.snapshot.payload['parsed']['source_date']if result and result.snapshot else None,
            reason=result.reason if result and result.status=='FAILED'else None))
    return rows
