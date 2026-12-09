"""Actual SOURCE05 capture and exactly scoped SOURCE06 dated-fact batches."""
from datetime import datetime
import time
from zoneinfo import ZoneInfo
import httpx

from pam.core.transactions import run_short_write
from pam.core.values import require_utc, utc_now, INT64_MAX
from pam.jobs.market_retention import _checked
from pam.jobs.market_refresh import MarketJobFailure
from pam.jobs.models import SystemSetting
from pam.jobs.scheduler import BatchResult, JobOutcome, batch_committed, checkpoint_outcome, commit_batch, commit_publication
from .adapters.bond_contracts import BondContractAdapter
from .body_intents import register_source05_validation_owner
from .bond_conventions import DOCUMENTS
from .bond_quote_store import BondQuoteStore, OWNER as QUOTE_OWNER
from .collection_reports import BudgetUnavailable, make_collection_report
from .http import PublicHTTP
from .models import BondInstrumentRevision, MarketSource, RawMarketEvidence
from .official_profiles import CHINABOND_ABC_0002, QUOTE_SOURCE_PROFILES
from .quote_capture import MatchedQuoteCapture, MatchedEmptyQuoteCapture, SandboxedQuoteCapture
from .registry import SourceRegistry, source05_raw_evidence_spec
from .source_policy import ClockSample, PolicyRejected, _retry_after

CONTRACT_CODES=('269953','260016','250420','250220','2604103','2605682','2603001')


class Source06HostBackoff:
    """One fixed official host's Retry-After survives batches, days and restarts."""
    KEY='source06-host-backoff:www.chinamoney.com.cn'
    HOST='www.chinamoney.com.cn'

    def __init__(self, *, clock=utc_now, monotonic=time.monotonic):
        self.clock,self.monotonic=clock,monotonic

    @classmethod
    def _state(cls,row):
        if row is None:return dict(schema_version=1,host=cls.HOST,source_id='SOURCE06',
            until=None,highest_utc=None,blocked=False)
        value=row.value
        if (type(row.version) is not int or not 1<=row.version<INT64_MAX or type(value) is not dict
                or set(value)!={'schema_version','host','source_id','until','highest_utc','blocked'}
                or type(value['schema_version']) is not int or value['schema_version']!=1
                or value['host']!=cls.HOST or value['source_id']!='SOURCE06'
                or type(value['blocked']) is not bool):
            raise ValueError('SOURCE06_BACKOFF_STATE')
        for field in ('until','highest_utc'):
            if value[field] is not None:
                parsed=datetime.fromisoformat(value[field]);require_utc(parsed)
        return dict(value)

    def check(self):
        sample=ClockSample(self.clock(),self.monotonic()).validate()
        value=self._state(SystemSetting.objects.filter(pk=self.KEY).first())
        if value['highest_utc'] and sample.utc<datetime.fromisoformat(value['highest_utc']):
            raise ValueError('SOURCE06_BACKOFF_CLOCK')
        if value['blocked']:raise ValueError('SOURCE06_BACKOFF_BLOCKED')
        if value['until'] and sample.utc<datetime.fromisoformat(value['until']):
            raise BudgetUnavailable('SOURCE06_HOST_BACKOFF')
        return sample

    def record(self, feedback, *, wire):
        sample=ClockSample(self.clock(),self.monotonic()).validate()
        blocked=False;until=None
        try:_,until=_retry_after(feedback,wire,sample)
        except (PolicyRejected,ValueError,OverflowError):blocked=True
        def save():
            row=SystemSetting.objects.filter(pk=self.KEY).first()
            value=self._state(row)
            highest=datetime.fromisoformat(value['highest_utc']) if value['highest_utc'] else None
            prior=datetime.fromisoformat(value['until']) if value['until'] else None
            if highest and sample.utc<highest:raise ValueError('SOURCE06_BACKOFF_CLOCK')
            deadline=max((v for v in (prior,until) if v is not None),default=None)
            value.update(until=deadline.isoformat() if deadline else None,
                highest_utc=sample.utc.isoformat(),blocked=value['blocked'] or blocked)
            if row:
                if SystemSetting.objects.filter(pk=self.KEY,version=row.version).update(value=value,version=row.version+1)!=1:
                    raise ValueError('SOURCE06_BACKOFF_CAS')
            else:SystemSetting.objects.create(key=self.KEY,version=1,value=value)
        run_short_write(save,idempotent=True,max_attempts=3)


def shanghai_day(value):
    require_utc(value)
    return value.astimezone(ZoneInfo('Asia/Shanghai')).date()


def scoped_contract_codes(config):
    codes=config.get('codes') if type(config) is dict else None
    if (type(codes) is not list or not codes or len(codes)>7
            or any(type(code) is not str or code not in CONTRACT_CODES for code in codes)
            or len(set(codes))!=len(codes)):
        raise ValueError('SOURCE06_SCOPE')
    known={contract.code for contract in DOCUMENTS.values()}
    if not set(codes)<=known:raise ValueError('SOURCE06_SCOPE')
    return tuple(sorted(codes))


class ScopedContractClient:
    """Only this job's exact approved GET paths; recheck after host-floor wait."""
    def __init__(self, codes, guard, *, client=None, backoff=None, clock=utc_now):
        self.contracts={key:value for key,value in DOCUMENTS.items() if value.code in codes}
        if any(c.spec.host!=Source06HostBackoff.HOST for c in self.contracts.values()):raise ValueError('SOURCE06_SCOPE')
        self.guard=guard
        self.requested=0
        self.responses=[]
        self.error_responses=0
        self.deferred=False
        self.backoff=backoff or Source06HostBackoff(clock=clock)
        self._wire_sample=None
        self._owns_client=client is None
        self.client=client or PublicHTTP(SourceRegistry(tuple(c.spec for c in self.contracts.values())),
            max_attempts=1,request_guard=self._before_send)

    def _before_send(self):
        self._wire_sample=self.backoff.check()
        self.guard()
        self.requested+=1

    def get(self, identifier, path):
        contract=self.contracts.get(identifier)
        if contract is None or path!=contract.spec.paths[0]:raise ValueError('SOURCE06_SCOPE')
        self.backoff.check()
        self.guard()
        if not self._owns_client:self._before_send()
        try:response=self.client.get(identifier,path)
        except httpx.HTTPStatusError as error:
            if error.response.status_code==429 or 500<=error.response.status_code<=599:
                self.deferred=True
                self.error_responses+=1
                valid=(str(error.request.url)==contract.url and error.response.is_closed)
                self.backoff.record(tuple(error.response.headers.get_list('retry-after')) if valid else None,
                    wire=self._wire_sample)
            raise
        self.responses.append((contract,response))
        # Guard the exact returned bytes before adapter archival/publication.
        self.guard(publication=True)
        return response


class ConfirmedBondCollectors:
    def __init__(self, store, owners, *, scope_checker, clock, quote_capture=None,
                  reporter=None, batch_claimer=None, contract_client=None, timezone_policy=None,
                  reference_enrichment=False,reference_client=None,reference_owner_ids=None,
                  quote_capture_factory=None):
        if not callable(scope_checker) or not callable(clock):raise ValueError('Guarded bond collector required.')
        self.store,self.owners,self.scope_checker,self.clock=store,owners,scope_checker,clock
        self.quote_capture_factory = quote_capture_factory
        self.quote_capture = quote_capture or (None if quote_capture_factory else SandboxedQuoteCapture(store))
        self.reporter,self.batch_claimer,self.contract_client=reporter,batch_claimer,contract_client
        self.timezone_policy=timezone_policy
        self.reference_enrichment=reference_enrichment
        self.reference_client=reference_client
        self.reference_owner_ids=reference_owner_ids
        if reference_enrichment:
            from .bond_reference import register_reference_owner
            register_reference_owner(owners)
        self.quote_store=BondQuoteStore(store,owners)
        owners.register(QUOTE_OWNER,self.quote_store.resolve)
        register_source05_validation_owner(owners)

    def _scope(self, context, operation):
        self.scope_checker(context,operation)

    def _start(self, context):
        self._scope(context,'callback')
        run_short_write(lambda:_checked(context))

    _done = staticmethod(batch_committed)
    _outcome = staticmethod(checkpoint_outcome)

    def _writer(self, context, key, source_id, kind, *, quote_capture=None):
        def write(operation, *, data_date=None):
            from pam.jobs.collection_diagnostics import record, stage
            self._scope(context,'publication')

            def mutation():
                _checked(context)
                return operation()

            def measure(value):
                count = 1
                if kind == 'bond_quote':
                    count = value.snapshot.sides.count() if value.snapshot is not None else 0
                return BatchResult(candidates=count, accepted=count, skipped=int(count == 0))

            checkpoint=dict(source_id=source_id,kind=kind,data_date=data_date.isoformat() if data_date else None)
            if quote_capture is not None:checkpoint['quote_capture']=quote_capture
            with stage('persist'):
                published, result = commit_publication(context, key, checkpoint, mutation, measure, commit=commit_batch)
            if published:
                record('persist','OK',business_date=data_date)
            return result
        return write

    def _witness(self, context, source_id, refs):
        # New publication UUIDs exist only after the publishing transaction.
        # A second fenced DB-only receipt batch witnesses those actual objects.
        for offset in range(0,len(refs),16):
            self._scope(context,'publication')
            commit_batch(context,'receipt:'+source_id+':'+str(offset),
                dict(source_id=source_id,publication_refs=refs[offset:offset+16]),lambda:BatchResult())

    def _report(self, context, source_id, status, *, started, counts=None, business_dates=(),
                evidence_refs=(), publication_refs=(), captured_at=None, reason='', items=(),quote_capture=None):
        report=make_collection_report(context,source_id,status,attempted_at=started,checked_at=self.clock(),
            captured_at=captured_at,business_dates=business_dates,counts=counts,
            evidence_refs=evidence_refs,publication_refs=publication_refs,reason=reason,items=items,quote_capture=quote_capture)
        if self.reporter is not None:self.reporter(context,report)
        return report

    def _diagnostic(self, context, profile=CHINABOND_ABC_0002):
        from pathlib import Path
        from pam.jobs.models import JobRun
        from .quote_diagnostics import QuoteDiagnostics
        run=JobRun.objects.get(pk=context.ref.run_id,attempt=context.ref.attempt)
        return QuoteDiagnostics(Path(self.store.root).parent,str(run.pk),run.attempt,
            run.scheduled_slot,source_id=profile.source_id,trader_code=profile.trader_code,clock=self.clock)

    def quotes(self, context):
        self._start(context)
        factory = getattr(self, 'quote_capture_factory', None)
        if factory is None:
            return self._quote(context, CHINABOND_ABC_0002)

        # Try ABC first, then the other profiles in registry order.
        profiles = (CHINABOND_ABC_0002, *(profile for profile in QUOTE_SOURCE_PROFILES.values()
                                         if profile != CHINABOND_ABC_0002))
        failure = None
        pause = getattr(self, 'inter_bank_sleep', None)
        if pause is None:
            import time
            pause = time.sleep
        for index, profile in enumerate(profiles):
            if index > 0:
                pause(getattr(profile, 'host_interval_seconds', 5) + 0.2)
            self._scope(context, 'callback')
            try:
                self._quote(context, profile, factory=factory)
            except MarketJobFailure as error:
                failure = failure or error
            except Exception:
                # One bank's receipt or setup error cannot suppress sibling attempts.
                failure = failure or MarketJobFailure('SOURCE_CAPTURE_FAILED')
        if failure:
            raise failure from None
        return self._outcome(context)

    def _ensure_quote_source(self, context, profile):
        self._scope(context, 'publication')
        spec = source05_raw_evidence_spec(profile_id=profile.profile_id)

        def ensure():
            _checked(context)
            source, _ = MarketSource.objects.get_or_create(identifier=spec['identifier'], version=spec['version'],
                                                            defaults={'spec': spec})
            source.clean()
            if source.spec != spec or source.validation_status != 'NOT_VALIDATED':
                raise ValueError('QUOTE_SOURCE_PROVENANCE')

        run_short_write(ensure, idempotent=True, max_attempts=3)

    def _quote(self, context, profile, *, factory=None):
        source_id = profile.source_id
        legacy_key = 'confirmed-quote-complete'
        key = f'{legacy_key}:{source_id}' if factory else legacy_key
        if self._done(context,key):return self._outcome(context)
        if factory and source_id == 'SOURCE05' and self._done(context, legacy_key):
            return self._outcome(context)
        started=self.clock();day=shanghai_day(started)
        try:
            diagnostic = self._diagnostic(context, profile) if factory else self._diagnostic(context)
        except (OSError, ValueError):
            self._report(context, source_id, 'FAILED', started=started, reason='SOURCE05_DIAGNOSTIC_WRITE_FAILED')
            raise MarketJobFailure('SOURCE_CAPTURE_FAILED') from None
        capture = None
        captured=None;result=None;refs=[];update_state='UNKNOWN'
        try:
            if factory:
                self._ensure_quote_source(context, profile)
            capture = factory(profile) if factory else self.quote_capture
            capture.diagnostic_hook = diagnostic.stage
            capture.last_failure = None
            try:
                captured=capture.capture(quotation_date=day,request_guard=lambda:self._scope(context,'wire'))
            except PolicyRejected as error:
                if str(error) in {'DAILY','DEBT','HOST','SLOT','WINDOW','DISABLED'} and not getattr(capture,'attempted',False):
                    diagnostic.finish('UNKNOWN','DEFERRED','SOURCE05_BUDGET_UNAVAILABLE')
                    self._report(context,source_id,'SKIPPED',started=started,reason='SOURCE05_BUDGET_UNAVAILABLE')
                    return JobOutcome(True)
                raise
            if type(captured)not in(MatchedQuoteCapture,MatchedEmptyQuoteCapture):raise ValueError('TYPED_CAPTURE_REQUIRED')
            captured.validate(shanghai_day(self.clock()))
            if captured.candidate.request_context_date!=day.isoformat():raise ValueError('QUOTE_DAY_SCOPE')
            if captured.candidate.source_id != source_id:
                raise ValueError('CAPTURE_BINDING')
            diagnostic.stage('CANDIDATE_VALIDATION',request_sent=True,response_received=True,
                query_verified=True,http_status=200,row_count=len(captured.candidate.rows),
                raw_sha256=captured.candidate.raw_sha256,evidence_id=str(captured.candidate.raw_evidence_id))
            self._scope(context,'publication')
            if type(captured)is MatchedEmptyQuoteCapture:
                diagnostic.stage('PUBLISH')
                result=self.quote_store.record_empty(captured,created_at=self.clock(),
                    _commit=self._writer(context,key,source_id,'bond_quote',quote_capture=captured.ui_evidence.payload()))
                self._report(context,source_id,'SKIPPED',started=started,
                    counts=dict(requested=1,received=1,published=0,failed=0),
                    evidence_refs=[captured.candidate.raw_evidence_id],captured_at=captured.candidate.captured_at,
                    reason='NO_NEW_QUOTE_FOR_QUERY_CONTEXT')
                diagnostic.finish('NO_RECORDS','SUCCEEDED','SOURCE05_NO_RECORDS')
                return self._outcome(context)
            diagnostic.stage('COMPARE')
            update_state=self.quote_store.update_state(captured.candidate,date_binding=captured.date_binding,
                created_at=self.clock(),timezone_policy=self.timezone_policy)
            diagnostic.stage('PUBLISH',update_state=update_state)
            result=self.quote_store.publish(captured.candidate,date_binding=captured.date_binding,
                timezone_policy=self.timezone_policy,created_at=self.clock(),
                _commit=self._writer(context,key,source_id,'bond_quote',quote_capture=captured.ui_evidence.payload()))
            if result.snapshot is not None:
                refs=[dict(kind='bond_quote',id=str(result.snapshot.pk))]
                self._witness(context,source_id,refs)
                identities=list(result.snapshot.sides.values_list('pk',flat=True))
                if identities and result.changed:
                    diagnostic.stage('REFERENCE')
                    self._scope(context,'publication')
                    from .bond_quote_store import accepted_quote_group
                    with accepted_quote_group(identities):
                        BondContractAdapter(self.store,self.owners).enrich_quote_snapshot(identities,
                            protected_codes=(),reference=str(result.snapshot.pk),as_of=day,collect=False)
        except Exception as error:
            # Persist outside SQLite first: DB contention must not erase the cause.
            detail=getattr(capture,'last_failure',None)
            if detail and diagnostic.value['phase']not in('PUBLISH','REFERENCE','COMPARE'):
                from .quote_diagnostics import SAFE_CODES
                if detail.get('reason')in SAFE_CODES:error=ValueError(detail['reason'])
                if type(detail.get('http_status'))is int:diagnostic.value['http_status']=detail['http_status']
            try:
                diagnostic.stage(diagnostic.value['phase'],request_sent=bool(captured is not None or getattr(capture,'attempted',False)),
                    response_received=bool(captured is not None or getattr(capture,'received',False)))
                diagnostic.fail(error,partial=result is not None and result.snapshot is not None)
            except (OSError,ValueError):
                import logging
                logging.getLogger(__name__).warning('SOURCE05_DIAGNOSTIC_WRITE_FAILED')
            if result is not None and result.snapshot is not None:
                self._witness(context,source_id,refs)
                self._report(context,source_id,'PARTIAL',started=started,
                    counts=dict(requested=1,received=1,published=int(result.changed),failed=1),business_dates=[day],
                    evidence_refs=[captured.candidate.raw_evidence_id],publication_refs=refs,
                    captured_at=captured.candidate.captured_at,reason='SOURCE05_ENRICHMENT_FAILED',
                    quote_capture=captured.ui_evidence.payload())
                raise MarketJobFailure('SOURCE_ENRICHMENT_FAILED') from None
            # Preserve last-good sides and record the actual unsuccessful refresh.
            self._scope(context,'publication')
            try:
                self.quote_store.failed_refresh(attempted_at=self.clock(), source_id=source_id)
            finally:
                self._report(context,source_id,'FAILED',started=started,
                    counts=dict(requested=int(captured is not None or getattr(capture,'attempted',False)),
                        received=int(captured is not None or getattr(capture,'received',False)),published=0,failed=1),
                    reason=diagnostic.value.get('reason')or'SOURCE05_CAPTURE_OR_PUBLICATION_FAILED')
            raise MarketJobFailure(self._quote_failure(detail) if factory else 'SOURCE_CAPTURE_FAILED') from None
        counts=dict(requested=1,received=1,published=int(result.snapshot is not None and result.changed),failed=0)
        try:
            self._report(context,source_id,('PUBLISHED'if result.changed else'UNCHANGED_RECONFIRMED')if refs else'SKIPPED',started=started,counts=counts,
                business_dates=[day] if refs else [],evidence_refs=[captured.candidate.raw_evidence_id],
                publication_refs=refs,captured_at=captured.candidate.captured_at,
                reason='' if refs else 'NO_NEW_QUOTE_FOR_QUERY_CONTEXT',quote_capture=captured.ui_evidence.payload())
        except Exception as error:
            diagnostic.fail(error,partial=bool(refs))
            raise
        diagnostic.finish(update_state,'SUCCEEDED','SOURCE05_'+('UNCHANGED'if update_state=='UNCHANGED'else'PUBLISHED'if refs else'NO_ACCEPTED_SIDES'))
        return self._outcome(context)

    @staticmethod
    def _quote_failure(detail):
        detail = detail or {}
        if detail.get('reason') == 'CDP_TIMEOUT' and detail.get('last_cdp_method') == 'Page.navigate':
            return 'SOURCE05_NAV_TIMEOUT'
        return {
            'CDP_TIMEOUT': 'SOURCE05_CDP_TIMEOUT', 'UI_CAPTURE_TIMEOUT': 'SOURCE05_UI_TIMEOUT',
            'QUOTE_WIRE_TIMEOUT': 'SOURCE05_WIRE_TIMEOUT', 'QUOTE_HTTP_STATUS': 'SOURCE05_HTTP_STATUS',
            'QUOTE_SCHEMA_SECURITY': 'SOURCE05_SCHEMA_REJECTED', 'CLOSE_UNKNOWN': 'SOURCE05_CLOSE_UNKNOWN',
        }.get(detail.get('reason'), 'SOURCE_CAPTURE_FAILED')

    def contracts(self, context):
        if getattr(self,'reference_enrichment',False):
            from .bond_reference_job import collect_references
            return collect_references(self,context)
        self._start(context)
        started=self.clock();day=shanghai_day(started)
        try:codes=scoped_contract_codes(context.config)
        except ValueError:
            self._report(context,'SOURCE06','FAILED',started=started,reason='SOURCE06_SCOPE')
            raise MarketJobFailure('SOURCE_SCOPE') from None
        pending=[code for code in codes if not self._done(context,'confirmed-contract:'+code)]
        if not pending:return self._outcome(context)
        if self.batch_claimer is None:
            self._report(context,'SOURCE06','FAILED',started=started,reason='SOURCE06_BUDGET_UNAVAILABLE')
            raise MarketJobFailure('SOURCE_BUDGET')
        self._scope(context,'wire')
        try:self.batch_claimer(context)
        except BudgetUnavailable:
            self._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_BUDGET_UNAVAILABLE')
            return JobOutcome(True)
        except ValueError as error:
            self._report(context,'SOURCE06','FAILED',started=started,reason='SOURCE06_BUDGET_UNAVAILABLE')
            raise MarketJobFailure('SOURCE_BUDGET') from None
        backoff=Source06HostBackoff(clock=self.clock)
        try:backoff.check()
        except BudgetUnavailable:
            self._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_UPSTREAM_BACKOFF')
            return JobOutcome(True)
        except ValueError:
            self._report(context,'SOURCE06','FAILED',started=started,reason='SOURCE06_BACKOFF_INTEGRITY')
            raise MarketJobFailure('SOURCE_BUDGET') from None
        def guard(*, publication=False):
            self._scope(context,'publication' if publication else 'wire')
        client=ScopedContractClient(pending,guard,client=self.contract_client,clock=self.clock,backoff=backoff)
        adapter=BondContractAdapter(self.store,self.owners,client=client)
        items=[];refs=[];evidence_refs=[];dates=[];failures=0
        for index,code in enumerate(pending):
            before=set(BondInstrumentRevision.objects.filter(code=code).values_list('pk',flat=True))
            try:
                selection=adapter.collect_code(code,as_of=day,
                    _commit=self._writer(context,'confirmed-contract:'+code,'SOURCE06','bond_contract'))
                if selection.get('refresh_result')=='REFRESH_FAILED':raise ValueError('SOURCE06_REFRESH_FAILED')
                if not selection['revision_refs']:raise ValueError('SOURCE06_NO_ACCEPTED_REVISION')
                selected=list(BondInstrumentRevision.objects.filter(pk__in=selection['revision_refs']))
                code_refs=[dict(kind='bond_contract',id=str(row.pk)) for row in selected]
                current=[]
                for contract,response in client.responses:
                    if contract.code==code:
                        from hashlib import sha256
                        current.extend(RawMarketEvidence.objects.filter(source__identifier=contract.spec.identifier,
                            fetched_at=response.fetched_at,content_hash=sha256(response.body).hexdigest()).values_list('pk',flat=True))
                if not current:raise ValueError('SOURCE06_CURRENT_EVIDENCE_MISSING')
                changed=any(row.pk not in before for row in selected)
                status='PUBLISHED' if changed else 'UNCHANGED_RECONFIRMED'
                fact_day=max(row.document_date for row in selected)
                items.append(dict(code=code,status=status,business_date=fact_day.isoformat(),
                    evidence_refs=list(map(str,current)),publication_refs=code_refs,reason=''))
                refs.extend(code_refs);evidence_refs.extend(current);dates.append(fact_day)
            except Exception:
                failures+=1
                items.append(dict(code=code,status='FAILED',business_date=None,evidence_refs=[],publication_refs=[],
                    reason='SOURCE06_REFRESH_FAILED'))
                if client.deferred:
                    items.extend(dict(code=remaining,status='SKIPPED',business_date=None,evidence_refs=[],
                        publication_refs=[],reason='SOURCE06_UPSTREAM_BACKOFF') for remaining in pending[index+1:])
                    break
        if refs:self._witness(context,'SOURCE06',refs)
        counts=dict(requested=client.requested,received=len(client.responses)+client.error_responses,
            published=sum(item['status']=='PUBLISHED' for item in items),failed=failures)
        status='PARTIAL' if failures and refs else 'FAILED' if failures else (
            'PUBLISHED' if any(item['status']=='PUBLISHED' for item in items) else 'UNCHANGED_RECONFIRMED')
        self._report(context,'SOURCE06',status,started=started,counts=counts,business_dates=dates,
            evidence_refs=evidence_refs,publication_refs=refs,items=items,
            captured_at=max((r.fetched_at for _,r in client.responses),default=None),
            reason='SOURCE06_REFRESH_FAILED' if failures else '')
        if failures:raise MarketJobFailure('SOURCE_FAILED')
        return self._outcome(context)
