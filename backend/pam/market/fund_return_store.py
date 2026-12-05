"""Public input acceptance and immutable, read-only comparison projections."""
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json,re
from urllib.parse import urlsplit,parse_qs
from uuid import UUID,uuid4
from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from .fund_return_contracts import VERSION,INDEX_TICKERS,share_scope,period_bounds,decimal,calculate_comparison

OWNER='FUND_RETURN_HISTORY'
QQQM_GROWTH_URL='https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/46138G649/performance/rolling?idType=cusip&variationType=10Y&productType=ETF'
US_URLS={
    'https://workplace.vanguard.com/assets/corp/fund_communications/pdf_publish/us-products/fact-sheet/F0968.pdf',
    'https://personal1.vanguard.com/pub/Pdf/p968.pdf',
    'https://www.invesco.com/us-rest/contentdetail?contentId=5b4d8e58e0737710VgnVCM1000006e36b50aRCRD&dnsName=us',
    QQQM_GROWTH_URL}
SAFE_PATH='/AppStructured/hlw/RMBQuery.do'


def digest(value):return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def claim_slot_attempt(key, slot, *, guard, clock, commit=run_short_write, aliases=(), window=None):
    """Spend a source opportunity atomically before a collector makes a request."""
    from .fund_return_models import FundReturnAttempt

    def claim():
        guard()
        attempts = FundReturnAttempt.objects.filter(request_key__in=(key, *aliases))
        if window is None:
            spent = attempts.filter(slot_at=slot)
        else:
            start, end = window
            spent = attempts.filter(slot_at__gte=start, slot_at__lt=end)
        if not spent.exists():
            return FundReturnAttempt.objects.create(request_key=key, slot_at=slot, claimed_at=clock())
        return None

    return commit(claim)


def finish_slot_attempt(attempt, evidence, *, status, reason, guard, clock,
                        commit=run_short_write, retry_at=None):
    from .fund_return_models import FundReturnResult

    def save():
        guard()
        return FundReturnResult.objects.create(attempt=attempt, evidence=evidence, status=status,
            reason=reason, completed_at=clock(), retry_at=retry_at)

    return commit(save)


def source_kind(url):
    if type(url) is not str or len(url)>4096:raise ValueError('FUND_RETURN_SOURCE')
    u=urlsplit(url)
    if u.fragment or u.port is not None or u.netloc!=u.hostname:raise ValueError('FUND_RETURN_SOURCE')
    from .gold_returns import is_history_url
    if is_history_url(url):return 'GOLD_BENCHMARK'
    if url in US_URLS:return 'BENCHMARK'
    if u.scheme=='https' and u.hostname=='www.safe.gov.cn' and u.path==SAFE_PATH:
        if set(parse_qs(u.query))<={'startDate','endDate','queryYN'}:return 'FX'
    if u.scheme in ('http','https') and u.hostname=='eid.csrc.gov.cn':
        if u.path=='/fund/disclose/instance_show_pdf_id.do' and re.fullmatch(r'instanceid=[1-9][0-9]{0,8}',u.query):return 'DOMESTIC'
        if u.path=='/fund/disclose/fund_detail.do' and re.fullmatch(r'fundId=[1-9][0-9]{0,8}',u.query):return 'CATALOG'
        if u.path=='/fund/disclose/advanced_search_report.do':
            from .dividend_live_nav import DividendEIDRequest
            query=parse_qs(u.query,strict_parsing=True)
            if set(query)=={'aoData'} and len(query['aoData'])==1:
                entries=json.loads(query['aoData'][0])
                values={r['name']:r['value']for r in entries}
                from .gold_nav import GoldEIDRequest
                for request_type, label in ((DividendEIDRequest, 'DIVIDEND_CATALOG'), (GoldEIDRequest, 'GOLD_CATALOG')):
                    try:
                        options = {'report_type': values['reportType']} if request_type is DividendEIDRequest else {}
                        request=request_type('summary',values['fundCode'],
                            date.fromisoformat(values['startUploadDate']), date.fromisoformat(values['endUploadDate']),
                            values['iDisplayStart'], **options)
                    except ValueError:
                        continue
                    if request.query==u.query:return label
    if u.scheme=='https' and u.hostname=='www.csindex.com.cn' and u.path=='/csindex-home/perf/index-perf':
        from .dividend_benchmarks import HUAZHENG_CODE, approved_codes
        q=parse_qs(u.query,strict_parsing=True)
        if (set(q)=={'indexCode','startDate','endDate'} and all(len(v)==1 for v in q.values())
                and q['indexCode'][0] != HUAZHENG_CODE and q['indexCode'][0] in approved_codes()):
            start=datetime.strptime(q['startDate'][0],'%Y%m%d').date()
            end=datetime.strptime(q['endDate'][0],'%Y%m%d').date()
            if 0<=(end-start).days<=380:return 'DIVIDEND_BENCHMARK'
    if u.scheme == 'https' and u.hostname == 'idmt.chindices.com':
        from .dividend_benchmarks import HUAZHENG_ARCHIVE, HUAZHENG_CODE, approved_codes, huazheng_interval
        if (url == HUAZHENG_ARCHIVE or huazheng_interval(url) is not None) and HUAZHENG_CODE in approved_codes():
            return 'DIVIDEND_BENCHMARK'
    raise ValueError('FUND_RETURN_SOURCE')


def validate_evidence(row):
    require_utc(row.captured_at);source_kind(row.request_url)
    if row.body.availability!='PRESENT' or not 0<row.body.size<=16*1024*1024:raise ValueError('FUND_RETURN_RAW_BODY')


def input_hash(kind,identity,period,payload,evidence):
    return digest(dict(kind=kind,identity=identity,period=period,payload=payload,body=evidence.body_id,url=evidence.request_url))


def validate_input(row):
    require_utc(row.observed_at);row.evidence.clean();bounds=period_bounds(row.period)
    p=row.payload;kind=source_kind(row.evidence.request_url)
    if row.observed_at<row.evidence.captured_at or set(p) not in ({'nav_return_pct','publication_date'},{'nav_return_pct','publication_date','reason'},{'nav_return_pct','as_of_date','reason'},{'date','cny_per_usd'}):
        raise ValueError('FUND_RETURN_INPUT_SHAPE')
    if row.kind!=kind:raise ValueError('FUND_RETURN_INPUT_SOURCE')
    if kind=='DOMESTIC':
        if row.identity not in share_scope():raise ValueError('FUND_RETURN_SHARE')
    elif kind=='BENCHMARK':
        if row.identity not in INDEX_TICKERS.values() or (row.identity=='VOO')!=('vanguard.com' in row.evidence.request_url):raise ValueError('FUND_RETURN_BENCHMARK_IDENTITY')
        if set(p)!={'nav_return_pct','as_of_date','reason'} or p['as_of_date']!=bounds['end']:raise ValueError('FUND_RETURN_BENCHMARK_PERIOD')
    elif kind=='FX':
        endpoint=date.fromisoformat(row.identity);actual=date.fromisoformat(p['date'])
        if not actual<=endpoint or (endpoint-actual).days>14 or p.keys()!={'date','cny_per_usd'}:raise ValueError('FUND_RETURN_FX_DATE')
        decimal(p['cny_per_usd'],lower=Decimal('.000001'),upper=Decimal(1000))
    else:raise ValueError('FUND_RETURN_INPUT_KIND')
    if kind in ('DOMESTIC','BENCHMARK'):
        if kind=='DOMESTIC':
            published=date.fromisoformat(p['publication_date'])
            if not date.fromisoformat(bounds['end'])<=published<=row.observed_at.date():raise ValueError('FUND_RETURN_PUBLICATION_DATE')
        if p['nav_return_pct'] is None:
            if p.get('reason') not in ('FULL_PERIOD_RETURN_MISSING','AMBIGUOUS_REPORT_TABLE','BENCHMARK_PERIOD_RETURN_MISSING','REPORT_PERIOD_NOT_COVERED','REPORT_TABLE_LAYOUT_UNSUPPORTED'):raise ValueError('FUND_RETURN_MISSING_REASON')
        else:
            decimal(p['nav_return_pct'],lower=Decimal(-100),upper=Decimal(10000))
            if p.get('reason') is not None:raise ValueError('FUND_RETURN_AVAILABLE_REASON')
    if row.payload_hash!=input_hash(row.kind,row.identity,row.period,p,row.evidence):raise ValueError('FUND_RETURN_INPUT_HASH')


def _attempt_lane(key):
    # This shared ledger also holds ordinary NAV and dividend fee attempts.
    # Only the existing heavy collectors' exact namespaces gain the forward window.
    if key.startswith('gold-metadata/'):return 'gold-metadata'
    if key.startswith('dividend-metadata/'):return 'dividend-metadata'
    if key.startswith('gold-nav/'):return 'gold-nav'
    if key.startswith('gold-fee/'):return 'gold-fees'
    if key.startswith(('gold-report/','gold-benchmark/','gold-initial/')):return 'gold-returns'
    if key.startswith('dividend-fee/'):return 'dividend-fees'
    if key.startswith(('dividend-report/','dividend-parse/','dividend-benchmark/')):return 'dividend-returns'
    if key.startswith(('eid.csrc.gov.cn/','workplace.vanguard.com/',
            'personal1.vanguard.com/','www.invesco.com/','dng-api.invesco.com/','www.safe.gov.cn/')):return 'fund-returns'
    return 'fund-nav'


def validate_attempt(row):
    from pam.jobs.calendar_collection_policy import effective_deadline
    require_utc(row.slot_at);require_utc(row.claimed_at)
    if type(row.request_key)is not str or re.fullmatch(r'[A-Za-z0-9:/_.-]{1,160}',row.request_key) is None:
        raise ValueError('FUND_RETURN_ATTEMPT')
    deadline=effective_deadline(_attempt_lane(row.request_key),row.slot_at)
    if row.request_key.startswith('gold-') and not row.request_key.startswith('gold-metadata/'):
        from .gold_initial import attempt_deadline
        deadline=attempt_deadline(row.slot_at) or deadline
    if not row.slot_at<=row.claimed_at<deadline:
        raise ValueError('FUND_RETURN_ATTEMPT')


def validate_result(row):
    from pam.jobs.calendar_collection_policy import active_at, effective_deadline, HEAVY_LANES
    require_utc(row.completed_at);row.attempt.clean()
    if row.status not in ('SUCCEEDED','FAILED','UNCHANGED') or row.completed_at<row.attempt.claimed_at or re.fullmatch('FUND_RETURN_[A-Z0-9_]{1,48}',row.reason) is None:
        raise ValueError('FUND_RETURN_RESULT')
    lane=_attempt_lane(row.attempt.request_key)
    deadline=effective_deadline(lane,row.attempt.slot_at)
    if lane.startswith('gold-') and lane!='gold-metadata':
        from .gold_initial import attempt_deadline
        deadline=attempt_deadline(row.attempt.slot_at) or deadline
    if ((active_at(row.attempt.slot_at) and lane in HEAVY_LANES or lane.startswith('gold-') or lane=='dividend-metadata') and row.status!='FAILED'
            and row.completed_at>=deadline):
        raise ValueError('FUND_RETURN_RESULT_DEADLINE')
    if row.evidence_id is not None:
        row.evidence.clean()
        if row.evidence.captured_at>row.completed_at:raise ValueError('FUND_RETURN_RESULT_EVIDENCE')
    if row.retry_at is not None:
        require_utc(row.retry_at)
        if row.status!='FAILED' or row.retry_at<row.completed_at:raise ValueError('FUND_RETURN_RETRY_DATE')


@lru_cache(maxsize=1)
def names():
    data=json.loads(files('pam.market').joinpath('data/source02-v1.json').read_bytes())
    identities=[json.loads(r['identity_json']) for r in data['members']]
    return {r['share_code']:r['official_share_name'] for r in identities}


def make_payload(index,period,inputs):
    scope=share_scope(index);bounds=period_bounds(period);selected={}
    for entry in inputs:
        key=(entry['kind'],entry['identity'])
        if key in selected or entry['period']!=period:raise ValueError('FUND_RETURN_DUPLICATE_INPUT')
        UUID(entry['id']);selected[key]=entry
    def get(kind,key):return selected.get((kind,key))
    benchmark=get('BENCHMARK',INDEX_TICKERS[index]);first=get('FX',bounds['base']);last=get('FX',bounds['end'])
    rows=[]
    for code,identity in sorted(scope.items()):
        domestic=get('DOMESTIC',code);value=domestic['payload']['nav_return_pct'] if domestic else None
        reason=(domestic['payload'].get('reason') if domestic else 'DOMESTIC_REPORT_MISSING') if value is None else None
        usd=benchmark['payload']['nav_return_pct'] if benchmark else None
        if reason is None and usd is None:reason='BENCHMARK_PERIOD_RETURN_MISSING'
        if reason is None and (first is None or last is None):reason='FX_ENDPOINT_MISSING'
        result=calculate_comparison(value,usd,first['payload']['cny_per_usd'],last['payload']['cny_per_usd']) if reason is None else dict(benchmark_cny_return_pct=None,deviation_pp=None)
        rows.append(dict(code=code,name=names().get(code,code),share_class=identity['share_class'],
            domestic_return_pct=value,**result,status='AVAILABLE' if reason is None else 'PENDING',reason=reason,
            publication_date=domestic['payload']['publication_date'] if domestic else None,
            source_url=domestic['source_url'] if domestic else None))
    return dict(version=VERSION,index=index,period=period,bounds=bounds,ticker=INDEX_TICKERS[index],
        benchmark_usd_return_pct=benchmark['payload']['nav_return_pct'] if benchmark else None,
        fx_start=first['payload'] if first else None,fx_end=last['payload'] if last else None,inputs=inputs,rows=rows)


def validate_comparison(row):
    require_utc(row.observed_at)
    if row.index not in INDEX_TICKERS or row.payload!=make_payload(row.index,row.period,row.payload['inputs']) or row.payload_hash!=digest(row.payload):
        raise ValueError('FUND_RETURN_COMPARISON_HASH')


def archive_evidence(*,body,url,captured_at,store,write_guard,_commit=None):
    from .body_intents import storage_lock,_durable_write
    from .models import RawBody,ProtectionOwner
    from .retention import _pin_body
    from .fund_return_models import FundReturnEvidence
    source_kind(url);require_utc(captured_at)
    if type(body) is not bytes or not 0<len(body)<=16*1024*1024:raise ValueError('FUND_RETURN_BODY_LIMIT')
    identity=sha256(body).hexdigest()
    with storage_lock():
        store.write(body)
        if store._read_bytes(identity)!=body:raise ValueError('FUND_RETURN_BODY_READBACK')
        def save():
            write_guard()
            raw,_=RawBody.objects.get_or_create(content_hash=identity,defaults={'size':len(body),'availability':'PRESENT'})
            if raw.size!=len(body) or raw.availability!='PRESENT':raise ValueError('FUND_RETURN_BODY_STATE')
            evidence,created=FundReturnEvidence.objects.get_or_create(request_url=url,body=raw,defaults={'captured_at':captured_at})
            if created:
                ProtectionOwner.objects.get_or_create(name=OWNER,defaults={'version':'owner-protocol-v1'})
                _pin_body(OWNER,'FUND_RETURN:'+str(evidence.pk),identity,pin_class='SOURCE_VALIDATION',
                    reason='Fund return historical source evidence',durable=True,group=uuid4())
            return evidence
        return _durable_write(save, _commit=_commit)


def accept_input(kind,identity,period,payload,evidence,*,observed_at,write_guard=lambda:None):
    from pam.core.transactions import run_short_write
    from .fund_return_models import FundReturnInput
    value=FundReturnInput(kind=kind,identity=identity,period=period,payload=payload,evidence=evidence,observed_at=observed_at,
        payload_hash=input_hash(kind,identity,period,payload,evidence))
    value.clean()
    def save():
        write_guard()
        current=FundReturnInput.objects.filter(payload_hash=value.payload_hash).first()
        if current:return current
        value.save();return value
    return run_short_write(save)


def publish_comparison(index,period,*,at,write_guard=lambda:None):
    from pam.core.transactions import run_short_write
    from .fund_return_models import FundReturnInput,FundReturnComparison
    scope=share_scope(index);bounds=period_bounds(period);inputs=[];seen=set()
    candidates=list(FundReturnInput.objects.filter(period=period,observed_at__lte=at).select_related('evidence__body'))
    def priority(row):
        return (row.payload.get('publication_date',''),int(row.evidence.request_url.split('instanceid=')[-1]) if row.kind=='DOMESTIC' else 0,row.observed_at,str(row.pk))
    for row in sorted(candidates,key=priority,reverse=True):
        if row.kind=='DOMESTIC' and row.identity not in scope or row.kind=='BENCHMARK' and row.identity!=INDEX_TICKERS[index] or row.kind=='FX' and row.identity not in (bounds['base'],bounds['end']):continue
        key=(row.kind,row.identity)
        if key in seen:continue
        row.clean();seen.add(key)
        inputs.append(dict(id=str(row.pk),kind=row.kind,identity=row.identity,period=period,payload=row.payload,
            source_url=row.evidence.request_url,body_sha256=row.evidence.body_id,evidence_id=str(row.evidence_id),input_hash=row.payload_hash))
    inputs.sort(key=lambda r:(r['kind'],r['identity']))
    payload=make_payload(index,period,inputs)
    def save():
        write_guard()
        value,_=FundReturnComparison.objects.get_or_create(payload_hash=digest(payload),defaults=dict(index=index,period=period,payload=payload,observed_at=at))
        return value
    return run_short_write(save)


def read_comparisons(index,period=None,*,at):
    require_utc(at)
    from .fund_return_models import FundReturnComparison
    if index not in INDEX_TICKERS:raise ValueError('FUND_RETURN_INDEX')
    qs=FundReturnComparison.objects.filter(index=index,observed_at__lte=at)
    periods=sorted(set(qs.values_list('period',flat=True)),reverse=True)
    if period is not None:period_bounds(period)
    chosen=period or (periods[0] if periods else None)
    row=qs.filter(period=chosen).order_by('-observed_at','-id').first() if chosen else None
    if row and (row.index!=index or row.period!=chosen or row.payload_hash!=digest(row.payload)):
        raise ValueError('FUND_RETURN_READ_HASH')
    data={k:v for k,v in row.payload.items() if k not in ('inputs','version','index','period')} if row else dict(
        ticker=INDEX_TICKERS[index],bounds=period_bounds(chosen) if chosen else None,
        benchmark_usd_return_pct=None,fx_start=None,fx_end=None,rows=[])
    return dict(index=index,period=chosen,periods=periods,snapshot_id=str(row.pk) if row else None,
        captured_at=row.observed_at.isoformat() if row else None,**data)


def register_history_owner(owners):
    from .fund_return_models import FundReturnEvidence
    def resolve(reference):
        if reference=='__protection_scope__':return True
        if type(reference) is not str or not reference.startswith('FUND_RETURN:'):return None
        try:identity=UUID(reference.removeprefix('FUND_RETURN:'))
        except ValueError:return None
        return True if FundReturnEvidence.objects.filter(pk=identity).exists() else None
    owners.resolvers[OWNER]=resolve
