"""Fenced immutable calendar publication and read-only historical projections."""
import json
import re
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc

from .calendar_contracts import (CALENDAR_SPECS, MAX_DOCUMENT_BYTES, digest, iso_date,
    merge_metadata, normalize_metadata, require_year, validate_payload, validate_source_url,
    NASDAQ_HEADLINES_RPC, NASDAQ_HEADLINES_REQUEST, NASDAQ_RSS_URL)


OWNER = 'OFFICIAL_CALENDAR_HISTORY'
HTTP_HEADERS = frozenset(('etag', 'last-modified', 'content-type'))
CHECK_STATUSES = frozenset(('ATTEMPT', 'SUCCESS', 'FAILED', 'NOT_MODIFIED'))


def _headers(headers):
    if type(headers) is not dict:
        raise ValueError('CALENDAR_HEADERS')
    output = {}
    for key, value in headers.items():
        if type(key) is not str:
            raise ValueError('CALENDAR_HEADERS')
        if key.lower() in HTTP_HEADERS:
            if type(value) is not str or len(value) > 1024 or any(ord(char) < 32 for char in value):
                raise ValueError('CALENDAR_HEADERS')
            if key.lower() in output and output[key.lower()] != value:
                raise ValueError('CALENDAR_HEADERS')
            output[key.lower()] = value
    if 'request' in headers:
        request = headers['request']
        if (type(request) is not dict or set(request) != {'method', 'data'}
                or request['method'] not in ('GET', 'POST') or type(request['data']) is not dict
                or len(request['data']) > 16 or any(type(key) is not str or type(value) is not str
                    or len(key) > 64 or len(value) > 1024 or any(ord(char) < 32 for char in key + value)
                    for key, value in request['data'].items())
                or request['method'] == 'GET' and request['data']):
            raise ValueError('CALENDAR_REQUEST_METADATA')
        output['request'] = json.loads(json.dumps(request))
    return output


def _metadata_hash(source_key, url, body_hash, metadata, request=None):
    return digest(dict(source_key=source_key, url=url, body_hash=body_hash, metadata=metadata, request=request))


def _validate_request(source_key, url, headers):
    request = headers.get('request')
    if source_key == 'nasdaq' and url == NASDAQ_HEADLINES_RPC:
        if request != dict(method='POST', data=NASDAQ_HEADLINES_REQUEST):
            raise ValueError('CALENDAR_REQUEST_METADATA')
        return
    if request is not None and request['method'] == 'POST':
        data = request['data']
        if (source_key != 'chinamoney' or url != 'https://www.chinamoney.com.cn/ags/ms/cm-s-notice-query/contents'
                or set(data) != {'channelId', 'pageSize', 'pageNo'}
                or data['channelId'] not in ('2860', '2497', '2839')
                or data['pageSize'] != '100' or data['pageNo'] != '1'):
            raise ValueError('CALENDAR_REQUEST_METADATA')


def _published_on(metadata):
    values = {item['published_on'] for item in metadata}
    if len(values) == 1 and None not in values:
        return iso_date(next(iter(values)))
    return None


def validate_document(row):
    require_utc(row.captured_at)
    validate_source_url(row.source_key, row.request_url)
    normalized = normalize_metadata(row.metadata, source_key=row.source_key,
        captured_on=row.captured_at)
    _validate_request(row.source_key, row.request_url, row.headers)
    if (normalized != row.metadata or row.published_on != _published_on(normalized)
            or row.headers != _headers(row.headers)
            or row.metadata_hash != _metadata_hash(row.source_key, row.request_url, row.body_id, normalized, row.headers.get('request'))
            or row.body.availability != 'PRESENT' or not 0 < row.body.size <= MAX_DOCUMENT_BYTES):
        raise ValueError('CALENDAR_DOCUMENT_INTEGRITY')


def archive_document(source_key, url, body, captured_at, store, write_guard, headers):
    """Archive exact response bytes, including unparsed failures, outside DB I/O."""
    from .body_intents import _durable_write, storage_lock
    from .calendar_models import CalendarDocument
    from .evidence import BodyStore
    from .models import ProtectionOwner, RawBody
    from .retention import _pin_body
    require_utc(captured_at)
    validate_source_url(source_key, url)
    if type(store) is not BodyStore or not callable(write_guard):
        raise ValueError('CALENDAR_ARCHIVE_BOUNDARY')
    if type(body) is not bytes or not 0 < len(body) <= MAX_DOCUMENT_BYTES:
        raise ValueError('CALENDAR_BODY_LIMIT')
    retained_headers = _headers(headers)
    _validate_request(source_key, url, retained_headers)
    metadata = normalize_metadata(headers.get('calendar', []), source_key=source_key,
        captured_on=captured_at)
    from hashlib import sha256
    identity = sha256(body).hexdigest()
    metadata_hash = _metadata_hash(source_key, url, identity, metadata, retained_headers.get('request'))
    with storage_lock():
        store.write(body)
        if store._read_bytes(identity) != body:
            raise ValueError('CALENDAR_BODY_READBACK')
        def save():
            write_guard()
            raw, _ = RawBody.objects.get_or_create(content_hash=identity,
                defaults={'size': len(body), 'availability': 'PRESENT'})
            if raw.size != len(body) or raw.availability != 'PRESENT':
                raise ValueError('CALENDAR_BODY_STATE')
            document, created = CalendarDocument.objects.get_or_create(source_key=source_key,
                request_url=url, body=raw, metadata_hash=metadata_hash,
                defaults={'captured_at': captured_at, 'published_on': _published_on(metadata),
                    'headers': retained_headers, 'metadata': metadata})
            if created:
                ProtectionOwner.objects.get_or_create(name=OWNER, defaults={'version': 'owner-protocol-v1'})
                _pin_body(OWNER, 'CALENDAR_DOCUMENT:' + str(document.pk), identity,
                    pin_class='EXPLICIT_HISTORICAL_EVIDENCE', reason='Official calendar source history',
                    durable=True, group=uuid4())
            return document
        return _durable_write(save)


def _entry(document, calendar_id, year):
    values = [value for value in document.metadata if value['calendar_id'] == calendar_id and value['year'] == year]
    if len(values) != 1:
        raise ValueError('CALENDAR_DOCUMENT_MARKET')
    return values[0]


def make_payload(calendar_id, year, documents):
    """Build exact annual-plus-notice lineage; no extrapolated year is accepted."""
    require_year(year)
    documents = list(documents)
    if (not documents or len(documents) > 128
            or len({str(document.pk) for document in documents}) != len(documents)):
        raise ValueError('CALENDAR_DOCUMENT_IDS')
    for document in documents:
        validate_document(document)
    annuals = [document for document in documents if _entry(document, calendar_id, year)['kind'] == 'ANNUAL']
    if len(annuals) != 1:
        raise ValueError('CALENDAR_ANNUAL_REQUIRED')
    annual = annuals[0]
    notices = sorted((document for document in documents if document.pk != annual.pk), key=lambda document:
        (_entry(document, calendar_id, year)['published_on'], document.captured_at, document.metadata_hash, str(document.pk)))
    ordered = [annual, *notices]
    payload = merge_metadata(calendar_id, year, [_entry(document, calendar_id, year) for document in ordered])
    payload.update(document_ids=[str(document.pk) for document in ordered], annual_document_id=str(annual.pk),
        evidence={str(document.pk): document.body_id for document in ordered})
    validate_payload(payload)
    return payload


def _documents(payload):
    from .calendar_models import CalendarDocument
    validate_payload(payload)
    rows = CalendarDocument.objects.filter(pk__in=payload['document_ids']).select_related('body').in_bulk()
    if len(rows) != len(payload['document_ids']):
        raise ValueError('CALENDAR_MISSING_DOCUMENT')
    return [rows[uuid] for uuid in map(UUID, payload['document_ids'])]


def validate_revision(row):
    require_utc(row.observed_at)
    validate_payload(row.payload)
    documents = _documents(row.payload)
    if (row.calendar_id != row.payload['calendar_id'] or row.year != row.payload['year']
            or str(row.annual_document_id) != row.payload['annual_document_id']
            or any(document.captured_at > row.observed_at for document in documents)
            or row.payload != make_payload(row.calendar_id, row.year, documents)
            or row.payload_hash != digest(row.payload)):
        raise ValueError('CALENDAR_REVISION_INTEGRITY')


def _parse_document(source_key, url, body, at, request=None):
    # The official adapters additionally constrain exact source paths and reparse
    # public originals; never accept caller-supplied metadata as proof by itself.
    from .calendar_sources import parse_document
    return parse_document(source_key, url, body, at=at, request=request)


def publish_revision(calendar_id, year, payload, observed_at, write_guard, *, store):
    """Verify files and parsing first, then recheck lineage inside a short fence."""
    from .body_intents import storage_lock
    from .calendar_models import CalendarRevision
    from .evidence import BodyStore
    require_utc(observed_at)
    if type(store) is not BodyStore or not callable(write_guard):
        raise ValueError('CALENDAR_PUBLICATION_BOUNDARY')
    # Defensive JSON copy prevents mutation after validation or by a guard.
    payload = json.loads(json.dumps(payload, allow_nan=False))
    candidate = CalendarRevision(calendar_id=calendar_id, year=year, payload=payload,
        payload_hash=digest(payload), annual_document_id=payload.get('annual_document_id'), observed_at=observed_at)
    validate_revision(candidate)
    documents = _documents(payload)
    with storage_lock():
        for document in documents:
            body = store.read(document.body_id)
            if len(body) != document.body.size:
                raise ValueError('CALENDAR_BODY_SIZE')
            replayed = normalize_metadata(_parse_document(document.source_key, document.request_url,
                body, document.captured_at, request=document.headers.get('request')), source_key=document.source_key,
                captured_on=document.captured_at)
            if replayed != document.metadata:
                raise ValueError('CALENDAR_ORIGINAL_REPLAY')
        def save():
            write_guard()
            validate_revision(candidate)
            latest = CalendarRevision.objects.filter(calendar_id=calendar_id, year=year).order_by('-observed_at', '-id').first()
            if latest is not None and latest.observed_at <= observed_at:
                lineage = {'document_ids', 'annual_document_id', 'evidence'}
                if ({key: value for key, value in latest.payload.items() if key not in lineage}
                        == {key: value for key, value in payload.items() if key not in lineage}):
                    return latest
            if latest is not None and latest.observed_at >= observed_at:
                raise ValueError('CALENDAR_NONMONOTONIC_PUBLICATION')
            candidate.save()
            return candidate
        return run_short_write(save)


def latest_revision(calendar_id, year, at):
    """Return only versions already observed at the requested historical instant."""
    from .calendar_models import CalendarRevision
    require_utc(at)
    require_year(year)
    if calendar_id not in CALENDAR_SPECS:
        return None
    row = CalendarRevision.objects.filter(calendar_id=calendar_id, year=year,
        observed_at__lte=at).select_related('annual_document__body').order_by('-observed_at', '-id').first()
    if row is not None:
        validate_revision(row)
    return row


def validate_check(row):
    require_utc(row.slot_at); require_utc(row.checked_at)
    validate_source_url(row.source_key, row.request_url)
    if (row.status not in CHECK_STATUSES or row.checked_at < row.slot_at
            or type(row.request_key) is not str or row.request_key and re.fullmatch('[a-f0-9]{64}', row.request_key) is None
            or type(row.reason) is not str or len(row.reason) > 160
            or any(ord(char) < 32 for char in row.reason)):
        raise ValueError('CALENDAR_CHECK')
    if row.status == 'FAILED' and not row.reason:
        raise ValueError('CALENDAR_CHECK_FAILURE_REASON')
    if row.reason.startswith('CALENDAR_REVISION_UNRESOLVED:'):
        targets=row.reason.split(':',1)[1].split(',')
        if row.status!='FAILED'or row.document_id is None or targets!=sorted(set(targets)):
            raise ValueError('CALENDAR_CHECK_REVISION_TARGETS')
        for target in targets:
            match=re.fullmatch(r'([a-z0-9_]+)@([0-9]{4})',target)
            if (match is None or match[1]not in CALENDAR_SPECS or CALENDAR_SPECS[match[1]][0]!=row.source_key
                    or not any(m['calendar_id']==match[1]and m['year']==int(match[2])for m in row.document.metadata)):
                raise ValueError('CALENDAR_CHECK_REVISION_TARGETS')
    if row.document_id is not None:
        document = row.document
        validate_document(document)
        if (document.source_key != row.source_key or document.request_url != row.request_url
                or document.captured_at > row.checked_at):
            raise ValueError('CALENDAR_CHECK_DOCUMENT')
        request = document.headers.get('request')
        if request is not None and (request['method'] == 'POST' or row.request_key):
            if row.request_key != digest(request):
                raise ValueError('CALENDAR_CHECK_REQUEST_IDENTITY')
    elif row.status in ('SUCCESS', 'NOT_MODIFIED'):
        raise ValueError('CALENDAR_CHECK_DOCUMENT_REQUIRED')
    if row.revision_id is not None:
        validate_revision(row.revision)
        if (row.document_id is None or str(row.document_id) not in row.revision.payload['document_ids']
                or row.revision.observed_at > row.checked_at):
            raise ValueError('CALENDAR_CHECK_REVISION')


def record_check(*, slot_at, source_key, url, status, checked_at, reason='', document=None, request_key='',
                 revision=None, write_guard, return_created=False):
    from .calendar_models import CalendarCheck
    if type(return_created) is not bool:
        raise ValueError('CALENDAR_CHECK_CLAIM_MODE')
    candidate = CalendarCheck(slot_at=slot_at, source_key=source_key, request_url=url,
        request_key=request_key, status=status, checked_at=checked_at, reason=reason, document=document, revision=revision)
    validate_check(candidate)
    def save():
        write_guard()
        existing = CalendarCheck.objects.filter(slot_at=slot_at, source_key=source_key,
            request_url=url, request_key=request_key, status=status).first()
        if existing is not None:
            if (existing.reason, existing.document_id, existing.revision_id) != (reason, candidate.document_id, candidate.revision_id):
                raise ValueError('CALENDAR_CHECK_CONFLICT')
            return (existing, False) if return_created else existing
        if status == 'ATTEMPT':
            terminal = CalendarCheck.objects.filter(slot_at=slot_at, source_key=source_key,
                request_url=url, request_key=request_key).exclude(status='ATTEMPT').first()
            if terminal is not None:
                return (terminal, False) if return_created else terminal
        if status != 'ATTEMPT' and CalendarCheck.objects.filter(slot_at=slot_at, source_key=source_key,
                request_url=url, request_key=request_key).exclude(status='ATTEMPT').exists():
            raise ValueError('CALENDAR_CHECK_TERMINAL_CONFLICT')
        candidate.save()
        return (candidate, True) if return_created else candidate
    result = run_short_write(save)
    from pam.jobs.collection_diagnostics import source_result
    if status == 'ATTEMPT':
        if return_created and result[1]:
            source_result(source_key, 'budget', 'OK')
    else:
        state = {'SUCCESS':'OK', 'NOT_MODIFIED':'UNCHANGED', 'FAILED':'FAILED'}.get(status,'UNKNOWN')
        source_result(source_key, 'update', state, reason or None)
    return result


def _check_status(row):
    return dict(id=str(row.pk), source_key=row.source_key, url=row.request_url, status=row.status,
        request_key=row.request_key,
        reason=row.reason, slot_at=row.slot_at.isoformat(), checked_at=row.checked_at.isoformat(),
        document_id=str(row.document_id) if row.document_id else None,
        revision_id=str(row.revision_id) if row.revision_id else None)


def current_calendar_checks(checks, at):
    """Retire legacy feed checks at the first independently verified replacement."""
    from django.db.models import Exists, OuterRef
    from .calendar_models import CalendarCheck

    replacement = CalendarCheck.objects.filter(source_key='nasdaq', request_url=NASDAQ_HEADLINES_RPC,
        request_key=digest(dict(method='POST', data=dict(NASDAQ_HEADLINES_REQUEST))),
        status='SUCCESS', document__isnull=False, checked_at__gt=OuterRef('checked_at'), checked_at__lte=at)
    return checks.exclude(Exists(replacement), source_key='nasdaq', request_url=NASDAQ_RSS_URL)


def read_status(at):
    """Pure database read: explicit missing annual coverage and failed checks."""
    from .calendar_models import CalendarCheck, CalendarRevision
    from django.db.models import Case, IntegerField, Value, When
    require_utc(at)
    selected, revisions = set(), []
    for row in CalendarRevision.objects.filter(observed_at__lte=at).select_related(
            'annual_document').order_by('calendar_id', 'year', '-observed_at', '-id'):
        key = (row.calendar_id, row.year)
        if key in selected:
            continue
        validate_revision(row)
        selected.add(key)
        documents = _documents(row.payload)
        revisions.append(dict(calendar_id=row.calendar_id, year=row.year, revision_id=str(row.pk),
            version=row.payload_hash, observed_at=row.observed_at.isoformat(), complete=True,
            coverage_start=row.payload['coverage_start'], coverage_end=row.payload['coverage_end'],
            timezone=row.payload['timezone'], document_ids=row.payload['document_ids'],
            source_urls=list(dict.fromkeys(document.request_url for document in documents))))
    from pam.jobs import weekly_fund_policy as weekly
    active_sources = weekly.CALENDAR_SOURCES if weekly.active_at(at) else {s for s, _ in CALENDAR_SPECS.values()}
    checks, sources = [], set()
    latest_checks = CalendarCheck.objects.filter(checked_at__lte=at, source_key__in=active_sources).exclude(status='ATTEMPT').annotate(terminal_rank=Case(
        When(status='FAILED', then=Value(3)), When(status='ATTEMPT', then=Value(0)),
        default=Value(2), output_field=IntegerField())).order_by('-checked_at', '-terminal_rank', '-id')
    for check in current_calendar_checks(latest_checks, at):
        identity=(check.source_key,check.request_url,check.request_key)
        if identity not in sources:
            checks.append(_check_status(check)); sources.add(identity)
    uncovered = []
    for calendar_id, (source, zone) in CALENDAR_SPECS.items():
        if source not in active_sources:continue
        current_year = at.astimezone(ZoneInfo(zone)).year
        for year in (current_year, current_year + 1):
            if (calendar_id, year) not in selected:
                uncovered.append(dict(calendar_id=calendar_id, year=year, reason='ANNUAL_EVIDENCE_MISSING'))
    return dict(revisions=revisions, checks=checks, last_check=checks[0] if checks else None,
        last_activation=max((row['observed_at'] for row in revisions), default=None), uncovered=uncovered)
