"""Bounded independent official calendar checks and atomic revision activation."""
from datetime import timedelta
from zoneinfo import ZoneInfo
import httpx
from django.core.exceptions import ValidationError
from pam.core.values import utc_now,require_utc
from .calendar_sources import source_specs,discover_documents,parse_document,CalendarTransport,CalendarRequest
from .calendar_store import archive_document,make_payload,publish_revision,record_check
from .calendar_contracts import CALENDAR_SPECS, NASDAQ_HEADLINES_RPC, NASDAQ_RSS_URL

MAX_REQUESTS=32
ANNUAL_RECHECK = timedelta(days=7)
NOTICE_RECHECK = timedelta(days=7)
ARCHIVED_NOTICE_REVIEW = 'CALENDAR_ARCHIVED_NOTICE_IRRELEVANT'

# Local time for each source, with one following hourly slot for failed requests.
# The US windows shift with New York daylight saving time.
NOTICE_HOURS = {'chinamoney': (8, 18), 'sse': (8, 17), 'sge': (8, 16, 20),
                'cifm': (8, 17), 'nyse': (8, 17), 'nasdaq': (8, 17)}
CALENDAR_SUCCESS = ('SUCCESS', 'NOT_MODIFIED')
SOURCE_ZONES = {source: ZoneInfo(zone) for source, zone in CALENDAR_SPECS.values()}


def _scheduled_request_due(request, slot, last, known_annual, *, discovered=False):
    zone = SOURCE_ZONES[request.source_key]
    hours = NOTICE_HOURS[request.source_key]
    regular = slot.astimezone(zone).hour in hours
    if not regular:
        previous = slot - timedelta(hours=1)
        return previous.astimezone(zone).hour in hours and (
            discovered and (last is None or last.status not in CALENDAR_SUCCESS)
            or last is not None and last.status not in CALENDAR_SUCCESS and last.slot_at == previous)
    if last is None or last.status not in CALENDAR_SUCCESS:
        return True
    if request.kind == 'ANNUAL' and known_annual:
        return slot - last.slot_at >= ANNUAL_RECHECK
    return request.kind != 'NOTICE' or slot - last.slot_at >= NOTICE_RECHECK


def _live_check():
    from .calendar_scope import recheck_config,require_live_setting
    recheck_config();require_live_setting()


def _review_archived_nasdaq_launches(slot, store, business, writing):
    from django.db.models import OuterRef, Subquery
    from .calendar_models import CalendarCheck
    from .calendar_us import is_nasdaq_overnight_launch

    terminal = CalendarCheck.objects.filter(source_key='nasdaq', slot_at__lt=slot).exclude(status='ATTEMPT')
    latest = terminal.filter(request_url=OuterRef('request_url'), request_key=OuterRef('request_key'))
    latest = latest.order_by('-checked_at', '-id').values('pk')[:1]
    unresolved = (terminal.filter(status='FAILED', reason='CALENDAR_NOTICE_UNRESOLVED', document__isnull=False,
                                  checked_at__gte=slot - NOTICE_RECHECK, pk=Subquery(latest))
                  .select_related('document__body').order_by('-checked_at')[:8])
    reviewed = False
    for failed in unresolved:
        document = failed.document
        try:
            body = store.read(document.body_id)
        except (ValueError, OSError):
            continue
        if not is_nasdaq_overnight_launch(document.request_url, body, document.captured_at):
            continue
        business()
        request = dict(slot_at=slot, source_key=failed.source_key, url=failed.request_url,
                       request_key=failed.request_key, write_guard=writing, reason=ARCHIVED_NOTICE_REVIEW)
        _, claimed = record_check(**request, status='ATTEMPT', checked_at=utc_now(), return_created=True)
        if claimed:
            record_check(**request, status='SUCCESS', checked_at=utc_now(), document=document)
            reviewed = True
    return reviewed


def run_collection(*,slot,store,guard,write_guard,transport=None,scheduled=False):
    from .calendar_models import CalendarDocument,CalendarCheck,CalendarRevision
    require_utc(slot)
    reader=transport or CalendarTransport()
    totals=dict(attempted=0,published=0,unchanged=0,failed=0,cached=0,pending=0)
    now=utc_now()
    if not slot<=now<slot+timedelta(minutes=15):raise ValueError('CALENDAR_COLLECTION_WINDOW')
    wire_due = not scheduled or any(
        slot.astimezone(SOURCE_ZONES[source]).hour in hours
        or (slot - timedelta(hours=1)).astimezone(SOURCE_ZONES[source]).hour in hours
        for source, hours in NOTICE_HOURS.items()
    )
    from pam.jobs import weekly_fund_policy as weekly
    allowed = set(weekly.CALENDAR_SOURCES if weekly.active_at(slot) else NOTICE_HOURS)
    roots=tuple(request for request in source_specs() if request.source_key in allowed)
    # Recheck an unavailable legacy feed on the next scheduled pass after cutover.
    # Once attempted, the new listing returns to the source's normal hours.
    nasdaq_cutover = (scheduled and any(request.url == NASDAQ_HEADLINES_RPC for request in roots)
        and not CalendarCheck.objects.filter(source_key='nasdaq', request_url=NASDAQ_HEADLINES_RPC,
                                            slot_at__lte=slot).exists()
        and CalendarCheck.objects.filter(source_key='nasdaq', request_url=NASDAQ_RSS_URL,
            slot_at__lt=slot).exclude(status='ATTEMPT').order_by('-checked_at').values_list('status', flat=True).first() == 'FAILED')
    dated_seeds={r.url for r in roots if r.kind=='ANNUAL'and r.source_key in('chinamoney','sse','sge')}
    touched=set();unresolved=set();checked=set();pending=[];finished_checks=[];failed_keys=set();irrelevant=set()
    def business():
        guard();_live_check()
        if not slot<=utc_now()<slot+timedelta(minutes=15):raise ValueError('CALENDAR_COLLECTION_WINDOW')
    # File/seal reads happen in business() outside SQLite write transactions;
    # the caller's short-write fence includes the exact live setting.
    def writing():write_guard()
    if not wire_due and not nasdaq_cutover:
        if 'nasdaq' in allowed and _review_archived_nasdaq_launches(slot, store, business, writing):
            from .calendar_runtime import invalidate
            invalidate()
        return totals
    def latest(request):
        for document in CalendarDocument.objects.filter(source_key=request.source_key,request_url=request.url).order_by('-captured_at','-id')[:50]:
            if document.headers.get('request',{'method':'GET','data':{}})==request.identity:return document
        return None
    def current_year(meta):
        year=now.astimezone(ZoneInfo(CALENDAR_SPECS[meta['calendar_id']][1])).year
        return meta['year']in(year,year+1)
    def known_annual(request):
        # Capture-before-parse creates two equal-time rows for a successful
        # 200. Do not let random UUID ordering choose an empty capture instead.
        for doc in CalendarDocument.objects.filter(source_key=request.source_key,request_url=request.url).order_by('-captured_at','-id'):
            if doc.headers.get('request',{'method':'GET','data':{}})==request.identity and any(
                    m['kind']=='ANNUAL'for m in doc.metadata):return doc
        return None
    def get(request, *, discovered=False):
        if request.source_key not in allowed:return
        identity=(request.source_key,request.url,request.request_key)
        if identity in checked or totals['attempted']>=MAX_REQUESTS:return
        checked.add(identity)
        known = known_annual(request) if request.kind == 'ANNUAL' else None
        if request.url in dated_seeds and known is not None and not any(current_year(m) for m in known.metadata):
            return
        checks = CalendarCheck.objects.filter(source_key=request.source_key, request_url=request.url,
                                             request_key=request.request_key).exclude(reason=ARCHIVED_NOTICE_REVIEW)
        if scheduled:
            previous_check = checks.filter(slot_at__lt=slot).order_by('-slot_at', '-checked_at', '-status').first()
            cutover_notice = nasdaq_cutover and (request.url == NASDAQ_HEADLINES_RPC
                or (discovered and request.source_key == 'nasdaq' and (previous_check is None
                    or previous_check.status not in CALENDAR_SUCCESS or slot - previous_check.slot_at >= NOTICE_RECHECK)))
            if not cutover_notice and not _scheduled_request_due(request, slot, previous_check,
                    known is not None, discovered=discovered):
                if request.kind == 'NOTICE' and previous_check and previous_check.status == 'FAILED':
                    unresolved.add(request.source_key)
                return
        elif request.kind == 'ANNUAL' and checks.filter(status__in=CALENDAR_SUCCESS, checked_at__date=now.date()).exists():
            return
        business()
        _,claimed=record_check(slot_at=slot,source_key=request.source_key,url=request.url,
            request_key=request.request_key,status='ATTEMPT',checked_at=utc_now(),write_guard=writing,return_created=True)
        if not claimed:return
        previous=latest(request);document=None
        try:
            headers={}
            if previous:
                if previous.headers.get('etag'):headers['If-None-Match']=previous.headers['etag']
                if previous.headers.get('last-modified'):headers['If-Modified-Since']=previous.headers['last-modified']
            totals['attempted']+=1
            response=reader.fetch(request,headers=headers,guard=business)
            require_utc(response.fetched_at)
            if response.url!=request.url or not slot<=response.fetched_at<=utc_now():
                raise ValueError('CALENDAR_RESPONSE_IDENTITY')
            if response.status==304:
                if previous is None:raise ValueError('CALENDAR_304_WITHOUT_ORIGINAL')
                document=previous;body=store.read(previous.body_id);totals['cached']+=1
            else:
                body=response.body
                # Capture failures as well as successes before interpretation.
                document=archive_document(request.source_key,request.url,body,response.fetched_at,store,writing,
                    {**response.headers,'request':request.identity})
            metadata=parse_document(request.source_key,request.url,body,at=response.fetched_at,request=request.identity)
            outside_scope=False
            if request.kind=='NOTICE' and not metadata:
                if request.source_key=='chinamoney':
                    from .calendar_cn import is_irrelevant_cn_notice
                    outside_scope=is_irrelevant_cn_notice(request.source_key,request.url,body,response.fetched_at)
                elif request.source_key=='nasdaq':
                    from .calendar_us import is_nasdaq_irrelevant_notice
                    outside_scope=is_nasdaq_irrelevant_notice(request.url,body,response.fetched_at)
                if outside_scope:irrelevant.add(identity)
            # Only positively identified notices can pass without a dated patch.
            if request.kind!='LIST'and not metadata and not outside_scope and not(request.kind=='NOTICE'and request.source_key=='sge'):
                raise ValueError('CALENDAR_DOCUMENT_UNRESOLVED')
            if metadata:
                document=archive_document(request.source_key,request.url,body,response.fetched_at,store,writing,
                    {**(previous.headers if response.status==304 else{}),**response.headers,
                        'request':request.identity,'calendar':metadata})
            for meta in metadata:
                year=now.astimezone(ZoneInfo(CALENDAR_SPECS[meta['calendar_id']][1])).year
                if meta['year']in(year,year+1):touched.add((meta['calendar_id'],meta['year']))
            if request.kind=='LIST':pending.extend(discover_documents(request,body,response.fetched_at))
            finished_checks.append((request,document,metadata,'NOT_MODIFIED'if response.status==304 else'SUCCESS'))
        except (ValueError,TypeError,KeyError,UnicodeError,ArithmeticError,ValidationError,httpx.HTTPError):
            reason='CALENDAR_NOTICE_UNRESOLVED'if request.kind=='NOTICE'else'CALENDAR_SOURCE_CHECK_FAILED'
            if request.kind=='NOTICE':unresolved.add(request.source_key)
            record_check(slot_at=slot,source_key=request.source_key,url=request.url,request_key=request.request_key,
                status='FAILED',checked_at=utc_now(),reason=reason,document=document,write_guard=writing)
            totals['failed']+=1
    for request in roots:get(request)
    if scheduled:
        # A failed newly discovered notice must be retryable even when its
        # catalog was successfully checked in the preceding slot.
        previous_slot = slot - timedelta(hours=1)
        retry_sources = [source for source, hours in NOTICE_HOURS.items()
                         if previous_slot.astimezone(SOURCE_ZONES[source]).hour in hours]
        retry_notices = CalendarCheck.objects.filter(slot_at=previous_slot, source_key__in=retry_sources,
            status='FAILED', reason='CALENDAR_NOTICE_UNRESOLVED').values_list('source_key', 'request_url')
        for source, url in retry_notices:
            pending.append(CalendarRequest(source, url, 'NOTICE'))
    # Keep current and next annual pages eligible after they leave the listing.
    annual_requests={}
    for doc in CalendarDocument.objects.filter(source_key__in=allowed).order_by('-captured_at','-id'):
        if not any(m['kind']=='ANNUAL'and current_year(m)for m in doc.metadata):continue
        identity=doc.headers.get('request',{'method':'GET','data':{}})
        request=CalendarRequest(doc.source_key,doc.request_url,'ANNUAL',identity['method'],identity['data'])
        annual_requests.setdefault((request.source_key,request.url,request.request_key),request)
    for request in annual_requests.values():get(request)
    # Discovery is handled after all fixed roots, so one host cannot consume the
    # entire first-pass budget before the other official annual pages are read.
    # Unseen/least recently checked documents come first. A long annual or
    # temporary listing must not starve later URLs on every hourly round.
    def priority(request):
        last=CalendarCheck.objects.filter(source_key=request.source_key,request_url=request.url,
            request_key=request.request_key).exclude(status='ATTEMPT').order_by('-checked_at').first()
        return (last is not None,last.checked_at if last else slot,request.kind!='ANNUAL',request.source_key,request.url)
    for request in sorted(pending,key=priority):
        if totals['attempted']>=MAX_REQUESTS:break
        get(request, discovered=True)
    for calendar_id,year in sorted(touched):
        if CALENDAR_SPECS[calendar_id][0]in unresolved:
            totals['pending']+=1;failed_keys.add((calendar_id,year));continue
        relevant=[]
        for document in CalendarDocument.objects.filter(source_key=CALENDAR_SPECS[calendar_id][0]).order_by('-captured_at','-id'):
            matching=[m for m in document.metadata if m['calendar_id']==calendar_id and m['year']==year]
            if matching:relevant.append((document,matching[0]))
        annuals=[pair for pair in relevant if pair[1]['kind']=='ANNUAL']
        if not annuals:totals['pending']+=1;failed_keys.add((calendar_id,year));continue
        annual,meta=max(annuals,key=lambda p:(p[1]['published_on']or'',p[0].captured_at))
        notices={}
        for document,value in relevant:
            if value['kind']=='NOTICE'and(meta['published_on']is None or value['published_on']>=meta['published_on']):
                notices.setdefault(document.request_url,document)
        try:
            business();payload=make_payload(calendar_id,year,[annual,*notices.values()])
            before=CalendarRevision.objects.filter(calendar_id=calendar_id,year=year).order_by('-observed_at','-id').first()
            row=publish_revision(calendar_id,year,payload,utc_now(),writing,store=store)
            totals['published'if before is None or row.pk!=before.pk else'unchanged']+=1
        except (ValueError,TypeError,KeyError,ArithmeticError,ValidationError):
            totals['pending']+=1;failed_keys.add((calendar_id,year))
    # A successful HTTP response is not a successful calendar update. Delay the
    # immutable terminal check until revision validation has completed so a
    # conflict/missing annual cannot leave a false clean success behind.
    for request,document,metadata,status in finished_checks:
        failures=sorted({(m['calendar_id'],m['year'])for m in metadata}&failed_keys)
        reason=('CALENDAR_SOURCE_IRRELEVANT'if(request.source_key,request.url,request.request_key)in irrelevant
            else'CALENDAR_SOURCE_CHECKED')
        if failures:
            status='FAILED';totals['failed']+=1
            reason='CALENDAR_REVISION_UNRESOLVED:'+','.join(f'{identifier}@{year}'for identifier,year in failures)
        record_check(slot_at=slot,source_key=request.source_key,url=request.url,request_key=request.request_key,
            status=status,checked_at=utc_now(),document=document,reason=reason,write_guard=writing)
    from .calendar_runtime import invalidate
    if totals['attempted']:
        invalidate()
    return totals
