"""SOURCE06 current-quote/protected-code queue and bounded reference drain."""
from django.db.models import Max, OuterRef, Subquery
from pam.core.transactions import run_short_write
from pam.jobs.scheduler import commit_batch,BatchResult,JobOutcome
from pam.jobs.market_refresh import MarketJobFailure
from .models import BondQuoteCurrent,SourceValidationRecord
from .bond_quote_store import accepted_quote_group
from .adapters.bond_contracts import BondContractAdapter
from .bond_reference import choose_batch,reference_spec,register_source,ReferenceHTTP,ReferenceStore
from .collection_reports import BudgetUnavailable
from .confirmed_bonds import shanghai_day

BASIC_FIELDS=('bondCode','bondName','issuer','currencyDesc','bondAccruedDate','bondMaturityDate','couponIntrstRate','intrstPayPeriod')


def basic_missing_fields(fields):
    """Coupon frequency is inapplicable to explicitly disclosed discount debt.

    This only controls reference reuse; it supplies no missing source value or
    legal cashflow convention and cannot qualify any valuation calculation.
    """
    from decimal import Decimal,InvalidOperation
    missing=[key for key in BASIC_FIELDS if fields.get(key)in(None,'','-','--','/')]
    if 'intrstPayPeriod'in missing and fields.get('intrstAccrlMethDesc')=='贴现':
        try:discount_zero=Decimal(fields.get('couponIntrstRate')or'NaN')==0
        except (InvalidOperation,TypeError):discount_zero=False
        if discount_zero:missing.remove('intrstPayPeriod')
    return missing


def bank_code_inventory(entries):
    """Deduplicate within each bank; reference facts alone are shared by code."""
    import re
    from .bond_conventions import validate_code
    pairs=set()
    for bank,code in entries:
        if type(bank)is not str or re.fullmatch(r'[0-9]{4}',bank)is None:raise ValueError('BOND_REFERENCE_BANK_ID')
        pairs.add((bank,validate_code(code)))
    if len(pairs)>2048:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    return dict(bank_codes=[list(v)for v in sorted(pairs)],reference_codes=sorted({code for _,code in pairs}))


def reference_inventory(codes,store):
    """Finish all cache checks, including raw provenance, before network IO."""
    from hashlib import sha256
    from django.core.exceptions import ValidationError
    from .bond_reference import parse_reference
    from .models import BondReferenceSnapshot
    from .bond_conventions import validate_code
    codes=tuple(sorted({validate_code(code)for code in codes}))
    if len(codes)>1024:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    latest=BondReferenceSnapshot.objects.filter(code=OuterRef('code')).order_by('-observed_at','-id').values('id')[:1]
    rows=BondReferenceSnapshot.objects.filter(code__in=codes,pk=Subquery(latest)).select_related('source','evidence__source','evidence__body')
    cached=[];incomplete={}
    for row in rows:
        try:
            row.clean()
            body=store.read(row.evidence.body_id)
            if sha256(body).hexdigest()!=row.evidence.body_id or parse_reference(row.code,body)!=row.payload:
                raise ValueError('BOND_REFERENCE_CACHE_EVIDENCE')
            missing=basic_missing_fields(row.payload['fields'])
            if missing:incomplete[row.code]=missing
            else:cached.append(row.code)
        except (ValidationError,ValueError,TypeError,KeyError,OSError):
            incomplete[row.code]=['INVALID_OR_UNAVAILABLE_EVIDENCE']
    cached=sorted(cached)
    return dict(codes=list(codes),cached=cached,missing=sorted(set(codes)-set(cached)),incomplete=incomplete)


def claim_reference_inventory(context,inventory,*,clock):
    """Additive exact inventory receipt; never reset legacy daily budgets."""
    from hashlib import sha256
    from .contracts import canonical
    from pam.jobs.models import SystemSetting
    from pam.core.values import require_utc
    from .bond_conventions import validate_code
    codes=inventory['missing']
    if type(codes)is not list or not 0<len(codes)<=1024 or len(set(codes))!=len(codes):
        raise ValueError('BOND_REFERENCE_INVENTORY_BOUND')
    for code in codes:validate_code(code)
    stamp=clock();require_utc(stamp)
    value=dict(kind='CACHE_FIRST_CODE_INVENTORY_V2',run_id=str(context.ref.run_id),
        inventory=inventory,inventory_sha256=sha256(canonical(inventory).encode()).hexdigest(),claimed_at=stamp.isoformat())
    key='bond-reference-inventory-v2:'+str(context.ref.run_id)
    def claim():
        prior=SystemSetting.objects.filter(pk=key).first()
        if prior is not None:raise BudgetUnavailable('SOURCE06_INVENTORY_ALREADY_CLAIMED')
        SystemSetting.objects.create(key=key,version=1,value=value)
    run_short_write(claim)

def sync_scope(store,owners,*,as_of,owner_ids=None):
    """Read codes only. Existing personal quantities/costs are never read."""
    from pam.accounts.models import BondHolding
    from .models import BondQuoteSide
    current=list(BondQuoteCurrent.objects.order_by('instrument_code','side').values_list('quote_id',flat=True)[:2049])
    if len(current)>2048:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    adapter=BondContractAdapter(store,owners)
    if current:
        with accepted_quote_group(current):
            # The queue owns exact current quote identities; stable reference
            # per snapshot is idempotent across callback retry and restart.
            snapshots={}
            for identity,snapshot in BondQuoteSide.objects.filter(pk__in=current).values_list('pk','snapshot_id'):
                snapshots.setdefault(snapshot,[]).append(identity)
            for snapshot,identities in snapshots.items():
                adapter.enrich_quote_snapshot(identities,protected_codes=(),reference=str(snapshot),as_of=as_of,collect=False)
    holdings = BondHolding.objects.filter(archived_at__isnull=True)
    if owner_ids is not None:
        holdings = holdings.filter(owner_id__in=owner_ids)
    protected=tuple(holdings.values_list('instrument__bond_code',flat=True).distinct()[:1025])
    if len(protected)>1024:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    if protected:adapter.enrich_codes(protected,protected_codes=(),origin='PROTECTED',reference='ACTIVE_HOLDINGS_REFERENCE_V1',as_of=as_of,collect=False)
    # The current admitted quotation profile binds exactly bank0002. A future
    # bank needs its own admitted profile/source; never silently merge sources.
    pairs=[]
    for code,source in BondQuoteSide.objects.filter(pk__in=current).values_list('instrument_code','snapshot__source__identifier'):
        if source!='SOURCE05':raise ValueError('BOND_REFERENCE_BANK_SCOPE_UNDECLARED')
        pairs.append(('0002',code))
    scoped=bank_code_inventory(pairs)
    codes=set(scoped['reference_codes'])|set(protected)
    if len(codes)>1024:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    return tuple(sorted(codes))

def collect_references(collector,context):
    collector._start(context)
    started=collector.clock();day=shanghai_day(started)
    owner_ids = getattr(collector, 'reference_owner_ids', None)
    codes=sync_scope(collector.store,collector.owners,as_of=day,owner_ids=owner_ids() if owner_ids is not None else None)
    if not codes:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='NO_CURRENT_QUOTE_OR_PROTECTED_CODE')
        return JobOutcome(True)
    missing_only=getattr(collector,'reference_missing_only',False)
    inventory=reference_inventory(codes,collector.store)if missing_only else None
    if inventory is not None:
        codes=tuple(inventory['missing'])
        if not codes:
            collector._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_REFERENCES_ALREADY_PRESENT')
            return JobOutcome(True)
    guard=lambda:collector._scope(context,'wire')
    if collector.reference_client is None:
        from .source_policy import SourceCoordinator
        collector.reference_client=ReferenceHTTP(guard=guard,coordinator=SourceCoordinator())
    client=collector.reference_client
    if isinstance(client,ReferenceHTTP):
        from pam.jobs.models import JobRun
        from datetime import timedelta
        client.guard=guard
        run=JobRun.objects.get(pk=context.ref.run_id)
        client.coordinator._bind_approved_slot(run.scheduled_slot)
        cutoff=run.scheduled_slot+timedelta(seconds=840)
    else:cutoff=None
    # A SOURCE05 pending send or Retry-After must defer this batch before its
    # once-per-day SOURCE06 opportunity is spent. Never reset shared host state.
    try:client.ready()
    except BudgetUnavailable:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_SHARED_HOST_UNAVAILABLE')
        return JobOutcome(True)
    identifiers={reference_spec(code)['identifier']:code for code in codes}
    latest=SourceValidationRecord.objects.filter(source__identifier__in=identifiers).values('source__identifier').annotate(checked=Max('recorded_at'))
    checked={identifiers[r['source__identifier']]:r['checked']for r in latest}
    selected=[]
    remaining=set(codes)
    while remaining and len(selected)<(1024 if missing_only else 7):
        group=choose_batch(remaining,checked)
        remaining.difference_update(group)
        for code in group:
            if client.eligible(code):selected.append(code)
            if len(selected)==(1024 if missing_only else 7):break
        if missing_only:
            # choose_batch is a seven-item fair selector only; loop through the
            # whole missing inventory instead of spending a seven-code quota.
            if remaining:continue
            break
    if not selected:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_REFERENCE_CODE_DEBT')
        return JobOutcome(True)
    if isinstance(client,ReferenceHTTP):client.maximum_requests=len(selected)
    if not missing_only and collector.batch_claimer is None:raise MarketJobFailure('SOURCE_BUDGET')
    try:
        if missing_only:
            claim=getattr(collector,'reference_inventory_claimer',None)
            if claim is None:claim=lambda c,i:claim_reference_inventory(c,i,clock=collector.clock)
            collector._scope(context,'publication');claim(context,inventory)
        else:collector.batch_claimer(context)
    except BudgetUnavailable:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_BUDGET_UNAVAILABLE')
        return JobOutcome(True)
    client.requested=0
    store=ReferenceStore(collector.store,collector.owners)
    items=[];refs=[];evidence=[];received=0;failed=0;consecutive_failures=0
    for code in selected:
        # Leave room for the bounded final request and publication/reporting
        # before the existing fifteen-minute slot closes. Next slot resumes
        # through a new whole-scope cache check; no forced catch-up or retry.
        if missing_only and cutoff is not None and collector.clock()>=cutoff:break
        key='reference:'+code
        if collector._done(context,key):continue
        collector._scope(context,'publication')
        source=register_source(code)
        try:
            from pam.jobs.collection_diagnostics import request_item, stage
            guard();response=client.fetch(code);received+=1
            collector._scope(context,'publication')
            def commit(operation):
                collector._scope(context,'publication');result=[]
                def mutate():
                    value=operation();result.append(value)
                    return BatchResult(candidates=1,accepted=1)
                commit_batch(context,key,dict(source_id='SOURCE06',kind='bond_reference',code=code),mutate)
                return result[0]
            with request_item(code), stage('persist'):
                row=store.publish(code,response,commit=commit,stage_guard=lambda:collector._scope(context,'publication'))
            ref=dict(kind='bond_reference',id=str(row.pk));refs.append(ref);evidence.append(str(row.evidence_id))
            items.append(dict(code=code,status='PUBLISHED',business_date=None,evidence_refs=[str(row.evidence_id)],publication_refs=[ref],reason='OBSERVED_REFERENCE_ONLY'))
            consecutive_failures=0
        except Exception as error:
            failed+=1;consecutive_failures+=1
            collector._scope(context,'publication')
            # An attempt is durable for fair scheduling; never replace old facts.
            run_short_write(lambda:SourceValidationRecord.objects.create(source=source,access_success=False,parse_success=False,new_data_date=None))
            import re
            reason=str(error)
            if re.fullmatch(r'BOND_REFERENCE_[A-Z0-9_]{1,70}',reason)is None:reason='SOURCE06_REFERENCE_FETCH_OR_PARSE_FAILED'
            items.append(dict(code=code,status='FAILED',business_date=None,evidence_refs=[],publication_refs=[],reason=reason))
            if missing_only and consecutive_failures>=2:break
            try:client.ready()
            except (BudgetUnavailable,ValueError):break
    if refs:collector._witness(context,'SOURCE06',refs)
    status='PARTIAL'if failed and refs else 'FAILED'if failed else 'PUBLISHED'if refs else 'SKIPPED'
    collector._report(context,'SOURCE06',status,started=started,counts=dict(requested=client.requested,received=received,published=len(refs),failed=failed),
        business_dates=(),evidence_refs=evidence,publication_refs=refs,items=items,reason='SOURCE06_REFERENCE_PARTIAL'if failed else 'OBSERVED_REFERENCE_NO_OFFICIAL_DATE')
    if failed:raise MarketJobFailure('SOURCE_REFERENCE_FAILED')
    return JobOutcome(True)
