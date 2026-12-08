"""Derived metrics from exact accepted inputs. No HTTP or API-time calculation."""
from hashlib import sha256
from decimal import Decimal
from django.utils import timezone
from pam.core.values import require_utc
from pam.core.transactions import run_short_write
from pam.calculation.bonds.market_metrics import calculate_market_metrics,VERSION
from .bond_calculation_terms import (terms_from_reference,term_payload,from_payload,validate_terms_fields,
    owner_discount_assumption,OWNER_DISCOUNT_PAR,SCOPE)
from .contracts import canonical
from .official_profiles import QUOTE_SOURCE_PROFILES, QUOTE_SOURCE_VERSION


def digest(value):return sha256(canonical(value).encode()).hexdigest()


def input_key(quote,reference,*,legacy=False):
    parts=[str(quote.pk),str(reference.pk)if reference else None,VERSION]
    if not legacy and reference and owner_discount_assumption(reference.payload['fields']):
        parts.append(OWNER_DISCOUNT_PAR)
    return digest(parts)


def _payload(quote,reference,terms=None,reason=None):
    source = quote.snapshot.source
    if (source.identifier not in QUOTE_SOURCE_PROFILES or
            (source.version,quote.currency,quote.face_unit,quote.price_basis)!=(QUOTE_SOURCE_VERSION,'CNY',100,'DIRTY')):
        raise ValueError('BOND_METRIC_QUOTE_SCOPE')
    if reference is not None and reference.code!=quote.instrument_code:raise ValueError('BOND_METRIC_REFERENCE_CODE')
    metrics=None
    if terms is not None:
        if terms.code!=quote.instrument_code:raise ValueError('BOND_METRIC_TERMS_CODE')
        if quote.maturity_date is not None and terms.maturity!=quote.maturity_date:raise ValueError('BOND_MATURITY_CONFLICT')
        result=calculate_market_metrics(terms,quote.snapshot.quote_date,Decimal(quote.price))
        metrics={k:str(result[k])for k in('ytm','modified_duration','dv01_per_100','dirty_price','frequency')}
        metrics['compounding']=result['compounding']
    return dict(version=VERSION,scope=SCOPE,status='READY'if metrics else'NOT_EVALUATED',reason=reason,
        code=quote.instrument_code,side=quote.side,quote_id=str(quote.pk),quote_date=str(quote.snapshot.quote_date),
        price=str(quote.price),quote_snapshot_sha256=quote.snapshot.snapshot_hash,
        reference_id=str(reference.pk)if reference else None,
        reference_sha256=reference.payload_hash if reference else None,
        raw_sha256=reference.evidence.body_id if reference else None,
        terms=term_payload(terms)if terms else None,metrics=metrics)


def build_payload(quote,reference,body=None,*,legacy=False):
    if reference is None:return _payload(quote,None,reason='BOND_REFERENCE_MISSING')
    try:
        terms=terms_from_reference(reference.code,body,reference.evidence.body_id,legacy=legacy)
        # A typed row and retained original must describe exactly the same facts.
        from .bond_reference import parse_reference
        if parse_reference(reference.code,body)!=reference.payload:raise ValueError('BOND_REFERENCE_PAYLOAD')
        return _payload(quote,reference,terms)
    except ValueError as exc:
        reason=str(exc)
        return _payload(quote,reference,reason=reason if reason.startswith('BOND_')and len(reason)<100 else'BOND_TERMS_INVALID')


def validate_snapshot(row):
    require_utc(row.computed_at)
    q,r=row.quote,row.reference
    if row.computed_at<q.snapshot.created_at or r and row.computed_at<r.observed_at:raise ValueError('BOND_METRIC_KNOWLEDGE_TIME')
    p=row.payload
    if p.get('status')=='READY':
        if not r:raise ValueError('BOND_REFERENCE_MISSING')
        t=from_payload(p['terms']);f=r.payload['fields']
        validate_terms_fields(t,f)
        expected=_payload(q,r,t)
    else:
        reason=p.get('reason')
        if type(reason)is not str or not reason.startswith('BOND_')or len(reason)>100:raise ValueError('BOND_METRIC_REASON')
        if r is None and reason!='BOND_REFERENCE_MISSING':raise ValueError('BOND_METRIC_REASON')
        expected=_payload(q,r,reason=reason)
    # Preserve immutable pre-policy failures for history/backup validation.
    # Never accept a new assumption-based READY row under the old identity.
    keys={input_key(q,r)}
    if p.get('status')=='NOT_EVALUATED':
        keys.add(input_key(q,r,legacy=True))
    if (p!=expected or row.payload_hash!=digest(p)or row.input_key not in keys):
        raise ValueError('BOND_METRIC_BINDING')


def current_metrics(quote_ids):
    """Only the current exact reference identity/version can match a quote."""
    from .models import BondMetricSnapshot,BondReferenceSnapshot,BondQuoteSide
    quotes=list(BondQuoteSide.objects.filter(pk__in=quote_ids).only('id','instrument_code'))
    refs={}
    for r in BondReferenceSnapshot.objects.filter(code__in={q.instrument_code for q in quotes}).only('id','code','observed_at','payload').order_by('observed_at','id'):
        refs[r.code]=r
    keys={input_key(q,refs.get(q.instrument_code))for q in quotes}
    return {r.quote_id:r for r in BondMetricSnapshot.objects.filter(input_key__in=keys).select_related('reference')}


def refresh_metrics(store,*,at=None,guard=lambda:None,write_guard=lambda:None,progress_guard=lambda:None):
    """Check batch scope at both boundaries and fence each short insert."""
    from .models import BondQuoteCurrent,BondReferenceSnapshot,BondMetricSnapshot
    from .bond_quote_store import accepted_quote,accepted_quote_group
    at=at or timezone.now();require_utc(at);guard()
    current = BondQuoteCurrent.objects.as_of(at).filter(source__version=QUOTE_SOURCE_VERSION,
        currency='CNY', face_unit=100, price_basis='DIRTY')
    batches = []
    for source_id in QUOTE_SOURCE_PROFILES:
        batch = list(current.filter(source__identifier=source_id).values_list('quote_id', flat=True)[:2049])
        if len(batch) > 2048:
            raise ValueError('BOND_METRIC_BATCH_BOUND')
        if batch:
            batches.append(batch)
    ids = [identity for batch in batches for identity in batch]
    if not ids:return []
    existing=current_metrics(ids)
    if len(existing)==len(ids):guard();return [existing[i]for i in ids]
    out=[];refs={};bodies={}
    for batch in batches:
        if all(identity in existing for identity in batch):
            out.extend(existing[identity] for identity in batch)
            continue
        with accepted_quote_group(batch):
            for identity in batch:
                if identity in existing:out.append(existing[identity]);continue
                q=accepted_quote(identity)
                if q.instrument_code not in refs:
                    refs[q.instrument_code]=BondReferenceSnapshot.objects.filter(code=q.instrument_code).order_by('-observed_at','-id').first()
                r=refs[q.instrument_code];body=None
                if r:
                    r.clean()
                    if r.evidence.body_id not in bodies:bodies[r.evidence.body_id]=store.read(r.evidence.body_id)
                    body=bodies[r.evidence.body_id]
                payload=build_payload(q,r,body);key=input_key(q,r)
                # The batch guard verifies the release/profile. Fence each
                # short insert against live lease and version changes.
                progress_guard()
                def save():
                    write_guard()
                    row,_=BondMetricSnapshot.objects.get_or_create(input_key=key,defaults=dict(quote=q,reference=r,
                        payload=payload,payload_hash=digest(payload),computed_at=at))
                    return row
                out.append(run_short_write(save))
    guard()
    return out
