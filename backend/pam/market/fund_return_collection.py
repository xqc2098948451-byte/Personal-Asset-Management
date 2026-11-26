"""Bounded report checks; existing lease/host admission, no private API or retry loop."""
from datetime import datetime,date,timedelta,timezone
from email.utils import parsedate_to_datetime
import ipaddress,time
from urllib.parse import urlsplit,urlencode
import httpx
from django.core.exceptions import ValidationError
from pam.core.values import utc_now,require_utc
from pam.core.transactions import run_short_write
from pam.jobs.report_collection_schedule import report_check_due,SHANGHAI
from pam.jobs.calendar_collection_policy import effective_deadline
from .formal_collection_window import is_supplemental_slot
from . import fund_return_scope as scope
from .fund_return_contracts import catalog_data,share_scope,INDEX_TICKERS,period_bounds
from .fund_return_parsers import parse_report_catalogue,parse_domestic_report,parse_us_factsheet,parse_fx_endpoint,extract_report_pdf,parse_qqqm_growth
from .fund_return_store import US_URLS,QQQM_GROWTH_URL,source_kind,archive_evidence,accept_input,publish_comparison


def target_periods(at):
    local=at.astimezone(SHANGHAI);q=(local.month-1)//3
    return ((f'{local.year}Q{q}' if q else f'{local.year-1}Q4'),f'{local.year-1}Y')


def period_complete(period,at):
    from .fund_return_models import FundReturnInput
    bounds=period_bounds(period);latest={}
    for r in FundReturnInput.objects.filter(period=period,observed_at__lte=at).order_by('-observed_at','-id'):
        latest.setdefault((r.kind,r.identity),r.payload)
    return all((latest.get((kind,key),{}).get('nav_return_pct') is not None or
        kind=='DOMESTIC' and latest.get((kind,key),{}).get('reason')=='REPORT_PERIOD_NOT_COVERED') for kind,keys in (
        ('DOMESTIC',share_scope()),('BENCHMARK',INDEX_TICKERS.values())) for key in keys) and all(('FX',day) in latest for day in (bounds['base'],bounds['end']))


def public_fetch(url,guard):
    """Exact fixed anonymous endpoints, fresh empty cookies, no redirects/retries."""
    source_kind(url);u=urlsplit(url)
    if u.hostname=='eid.csrc.gov.cn':
        from .eid_transport import LiveEIDRequest,EIDHTTP
        from .collection_reports import assert_eid_host_available
        assert_eid_host_available(utc_now())
        if source_kind(url)=='CATALOG':
            parent=next(p for p,r in catalog_data()['parents'].items() if 'fundId='+r['fund_id']==u.query)
            request=LiveEIDRequest.detail(parent)
        else:request=LiveEIDRequest.document(next(iter(catalog_data()['parents'])),u.query.split('=')[1])
        return EIDHTTP(scheme=u.scheme,clock=utc_now).get(request,guard=guard)
    from .http import public_addresses,PublicResponse
    from pam.jobs.collection_context import wait_for_host,current
    from pam.jobs.collection_diagnostics import record, response_status, stage
    with stage('dns', default_error='DNS'):
        addresses=public_addresses(u.hostname)
        if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):raise ValueError('FUND_RETURN_DNS')
    wait_for_host(u.hostname,guard)
    record('send','START')
    guard();started=time.monotonic()
    deadline=getattr(guard,'deadline',None)
    context=current()
    if context is not None:
        caller_deadline=effective_deadline(context[0],context[1],context[2])
        deadline=min(deadline,caller_deadline) if deadline is not None else caller_deadline
    seconds=min(30.,(deadline-utc_now()).total_seconds()) if deadline is not None else 30.
    if seconds<=0:raise ValueError('FUND_RETURN_EXPIRED')
    with httpx.Client(auth=None,cookies={},trust_env=False,follow_redirects=False,
            timeout=httpx.Timeout(seconds,connect=min(10.,seconds)),limits=httpx.Limits(max_connections=1,max_keepalive_connections=0)) as client:
        accept = 'application/json,text/plain' if url == QQQM_GROWTH_URL else 'application/pdf,text/html'
        with client.stream('GET',url,headers={'Accept':accept,'User-Agent':'PAM public report comparison/1'}) as response:
            response_status(response.status_code)
            # A Retry-After also defers to the next approved slot; never retry here.
            if response.is_redirect:raise ValueError('FUND_RETURN_REDIRECT')
            response.raise_for_status();chunks=[];size=0
            for chunk in response.iter_bytes(65536):
                guard();size+=len(chunk)
                if u.hostname=='www.sge.com.cn':
                    from .gold_initial import current as initial_activity
                    initial=initial_activity()
                    if initial:initial.body(chunk)
                if size>16*1024*1024 or time.monotonic()-started>seconds:raise ValueError('FUND_RETURN_RESPONSE_LIMIT')
                chunks.append(chunk)
            return PublicResponse(b''.join(chunks),dict(response.headers),url,utc_now())


def run_fund_return_collection(*,at,slot_at,store,guard,write_guard,fetch=None):
    from .fund_return_models import FundReturnAttempt as Attempt,FundReturnResult as Result,FundReturnEvidence as Evidence,FundReturnInput as Input
    totals=dict(status='DISABLED',attempted=0,succeeded=0,failed=0,issues=[])
    if not scope.enabled():return totals
    require_utc(at);require_utc(slot_at)
    until=effective_deadline('fund-returns',slot_at)
    if not slot_at<=at<until:raise ValueError('FUND_RETURN_SLOT')
    scope.require_live_setting()
    supplement = is_supplemental_slot('fund-returns', slot_at)
    periods = []
    for period in target_periods(slot_at):
        complete = period_complete(period, at)
        if supplement and not complete or report_check_due(
                slot_at, report_kind=period_bounds(period)['kind'], period_complete=complete):
            periods.append(period)
    if not periods:return {**totals,'status':'NOT_DUE'}
    from .disclosure_reuse import slot_detail
    wire=fetch or public_fetch;cache={}
    def check():
        guard();scope.recheck_config();scope.require_live_setting()
        if not slot_at<=utc_now()<until:raise ValueError('FUND_RETURN_EXPIRED')
    check.deadline=until
    def writing():
        write_guard();scope.require_live_setting()
        if not slot_at<=utc_now()<until:raise ValueError('FUND_RETURN_EXPIRED')
    # Full wire admission owns a transaction. Inside the short publication
    # transaction only recheck the pure window, live scope and fenced write guard.
    def business_writing():writing()
    def parsed_result(identity,period,evidence,exc=None):
        from .fund_data_status import failure_code,diagnostic
        from pam.jobs.collection_diagnostics import source_result
        host = urlsplit(evidence.request_url).hostname if evidence.request_url == QQQM_GROWTH_URL else 'eid.csrc.gov.cn'
        key=host+'/parse/'+identity+'/'+period
        reason=failure_code(exc,'FUND_RETURN') if exc is not None else 'FUND_RETURN_PARSE_ACCEPTED'
        check()
        def save():
            writing()
            attempt,created=Attempt.objects.get_or_create(request_key=key,slot_at=slot_at,defaults=dict(claimed_at=utc_now()))
            if created:Result.objects.create(attempt=attempt,status='FAILED' if exc is not None else 'SUCCEEDED',
                reason=reason,evidence=evidence,completed_at=utc_now())
        run_short_write(save)
        source_result(identity, 'parse', 'FAILED' if exc is not None else 'OK', reason)
        if exc is not None:totals['issues'].append(dict(identity=identity,period=period,**diagnostic(reason)))
    def get(url):
        check()
        if url in cache:return cache[url]
        detail = source_kind(url) == 'CATALOG'
        # Legacy backfill may have typed SOURCE02 archives without a slot receipt.
        if detail and fetch is not None:
            from .models import FundDisclosure,RawMarketEvidence
            parent=next(p for p,r in catalog_data()['parents'].items() if 'fundId='+r['fund_id']==urlsplit(url).query)
            shared=FundDisclosure.objects.filter(kind='METADATA',parent_code=parent,observed_at__gte=slot_at,observed_at__lte=utc_now()).select_related('evidence__body').order_by('-observed_at','-id').first()
            if shared:
                body=store.read(shared.evidence.body_id)
                cache[url]=archive_evidence(body=body,url=url,captured_at=shared.evidence.fetched_at,store=store,write_guard=writing)
                return cache[url]
            # Unchanged metadata preserves its old business snapshot, while
            # its new exact-parent raw capture can still serve this slot.
            from .fund_disclosure_store import live_spec
            from .eid_transport import LiveEIDRequest
            from .fund_live_collectors import validate_live_request_binding
            spec=live_spec('METADATA',parent)
            raw=RawMarketEvidence.objects.filter(source__identifier=spec.identifier,fetched_at__gte=slot_at,
                fetched_at__lte=utc_now()).select_related('source','body').order_by('-fetched_at','-id').first()
            if raw:
                validate_live_request_binding(raw,LiveEIDRequest.detail(parent),'SOURCE02')
                cache[url]=archive_evidence(body=store.read(raw.body_id),url=url,captured_at=raw.fetched_at,store=store,write_guard=writing)
                return cache[url]
        if source_kind(url)=='DOMESTIC':
            saved=Evidence.objects.filter(request_url=url,fundreturninput__kind='DOMESTIC').select_related('body').order_by('-captured_at','-id').first()
            if saved:
                store.read(saved.body_id);cache[url]=saved;return saved
        key=urlsplit(url).hostname+'/'+urlsplit(url).path.rsplit('/',1)[-1]+'/'+__import__('hashlib').sha256(url.encode()).hexdigest()
        if Result.objects.filter(attempt__request_key__startswith=urlsplit(url).hostname+'/',retry_at__gt=utc_now()).exists():
            cache[url]=None;return None
        def claim():
            writing()
            if Attempt.objects.filter(request_key=key,slot_at=slot_at).exists():return None
            if totals['attempted']>=128:raise ValueError('FUND_RETURN_REQUEST_BUDGET')
            return Attempt.objects.create(request_key=key,slot_at=slot_at,claimed_at=utc_now())
        attempt=run_short_write(claim)
        if attempt is None:cache[url]=None;return None
        evidence=None;retry_at=None;failure='FUND_RETURN_FETCH_FAILED'
        sent = False

        def request():
            nonlocal sent
            sent = True
            totals['attempted'] += 1
            return wire(url, check)

        try:
            check()
            response = (slot_detail(store, slot_at, url, fetch=request, guard=check, clock=utc_now)
                        if detail and fetch is None else request())
            check()
            if response.url != url or not (attempt.claimed_at if sent else slot_at) <= response.fetched_at <= utc_now():
                raise ValueError('FUND_RETURN_RESPONSE_BINDING')
            if not sent:
                from pam.jobs.collection_diagnostics import source_result
                source_result(None, 'request_binding', 'UNCHANGED', 'FUND_RETURN_SHARED_PARENT_DETAIL')
            evidence=archive_evidence(body=response.body,url=url,captured_at=response.fetched_at,store=store,write_guard=writing)
            totals['succeeded']+=1
        except (ValueError,TypeError,KeyError,httpx.HTTPError,ValidationError) as exc:
            from .fund_data_status import failure_code
            failure=failure_code(exc,'FUND_RETURN')
            totals['failed']+=1
            if isinstance(exc,httpx.HTTPStatusError):
                header=exc.response.headers.get('Retry-After','')
                try:
                    retry_at=utc_now()+timedelta(seconds=int(header)) if header.isdigit() else parsedate_to_datetime(header).astimezone(timezone.utc)
                    if retry_at<=utc_now():retry_at=None
                except (ValueError,TypeError,OverflowError):retry_at=None
        def finish():
            writing();Result.objects.create(attempt=attempt,status='SUCCEEDED' if evidence else 'FAILED',
                reason='FUND_RETURN_RAW_CAPTURED' if evidence else failure,evidence=evidence,completed_at=utc_now(),retry_at=retry_at)
        run_short_write(finish);cache[url]=evidence;return evidence
    def refresh_benchmark(ticker, period, url):
        evidence = get(url)
        if evidence is None:
            return False
        try:
            saved = Input.objects.filter(kind='BENCHMARK', identity=ticker, period=period, evidence=evidence,
                observed_at__lte=utc_now()).select_related('evidence__body').first()
            if saved is not None:
                saved.clean()
                return saved.payload['nav_return_pct'] is not None
            if url == QQQM_GROWTH_URL:
                import json
                from decimal import Decimal
                data = json.loads(store.read(evidence.body_id), parse_float=Decimal)
                parsed = parse_qqqm_growth(period, data, observed_on=at.date())
            else:
                parsed = parse_us_factsheet(ticker, period, extract_report_pdf(store.read(evidence.body_id)))
            check()
            accept_input('BENCHMARK', ticker, period, dict(nav_return_pct=parsed['nav_return_pct'],
                reason=parsed['reason'], as_of_date=period_bounds(period)['end']), evidence,
                observed_at=utc_now(), write_guard=business_writing)
            parsed_result(ticker, period, evidence)
            return parsed['nav_return_pct'] is not None
        except (ValueError, UnicodeError, ValidationError) as exc:
            totals['failed'] += 1
            parsed_result(ticker, period, evidence, exc)
            return False

    # The official QQQM series is independent of the disclosure catalogue.
    # Refresh it during each due quarterly check and publish if its inputs are ready.
    for period in periods:
        if period.endswith('Y') or not refresh_benchmark('QQQM', period, QQQM_GROWTH_URL):
            continue
        bounds = period_bounds(period)
        required = {('DOMESTIC', code) for code in share_scope('NASDAQ100')}
        required.update(('FX', bounds[key]) for key in ('base', 'end'))
        available = set(Input.objects.filter(period=period, observed_at__lte=utc_now()).values_list('kind', 'identity'))
        if required <= available:
            check()
            publish_comparison('NASDAQ100', period, at=utc_now(), write_guard=business_writing)

    parents=sorted({r['parent_code'] for r in share_scope().values()})
    for parent in parents:
        catalog=get('http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+catalog_data()['parents'][parent]['fund_id'])
        if catalog is None:continue
        try:reports=parse_report_catalogue(parent,store.read(catalog.body_id),at.astimezone(SHANGHAI).date())
        except (ValueError,UnicodeError) as exc:
            totals['failed']+=1;parsed_result(parent,'catalog',catalog,exc);continue
        for period in periods:
            versions=[r for r in reports if r['period']==period]
            if not versions:continue
            selected=max(versions,key=lambda r:(r['publication_date'],int(r['instance_id'])))
            evidence=get(selected['source_url'])
            if evidence is None:continue
            try:
                expected={code for code,identity in share_scope().items() if identity['parent_code']==parent}
                history=Input.objects.filter(kind='DOMESTIC',period=period,evidence=evidence,
                    payload__publication_date=selected['publication_date'],observed_at__lte=utc_now()).select_related('evidence__body').order_by('-observed_at','-id')
                newest={}
                for old in history:newest.setdefault(old.identity,old)
                saved=list(newest.values())
                if set(newest)==expected and all(row.payload.get('nav_return_pct') is not None or
                        row.payload.get('reason')=='REPORT_PERIOD_NOT_COVERED' for row in saved):
                    # Proven absence can finish this period; technical unknowns
                    # retry parsing retained bytes at the next legal report slot.
                    for row in saved:row.clean()
                    continue
                parsed_rows=parse_domestic_report(parent,period,extract_report_pdf(store.read(evidence.body_id)))
                for row in parsed_rows:
                    check()
                    accept_input('DOMESTIC',row['share_code'],period,dict(nav_return_pct=row['nav_return_pct'],publication_date=selected['publication_date'],reason=row['reason']),evidence,observed_at=utc_now(),write_guard=business_writing)
                unsupported=any(row['reason'] in ('REPORT_TABLE_LAYOUT_UNSUPPORTED','AMBIGUOUS_REPORT_TABLE') for row in parsed_rows)
                if unsupported:totals['failed']+=1
                parsed_result(parent,period,evidence,ValueError('FUND_RETURN_TABLE_LAYOUT_UNSUPPORTED') if unsupported else None)
            except (ValueError,UnicodeError,ValidationError) as exc:
                totals['failed']+=1;parsed_result(parent,period,evidence,exc)
    for period in periods:
        bounds=period_bounds(period)
        for ticker in INDEX_TICKERS.values():
            if ticker == 'QQQM' and not period.endswith('Y'):
                continue
            latest=Input.objects.filter(kind='BENCHMARK',identity=ticker,period=period).order_by('-observed_at','-id').first()
            if latest and latest.payload['nav_return_pct'] is not None:continue
            url=next(u for u in US_URLS if ('/us-rest/' in u if ticker=='QQQM' else 'p968.pdf' in u if period.endswith('Y') else 'F0968.pdf' in u))
            refresh_benchmark(ticker, period, url)
        for endpoint in (bounds['base'],bounds['end']):
            if Input.objects.filter(kind='FX',identity=endpoint,period=period).exists():continue
            query=urlencode(dict(startDate=(date.fromisoformat(endpoint)-timedelta(days=14)).isoformat(),endDate=endpoint,queryYN='true'))
            evidence=get('https://www.safe.gov.cn/AppStructured/hlw/RMBQuery.do?'+query)
            if evidence is None:continue
            try:
                parsed=parse_fx_endpoint(store.read(evidence.body_id),endpoint);check()
                accept_input('FX',endpoint,period,parsed,evidence,observed_at=utc_now(),write_guard=business_writing)
            except (ValueError,UnicodeError,ValidationError) as exc:
                totals['failed']+=1;parsed_result(endpoint,period,evidence,exc)
        for index in INDEX_TICKERS:check();publish_comparison(index,period,at=utc_now(),write_guard=business_writing)
    totals['status']='COMPLETED';return totals
