"""Code-bound public reference facts, distinct from dated legal contracts."""
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import time

from pam.core.values import require_utc
from .bond_conventions import validate_code, REQUIRED_CALCULATION_FIELDS
from .contracts import canonical
from .http import PublicResponse
from .registry import SourceSpec

HOST='www.chinabond.com.cn'
PATH='/cbiw/GetBase/queryBondByCode'
PARSER='CHINABOND_CODE_REFERENCE_V1'
LIMIT=2*1024*1024
ROLE='OBSERVED_REFERENCE_CURRENT_CONTRACT_UNKNOWN'
# Fixed fields read by the retained official detail renderer; never arbitrary JSON.
FIELDS=frozenset('actTotalIssueFaceAmount annualIntrstDayCode baseIntrstRate basicSpread birateTypeDesc bondAccruedDate bondCode bondCredRateDesc bondCredRateInstName bondFeatureDesc bondMaturityDate bondName bondNameAbbr bondTerm couponIntrstRate credDebtRecordDate currencyDesc firstIssuePrice firstIssueRangeDesc installmentPrcplRepayFlag intrstAccrlMethDesc intrstN229Flag intrstPayPeriod isinCode issueDate issuer leapYearIntrstDayCode lstTranscDate optionTypeDesc planTotalIssueFaceAmount prcpl prptlBondFlag redempDate remark subjCredRateDesc transcStatusDesc transcVenueName'.split())
NUMBERS=frozenset('actTotalIssueFaceAmount baseIntrstRate basicSpread couponIntrstRate firstIssuePrice intrstPayPeriod planTotalIssueFaceAmount prcpl'.split())
DATES=frozenset('bondAccruedDate bondMaturityDate credDebtRecordDate issueDate lstTranscDate redempDate'.split())
# Observed in the one actual anonymous code-bound response. Opaque source
# columns stay out of the typed business payload; original bytes are retained.
IGNORED_OBSERVED_FIELDS=frozenset('acctNameAbbr actIssueVol birateTypeCode bondFeatureCode bondFeatureDescEn bondFeatureNo bondTermEn bondTermNo bondTermUnit clientNameAbbrEn currencyCode firstFundTransfDate firstIssueRangeCode firstIssueRangeDescEn id intrstAccrlMethDescEn intrstAccrlMethNo intrstPayMethCode intrstPayMethDesc issueEndDate issueFeeRate issueMethCode issueNo issuePeriod issueRange issuerCode periodValDate planIssueVol termUnit transcStatusCode transcStatusDescEn transcVenueCode transcVenueNameEn uciBondFlag bondCredRateInstNo bondCredRateNo subjCredRateInstName subjRateInstNo intrstPayFeeRate prcplPayFeeRate refYield'.split())

def reference_spec(code):
    validate_code(code)
    base=SourceSpec('chinabond-reference-'+code,'1',HOST,(PATH,),('application/json',),LIMIT,
        'OWNER_CODE_DRIVEN_NONPRODUCTION_REFERENCE_20261101',5,'NO_OFFICIAL_DATE_OR_CALENDAR_CLAIM','Asia/Shanghai')
    from dataclasses import asdict
    data=asdict(base);data['paths']=list(base.paths);data['mime_types']=list(base.mime_types)
    return dict(**data,spec_kind='BOND_REFERENCE_FORM_V1',method='POST',path=PATH,
        request_body='bondCode='+code,code=code,parser_version=PARSER)

def checked_spec(value):
    if type(value) is not dict or value!=reference_spec(value.get('code')):
        raise ValueError('BOND_REFERENCE_SOURCE_SCOPE')
    legacy={k:v for k,v in value.items()if k not in ('spec_kind','method','path','request_body','code','parser_version')}
    return SourceSpec(**legacy)

def _fields(row,code):
    if type(row)is not dict or set(row)-FIELDS-IGNORED_OBSERVED_FIELDS or row.get('bondCode')!=code:
        raise ValueError('BOND_REFERENCE_IDENTITY_OR_SCHEMA')
    out={}
    for key,value in row.items():
        if key in IGNORED_OBSERVED_FIELDS:
            if key=='periodValDate':
                if (type(value)is not list or len(value)>1024
                        or any(type(v)is not int or not 0<=v<=253402300799999 for v in value)):
                    raise ValueError('BOND_REFERENCE_PERIOD_BOUND')
            elif value is not None:
                if type(value)not in(str,int,bool,Decimal)or len(str(value))>4096:
                    raise ValueError('BOND_REFERENCE_FIELD_BOUND')
                if isinstance(value,Decimal)and not value.is_finite():raise ValueError('BOND_REFERENCE_NUMBER')
            continue
        if value is None:out[key]=None;continue
        if type(value)not in(str,int,bool,Decimal):raise ValueError('BOND_REFERENCE_FIELD_TYPE')
        text=str(value) if not isinstance(value,Decimal)else format(value,'f')
        if len(text)>4096 or any(ord(c)<32 and c not in '\t\n\r'for c in text):
            raise ValueError('BOND_REFERENCE_FIELD_BOUND')
        if key in NUMBERS and text not in ('','-','--','/'):
            if type(value)is bool:raise ValueError('BOND_REFERENCE_NUMBER')
            try:n=Decimal(text)
            except Exception:raise ValueError('BOND_REFERENCE_NUMBER')from None
            if not n.is_finite() or abs(n)>Decimal('1e18'):raise ValueError('BOND_REFERENCE_NUMBER')
        if key in DATES and text not in ('','-','--','/'):
            try:date.fromisoformat(text)
            except ValueError:raise ValueError('BOND_REFERENCE_DATE')from None
        out[key]=text
    if not out.get('bondName') or not out.get('issuer'):raise ValueError('BOND_REFERENCE_IDENTITY_MISSING')
    return out

def parse_reference(code,body):
    validate_code(code)
    if type(body)is not bytes or not 0<len(body)<=LIMIT:raise ValueError('BOND_REFERENCE_BODY_BOUND')
    def pairs(items):
        out={}
        for key,value in items:
            if key in out:raise ValueError('BOND_REFERENCE_DUPLICATE_KEY')
            out[key]=value
        return out
    def constant(value):raise ValueError('BOND_REFERENCE_NONFINITE')
    try:data=json.loads(body.decode('utf-8'),object_pairs_hook=pairs,parse_float=Decimal,parse_constant=constant)
    except (UnicodeError,RecursionError,json.JSONDecodeError):raise ValueError('BOND_REFERENCE_JSON')from None
    if (type(data)is not dict or set(data)-{'success','data','message','msg','code'} or data.get('success')is not True
            or type(data.get('data'))is not dict or set(data['data'])not in ({'list'},{'list','pageNum','pageSize','pages','total'})
            or type(data['data']['list'])is not list or len(data['data']['list'])!=1):
        raise ValueError('BOND_REFERENCE_UNAVAILABLE')
    metadata=data['data']
    if 'total'in metadata:
        # The actual source reports pageNum=2 with pages=1 for this unique
        # code. Identity plus total/list length establish uniqueness; do not
        # interpret the page cursor as a disclosure or financial convention.
        if (any(type(metadata[k])is not int for k in ('pageNum','pageSize','pages','total'))
                or metadata['total']!=1 or metadata['pages']!=1
                or metadata['pageNum']not in(1,2)or not 1<=metadata['pageSize']<=1024):
            raise ValueError('BOND_REFERENCE_PAGINATION')
    fields=_fields(data['data']['list'][0],code)
    return dict(code=code,fields=fields,body_sha256=sha256(body).hexdigest(),parser_version=PARSER,
        source_url='https://'+HOST+PATH,request_body_sha256=sha256(('bondCode='+code).encode()).hexdigest(),
        role=ROLE,disclosure_date=None,current_contract_effectivity='UNKNOWN',calculation_ready=False,
        missing=list(REQUIRED_CALCULATION_FIELDS))

def validate_payload(value,code,body_sha):
    expected=dict(code=code,fields=_fields(value['fields'],code),body_sha256=body_sha,parser_version=PARSER,
        source_url='https://'+HOST+PATH,request_body_sha256=sha256(('bondCode='+code).encode()).hexdigest(),
        role=ROLE,disclosure_date=None,current_contract_effectivity='UNKNOWN',calculation_ready=False,
        missing=list(REQUIRED_CALCULATION_FIELDS))
    if value!=expected:raise ValueError('BOND_REFERENCE_PAYLOAD')

def choose_batch(codes,checked,*,limit=7):
    if type(limit)is not int or not 1<=limit<=7 or len(codes)>1024:raise ValueError('BOND_REFERENCE_BATCH_BOUND')
    for code in codes:validate_code(code)
    oldest=datetime.min.replace(tzinfo=timezone.utc)
    for stamp in checked.values():
        if stamp is not None:require_utc(stamp)
    return tuple(sorted(set(codes),key=lambda c:(checked.get(c)or oldest,c))[:limit])

class ReferenceHTTP:
    """Dedicated code policies share SOURCE05's actual host lock/debt."""
    def __init__(self,*,guard,coordinator=None,exchange=None,sleep=time.sleep,monotonic=time.monotonic,maximum_requests=7):
        from .bond_reference_transport import exchange as default_exchange
        from .source_policy import SourceCoordinator
        if type(maximum_requests)is not int or not 1<=maximum_requests<=1024:raise ValueError('BOND_REFERENCE_WIRE_BOUND')
        self.maximum_requests=maximum_requests
        self.guard,self.coordinator,self.exchange=guard,coordinator or SourceCoordinator(),exchange or default_exchange
        self.sleep,self.monotonic=sleep,monotonic;self.next_at=0.0;self.requested=0
    def ready(self):
        from .source_policy import _state,_policy
        from .collection_reports import BudgetUnavailable
        host=_state('host',HOST+':443')
        if host.status!='READY':raise BudgetUnavailable('SOURCE06_SHARED_HOST_'+host.status)
        sample=self.coordinator._sample()
        utc_lower,mono_lower=self.coordinator._debts(host,_policy('bond_refresh'),sample)
        wait=max(0,(utc_lower-sample.utc).total_seconds()if utc_lower else 0,mono_lower-sample.mono)
        if wait>5:raise BudgetUnavailable('SOURCE06_SHARED_HOST_DEBT')
        if wait:self.sleep(wait)
    def eligible(self,code):
        from .source_policy import _policy
        from .official_profiles import reference_profile
        from .models import SourceRefreshAttempt
        from zoneinfo import ZoneInfo
        self.guard();register_reference_policy(code)
        profile=reference_profile(code);policy=_policy(profile.policy_id);sample=self.coordinator._sample()
        states=self.coordinator._rows(profile)
        if not policy.enabled or self.coordinator._time_conditions(policy,sample):return False
        debts=[self.coordinator._debts(state,policy,sample)for state in states]
        if any(state.status!='READY'for state in states):return False
        if any(sample.mono<mono_lower or utc_lower is not None and sample.utc<utc_lower for utc_lower,mono_lower in debts):return False
        attempts=SourceRefreshAttempt.objects.filter(policy_id=profile.policy_id,
            local_date=sample.utc.astimezone(ZoneInfo('Asia/Shanghai')).date())
        return attempts.count()<policy.max_opportunities_per_day and not attempts.filter(
            local_hour=sample.utc.astimezone(ZoneInfo('Asia/Shanghai')).hour).exists()
    def fetch(self,code):
        from pam.jobs.collection_diagnostics import request, stage
        with request(code), stage('wire'):
            return self._fetch(code)

    def _fetch(self,code):
        from .source_policy import PolicyRejected
        from .official_profiles import reference_profile
        from .official_network import TransportRejected
        reference_spec(code)
        if self.requested>=self.maximum_requests:raise ValueError('BOND_REFERENCE_WIRE_BOUND')
        wait=max(0,self.next_at-self.monotonic())
        if wait:self.sleep(wait)
        from pam.jobs.collection_context import wait_for_host
        wait_for_host(HOST,self.guard)
        profile=reference_profile(code);register_reference_policy(code)
        self.ready();self.guard()
        try:attempt=self.coordinator.acquire_one_shot(profile.profile_id)
        except PolicyRejected as exc:
            if str(exc)!='DEBT':raise
            self.sleep(5);attempt=self.coordinator.acquire_one_shot(profile.profile_id)
        claim=self.coordinator._claim_send(attempt)
        from pam.jobs.collection_diagnostics import record, response_status
        record('budget','OK')
        wire=None;feedback=();outcome='NETWORK'
        def before_wire():
            nonlocal wire
            if wire is not None:raise TransportRejected('DUPLICATE_SEND')
            self.guard();sample=self.coordinator._sample();self.coordinator._authorize(claim,sample);wire=sample
        def mark_sent():
            nonlocal feedback
            feedback=None
        self.requested+=1;self.next_at=self.monotonic()+5
        try:
            record('send','START')
            status,body,mime,feedback,stamp=self.exchange(code,before_wire,mark_sent)
            response_status(status)
            if feedback:
                from pam.jobs.collection_context import current
                if current() is not None:
                    from .host_admission import defer
                    from .daily_reference_runtime import _retry
                    defer(HOST,_retry(feedback,stamp))
            require_utc(stamp)
            if wire is None:raise TransportRejected('BOND_REFERENCE_SEND_UNPROVEN')
            outcome='OK'if status==200 else 'NETWORK'
        except TransportRejected as exc:
            if str(exc)=='BOND_REFERENCE_CLOSE_UNKNOWN':raise  # Keep PENDING until explicit operator recovery.
            self.coordinator._complete(attempt,outcome='NETWORK',feedback=feedback,wire=wire)
            raise
        except Exception:
            self.coordinator._complete(attempt,outcome='NETWORK',feedback=feedback,wire=wire)
            raise
        self.coordinator._complete(attempt,outcome=outcome,feedback=feedback,wire=wire)
        if 300<=status<=399:raise ValueError('BOND_REFERENCE_REDIRECT_DENIED')
        if status!=200:raise ValueError('BOND_REFERENCE_HTTP_'+str(status))
        if type(body)is not bytes or len(body)>LIMIT:raise ValueError('BOND_REFERENCE_BODY_BOUND')
        if mime.split(';')[0].strip().lower()!='application/json':raise ValueError('BOND_REFERENCE_MIME')
        return PublicResponse(body,{'content-type':'application/json'},'https://'+HOST+PATH,stamp)

def register_reference_policy(code):
    from .official_profiles import reference_profile
    from .models import SourceRefreshPolicy,SourceRefreshState
    from .source_policy import initial_payload,_state
    from pam.core.transactions import run_short_write
    profile=reference_profile(code)
    def save():
        # The shared host must already be declared by SOURCE05. Never reset it.
        _state('host',profile.host_id)
        values=dict(version=1,timezone='Asia/Shanghai',active_start='08:00:00',active_end='19:00:00',min_interval_seconds=3600,max_opportunities_per_day=2)
        policy,_=SourceRefreshPolicy.objects.get_or_create(policy_id=profile.policy_id,defaults={**values,'enabled':True})
        if (any(getattr(policy,k)!=v for k,v in values.items()if k not in('version','max_opportunities_per_day'))
                or (policy.version,policy.max_opportunities_per_day)not in((1,1),(1,2),(2,2))):
            raise ValueError('BOND_REFERENCE_POLICY_CHANGED')
        for scope,identity in (('policy',profile.policy_id),('source',profile.source_id)):
            SourceRefreshState.objects.get_or_create(key=scope+':'+identity,defaults=dict(scope=scope,identifier=identity,payload=initial_payload()))
    run_short_write(save)
    # Forward the old one-attempt policy, retaining every consumed opportunity
    # and debt. The normal missing-only inventory prevents successful refetches.
    from .source_policy import _policy,configure_policy
    policy=_policy(profile.policy_id)
    if policy.version==1 and policy.max_opportunities_per_day==1:
        configure_policy(profile.policy_id,expected_version=1,max_opportunities_per_day=2)

def register_source(code):
    from .models import MarketSource
    spec=reference_spec(code)
    source,created=MarketSource.objects.get_or_create(identifier=spec['identifier'],version=spec['version'],defaults={'spec':spec})
    if source.spec!=spec:raise ValueError('BOND_REFERENCE_SOURCE_CHANGED')
    return source

def register_reference_owner(owners):
    def current(reference):
        if reference=='__protection_scope__':return True
        from .models import BondReferenceSnapshot
        from uuid import UUID
        try:row=BondReferenceSnapshot.objects.get(pk=UUID(reference))
        except (ValueError,BondReferenceSnapshot.DoesNotExist):return None
        latest=BondReferenceSnapshot.objects.filter(code=row.code).order_by('-observed_at','-id').first()
        return latest is not None and latest.pk==row.pk
    owners.register('bond-reference-current',current)

class ReferenceStore:
    def __init__(self,store,owners):
        self.store,self.owners=store,owners
        register_reference_owner(owners)
    def publish(self,code,response,*,commit,stage_guard):
        from . import evidence
        from .models import BondReferenceSnapshot,SourceValidationRecord,RetentionPin,PinRelease,MarketState
        from .guards import _permit
        from uuid import uuid4
        require_utc(response.fetched_at)
        if response.url!='https://'+HOST+PATH or response.headers.get('content-type')!='application/json':
            raise ValueError('BOND_REFERENCE_RESPONSE_BINDING')
        payload=parse_reference(code,response.body);stage_guard();source=register_source(code)
        ev=evidence.archive(source,self.store,response.body,fetched_at=response.fetched_at,mime_type='application/json',
            request_path=PATH,parser_version=PARSER,as_of_date=None)
        def save():
            row=BondReferenceSnapshot.objects.create(source=source,evidence=ev,code=code,payload=payload,
                payload_hash=sha256(canonical(payload).encode()).hexdigest(),observed_at=response.fetched_at)
            state=MarketState.objects.get(pk=1)
            if not state.policy_id:raise ValueError('BOND_REFERENCE_RETENTION_POLICY_REQUIRED')
            RetentionPin.objects.create(group=uuid4(),owner_id='bond-reference-current',reference=str(row.pk),
                pin_class='LATEST_ACCEPTED_FALLBACK',reason='Current observed bond reference original',target_kind='body',
                target_identity=ev.body_id,durable=True,policy_version=state.policy.version,protection_version=state.protection_generation)
            released=PinRelease.objects.values_list('group',flat=True)
            old=BondReferenceSnapshot.objects.filter(code=code).exclude(pk=row.pk).values_list('id',flat=True)
            refs=[str(identity)for identity in old]
            for pin in RetentionPin.objects.exclude(group__in=released).filter(owner_id='bond-reference-current',reference__in=refs):
                with _permit(('release',pin.group.hex)):
                    PinRelease.objects.get_or_create(group=pin.group,defaults=dict(owner_id=pin.owner_id,reason='New observed reference accepted; no data deletion'))
            SourceValidationRecord.objects.create(source=source,evidence=ev,access_success=True,parse_success=True,new_data_date=None)
            return row
        return commit(save)
