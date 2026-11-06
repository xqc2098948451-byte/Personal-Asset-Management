"""Daily exact-share collection with durable budget and immutable PDF caching."""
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
from .eid_product_summaries import summary_identities
from .fund_announcements import extract_pdf
from .fund_fee_contracts import fee_codes
from .fund_product_summary_store import (archive_response,digest,register_history_owner,
    latest_stored_publication_date,packaged_publication_date)


def _recognized_document(body):
    try:return bool(summary_identities(extract_pdf(body)))
    except (ValueError,UnicodeError):return False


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
    def conditions():
        nonlocal high
        scope.require_live_setting()
        now=utc_now();require_utc(now)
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
    recognized={}
    totals['status']='COMPLETED'
    for code in targets:
        check()
        try: assert_eid_host_available(utc_now())
        except BudgetUnavailable:
            totals['status']='DEFERRED';break
        def claim():
            writing();now=utc_now();day=now.astimezone(SHANGHAI).date()
            if Attempt.objects.filter(code=code,local_date=day).exists(): return None
            if Attempt.objects.filter(claimed_at__gt=now).exists(): raise ValueError('EID_SUMMARY_CLOCK_ROLLBACK')
            return Attempt.objects.create(code=code,local_date=day,claimed_at=now)
        attempt=run_short_write(claim)
        if attempt is None: continue
        documents=[]
        class CapturingClient:
            def get(self,request,*,guard):
                check();guard()
                if request.kind=='document':
                    history=Evidence.objects.filter(kind='document',request_url__in=(request.url,request.url.replace('https://','http://',1)))
                    accepted=history.filter(fundproductsummarysnapshot__fundproductsummaryresult__status='SUCCEEDED').select_related(
                        'body','attempt').order_by('-captured_at','-id').first()
                    cached=accepted or history.select_related('body','attempt').order_by('-captured_at','-id').first()
                    if cached:
                        body=store.read(cached.body_id);check()
                        if accepted is None and cached.body_id not in recognized:
                            recognized[cached.body_id]=_recognized_document(body)
                        if accepted is not None or recognized[cached.body_id]:
                            documents.append(cached)
                            return SimpleNamespace(body=body,url=cached.request_url,fetched_at=cached.captured_at,
                                headers={'content-type':cached.mime_type})
                response=wire.get(request,guard=check);check()
                require_utc(response.fetched_at)
                if not attempt.claimed_at <= response.fetched_at <= utc_now():
                    raise ValueError('EID_SUMMARY_RESPONSE_CAPTURE_BINDING')
                evidence=archive_response(attempt,request,response,store=store,write_guard=writing)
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
            text=str(exc)
            if re.fullmatch(r'EID_SUMMARY_[A-Z0-9_]{1,52}',text):reason=text
        def finish():
            writing()
            floor=max(filter(None,(packaged_floor,latest_stored_publication_date(code))),default=None)
            regressed=payload is not None and floor is not None and payload['publication_date']<floor
            if payload is not None and not regressed:
                snapshot=Snapshot.objects.filter(payload_hash=candidate.payload_hash).select_related('document__attempt','document__body').first()
                if snapshot is None:
                    candidate.save();snapshot=candidate
            else:snapshot=None
            return Result.objects.create(attempt=attempt,status='SUCCEEDED' if snapshot else 'FAILED',
                reason='EID_SUMMARY_PUBLISHED' if snapshot else 'EID_SUMMARY_CATALOG_REGRESSION' if regressed else reason,
                snapshot=snapshot,completed_at=utc_now())
        check()
        result=run_short_write(finish)
        totals['attempted']+=1;totals['succeeded' if result.status=='SUCCEEDED' else 'failed']+=1
        totals['items'].append(dict(code=code,status=result.status,reason=result.reason))
    return totals
