"""Offline atomic immutable WU017 publication over existing V19 storage/pins."""
from dataclasses import asdict, dataclass
from copy import deepcopy
from datetime import date, datetime
from hashlib import sha256
from uuid import UUID, uuid4
from contextlib import contextmanager
from contextvars import ContextVar

from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import F
from pam.core.values import require_utc, utc_now
from .adapters.chinabond_abc import verify_stored_candidate
from .body_intents import _durable_write, storage_lock
from .bond_quotes import (BEIJING, PRODUCER, DateBindingEvidence, OwnerTimezonePolicy,
    normalize, exact_number, CATEGORIES, source_binding)
from .contracts import canonical
from .freshness import evaluate
from .guards import _permit
from .models import (BondQuoteSnapshot, BondQuoteSide, BondQuotePublication, BondQuoteCurrent,
    BondQuoteRefreshState, MarketSource, BondInstrumentRevision, RawMarketEvidence, RawBodyWriteIntent, RawBody, RetentionPin, PinRelease)
from .official_profiles import QUOTE_SOURCE_PROFILES, QUOTE_SOURCE_VERSION, quote_profile
from .retention import _pin_body

OWNER = 'WU017_BOND_QUOTE'
_staging_snapshot = ContextVar('bond_quote_validated_staging_snapshot',default=None)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def validate_evidence(evidence, request_day):
    evidence.clean()
    source = evidence.source
    intent = RawBodyWriteIntent.objects.filter(published_evidence=evidence,state='PUBLISHED').first()
    if intent is None:
        raise ValueError('PUBLISHED_RAW_INTENT_REQUIRED')
    intent.clean()
    profile = quote_profile(profile_id=intent.profile_id, source_id=source.identifier)
    if ((source.identifier, source.version, evidence.parser_version) != source_binding(source.identifier)
            or source.spec.get('spec_kind') != 'RAW_EVIDENCE_V1'
            or source.spec.get('validator_binding') != profile.validator_binding
            or evidence.as_of_date is not None or evidence.body.availability != 'PRESENT'
            or intent.source_id != source.pk or intent.response_sha256 != evidence.content_hash
            or intent.captured_at != evidence.fetched_at
            or intent.request_sha256 != sha256(profile.request_body(request_day.isoformat())).hexdigest()):
        raise ValueError('EXACT_SOURCE05_V2_EVIDENCE_REQUIRED')
    return intent


def validate_snapshot(snapshot):
    from types import SimpleNamespace
    validate_evidence(snapshot.raw_evidence, snapshot.request_context_date)
    binding = source_binding(snapshot.source.identifier)
    m = snapshot.manifest
    b = dict(snapshot.date_binding)
    for field in ('request_context_date','ui_title_date'):
        b[field] = date.fromisoformat(b[field])
    b['raw_evidence_id'] = UUID(b['raw_evidence_id'])
    bound = DateBindingEvidence(**b)
    if BondQuoteSnapshot.objects.filter(date_binding__query_identity=bound.query_identity).exclude(
            raw_evidence_id=snapshot.raw_evidence_id).exists():
        raise ValueError('QUERY_IDENTITY_ALREADY_BOUND_TO_OTHER_RESPONSE')
    candidate = SimpleNamespace(raw_evidence_id=snapshot.raw_evidence_id,
        raw_sha256=snapshot.raw_evidence.content_hash, request_context_date=snapshot.request_context_date.isoformat())
    day = bound.validate(candidate, snapshot.created_at.astimezone(BEIJING).date())
    if (snapshot.source_id != snapshot.raw_evidence.source_id or snapshot.validator_binding != binding[2]
            or snapshot.quote_date != day or day > snapshot.raw_evidence.fetched_at.astimezone(BEIJING).date()
            or digest(m) != snapshot.snapshot_hash or m['producer'] != PRODUCER
            or m['raw_evidence_id'] != str(snapshot.raw_evidence_id) or m['raw_sha256'] != snapshot.raw_evidence.content_hash
            or m['date_binding'] != snapshot.date_binding or m['quote_date'] != day.isoformat()
            or m['source_binding'] != list(binding) or not m['sides']):
        raise ValueError('INVALID_BUSINESS_SNAPSHOT_BINDING')


def _side_payload(row):
    fields = ('instrument_code','bond_name','source_bond_type','category','side','price','coupon','remaining_maturity',
        'original_tenor','raw_quote_time','ytm_value','ytm_status','ytm_reason','ytm_origin')
    return {**{k:getattr(row,k) for k in fields},
        'quote_timestamp':row.quote_timestamp.astimezone(BEIJING).isoformat() if row.quote_timestamp else None,
        'maturity_date':row.maturity_date.isoformat() if row.maturity_date else None,
        'maturity_revision_id':str(row.maturity_revision_id) if row.maturity_revision_id else None,
        'provenance':row.field_provenance}


@contextmanager
def _validated_staging(snapshot):
    """Only this publisher's same immutable model instance, within one writer.

    The final publication still independently validates the persisted full set.
    Never cache across requests, transactions or a different snapshot instance.
    """
    validate_snapshot(snapshot)
    token=_staging_snapshot.set(snapshot)
    try:yield
    finally:_staging_snapshot.reset(token)


def validate_side(row):
    if _staging_snapshot.get() is not row.snapshot:
        validate_snapshot(row.snapshot)
    _validate_side_content(row)


def _validate_side_content(row):
    if (row.price_basis,row.currency,row.face_unit) != ('DIRTY','CNY',100):
        raise ValueError('INVALID_BUSINESS_PRICE_UNITS')
    if (row.side not in ('CLIENT_BUY','CLIENT_SELL') or CATEGORIES.get(row.source_bond_type) != row.category
            or exact_number(row.price,positive=True) != row.price or exact_number(row.coupon) != row.coupon):
        raise ValueError('INVALID_BUSINESS_SIDE')
    matches = [s for s in row.snapshot.manifest['sides']
        if (s['instrument_code'],s['side']) == (row.instrument_code,row.side)]
    if matches != [_side_payload(row)]:
        raise ValueError('SIDE_NOT_IN_EXACT_SNAPSHOT')
    if row.maturity_revision_id:
        revision = row.maturity_revision
        revision.clean()
        if (revision.code != row.instrument_code or revision.document_date > row.snapshot.quote_date
                or revision.payload['category'] != row.category
                or revision.payload['fields']['兑付日']['value'] != row.maturity_date.isoformat()):
            raise ValueError('WRONG_INSTRUMENT_MATURITY_REVISION')
    # Current WU018 schema admits dated facts only, never full current contracts.
    if (row.ytm_origin,row.ytm_status,row.ytm_value,row.ytm_reason) != (
            'SYSTEM_CALCULATED','NOT_EVALUATED',None,'CURRENT_CONVENTIONS_UNPROVEN'):
        raise ValueError('CURRENT_CONVENTIONS_UNPROVEN')


def protected_bodies(snapshot):
    bodies = {snapshot.raw_evidence.body_id}
    bodies.update(snapshot.sides.exclude(maturity_revision=None).values_list('maturity_revision__evidence__body_id',flat=True))
    return bodies


def validate_complete(snapshot):
    validate_snapshot(snapshot)
    rows = list(snapshot.sides.select_related('maturity_revision').order_by('instrument_code','side'))
    expected = sorted(snapshot.manifest['sides'],key=lambda s:(s['instrument_code'],s['side']))
    if [_side_payload(row) for row in rows] != expected:
        raise ValueError('INCOMPLETE_QUOTE_PUBLICATION')
    for row in rows:
        # The full snapshot is checked once above. Every persisted side is still
        # matched to its exact manifest and checked for units/contract semantics.
        row.snapshot=snapshot
        _validate_side_content(row)
    released = PinRelease.objects.values_list('group',flat=True)
    for body in protected_bodies(snapshot):
        if (not RawBody.objects.filter(pk=body,availability='PRESENT').exists()
                or not RetentionPin.objects.filter(owner_id=OWNER,reference=str(snapshot.pk),target_kind='body',
                    target_identity=body,pin_class='LATEST_ACCEPTED_FALLBACK',durable=True
                    ).exclude(group__in=released).exists()):
            raise ValueError('BUSINESS_BODY_PROTECTION_REQUIRED')


def _stage_quote_sides(snapshot, payloads):
    rows = []
    with _permit(('bond-quote-side', snapshot.pk.hex)), _validated_staging(snapshot):
        for payload in payloads:
            fields = dict(payload)
            fields['field_provenance'] = fields.pop('provenance')
            fields['maturity_date'] = date.fromisoformat(fields['maturity_date']) if fields['maturity_date'] else None
            fields['quote_timestamp'] = datetime.fromisoformat(fields['quote_timestamp']) if fields['quote_timestamp'] else None
            row = BondQuoteSide(snapshot=snapshot, **fields)
            if connection.vendor == 'postgresql':
                # The closed publisher validates each exact side. PostgreSQL
                # owns FK, uniqueness, constraint and side-guard validation.
                row.clean_fields(exclude={'id', 'snapshot', 'maturity_revision'})
                row.clean()
            else:
                row.save()
            rows.append(row)
        if connection.vendor == 'postgresql':
            BondQuoteSide._base_manager.bulk_create(rows, batch_size=64)
    return rows


def accepted_quote(identity):
    cached=_accepted_group.get()
    if cached is not None and str(identity)in cached:
        return cached[str(identity)]
    try:
        row = BondQuoteSide.objects.select_related('snapshot__source','snapshot__raw_evidence__body').get(pk=identity)
        snapshot = row.snapshot
        source = snapshot.source
        if (source.identifier not in QUOTE_SOURCE_PROFILES or source.version != QUOTE_SOURCE_VERSION
                or snapshot.manifest['producer'] != PRODUCER
                or not BondQuotePublication.objects.filter(snapshot=snapshot).exists()):
            raise ValueError('UNPUBLISHED_BUSINESS_QUOTE')
        row.clean()
        validate_complete(snapshot)
        return row
    except (BondQuoteSide.DoesNotExist,ValidationError,TypeError,KeyError) as exc:
        raise ValueError('UNKNOWN_ACCEPTED_WU017_QUOTE') from exc


_accepted_group=ContextVar('accepted_bond_quote_group',default=None)

@contextmanager
def accepted_quote_group(identities):
    """Validate complete immutable snapshots once before per-code queue writes."""
    if type(identities)not in(list,tuple)or not identities or len(identities)>2048:
        raise ValueError('BOUNDED_ACCEPTED_QUOTE_GROUP_REQUIRED')
    wanted={str(UUID(str(identity)))for identity in identities}
    # Each side can point at the same large all-bank manifest. Decode that
    # snapshot once below instead of materializing one JSON document per side.
    rows=list(BondQuoteSide.objects.filter(pk__in=wanted))
    if {str(row.pk)for row in rows}!=wanted:raise ValueError('UNKNOWN_ACCEPTED_WU017_QUOTE')
    snapshots={}
    for row in rows:
        if row.snapshot_id not in snapshots:
            checked=accepted_quote(row.pk)
            snapshots[row.snapshot_id]=checked.snapshot
        row.snapshot=snapshots[row.snapshot_id]
        _validate_side_content(row)
    token=_accepted_group.set({str(row.pk):row for row in rows})
    try:yield
    finally:_accepted_group.reset(token)


def maturity_for(side, quote_date, *, store, owners, require_body=True):
    """Use WU018's accepted selection, including its as-of identity conflicts.

    Enrichment is optional. Unreliable or conflicting contracts never discard
    independently accepted SOURCE05 prices. No collection/network is invoked.
    """
    if not BondInstrumentRevision.objects.filter(code=side.instrument_code,document_date__lte=quote_date).exists():
        return None, None, None, 'NO_ACCEPTED_MATURITY_REVISION'
    try:
        from .adapters.bond_contracts import BondContractAdapter
        selector = BondContractAdapter(store,owners)
        selected = selector.select(side.instrument_code,quote_date)
        readiness = selector.readiness(side.instrument_code,quote_date)
        if readiness['input'] is not None or readiness['status'] != 'NOT_EVALUATED':
            return None, None, None, 'UNREVIEWED_CURRENT_CONVENTIONS_ROLE'
        if selected['reason'] == 'SOURCE_IDENTITY_CONFLICT':
            return None, None, None, 'SOURCE_IDENTITY_CONFLICT'
        if selected['status'] == 'CONFLICT':
            return None, None, None, 'MATURITY_REVISION_CONFLICT'
        refs = selected.get('revision_refs',())
        if len(refs) != 1:
            return None, None, None, 'NO_UNIQUE_ACCEPTED_MATURITY_REVISION'
        revision = BondInstrumentRevision.objects.get(pk=refs[0],code=side.instrument_code,document_date__lte=quote_date)
        revision.clean()
        if revision.payload['category'] != side.category:
            return None, None, None, 'MATURITY_INSTRUMENT_CATEGORY_CONFLICT'
        field = dict(revision.payload['fields']['兑付日'])
        maturity = date.fromisoformat(field['value'])
        if require_body:
            try:
                store.read(revision.evidence.body_id)
            except (ValueError,OSError):
                return None, None, None, 'MATURITY_BODY_UNAVAILABLE'
        return maturity, revision, field, ''
    except (ValueError,ValidationError,KeyError,TypeError,AttributeError,BondInstrumentRevision.DoesNotExist):
        return None, None, None, 'MATURITY_REVISION_NOT_RELIABLE'


@dataclass(frozen=True, slots=True)
class PublicationResult:
    snapshot: BondQuoteSnapshot | None
    outcome: str
    exclusions: tuple = ()
    changed: bool = True


class BondQuoteStore:
    def __init__(self, store, owners):
        self.store, self.owners = store, owners

    @staticmethod
    def resolve(reference):
        if reference == '__protection_scope__':
            return True
        try:
            identity = UUID(reference)
        except (ValueError,TypeError):
            return None
        # Published history remains required until an explicit audited Owner
        # lifecycle decides otherwise. Advancing a pointer does not release it.
        return True if BondQuotePublication.objects.filter(snapshot_id=identity).exists() else None

    def _record_refresh(self, source, result, attempted_at, *, evidence=None, request_day=None):
        previous = BondQuoteRefreshState.objects.filter(source=source).first()
        if previous and attempted_at < previous.attempted_at:
            raise ValueError('QUOTE_REFRESH_CANNOT_REWIND')
        with _permit(('bond-quote-refresh',source.pk.hex)):
            BondQuoteRefreshState.objects.update_or_create(source=source,defaults=dict(snapshot=result.snapshot,
                raw_evidence=evidence,request_context_date=request_day,outcome=result.outcome,attempted_at=attempted_at))

    def failed_refresh(self, *, attempted_at=None, source_id=None, _commit=None):
        attempted_at = attempted_at or utc_now()
        require_utc(attempted_at)
        identifier, version, _ = source_binding(source_id)
        source = MarketSource.objects.filter(identifier=identifier,version=version).first()
        if source:
            save = lambda:self._record_refresh(source,PublicationResult(None,'FETCH_FAILED_NO_NEW_QUOTE'),attempted_at)
            if _commit is None:
                _durable_write(save)
            else:
                _durable_write(save, _commit=_commit)
        return PublicationResult(None,'FETCH_FAILED_NO_NEW_QUOTE')

    def record_empty(self, captured, *, created_at, _commit=None):
        from .quote_capture import MatchedEmptyQuoteCapture
        if type(captured)is not MatchedEmptyQuoteCapture:raise ValueError('TYPED_CAPTURE_REQUIRED')
        require_utc(created_at)
        if captured.candidate.captured_at>created_at:raise ValueError('FUTURE_CAPTURE')
        day=captured.validate(created_at.astimezone(BEIJING).date())
        with storage_lock():
            evidence=verify_stored_candidate(captured.candidate,self.store)
            result=PublicationResult(None,'NO_NEW_QUOTE_FOR_QUERY_CONTEXT',changed=False)
            def save():
                validate_evidence(evidence,day)
                self._record_refresh(evidence.source,result,created_at,evidence=evidence,request_day=day)
                return result
            return _durable_write(save,**({'_commit':_commit}if _commit else{}))

    def update_state(self, candidate, *, date_binding, created_at, timezone_policy=None):
        """Diagnostic comparison of the complete same-bank set, including same-day changes."""
        verify_stored_candidate(candidate,self.store)
        normalized=normalize(candidate,date_binding=date_binding,
            observed_on=created_at.astimezone(BEIJING).date(),timezone_policy=timezone_policy)
        if not normalized.sides:return 'UNKNOWN'
        old=BondQuoteSnapshot.objects.filter(source__identifier=candidate.source_id,
            source__version=QUOTE_SOURCE_VERSION,bondquotepublication__isnull=False).order_by('-created_at','-id').first()
        if old is None:return 'CHANGED'
        validate_complete(old)
        fields=('instrument_code','bond_name','source_bond_type','category','side','price','coupon',
            'remaining_maturity','original_tenor','raw_quote_time')
        projected=lambda rows:sorted((tuple(p[k]for k in fields)for p in rows),key=lambda p:(p[0],p[4]))
        return 'UNCHANGED'if(old.quote_date==normalized.quote_date and
            projected(old.manifest['sides'])==projected([s.payload()for s in normalized.sides]) and
            old.manifest['exclusions']==[list(e)for e in normalized.exclusions])else'CHANGED'

    def publish(self, candidate, *, date_binding, timezone_policy=None, created_at=None, _commit=None):
        created_at = created_at or utc_now()
        require_utc(created_at)
        if candidate.captured_at > created_at:
            raise ValueError('FUTURE_CAPTURE')
        with storage_lock():
            evidence = verify_stored_candidate(candidate,self.store)
            normalized = normalize(candidate,date_binding=date_binding,
                observed_on=created_at.astimezone(BEIJING).date(),timezone_policy=timezone_policy)
            if not normalized.sides:
                result = PublicationResult(None,'NO_NEW_QUOTE_FOR_QUERY_CONTEXT',normalized.exclusions)
                def no_new_quote():
                    validate_evidence(RawMarketEvidence.objects.get(pk=evidence.pk),normalized.quote_date)
                    self._record_refresh(evidence.source,result,created_at,evidence=evidence,request_day=normalized.quote_date)
                    return result
                if _commit is None:
                    return _durable_write(no_new_quote)
                return _durable_write(no_new_quote, _commit=_commit)
            payloads = []
            for side in normalized.sides:
                maturity, revision, field, reason = maturity_for(side,normalized.quote_date,store=self.store,owners=self.owners)
                payload = side.payload()
                payload.update(maturity_date=maturity.isoformat() if maturity else None,
                    maturity_revision_id=str(revision.pk) if revision else None)
                payload['provenance']['maturity'] = dict(origin='WU018_SOURCE06_ENRICHED',
                    revision_id=str(revision.pk),field=field) if revision else None
                payload['provenance'].update(maturity_status='ENRICHED' if revision else 'NOT_EVALUATED',maturity_reason=reason)
                payloads.append(payload)
            policy = asdict(timezone_policy) if type(timezone_policy) is OwnerTimezonePolicy else None
            if policy:
                policy = {k:v.isoformat() if type(v) is date else v for k,v in policy.items()}
            source = getattr(evidence, 'source', None)
            binding = source_binding(getattr(source, 'identifier', 'SOURCE05'))
            manifest = dict(producer=PRODUCER,source_binding=list(binding),raw_evidence_id=str(evidence.pk),
                raw_sha256=evidence.content_hash,date_binding=date_binding.payload(),
                quote_date=normalized.quote_date.isoformat(),timezone_policy=policy,sides=payloads,
                exclusions=[list(e) for e in normalized.exclusions])
            def save():
                fresh = RawMarketEvidence.objects.select_related('source','body').get(pk=evidence.pk)
                validate_evidence(fresh,normalized.quote_date)
                # No file writes inside this short transaction; the storage lock
                # fences physical GC and the body pin/availability recheck fences metadata.
                self.owners.register(OWNER,self.resolve)
                publication_payloads = deepcopy(payloads)
                for side, payload in zip(normalized.sides,publication_payloads,strict=True):
                    if payload['maturity_revision_id'] is None:
                        continue
                    maturity, revision, field, reason = maturity_for(side,normalized.quote_date,
                        store=self.store,owners=self.owners,require_body=False)
                    if (revision is None or str(revision.pk) != payload['maturity_revision_id']
                            or maturity.isoformat() != payload['maturity_date']
                            or field != payload['provenance']['maturity']['field']):
                        payload.update(maturity_date=None,maturity_revision_id=None)
                        payload['provenance'].update(maturity=None,maturity_status='NOT_EVALUATED',
                            maturity_reason=reason or 'MATURITY_SELECTION_CHANGED_DURING_PUBLICATION')
                publication_manifest = {**manifest,'sides':publication_payloads}
                publication_hash = digest(publication_manifest)
                # Fetch only the previous pointer and ordering fields under the
                # publication lock. Joining the full historical snapshot for
                # each side repeatedly decoded the same large JSON manifest.
                keys = {(p['instrument_code'], p['side']) for p in publication_payloads}
                prior_rows = BondQuoteCurrent._base_manager.filter(source=fresh.source,
                    instrument_code__in={code for code, _ in keys}, price_basis='DIRTY', currency='CNY', face_unit=100
                ).only('id', 'instrument_code', 'side', 'quote').annotate(
                    prior_snapshot=F('quote__snapshot_id'), prior_date=F('quote__snapshot__quote_date'),
                    prior_fetched_at=F('quote__snapshot__raw_evidence__fetched_at'))
                previous_by_key = {(p.instrument_code, p.side): p for p in prior_rows
                                   if (p.instrument_code, p.side) in keys}
                from pam.jobs.collection_context import current as worker_context
                if worker_context() is not None:
                    current_ids={p.prior_snapshot for p in previous_by_key.values()}
                    if len(current_ids)==1:
                        previous=BondQuoteSnapshot.objects.select_related('raw_evidence').get(pk=next(iter(current_ids)))
                        if (previous.quote_date==normalized.quote_date and previous.raw_evidence.content_hash==fresh.content_hash
                                and previous.manifest['sides']==publication_payloads
                                and previous.manifest['exclusions']==publication_manifest['exclusions']
                                and previous.manifest['timezone_policy']==policy):
                            validate_complete(previous)
                            result=PublicationResult(previous,'PUBLISHED',normalized.exclusions,False)
                            self._record_refresh(fresh.source,result,created_at,evidence=previous.raw_evidence,request_day=normalized.quote_date)
                            return result
                old = BondQuoteSnapshot.objects.filter(snapshot_hash=publication_hash).first()
                if old:
                    validate_complete(old)
                    if BondQuoteCurrent._base_manager.filter(quote__snapshot=old).count() != old.sides.count():
                        raise ValueError('SNAPSHOT_CANNOT_REWIND_CURRENT')
                    result = PublicationResult(old,'PUBLISHED',normalized.exclusions)
                    self._record_refresh(fresh.source,result,created_at,evidence=fresh,request_day=normalized.quote_date)
                    return result
                if BondQuoteSnapshot.objects.filter(date_binding__query_identity=date_binding.query_identity).exclude(
                        raw_evidence_id=fresh.pk).exists():
                    raise ValueError('QUERY_IDENTITY_ALREADY_BOUND_TO_OTHER_RESPONSE')
                with _permit(('bond-quote-stage',publication_hash)):
                    snapshot = BondQuoteSnapshot.objects.create(source=fresh.source,raw_evidence=fresh,
                        validator_binding=binding[2],request_context_date=date_binding.request_context_date,
                        quote_date=normalized.quote_date,date_binding=date_binding.payload(),manifest=publication_manifest,
                        snapshot_hash=publication_hash,created_at=created_at)
                rows = _stage_quote_sides(snapshot, publication_payloads)
                group = uuid4()
                for body in protected_bodies(snapshot):
                    _pin_body(OWNER,str(snapshot.pk),body,pin_class='LATEST_ACCEPTED_FALLBACK',
                        reason='WU017 accepted current/fallback and immutable history evidence',durable=True,group=group)
                with _permit(('bond-quote-publish',snapshot.pk.hex)):
                    BondQuotePublication.objects.create(snapshot=snapshot,created_at=created_at)
                    new_pointers, updated_pointers = [], []
                    for row in rows:
                        previous = previous_by_key.get((row.instrument_code, row.side))
                        if previous is None:
                            pointer = BondQuoteCurrent(source=fresh.source, instrument_code=row.instrument_code,
                                side=row.side, price_basis=row.price_basis, currency=row.currency,
                                face_unit=row.face_unit, quote=row)
                            if connection.vendor == 'postgresql':
                                new_pointers.append(pointer)
                            else:
                                pointer.save(force_insert=True)
                            continue
                        if (previous.prior_date, previous.prior_fetched_at) > (snapshot.quote_date, fresh.fetched_at):
                            raise ValueError('QUOTE_CURRENT_CANNOT_REWIND')
                        previous.previous_quote_id = previous.quote_id
                        previous.quote = row
                        if connection.vendor == 'postgresql':
                            updated_pointers.append(previous)
                        else:
                            previous.save(update_fields=('quote', 'previous_quote'))
                    if connection.vendor == 'postgresql':
                        BondQuoteCurrent._base_manager.bulk_create(new_pointers, batch_size=64)
                        updated = BondQuoteCurrent._base_manager.bulk_update(updated_pointers,
                            fields=('quote', 'previous_quote'), batch_size=64)
                        if updated != len(updated_pointers):
                            raise ValueError('QUOTE_CURRENT_UPDATE_INCOMPLETE')
                result = PublicationResult(snapshot,'PUBLISHED',normalized.exclusions)
                self._record_refresh(fresh.source,result,created_at,evidence=fresh,request_day=normalized.quote_date)
                return result
            if _commit is None:
                return _durable_write(save)
            return _durable_write(save, _commit=lambda operation: _commit(operation,
                data_date=normalized.quote_date))

    def view(self, instrument_code, *, now, source_id=None, refresh=None, calendar=None, max_trading_age=None):
        require_utc(now)
        identifier, version, _ = source_binding(source_id)
        if refresh is None:
            state = BondQuoteRefreshState.objects.select_related('snapshot').filter(
                source__identifier=identifier,source__version=version).first()
            if state:
                refresh = PublicationResult(state.snapshot,state.outcome)
        result = {}
        for side in ('CLIENT_BUY','CLIENT_SELL'):
            pointer = BondQuoteCurrent.objects.as_of(now).filter(instrument_code=instrument_code,side=side,
                source__identifier=identifier,source__version=version,
                price_basis='DIRTY',currency='CNY',face_unit=100).first()
            if pointer is None:
                result[side] = dict(availability='MISSING',price=None,quote_date=None,source=None,side=side,
                    freshness='MISSING',suspension='UNKNOWN_UNLESS_SOURCE_EXPLICIT')
                continue
            row = accepted_quote(pointer.quote_id)
            for body in protected_bodies(row.snapshot):
                self.store.read(body)
            fallback = refresh is not None and (refresh.snapshot is None or refresh.snapshot.pk != row.snapshot_id)
            freshness = 'NOT_EVALUATED'
            if calendar is not None and max_trading_age is not None:
                evaluated = evaluate(row.snapshot.quote_date,now,calendar,max_trading_age)
                if evaluated.reason != 'CALENDAR_UNKNOWN':
                    freshness = evaluated.status
            result[side] = dict(availability='FALLBACK' if fallback else 'CURRENT',price=row.price,
                quote_date=row.snapshot.quote_date,source=(identifier,version),side=row.side,
                freshness=freshness,ytm_status=row.ytm_status,ytm_value=row.ytm_value,
                fallback_reason=(refresh.outcome if refresh.snapshot is None else 'NO_CURRENT_NEW_QUOTE_FOR_SIDE')
                    if fallback else None,suspension='UNKNOWN_UNLESS_SOURCE_EXPLICIT')
        return result
