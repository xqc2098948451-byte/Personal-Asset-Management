"""Accepted public bond disclosures, independent of personal holdings/valuation.

This GET never fetches sources, registers jobs or promotes dated listing facts
to current legal terms or prices. Existing captured valuation reads are unchanged.
"""
import re
import os
from hashlib import sha256
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db.models import Count

from pam.jobs.models import JobDefinition, JobRun
from pam.market.bond_conventions import DOCUMENTS, select_facts
from pam.market.models import BondInstrumentRevision, BondRevisionEvidence, BondQuoteCurrent
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK, QUOTE_SOURCE_VERSION
from pam.api.common import owner_get
from .bonds import QUOTE_BANKS, bank_fields


def _when(value):
    return value.isoformat() if value is not None else None


def _report(source):
    # Read the existing validated receipt without _directory(), which may mkdir.
    # This uses only the runtime's fixed data root, never a request path selector.
    from pam.market.collection_reports import _bounded, _validate
    root = os.environ.get('PAM_DATA_ROOT')
    if not root:
        return None
    root = Path(root).absolute()
    database = (settings.PAM_DB_PATH if getattr(settings, 'PAM_PG_PRODUCTION', False)
                else settings.DATABASES['default']['NAME'])
    if Path(database).resolve() != root / 'sqlite/pam-test.sqlite3':
        raise ValueError('Collection database binding differs.')
    pointer = root / 'source-collection' / source / 'latest.json'
    if any(p.is_symlink() for p in (pointer, *pointer.parents)):
        raise ValueError('Collection report symlink rejected.')
    if not pointer.exists():
        return None
    latest = _bounded(pointer)
    if (set(latest) != {'file', 'sha256'} or not re.fullmatch(r'[0-9a-f-]{36}-[1-3]\.json', latest['file'])
            or not re.fullmatch('[0-9a-f]{64}', latest['sha256'])):
        raise ValueError('Collection pointer rejected.')
    path = pointer.parent / latest['file']
    report = _bounded(path)
    if sha256(path.read_bytes()).hexdigest() != latest['sha256'] or report['source_id'] != source:
        raise ValueError('Collection receipt hash/identity mismatch.')
    return _validate(report)


def _job(source, key):
    definition = JobDefinition.objects.filter(job_key=key).first() if key else None
    latest = (JobRun.objects.filter(definition=definition).order_by('-scheduled_slot').first()
              if definition is not None else None)
    try:
        report = _report(source)
        code = report['reason'] if report else 'NO_COLLECTION_REPORT'
    except (OSError, ValueError, TypeError, KeyError, ObjectDoesNotExist, ValidationError):
        report, code = None, 'COLLECTION_REPORT_UNAVAILABLE'
    return dict(source_id=source, enabled=definition.enabled if definition else None,
        status=report['status'] if report else 'UNKNOWN',
        job_status=latest.status if latest else 'NO_ATTEMPT',
        attempted_at=report['attempted_at'] if report else None,
        finished_at=report['checked_at'] if report else None,
        last_success_at=_when(definition.last_success_at) if definition else None,
        error_category=code if re.fullmatch('[A-Z][A-Z0-9_]{0,63}', code) else None)


@owner_get()
def market_data(owner_id, query):
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo('Asia/Shanghai')).date()
    revisions = list(BondInstrumentRevision.objects.filter(source__identifier__in=DOCUMENTS,
        document_date__lte=today).select_related('source', 'admission', 'admission__source',
        'evidence', 'evidence__source', 'evidence__body').order_by('code', '-document_date', 'id'))
    grouped = {}
    for row in revisions:
        row.clean()
        grouped.setdefault(row.code, []).append(row)
    output = []
    for code, rows in grouped.items():
        choice = select_facts([row.payload for row in rows], today)
        selected = next((row for row in rows if row.payload['revision_id'] in choice['selected']), None)
        latest = rows[0]
        contract = DOCUMENTS[latest.source.identifier]
        fetched = None
        if selected:
            link = BondRevisionEvidence.objects.filter(revision=selected).select_related(
                'evidence', 'evidence__source', 'evidence__body').order_by('-evidence__fetched_at').first()
            if link:
                link.clean()
                fetched = link.evidence.fetched_at
            else:
                fetched = selected.evidence.fetched_at
        output.append(dict(instrument_code=code, name=contract.legal_name, issuer=contract.issuer,
            category=contract.category, document_date=latest.document_date.isoformat(),
            fetched_at=_when(fetched), source_url=contract.url, source_id='SOURCE06',
            revision_id=str(selected.pk) if selected else None,
            status=choice['status'], reason=choice['reason'],
            effectivity='DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN',
            fields={key: value['value'] for key, value in selected.payload['fields'].items()} if selected else {}))
    quotes = BondQuoteCurrent.objects.filter(source__identifier__in=QUOTE_BANKS, source__version=QUOTE_SOURCE_VERSION,
        price_basis='DIRTY', currency='CNY', face_unit=100)
    counts = dict(quotes.values('source__identifier').annotate(count=Count('instrument_code', distinct=True))
        .values_list('source__identifier', 'count'))
    default_source = BANK_PROFILES[DEFAULT_BOND_BANK].source_id
    sources = [_job(default_source, 'bond-quote-refresh'), _job('SOURCE06', 'bond-contract-refresh')]
    for source in QUOTE_BANKS:
        entry = sources[0] if source == default_source else _job(source, None)
        entry.update(**bank_fields(source), quote_count=counts.get(source, 0))
        if source != default_source:
            sources.append(entry)
    return dict(schema_version='bond-market-read-v1', observed_at=now.isoformat(),
        data=dict(contracts=output, quote_count=quotes.values('instrument_code').distinct().count(), sources=sources))
