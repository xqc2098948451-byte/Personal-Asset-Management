"""Generic approved code enrichment; C facts never become inferred bond terms."""
from datetime import date,datetime,time,timezone
from hashlib import sha256
from uuid import UUID,uuid4
from zoneinfo import ZoneInfo
import httpx
from django.db import connection
from django.core.exceptions import ValidationError
from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from pam.market import evidence,registry
from pam.market.bond_conventions import (DOCUMENTS,SOURCE_REVIEW,SOURCE_CANDIDATE,PARSER_VERSION,
 IdentityMismatch,require_contract,validate_code,parse_listing,select_facts,calculation_readiness)
from pam.market.contracts import canonical
from pam.market.http import PublicHTTP
from pam.market.guards import _permit
from pam.market.models import (BondSourceAdmission,BondInstrumentRevision,BondRevisionEvidence,BondEnrichmentRequest,
 MarketState,RetentionPin,PinRelease,SourceValidationRecord,BondCollectionFailure)

_CLIENT=None

def _client():
    global _CLIENT
    if _CLIENT is None:_CLIENT=PublicHTTP(registry.SourceRegistry(tuple(c.spec for c in DOCUMENTS.values())),max_attempts=1)
    return _CLIENT

def register_bond_owners(owners):
    from pam.market.bond_reference import register_reference_owner
    from pam.market.models import ProtectionOwner
    if ProtectionOwner.objects.filter(pk='bond-reference-current').exists():register_reference_owner(owners)
    def current(reference):
        if reference=='__protection_scope__':return True
        try:row=BondInstrumentRevision.objects.get(pk=UUID(reference))
        except (ValueError,BondInstrumentRevision.DoesNotExist):return None
        rows=list(BondInstrumentRevision.objects.filter(code=row.code))
        now=datetime.now(timezone.utc).astimezone(ZoneInfo('Asia/Shanghai')).date()
        rows=[r for r in rows if r.document_date<=now]
        if not rows:return False
        chosen=select_facts([r.payload for r in rows],now)
        if chosen['reason']=='SAME_INSTRUMENT_IDENTITY_CONFLICT':return True
        same_day=[r.payload for r in rows if r.document_date==row.document_date]
        if select_facts(same_day,row.document_date)['status']=='CONFLICT':return True
        latest=max(r.document_date for r in rows)
        # Static facts have no quote TTL; all unresolved same-day branches stay.
        return row.document_date==latest
    owners.register('bond-contract-current',current)
    owners.register('bond-contract-validation',lambda ref:True if ref in ('__protection_scope__','SOURCE06_WU018_IMPLEMENTATION_RC_WINDOW') else None)
    owners.register('bond-contract-history',lambda ref:True if ref=='__protection_scope__' else
      True if BondInstrumentRevision.objects.filter(pk=ref).exists() else None)

class BondContractAdapter:
    def __init__(self,store,owners,*,client=None):
        self.store,self.owners,self.client=store,owners,client
        register_bond_owners(owners)

    def _body_pin(self,owner,reference,ev,pin_class,reason):
        ev.body.refresh_from_db()
        if ev.body.availability!='PRESENT':raise ValueError('Required original is unavailable; cannot create a raw-body read dependency.')
        released=PinRelease.objects.values_list('group',flat=True)
        if RetentionPin.objects.exclude(group__in=released).filter(owner_id=owner,reference=reference,
                target_kind='body',target_identity=ev.body_id,pin_class=pin_class).exists():return
        state=MarketState.objects.get(pk=1)
        if not state.policy_id:raise ValueError('WU012 versioned retention policy must be configured.')
        RetentionPin.objects.create(group=uuid4(),owner_id=owner,reference=reference,pin_class=pin_class,
          reason=reason,target_kind='body',target_identity=ev.body_id,durable=True,
          policy_version=state.policy.version,protection_version=state.protection_generation)

    def _protect(self,row,ev):
        self._body_pin('bond-contract-validation','SOURCE06_WU018_IMPLEMENTATION_RC_WINDOW',ev,'SOURCE_VALIDATION',
          'Required exact original through declared source validation, implementation and RC evidence window')
        self._body_pin('bond-contract-current',str(row.pk),ev,'LATEST_ACCEPTED_FALLBACK',
          'C dated contract facts/current unresolved branches; no high-frequency quote cutoff')
        # A later disclosure does not resolve disagreement in an earlier date's
        # evidence. Keep every branch original until that conflict is resolved.
        rows=list(BondInstrumentRevision.objects.filter(code=row.code))
        for day in {r.document_date for r in rows}:
            branches=[r for r in rows if r.document_date==day]
            if select_facts([r.payload for r in branches],day)['status']=='CONFLICT':
                for branch in branches:
                    self._body_pin('bond-contract-current',str(branch.pk),branch.evidence,'UNRESOLVED_CONFLICT',
                      'Unresolved same-date contract field disagreement; newer dates do not resolve history')
        released=PinRelease.objects.values_list('group',flat=True)
        for pin in RetentionPin.objects.exclude(group__in=released).filter(owner_id='bond-contract-current'):
            if self.owners.resolve(pin.owner_id,pin.reference) is False:
                # Already inside the atomic publication transaction. The public
                # release service opens a root write and cannot be nested here.
                with _permit(('release',pin.group.hex)):
                    PinRelease.objects.get_or_create(group=pin.group,defaults=dict(owner_id=pin.owner_id,
                      reason='Superseded owned dated-fact current dependency; other owners untouched'))

    def publish(self,contract,body,*,fetched_at,_commit=None):
        require_utc(fetched_at);require_contract(contract)
        parsed=parse_listing(contract,body,observed_on=fetched_at.astimezone(ZoneInfo(contract.spec.timezone)).date())
        if not MarketState.objects.get(pk=1).policy_id:raise ValueError('Versioned retention policy is not configured.')
        source=registry.register_source(contract.spec)
        # Network, parsing and content-addressed file work occur before the short
        # atomic admission/revision/parse-link/pin publication transaction.
        ev=evidence.archive(source,self.store,body,fetched_at=fetched_at,mime_type='text/html',
          request_path=contract.spec.paths[0],parser_version=PARSER_VERSION,
          as_of_date=date.fromisoformat(parsed['document_date']))
        digest=sha256(canonical(parsed).encode()).hexdigest()
        def save():
            if not connection.in_atomic_block:raise ValueError('Contract publication requires the publishing transaction.')
            admission=BondSourceAdmission.objects.filter(source=source).first()
            if admission is None:admission=BondSourceAdmission.objects.create(source=source,contract_hash=contract.digest,
              review_sha256=SOURCE_REVIEW,reviewed_candidate=SOURCE_CANDIDATE)
            admission.clean()
            row=BondInstrumentRevision.objects.filter(source=source,code=contract.code,payload_hash=digest).first()
            if row is None:row=BondInstrumentRevision.objects.create(source=source,admission=admission,evidence=ev,
              code=contract.code,document_date=date.fromisoformat(parsed['document_date']),payload=parsed,payload_hash=digest)
            row.clean();BondRevisionEvidence.objects.create(evidence=ev,revision=row)
            self._protect(row,ev)
            SourceValidationRecord.objects.create(source=source,evidence=ev,access_success=True,parse_success=True,
              new_data_date=row.document_date)
            return row
        return (_commit(save,data_date=date.fromisoformat(parsed['document_date'])) if _commit is not None
                else run_short_write(save))

    def select(self,code,as_of):
        validate_code(code)
        if type(as_of) is not date:raise ValueError('Explicit as-of date required.')
        cutoff=datetime.combine(as_of,time.max,ZoneInfo('Asia/Shanghai')).astimezone(timezone.utc)
        rows=list(BondInstrumentRevision.objects.filter(code=code))
        for row in rows:row.clean()
        result=select_facts([row.payload for row in rows],as_of)
        result['code']=code;result['enqueued']=BondEnrichmentRequest.objects.filter(code=code).exists()
        result['revision_refs']=[str(row.pk) for row in rows if row.payload['revision_id'] in result['selected']]
        failures=list(BondCollectionFailure.objects.filter(code=code).order_by('-recorded_at','-id'))
        for failure in failures:
            failure.clean()
            if failure.recorded_at.astimezone(ZoneInfo('Asia/Shanghai')).date()>as_of:continue
            success=SourceValidationRecord.objects.filter(source=failure.source,parse_success=True,
              recorded_at__lte=cutoff).order_by('-recorded_at').first()
            if success and success.recorded_at>failure.recorded_at:continue
            result['refresh_result']='REFRESH_FAILED'
            if failure.reason=='SOURCE_IDENTITY_CONFLICT':
                result.update(status='CONFLICT',reason='SOURCE_IDENTITY_CONFLICT',selected=[],revision_refs=[])
                break
        return result

    def readiness(self,code,as_of,*,quote=None):
        selection=self.select(code,as_of)
        result=calculation_readiness([row.payload for row in BondInstrumentRevision.objects.filter(code=code)],as_of,quote=quote)
        if selection['reason']=='SOURCE_IDENTITY_CONFLICT':
            result['missing'].insert(0,'SOURCE_IDENTITY_CONFLICT');result['selection']=selection
        return result

    def read_revision(self,identity,*,require_body=False,history_reference=None):
        row=BondInstrumentRevision.objects.get(pk=identity);row.clean()
        if require_body:
            if history_reference is None:raise ValueError('Explicit historical dependency required for raw read.')
            # C revision always remains; requesting exact historical original
            # declares a durable dependency before reading, separate from current.
            if not isinstance(history_reference,str) or not history_reference:raise ValueError('History reference required.')
            run_short_write(lambda:self._body_pin('bond-contract-history',str(row.pk),row.evidence,
              'EXPLICIT_HISTORICAL_EVIDENCE','Historical replay dependency '+history_reference[:200]))
            return row,self.store.read(row.evidence.body_id)
        return row

    def collect_code(self,code,*,as_of,_commit=None,_skip=None,_on_error=None):
        validate_code(code);failures=[]
        for contract in DOCUMENTS.values():
            if contract.code!=code:continue
            if _skip is not None and _skip(contract):continue
            source=registry.register_source(contract.spec)
            response=None
            try:
                response=(self.client or _client()).get(contract.spec.identifier,contract.spec.paths[0])
                if response.url!=contract.url or response.headers.get('content-type')!='text/html':raise ValueError('Response target/MIME mismatch.')
                self.publish(contract,response.body,fetched_at=response.fetched_at,_commit=_commit)
            except (ValueError,RuntimeError,OSError,httpx.HTTPError,ValidationError) as exc:
                failures.append(type(exc).__name__)
                ev=None
                if response is not None and response.url==contract.url and response.headers.get('content-type')=='text/html':
                    ev=evidence.archive(source,self.store,response.body,fetched_at=response.fetched_at,mime_type='text/html',
                      request_path=contract.spec.paths[0],parser_version=PARSER_VERSION)
                def failure():
                    SourceValidationRecord.objects.create(source=source,evidence=ev,access_success=response is not None,parse_success=False)
                    BondCollectionFailure.objects.create(source=source,evidence=ev,code=code,
                      reason='SOURCE_IDENTITY_CONFLICT' if isinstance(exc,IdentityMismatch) else 'REFRESH_FAILED')
                    if ev:self._body_pin('bond-contract-validation','SOURCE06_WU018_IMPLEMENTATION_RC_WINDOW',ev,
                      'SOURCE_VALIDATION','Rejected response needed by identity/schema conflict investigation')
                run_short_write(failure)
                if _on_error is not None:_on_error(exc)
        result=self.select(code,as_of)
        if failures:result['refresh_result']='REFRESH_FAILED';result['failure_types']=failures
        return result

    @staticmethod
    def _codes(values):
        if not isinstance(values,(list,tuple,set,frozenset)) or len(values)>1024:raise ValueError('Bounded code collection required.')
        return {validate_code(code) for code in values}

    def _queue(self,codes,origin,reference,quote_ids=()):
        if not isinstance(reference,str) or not 0<len(reference)<=256:raise ValueError('Explicit bounded dependency reference required.')
        def save():
            for code in sorted(codes):
                current=BondEnrichmentRequest.objects.filter(code=code,origin=origin,reference=reference).first()
                if current is None:BondEnrichmentRequest.objects.create(code=code,origin=origin,reference=reference,
                  quote_identities=[str(i) for i in quote_ids])
                else:current.clean()
        run_short_write(save)

    def enrich_codes(self,codes,*,protected_codes,origin,reference,as_of,collect=True):
        if origin not in ('PROTECTED','VALIDATION'):raise ValueError('ABC origin requires accepted snapshot API.')
        if type(as_of) is not date:raise ValueError('Explicit as-of date required.')
        universe=self._codes(codes)|self._codes(protected_codes)
        self._queue(universe,origin,reference)
        return {code:self.collect_code(code,as_of=as_of) if collect else self.select(code,as_of) for code in sorted(universe)}

    def enrich_quote_snapshot(self,identities,*,protected_codes,reference,as_of,collect=True):
        """Resolve shared instrument facts using exact accepted quote side identities."""
        from pam.market.bond_quote_store import accepted_quote

        if not isinstance(identities,(list,tuple)) or len(identities)>2048 or type(as_of) is not date:
            raise ValueError('Bounded accepted quote snapshot identities/as-of required.')
        bycode={}
        for identity in identities:
            row=accepted_quote(identity)
            if row.snapshot.quote_date>as_of:raise ValueError('Future quote is not an accepted snapshot input.')
            bycode.setdefault(validate_code(row.instrument_code),[]).append(row.pk)
        protected=self._codes(protected_codes)
        for code,ids in bycode.items():self._queue([code],'ABC_QUOTE',reference,ids)
        self._queue(protected,'PROTECTED',reference)
        return {code:self.collect_code(code,as_of=as_of) if collect else self.select(code,as_of) for code in sorted(set(bycode)|protected)}
