"""SOURCE06 current-quote/protected-code queue and bounded reference drain."""
from django.db.models import Max
from pam.core.transactions import run_short_write
from pam.jobs.scheduler import commit_batch,BatchResult,JobOutcome
from pam.jobs.market_refresh import MarketJobFailure
from .models import BondQuoteCurrent,SourceValidationRecord
from .bond_quote_store import accepted_quote_group
from .adapters.bond_contracts import BondContractAdapter
from .bond_reference import choose_batch,reference_spec,register_source,ReferenceHTTP,ReferenceStore
from .collection_reports import BudgetUnavailable
from .confirmed_bonds import shanghai_day

def sync_scope(store,owners,*,as_of):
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
    protected=tuple(BondHolding.objects.filter(archived_at__isnull=True).values_list('instrument__bond_code',flat=True).distinct()[:1025])
    if len(protected)>1024:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    if protected:adapter.enrich_codes(protected,protected_codes=(),origin='PROTECTED',reference='ACTIVE_HOLDINGS_REFERENCE_V1',as_of=as_of,collect=False)
    codes=set(BondQuoteCurrent.objects.values_list('instrument_code',flat=True))|set(protected)
    if len(codes)>1024:raise ValueError('BOND_REFERENCE_SCOPE_BOUND')
    return tuple(sorted(codes))

def collect_references(collector,context):
    collector._start(context)
    started=collector.clock();day=shanghai_day(started)
    codes=sync_scope(collector.store,collector.owners,as_of=day)
    if not codes:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='NO_CURRENT_QUOTE_OR_PROTECTED_CODE')
        return JobOutcome(True)
    guard=lambda:collector._scope(context,'wire')
    if collector.reference_client is None:
        from .source_policy import SourceCoordinator
        collector.reference_client=ReferenceHTTP(guard=guard,coordinator=SourceCoordinator())
    client=collector.reference_client
    if isinstance(client,ReferenceHTTP):
        from pam.jobs.models import JobRun
        client.guard=guard
        client.coordinator._bind_approved_slot(JobRun.objects.get(pk=context.ref.run_id).scheduled_slot)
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
    while remaining and len(selected)<7:
        group=choose_batch(remaining,checked)
        remaining.difference_update(group)
        for code in group:
            if client.eligible(code):selected.append(code)
            if len(selected)==7:break
    if not selected:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_REFERENCE_CODE_DEBT')
        return JobOutcome(True)
    if collector.batch_claimer is None:raise MarketJobFailure('SOURCE_BUDGET')
    try:collector.batch_claimer(context)
    except BudgetUnavailable:
        collector._report(context,'SOURCE06','SKIPPED',started=started,reason='SOURCE06_BUDGET_UNAVAILABLE')
        return JobOutcome(True)
    client.requested=0
    store=ReferenceStore(collector.store,collector.owners)
    items=[];refs=[];evidence=[];received=0;failed=0
    for code in selected:
        key='reference:'+code
        if collector._done(context,key):continue
        collector._scope(context,'publication')
        source=register_source(code)
        try:
            guard();response=client.fetch(code);received+=1
            collector._scope(context,'publication')
            def commit(operation):
                collector._scope(context,'publication');result=[]
                def mutate():
                    value=operation();result.append(value)
                    return BatchResult(candidates=1,accepted=1)
                commit_batch(context,key,dict(source_id='SOURCE06',kind='bond_reference',code=code),mutate)
                return result[0]
            row=store.publish(code,response,commit=commit,stage_guard=lambda:collector._scope(context,'publication'))
            ref=dict(kind='bond_reference',id=str(row.pk));refs.append(ref);evidence.append(str(row.evidence_id))
            items.append(dict(code=code,status='PUBLISHED',business_date=None,evidence_refs=[str(row.evidence_id)],publication_refs=[ref],reason='OBSERVED_REFERENCE_ONLY'))
        except Exception:
            failed+=1
            collector._scope(context,'publication')
            # An attempt is durable for fair scheduling; never replace old facts.
            run_short_write(lambda:SourceValidationRecord.objects.create(source=source,access_success=False,parse_success=False,new_data_date=None))
            items.append(dict(code=code,status='FAILED',business_date=None,evidence_refs=[],publication_refs=[],reason='SOURCE06_REFERENCE_FETCH_OR_PARSE_FAILED'))
            try:client.ready()
            except (BudgetUnavailable,ValueError):break
    if refs:collector._witness(context,'SOURCE06',refs)
    status='PARTIAL'if failed and refs else 'FAILED'if failed else 'PUBLISHED'if refs else 'SKIPPED'
    collector._report(context,'SOURCE06',status,started=started,counts=dict(requested=client.requested,received=received,published=len(refs),failed=failed),
        business_dates=(),evidence_refs=evidence,publication_refs=refs,items=items,reason='SOURCE06_REFERENCE_PARTIAL'if failed else 'OBSERVED_REFERENCE_NO_OFFICIAL_DATE')
    if failed:raise MarketJobFailure('SOURCE_REFERENCE_FAILED')
    return JobOutcome(True)
