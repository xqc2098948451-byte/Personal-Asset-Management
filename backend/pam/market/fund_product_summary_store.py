"""Read-only exact-share projections and append-only original evidence storage."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import re
from urllib.parse import urlsplit, parse_qs
from uuid import UUID, uuid4

from pam.core.values import require_utc
from .contracts import canonical
from .daily_reference_store import SHANGHAI
from .eid_product_summaries import VERSION, verified_summaries, verified_summary, document_url
from .eid_transport import HOST, FC_PATH, MAX_BYTES
from .fund_fee_contracts import fee_codes

OWNER='EID_PRODUCT_SUMMARY_HISTORY'
ORIGINAL_PIN_KEY = 'original_return_evidence_id'
_archive_origins = ContextVar('summary_archive_origins', default=None)


@contextmanager
def archive_document_origins(evidence):
    from .fund_return_store import source_kind
    origins = {(item.request_url.replace('https://', 'http://', 1), item.body_id, item.captured_at)
               for item in evidence if source_kind(item.request_url) == 'DOMESTIC'}
    token = _archive_origins.set(origins)
    try:
        yield
    finally:
        _archive_origins.reset(token)


def _prior_document_exists(row, captured_at):
    from .disclosure_reuse import document_urls
    urls = document_urls(row.request_url)
    origins = _archive_origins.get()
    if origins is not None:
        return (urls[0], row.body_id, captured_at) in origins
    from .fund_return_models import FundReturnEvidence
    return FundReturnEvidence.objects.filter(request_url__in=urls, body_id=row.body_id,
                                             captured_at=captured_at).exists()


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def validate_attempt(row):
    require_utc(row.claimed_at)
    if row.code not in fee_codes() or row.local_date != row.claimed_at.astimezone(SHANGHAI).date():
        raise ValueError('EID_SUMMARY_ATTEMPT_BINDING')
    if row.slot_at is not None:
        from pam.jobs.collection_schedule import fund_fee_evidence_eligible
        if not fund_fee_evidence_eligible(row.slot_at,row.claimed_at):raise ValueError('EID_SUMMARY_SLOT_BINDING')


def validate_evidence(row):
    require_utc(row.captured_at)
    row.attempt.clean()
    url=urlsplit(row.request_url)
    if (url.scheme not in ('http','https') or url.netloc != HOST or url.fragment
            or row.captured_at < row.attempt.claimed_at or row.body.availability != 'PRESENT'
            or not 0 < row.body.size <= MAX_BYTES):
        raise ValueError('EID_SUMMARY_EVIDENCE_BINDING')
    if row.kind == 'document':
        identities=parse_qs(url.query)
        if (set(identities) != {'instanceid'} or len(identities['instanceid']) != 1
                or row.request_url.replace('https://','http://',1) != document_url(identities['instanceid'][0])
                or row.mime_type not in ('application/pdf','text/html','text/plain')):
            raise ValueError('EID_SUMMARY_DOCUMENT_BINDING')
    elif row.kind != 'catalog' or url.path != FC_PATH or row.mime_type not in ('application/json','text/html','text/plain'):
        raise ValueError('EID_SUMMARY_CATALOG_BINDING')


def _supplement_document_exists(proof, cutoff, archive_evidence):
    urls = (proof['source_url'], proof['source_url'].replace('http://', 'https://', 1))
    if archive_evidence is not None:
        return any(item.kind == 'document' and item.request_url in urls
                   and item.body_id == proof['body_sha256'] and item.captured_at <= cutoff
                   for item in archive_evidence)
    from .fund_product_summary_models import FundProductSummaryEvidence as Evidence
    return Evidence.objects.filter(kind='document', request_url__in=urls, body_id=proof['body_sha256'],
                                   captured_at__lte=cutoff).exists()


def validate_snapshot(row, *, archive_evidence=None):
    require_utc(row.observed_at)
    row.document.clean()
    value=row.payload
    checked=date.fromisoformat(value['verified_on'])
    publication=date.fromisoformat(value['publication_date'])
    captured=datetime.fromisoformat(value['captured_at']);require_utc(captured)
    if (row.code not in fee_codes() or value['version'] != VERSION or value['code'] != row.code
            or value['currency'] != 'CNY' or checked != row.observed_at.astimezone(SHANGHAI).date()
            or publication > checked or not captured <= row.document.captured_at <= row.observed_at
            or row.document.kind != 'document' or value['body_sha256'] != row.document.body_id
            or value['source_url'] != row.document.request_url.replace('https://','http://',1)
            or row.payload_hash != digest(value) or len(canonical(value)) > 65536):
        raise ValueError('EID_SUMMARY_SNAPSHOT_BINDING')
    if captured != row.document.captured_at and not _prior_document_exists(row.document, captured):
        raise ValueError('EID_SUMMARY_PRIOR_DOCUMENT_BINDING')
    rate=value.get('comprehensive_rate')
    if rate is not None and (type(rate) is not str or re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',rate) is None
            or not Decimal(0) <= Decimal(rate) <= Decimal(100)):
        raise ValueError('EID_SUMMARY_OPERATING_RATE')
    tiers=value.get('subscription')
    supplement=value.get('subscription_evidence')
    if supplement is not None:
        if (type(supplement)is not dict or set(supplement)!={'source_url','body_sha256','publication_date','title','method'}
                or supplement['method']!='EXPLICIT_PROSPECTUS_ZERO_V1'
                or tiers!=[dict(lower='0',upper=None,kind='RATE',value='0')]
                or date.fromisoformat(supplement['publication_date'])>checked
                or not _supplement_document_exists(supplement, row.observed_at, archive_evidence)):
            raise ValueError('EID_SUMMARY_SUPPLEMENT_EVIDENCE')
    if tiers is not None:
        if tiers == []:
            if not value.get('subscription_reason'):raise ValueError('EID_SUMMARY_UNKNOWN_SUBSCRIPTION_REASON')
            return
        if type(tiers) is not list or not 1 <= len(tiers) <= 16:
            raise ValueError('EID_SUMMARY_SUBSCRIPTION_SHAPE')
        previous='0'
        for tier in tiers:
            if (set(tier) != {'lower','upper','kind','value'} or tier['lower'] != previous
                    or type(tier['lower']) is not str or Decimal(tier['lower']) < 0
                    or tier['upper'] is not None and (type(tier['upper']) is not str or Decimal(tier['upper']) <= Decimal(tier['lower']))
                    or tier['kind'] not in ('RATE','FIXED') or type(tier['value']) is not str
                    or not Decimal(0) <= Decimal(tier['value']) <= (Decimal(1) if tier['kind']=='RATE' else Decimal(1000000))):
                raise ValueError('EID_SUMMARY_SUBSCRIPTION_TIERS')
            previous=tier['upper']
        if previous is not None: raise ValueError('EID_SUMMARY_SUBSCRIPTION_INCOMPLETE')


def validate_result(row, *, archive_evidence=None):
    require_utc(row.completed_at)
    row.attempt.clean()
    if (row.status not in ('SUCCEEDED','FAILED') or row.completed_at < row.attempt.claimed_at
            or re.fullmatch(r'EID_SUMMARY_[A-Z0-9_]{1,52}',row.reason) is None):
        raise ValueError('EID_SUMMARY_RESULT_BINDING')
    if row.status == 'SUCCEEDED':
        if row.snapshot is not None:
            if archive_evidence is None:
                row.snapshot.clean()
            else:
                validate_snapshot(row.snapshot, archive_evidence=archive_evidence)
        if (row.reason not in ('EID_SUMMARY_PUBLISHED','EID_SUMMARY_UNCHANGED') or row.snapshot is None
                or row.snapshot.code != row.attempt.code or row.snapshot.observed_at > row.completed_at
                or row.reason=='EID_SUMMARY_PUBLISHED' and row.snapshot.observed_at<row.attempt.claimed_at):
            raise ValueError('EID_SUMMARY_RESULT_SNAPSHOT')
    elif row.snapshot_id is not None:
        raise ValueError('EID_SUMMARY_FAILED_SNAPSHOT')


def register_history_owner(owners):
    # Every historical PDF can back a confirmed purchase; no expiry releases it.
    from .fund_product_summary_models import FundProductSummaryEvidence as Evidence
    def resolve(reference):
        if reference == '__protection_scope__':return True
        if type(reference) is not str or not reference.startswith('EID_SUMMARY:'):return None
        try:
            identity=reference.removeprefix('EID_SUMMARY:')
            if str(UUID(identity)) != identity:return None
        except (ValueError,TypeError):return None
        return True if Evidence.objects.filter(pk=identity).exists() else None
    owners.resolvers[OWNER]=resolve


def archive_response(attempt,request,response,*,store,write_guard,original=None,registered_at=None):
    from .body_intents import storage_lock, _durable_write
    from .models import RawBody, ProtectionOwner
    from .retention import _pin_body
    from .fund_product_summary_models import FundProductSummaryEvidence as Evidence
    if (type(response.body) is not bytes or not 0 < len(response.body) <= MAX_BYTES
            or response.url not in (request.url,request.url.replace('https://','http://',1))):
        raise ValueError('EID_SUMMARY_RESPONSE_BINDING')
    identity=sha256(response.body).hexdigest()
    scope = {}
    if original is not None:
        from .fund_return_models import FundReturnEvidence
        require_utc(registered_at)
        if (not isinstance(original, FundReturnEvidence) or request.kind != 'document'
                or (original.request_url, original.body_id, original.captured_at) !=
                    (response.url, identity, response.fetched_at)
                or not attempt.claimed_at <= registered_at or original.captured_at > registered_at):
            raise ValueError('EID_SUMMARY_PRIOR_DOCUMENT_BINDING')
        scope[ORIGINAL_PIN_KEY] = str(original.pk)
    with storage_lock():
        current=RawBody.objects.filter(pk=identity).first()
        if current:
            if current.availability != 'PRESENT': raise ValueError('EID_SUMMARY_BODY_NOT_PRESENT')
            store.read(identity)
        store.write(response.body)
        if store._read_bytes(identity) != response.body: raise ValueError('EID_SUMMARY_BODY_READBACK')
        def save():
            write_guard()
            body,_=RawBody.objects.get_or_create(content_hash=identity,defaults={'size':len(response.body),'availability':'PRESENT'})
            if body.availability != 'PRESENT' or body.size != len(response.body): raise ValueError('EID_SUMMARY_BODY_BINDING')
            evidence=Evidence.objects.create(attempt=attempt,kind='document' if request.kind=='document' else 'catalog',
                request_url=response.url,body=body,captured_at=registered_at if original is not None else response.fetched_at,
                mime_type=response.headers['content-type'].partition(';')[0].strip().lower())
            ProtectionOwner.objects.get_or_create(name=OWNER,defaults={'version':'owner-protocol-v1'})
            _pin_body(OWNER,'EID_SUMMARY:'+str(evidence.pk),identity,pin_class='SOURCE_VALIDATION',
                reason='Official product summary immutable historical evidence',durable=True,group=uuid4(),scope=scope)
            return evidence
        return _durable_write(save)


def _latest(code,at):
    from .fund_product_summary_models import FundProductSummaryResult as Result
    return Result.objects.filter(attempt__code=code,status='SUCCEEDED',completed_at__lte=at).select_related(
        'snapshot__document').order_by('-snapshot__payload__publication_date','-completed_at','-id').first()


def latest_stored_publication_date(code):
    from .fund_product_summary_models import FundProductSummaryResult as Result
    return Result.objects.filter(attempt__code=code,status='SUCCEEDED').order_by(
        '-snapshot__payload__publication_date').values_list('snapshot__payload__publication_date',flat=True).first()


def packaged_publication_date(code):
    value=verified_summary(code)
    return value['publication_date'] if value else None


def has_verified_summary(summary):
    """Match an entire historical accepted payload, regardless of newer checks."""
    from .fund_product_summary_models import FundProductSummaryResult as Result
    if type(summary) is not dict or summary.get('code') not in fee_codes():return False
    try:payload_hash=digest(summary)
    except (ValueError,TypeError,ArithmeticError):return False
    accepted=Result.objects.filter(status='SUCCEEDED',attempt__code=summary['code'],
        snapshot__payload_hash=payload_hash).select_related('snapshot').first()
    if accepted is not None:return accepted.snapshot.payload==summary
    return any(value==summary for value in verified_summaries())


def find_verified_summary(code,body_sha256):
    """Exact historical original hash lookup; no I/O, writes or recency claims."""
    from .fund_product_summary_models import FundProductSummaryResult as Result
    if code not in fee_codes() or type(body_sha256) is not str or re.fullmatch('[0-9a-f]{64}',body_sha256) is None:
        return None
    row=Result.objects.filter(attempt__code=code,status='SUCCEEDED',snapshot__document__body_id=body_sha256).select_related(
        'snapshot').order_by('-snapshot__payload__publication_date','-completed_at','-id').first()
    if row: return row.snapshot.payload
    matches=[(index,value) for index,value in enumerate(verified_summaries())
        if value['code']==code and value['body_sha256']==body_sha256]
    return max(matches,key=lambda item:(item[1]['publication_date'],item[0]))[1] if matches else None


def read_product_summary(code,*,at):
    from .fund_product_summary_models import FundProductSummaryAttempt as Attempt, FundProductSummaryResult as Result
    require_utc(at)
    if code not in fee_codes(): raise ValueError('EID_SUMMARY_SCOPE')
    last=_latest(code,at)
    packaged=verified_summary(code)
    behind_seed=bool(last and packaged and packaged['publication_date']>last.snapshot.payload['publication_date'])
    attempt=Attempt.objects.filter(code=code,claimed_at__lte=at).order_by('-claimed_at','-id').first()
    outcome=Result.objects.filter(attempt=attempt,completed_at__lte=at).first() if attempt else None
    issue=('EID_SUMMARY_ATTEMPT_INCOMPLETE' if outcome is None else outcome.reason if outcome.status=='FAILED' else None) if attempt else None
    selected=last if not behind_seed else None
    value=selected.snapshot.payload if selected else packaged
    provenance=dict(origin='EID_STORED' if selected else 'VERIFIED_PACKAGED' if value else 'UNAVAILABLE',
        snapshot_id=str(selected.snapshot_id) if selected else None,verified_on=value.get('verified_on') if value else None)
    from .fund_data_status import diagnostic
    detail=diagnostic(issue) if issue else (diagnostic(value.get('subscription_reason'))
        if value and not value.get('subscription') else diagnostic('EID_PRODUCT_SUMMARY_NOT_COLLECTED') if value is None else None)
    return dict(code=code,summary=value,provenance=provenance,diagnostic=detail,
        issue=issue or ('EID_PRODUCT_SUMMARY_DB_BEHIND_VERIFIED_SEED' if behind_seed else
            None if selected else 'EID_PRODUCT_SUMMARY_SEED_ONLY' if value else 'EID_PRODUCT_SUMMARY_NOT_COLLECTED'),
        last_attempt_at=attempt.claimed_at.isoformat() if attempt else None,
        last_checked_at=selected.completed_at.isoformat() if selected else None,evaluated_at=at.isoformat())
