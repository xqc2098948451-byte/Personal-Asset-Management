"""Read disclosed maturity dates for held codes at the valuation knowledge cutoff."""
from collections import defaultdict
from datetime import date

from django.db.models import Exists, OuterRef, Subquery

from pam.market.bond_conventions import DOCUMENTS, select_facts
from pam.market.models import BondCollectionFailure, BondInstrumentRevision, BondReferenceSnapshot, SourceValidationRecord


def holding_maturities(codes, valuation_date, cutoff):
    if not codes:
        return {}
    as_of = date.fromisoformat(valuation_date)
    facts = defaultdict(list)
    # BondContractAdapter.select uses end-of-day. The account read must apply
    # its same-source recovery rule to the exact knowledge timestamp instead.
    recovered = SourceValidationRecord.objects.filter(source_id=OuterRef('source_id'),
        parse_success=True, recorded_at__gt=OuterRef('recorded_at'), recorded_at__lte=cutoff)
    conflicts = set(BondCollectionFailure.objects.filter(code__in=codes, recorded_at__lte=cutoff,
        reason='SOURCE_IDENTITY_CONFLICT').filter(~Exists(recovered)).values_list('code', flat=True))
    related = ('source', 'evidence', 'evidence__source', 'evidence__body')
    # A later observation can change the reference. Keep every observation at
    # the latest eligible timestamp so equal-time disagreements stay unknown.
    known = BondReferenceSnapshot.objects.filter(observed_at__lte=cutoff)
    latest = known.filter(code=OuterRef('code')).order_by('-observed_at').values('observed_at')[:1]
    references = known.filter(code__in=codes, observed_at=Subquery(latest)).select_related(*related)
    for row in references:
        row.clean()
        value = row.payload['fields'].get('bondMaturityDate')
        if value not in (None, '', '-', '--', '/'):
            facts[row.code].append((date.fromisoformat(value).isoformat(), 'CHINABOND_REFERENCE', str(row.pk)))

    disclosures = defaultdict(list)
    for row in BondInstrumentRevision.objects.filter(code__in=codes, source__identifier__in=DOCUMENTS,
            document_date__lte=as_of, evidence__fetched_at__lte=cutoff).select_related(
                *related, 'admission', 'admission__source'):
        row.clean()
        disclosures[row.code].append(row)
    for code, rows in disclosures.items():
        choice = select_facts([row.payload for row in rows], as_of)
        if choice['status'] == 'CONFLICT':
            conflicts.add(code)
        for row in rows:
            if row.payload['revision_id'] in choice['selected']:
                value = date.fromisoformat(row.payload['fields']['兑付日']['value']).isoformat()
                facts[code].append((value, 'CFETS_DISCLOSURE', str(row.pk)))

    result = {}
    for code in codes:
        sources = sorted(facts[code])
        dates = {value for value, _, _ in sources}
        conflict = code in conflicts or len(dates) > 1
        result[code] = dict(maturity_date=dates.pop() if len(dates) == 1 and not conflict else None,
            maturity_reason='MATURITY_SOURCE_CONFLICT' if conflict else None if sources else 'MATURITY_UNAVAILABLE',
            maturity_sources=[dict(source=source, id=identity) for _, source, identity in sources])
    return result
