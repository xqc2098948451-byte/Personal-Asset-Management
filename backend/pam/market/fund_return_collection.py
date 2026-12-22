"""Bounded report checks; existing lease/host admission, bounded anonymous retries."""
from contextlib import closing
from hashlib import sha256
from datetime import date,timedelta
import ipaddress,time
from urllib.parse import urlsplit,urlencode
import httpx
from django.core.exceptions import ValidationError
from pam.core.values import utc_now,require_utc
from pam.core.transactions import run_short_write
from .http import AnonymousSession, retry_after, retry_delay, request_timeout, paced_stream
from pam.jobs.collection_context import COMMIT_RESERVE, SlotRequests, charge_retry, retry_available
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


def fx_url(endpoint):
    query = urlencode(dict(startDate=(date.fromisoformat(endpoint)-timedelta(days=14)).isoformat(),
                           endDate=endpoint, queryYN='true'))
    return 'https://www.safe.gov.cn/AppStructured/hlw/RMBQuery.do?' + query


def benchmark_url(ticker, period):
    if ticker == 'QQQM' and not period.endswith('Y'):
        return QQQM_GROWTH_URL
    marker = '/us-rest/' if ticker == 'QQQM' else 'p968.pdf' if period.endswith('Y') else 'F0968.pdf'
    return next(url for url in US_URLS if marker in url)


def benchmark_payload(ticker, period, url, body, observed_on):
    if url == QQQM_GROWTH_URL:
        import json
        from decimal import Decimal
        parsed = parse_qqqm_growth(period, json.loads(body, parse_float=Decimal), observed_on=observed_on)
    else:
        parsed = parse_us_factsheet(ticker, period, extract_report_pdf(body))
    return dict(nav_return_pct=parsed['nav_return_pct'], reason=parsed['reason'],
                as_of_date=period_bounds(period)['end'])


def public_fetch(url,guard):
    """Exact fixed anonymous endpoints, fresh empty cookies, no redirects."""
    kind=source_kind(url);u=urlsplit(url)
    if u.hostname=='eid.csrc.gov.cn':
        from .eid_transport import LiveEIDRequest,EIDHTTP
        from .collection_reports import assert_eid_host_available
        assert_eid_host_available(utc_now())
        if kind=='CATALOG':
            parent=next(p for p,r in catalog_data()['parents'].items() if 'fundId='+r['fund_id']==u.query)
            request=LiveEIDRequest.detail(parent)
        else:request=LiveEIDRequest.document(next(iter(catalog_data()['parents'])),u.query.split('=')[1])
        with closing(EIDHTTP(scheme=u.scheme, clock=utc_now)) as reader:
            return reader.get(request, guard=guard)
    from .http import public_addresses, PublicResponse
    from pam.jobs.collection_context import wait_for_host, current, check
    from pam.jobs.collection_diagnostics import RedirectRejected, record, response_status, stage
    deadline = getattr(guard, 'deadline', None)
    context = current()
    if context is not None:
        end = effective_deadline(context[0], context[1], context[2])
        deadline = min(deadline, end) if deadline is not None else end

    def budget():
        check()
        guard()
        if deadline is None:
            return None
        seconds = (deadline - utc_now()).total_seconds()
        if seconds <= COMMIT_RESERVE:
            raise ValueError('FUND_RETURN_EXPIRED')
        return seconds

    document = kind == 'BENCHMARK' and url != QQQM_GROWTH_URL
    accept = 'application/json,text/plain' if url == QQQM_GROWTH_URL else 'application/pdf,text/html'
    headers = {'Accept': accept, 'User-Agent': 'PAM public report comparison/1'}
    with closing(AnonymousSession()) as session:
        for attempt in range(3):
            budget()
            with stage('dns', default_error='DNS'):
                addresses = public_addresses(u.hostname)
                if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
                    raise ValueError('FUND_RETURN_DNS')
            feedback = wait_for_host(u.hostname, guard)
            seconds = budget()
            if context is not None:
                seconds -= COMMIT_RESERVE
            timeout = request_timeout(seconds, document=document)
            client = session.session(timeout)
            if attempt:
                charge_retry()
            record('send', 'START', retry=attempt)
            started = time.monotonic()
            try:
                with paced_stream(client, feedback, 'GET', url, headers=headers, timeout=timeout) as response:
                    response_status(response.status_code)
                    if response.is_redirect:
                        raise RedirectRejected('FUND_RETURN_REDIRECT', response.status_code)
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes(65536):
                        budget()
                        if u.hostname == 'www.sge.com.cn':
                            from .gold_initial import current as initial_activity
                            initial = initial_activity()
                            if initial:
                                initial.body(chunk)
                        body.extend(chunk)
                        if len(body) > 16*1024*1024 or time.monotonic() - started > timeout.read:
                            raise ValueError('FUND_RETURN_RESPONSE_LIMIT')
                    budget()
                    return PublicResponse(bytes(body), dict(response.headers), url, utc_now())
            except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.NetworkError) as exc:
                now = utc_now()
                target = None
                if isinstance(exc, httpx.HTTPStatusError):
                    target = retry_after(exc.response.headers, now)
                    exc.retry_at = target
                    status = exc.response.status_code
                    if status != 429 and not 500 <= status < 600:
                        raise
                if attempt == 2 or not retry_available():
                    raise
                delay = retry_delay(attempt, now, target)
                remaining = budget()
                if delay > 30 or (remaining is not None and delay + COMMIT_RESERVE >= remaining):
                    raise
                time.sleep(delay)


def _wire_key(url):
    target = urlsplit(url)
    return target.hostname + '/' + target.path.rsplit('/', 1)[-1] + '/' + sha256(url.encode()).hexdigest()


def _parent_order(periods, slot_at, at):
    """Rotate unfinished parents by last catalog claim, including interrupted claims."""
    from django.db.models import Max
    from .fund_return_models import FundReturnAttempt, FundReturnInput

    expected = {}
    for code, share in share_scope().items():
        expected.setdefault(share['parent_code'], set()).update((code, period) for period in periods)
    latest = {}
    inputs = FundReturnInput.objects.filter(kind='DOMESTIC', period__in=periods, observed_at__lte=at)
    for code, period, payload in inputs.order_by('-observed_at', '-id').values_list('identity', 'period', 'payload'):
        latest.setdefault((code, period), payload)
    settled = {key for key, value in latest.items() if value.get('nav_return_pct') is not None
               or value.get('reason') == 'REPORT_PERIOD_NOT_COVERED'}
    data = catalog_data()['parents']
    urls = {parent: 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=' + data[parent]['fund_id']
            for parent in expected}
    keys = {_wire_key(url): parent for parent, url in urls.items()}
    history = FundReturnAttempt.objects.filter(slot_at__lt=slot_at)
    attempts = history.filter(request_key__in=keys).values('request_key').annotate(last_slot=Max('slot_at'))
    last = {keys[row['request_key']]: row['last_slot'] for row in attempts}
    # Inspect only the most recent opportunity per parent. A failed refresh
    # matters even when an older publication still has a usable value.
    parse_keys = {f'eid.csrc.gov.cn/parse/{parent}/{period}': parent
                  for parent in last for period in (*periods, 'catalog')}
    owners = {**keys, **parse_keys}
    errors = history.filter(request_key__in=owners, slot_at__in=set(last.values())).exclude(
        fundreturnresult__status='SUCCEEDED')
    failed = {owners[key] for key, slot in errors.values_list('request_key', 'slot_at')
              if last[owners[key]] == slot}

    def priority(parent):
        complete = expected[parent] <= settled and parent not in failed
        return complete, parent in last, last.get(parent), parent

    return [(parent, urls[parent]) for parent in sorted(expected, key=priority)]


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
    requests = SlotRequests(128, totals)
    wire=fetch or public_fetch;cache={}
    def check():
        guard();scope.recheck_config();scope.require_live_setting()
        if not slot_at<=utc_now()<until:raise ValueError('FUND_RETURN_EXPIRED')
    check.deadline=until
    def writing():
        write_guard();scope.require_live_setting()
        if not slot_at<=utc_now()<until-timedelta(seconds=COMMIT_RESERVE):raise ValueError('FUND_RETURN_EXPIRED')
    # Full wire admission owns a transaction. Inside the short publication
    # transaction only recheck the pure window, live scope and fenced write guard.
    def business_writing():writing()
    def parsed_result(identity,period,evidence,exc=None):
        from .fund_data_status import failure_code,diagnostic
        from pam.jobs.collection_diagnostics import source_result
        host = urlsplit(evidence.request_url).hostname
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
        key=_wire_key(url)
        if Result.objects.filter(attempt__request_key__startswith=urlsplit(url).hostname+'/',retry_at__gt=utc_now()).exists():
            cache[url]=None;return None
        def claim():
            writing()
            if Attempt.objects.filter(request_key=key,slot_at=slot_at).exists():return None
            if requests.used >= requests.limit:raise ValueError('FUND_RETURN_REQUEST_BUDGET')
            return Attempt.objects.create(request_key=key,slot_at=slot_at,claimed_at=utc_now())
        attempt=run_short_write(claim)
        if attempt is None:cache[url]=None;return None
        evidence=None;retry_at=None;failure='FUND_RETURN_FETCH_FAILED'
        sent = False

        def request():
            nonlocal sent
            sent = True
            with requests.request():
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
            from pam.jobs.collection_diagnostics import record_failure
            record_failure('receive', exc)
            failure=failure_code(exc,'FUND_RETURN')
            totals['failed']+=1
            if isinstance(exc,httpx.HTTPStatusError):
                retry_at=getattr(exc, 'retry_at', None) or retry_after(exc.response.headers, utc_now())
        def finish():
            writing()
            completed = utc_now()
            Result.objects.create(attempt=attempt,status='SUCCEEDED' if evidence else 'FAILED',
                reason='FUND_RETURN_RAW_CAPTURED' if evidence else failure,evidence=evidence,completed_at=completed,
                retry_at=retry_at if retry_at and retry_at > completed else None)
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
            parsed = benchmark_payload(ticker, period, url, store.read(evidence.body_id), at.date())
            check()
            accept_input('BENCHMARK', ticker, period, parsed, evidence,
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

    for parent, url in _parent_order(periods, slot_at, at):
        catalog=get(url)
        if catalog is None:continue
        try:reports=parse_report_catalogue(parent,store.read(catalog.body_id),at.astimezone(SHANGHAI).date())
        except (ValueError,UnicodeError) as exc:
            totals['failed']+=1;parsed_result(parent,'catalog',catalog,exc);continue
        for period in periods:
            versions=[r for r in reports if r['period']==period]
            if not versions:continue
            selected=max(versions,key=lambda r:(r['publication_date'],int(r['instance_id'])))
            # A document wire key contains only the URL hash. Bind an unfinished
            # selection to its parent and period using the catalog original.
            try:
                evidence = get(selected['source_url'])
            except ValueError as exc:
                if str(exc) == 'FUND_RETURN_REQUEST_BUDGET':
                    parsed_result(parent, period, catalog, exc)
                raise
            if evidence is None:
                parsed_result(parent, period, catalog, ValueError('FUND_RETURN_DOCUMENT_UNAVAILABLE'))
                continue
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
            url=benchmark_url(ticker, period)
            refresh_benchmark(ticker, period, url)
        for endpoint in (bounds['base'],bounds['end']):
            if Input.objects.filter(kind='FX',identity=endpoint,period=period).exists():continue
            evidence=get(fx_url(endpoint))
            if evidence is None:continue
            try:
                parsed=parse_fx_endpoint(store.read(evidence.body_id),endpoint);check()
                accept_input('FX',endpoint,period,parsed,evidence,observed_at=utc_now(),write_guard=business_writing)
                parsed_result(endpoint,period,evidence)
            except (ValueError,UnicodeError,ValidationError) as exc:
                totals['failed']+=1;parsed_result(endpoint,period,evidence,exc)
        for index in INDEX_TICKERS:check();publish_comparison(index,period,at=utc_now(),write_guard=business_writing)
    totals['status']='COMPLETED';return totals
