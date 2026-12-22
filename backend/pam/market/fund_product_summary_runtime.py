"""Daily exact-share collection with durable budget and immutable PDF caching."""
from contextlib import nullcontext
from types import SimpleNamespace
import re

import httpx
from django.core.exceptions import ValidationError

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now
from . import fund_product_summary_scope as scope
from .collection_reports import assert_eid_host_available, BudgetUnavailable
from .daily_reference_store import SHANGHAI
from .eid_transport import EIDHTTP
from .eid_product_collection import collect_product_summary
from .fund_fee_supplement import REVISION
from .disclosure_reuse import archived_fee_pdf, cache_root, document_urls, fee_document_lock, fee_text
from .http import PublicResponse
from .fund_fee_contracts import fee_codes
from .fund_product_summary_store import (archive_response,digest,register_history_owner,
    latest_stored_publication_date,packaged_publication_date)


def run_product_summaries(*,at,store,owners,guard,write_guard,client=None,collect=collect_product_summary,codes=None):
    from .fund_product_summary_models import (FundProductSummaryAttempt as Attempt,
        FundProductSummaryEvidence as Evidence,FundProductSummarySnapshot as Snapshot,FundProductSummaryResult as Result)
    require_utc(at)
    totals=dict(status='SKIPPED',attempted=0,succeeded=0,failed=0,items=[])
    if not scope.enabled(): return totals
    targets=tuple(fee_codes()) if codes is None else tuple(codes)
    if not targets or len(set(targets)) != len(targets) or any(code not in fee_codes() for code in targets):
        raise ValueError('EID_SUMMARY_SCOPE')
    high=at
    from pam.jobs.collection_context import current
    from pam.jobs.calendar_collection_policy import fund_fee_claim_deadline
    worker=current()
    slot=worker[1] if worker and worker[0]=='fund-fees' else None
    from . import fee_monthly_policy as monthly
    monthly_slot=slot or at
    progress=monthly.Progress('fund-fees',monthly_slot,lambda: writing()) if monthly.active(monthly_slot) else None
    signals={}
    successes={}
    refresh={}
    if progress:
        from .confirmed_funds import catalog
        totals.update(monthly_pending=0,monitor_unknown=0)
        for code in targets:
            accepted=Result.objects.filter(attempt__code=code,status='SUCCEEDED',completed_at__lte=at).select_related(
                'snapshot__document').order_by('-completed_at','-id')
            valid=next((row for row in accepted if row.snapshot.payload.get('comprehensive_rate') is not None),None)
            successes[code]=valid.completed_at if valid else None
            refresh[code]=bool(valid and valid.snapshot.payload.get('parser_revision')!=REVISION)
            parent=catalog()['shares'].get(code,{}).get('parent_code',code)
            if parent not in signals:
                history=Result.objects.filter(status='SUCCEEDED',completed_at__lte=at,
                    attempt__code__in=[c for c in targets if catalog()['shares'].get(c,{}).get('parent_code',c)==parent])
                urls=set(history.values_list('snapshot__payload__source_url',flat=True)) | progress.known_urls(parent)
                versions=dict(history.order_by('completed_at').values_list('snapshot__payload__source_url',
                    'snapshot__payload__publication_date'))
                versions.update(progress.known_versions(parent))
                floor=history.order_by('snapshot__payload__publication_date').values_list('snapshot__payload__publication_date',flat=True).first()
                signals[parent]=monthly.version_signal(parent,at=monthly_slot,store=store,known_urls=urls,
                    known_versions=versions,publication_floor=floor)
            signals[code]=signals[parent]
            if signals[code]['status']=='UNKNOWN':totals['monitor_unknown']+=1
    def conditions():
        nonlocal high
        scope.require_live_setting()
        if progress:
            monthly.calendar.recheck_config();monthly.calendar.require_live_setting()
        now=utc_now();require_utc(now)
        if progress and slot and not slot<=now<monthly.calendar.effective_deadline('fund-fees',slot):
            raise ValueError('EID_SUMMARY_WINDOW_EXPIRED')
        if now < high or now.astimezone(SHANGHAI).date() != at.astimezone(SHANGHAI).date():
            raise ValueError('EID_SUMMARY_CLOCK_OR_DAY_CHANGED')
        high=now
    def check():
        guard();scope.recheck_config();conditions()
    def writing():
        write_guard();conditions()
    check()
    register_history_owner(owners)
    wire=client if client is not None else EIDHTTP(clock=utc_now,scheme='http')
    catalog_cache={}
    parsed_pages = {}
    resolved_documents = {}
    totals['status']='COMPLETED'
    claim_until = fund_fee_claim_deadline(slot) if slot is not None else None
    for code in targets:
        check()
        changed=signals[code]['changed'] if progress else None
        if progress:
            previous_attempt=Attempt.objects.filter(code=code,claimed_at__lte=at).order_by('-claimed_at').first()
            if not progress.due(code,success_at=successes[code],
                    last_attempt_at=previous_attempt.claimed_at if previous_attempt else None,changed=changed,
                    require_refresh=refresh[code]):continue
        try: assert_eid_host_available(utc_now())
        except BudgetUnavailable:
            totals['status']='DEFERRED';break
        def claim():
            writing();now=utc_now();day=now.astimezone(SHANGHAI).date()
            if claim_until is not None and now >= claim_until:
                return None
            attempts=Attempt.objects.filter(code=code,local_date=day)
            if (attempts.count()>=5 or attempts.filter(slot_at=slot).exists())if slot else attempts.exists():return None
            if Attempt.objects.filter(claimed_at__gt=now).exists(): raise ValueError('EID_SUMMARY_CLOCK_ROLLBACK')
            if progress and not progress.claim([code],changed=changed):return None
            return Attempt.objects.create(code=code,local_date=day,claimed_at=now,slot_at=slot)
        attempt=run_short_write(claim)
        if attempt is None:
            if claim_until is not None and utc_now() >= claim_until:
                totals['status'] = 'CLAIM_WINDOW_CLOSED'
                break
            continue
        documents=[]
        class CapturingClient:
            # Run-local only. Unscheduled attempts still capture their own catalogs.
            summary_pages = parsed_pages
            summary_documents = resolved_documents

            def extract_summary_text(self, body):
                return fee_text(cache_root(store), body, guard=check)

            def cached_summary(self,code,row,body):
                if not slot:return None
                from hashlib import sha256
                from copy import deepcopy
                cached=Result.objects.filter(attempt__code=code,status='SUCCEEDED',
                    snapshot__document__body_id=sha256(body).hexdigest(),
                    snapshot__payload__publication_date=row['reportSendDate'],
                    snapshot__payload__title=row['reportName']).select_related('snapshot').order_by('-completed_at','-id').first()
                if cached:
                    cached.snapshot.clean()
                    if cached.snapshot.payload.get('parser_revision')==REVISION:
                        return deepcopy(cached.snapshot.payload)
            def get(self,request,*,guard):
                check();guard()
                if slot and request.kind in ('summary','prospectus') and request.url in catalog_cache:
                    return catalog_cache[request.url]
                lock = fee_document_lock(store, request.url, check) if request.kind == 'document' else nullcontext()
                with lock:
                    return self.capture(request)

            def capture(self, request):
                if request.kind == 'document':
                    shared = archived_fee_pdf(store, request.url, at=utc_now())
                    if shared is not None:
                        source, body = shared
                        source.clean()
                        response = PublicResponse(body, {'content-type': 'application/pdf'},
                                                  source.request_url, source.captured_at)
                        if isinstance(source, Evidence):
                            evidence = source
                        else:
                            evidence = Evidence.objects.filter(kind='document', request_url__in=document_urls(request.url),
                                body_id=source.body_id, captured_at__gte=source.captured_at,
                                captured_at__lte=utc_now()).order_by('captured_at', 'pk').first()
                            if evidence is None:
                                evidence = archive_response(attempt, request, response, store=store, write_guard=writing,
                                                            original=source, registered_at=utc_now())
                        documents.append(evidence)
                        from pam.jobs.collection_diagnostics import source_result
                        source_result(code, 'request_binding', 'UNCHANGED', 'EID_SUMMARY_SHARED_PDF')
                        return response
                    history=Evidence.objects.filter(kind='document',request_url__in=(request.url,request.url.replace('https://','http://',1)))
                    accepted=history.filter(fundproductsummarysnapshot__fundproductsummaryresult__status='SUCCEEDED').select_related(
                        'body','attempt').order_by('-captured_at','-id').first()
                    cached=accepted or history.select_related('body','attempt').order_by('-captured_at','-id').first()
                    if cached:
                        body=store.read(cached.body_id);check()
                        supplement_known=Result.objects.filter(status='SUCCEEDED',
                            snapshot__payload__subscription_evidence__body_sha256=cached.body_id,
                            snapshot__payload__subscription_evidence__source_url=cached.request_url.replace('https://','http://',1)).exists()
                        if accepted is not None or supplement_known:
                            documents.append(cached)
                            return SimpleNamespace(body=body,url=cached.request_url,fetched_at=cached.captured_at,
                                headers={'content-type':cached.mime_type})
                response=wire.get(request,guard=check);check()
                require_utc(response.fetched_at)
                if not attempt.claimed_at <= response.fetched_at <= utc_now():
                    raise ValueError('EID_SUMMARY_RESPONSE_CAPTURE_BINDING')
                evidence=archive_response(attempt,request,response,store=store,write_guard=writing)
                if progress and request.kind=='summary':progress.remember_versions(request.code,response.body)
                if slot and request.kind in ('summary','prospectus'):catalog_cache[request.url]=response
                if request.kind=='document':documents.append(evidence)
                return response
        payload=None;reason='EID_SUMMARY_COLLECTION_FAILED'
        packaged_floor=packaged_publication_date(code)
        try:
            payload,_=collect(code,client=CapturingClient(),guard=check,observed_on=attempt.local_date)
            check()
            floor=max(filter(None,(packaged_floor,latest_stored_publication_date(code))),default=None)
            if floor is not None and payload['publication_date']<floor:
                raise ValueError('EID_SUMMARY_CATALOG_REGRESSION')
            matching=[e for e in documents if e.body_id==payload['body_sha256']
                and e.request_url.replace('https://','http://',1)==payload['source_url']]
            if not matching: raise ValueError('EID_SUMMARY_SELECTED_DOCUMENT_MISSING')
            candidate=Snapshot(code=code,payload=payload,payload_hash=digest(payload),document=matching[-1],observed_at=utc_now())
            candidate.full_clean(validate_unique=False)
        except (ValueError,KeyError,TypeError,ValidationError,httpx.HTTPError,ArithmeticError) as exc:
            check();payload=None
            from .fund_data_status import failure_code
            reason=failure_code(exc,'EID_SUMMARY')
        def finish():
            writing()
            unchanged=False
            floor=max(filter(None,(packaged_floor,latest_stored_publication_date(code))),default=None)
            regressed=payload is not None and floor is not None and payload['publication_date']<floor
            if payload is not None and not regressed:
                snapshot=Snapshot.objects.filter(payload_hash=candidate.payload_hash).select_related('document__attempt','document__body').first()
                unchanged=bool(slot and snapshot is not None)
                if slot and snapshot is None:
                    from .source_check import compare
                    latest=Result.objects.filter(attempt__code=code,status='SUCCEEDED').select_related('snapshot').order_by('-completed_at','-id').first()
                    if latest and compare({'raw_sha256':None,'business':latest.snapshot.payload},
                            {'status':200,'raw_sha256':candidate.document.body_id},lambda _:payload).status=='UNCHANGED':
                        snapshot=latest.snapshot;unchanged=True
                if snapshot is None:
                    candidate.save();snapshot=candidate
            else:snapshot=None;unchanged=False
            result=Result.objects.create(attempt=attempt,status='SUCCEEDED' if snapshot else 'FAILED',
                reason=('EID_SUMMARY_UNCHANGED' if unchanged else 'EID_SUMMARY_PUBLISHED') if snapshot else 'EID_SUMMARY_CATALOG_REGRESSION' if regressed else reason,
                snapshot=snapshot,completed_at=utc_now())
            if progress and snapshot and snapshot.payload.get('comprehensive_rate') is not None:
                progress.succeed(code)
            return result
        check()
        result=run_short_write(finish, operation="fund_summary_publish")
        from pam.jobs.collection_diagnostics import source_result
        state = ('UNCHANGED' if result.reason == 'EID_SUMMARY_UNCHANGED' else 'PUBLISHED'
                 if result.status == 'SUCCEEDED' else 'FAILED')
        source_result(code, 'update', state, result.reason)
        totals['attempted']+=1;totals['succeeded' if result.status=='SUCCEEDED' else 'failed']+=1
        totals['items'].append(dict(code=code,status=result.status,reason=result.reason))
    if progress:
        completed={r['code'] for r in totals['items'] if r['status']=='SUCCEEDED'}
        totals['monthly_pending']=sum(not progress.complete(code,success_at=successes[code],
            require_refresh=refresh[code] and code not in completed) for code in targets)
        if totals['monthly_pending'] and totals['status'] == 'COMPLETED':totals['status']='PENDING'
    return totals
