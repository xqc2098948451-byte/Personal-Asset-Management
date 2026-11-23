"""Archive-local official calendar lineage and replay of exact source bytes."""
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID

from pam.core.values import require_utc
from pam.market.calendar_contracts import NASDAQ_HEADLINES_RPC, digest, normalize_metadata, validate_payload
from pam.market.calendar_store import make_payload, validate_check, validate_document
from .restore import RestoreInvalid


TABLES = {
    'market_calendardocument': tuple('id source_key request_url body_id captured_at published_on headers metadata metadata_hash'.split()),
    'market_calendarrevision': tuple('id calendar_id year payload payload_hash annual_document_id observed_at'.split()),
    'market_calendarcheck': tuple('id slot_at source_key request_url request_key status checked_at reason document_id revision_id'.split()),
}


def validate_objects(objects, cutoff):
    documents = objects['market_calendardocument']
    revisions = objects['market_calendarrevision']
    pins = objects['market_retentionpin'].values()
    released = {row.group for row in objects['market_pinrelease'].values()}
    for row in documents.values():
        validate_document(row)
        if row.captured_at > cutoff:
            raise ValueError('Calendar original lies after archive cutoff')
        if not any(pin.owner_id == 'OFFICIAL_CALENDAR_HISTORY'
                   and pin.reference == 'CALENDAR_DOCUMENT:' + str(row.pk)
                   and pin.target_kind == 'body' and pin.target_identity == row.body_id
                   and pin.pin_class == 'EXPLICIT_HISTORICAL_EVIDENCE' and pin.durable
                   and pin.created_at <= cutoff and pin.expires_at is None
                   and pin.group not in released for pin in pins):
            raise ValueError('Calendar original historical protection is missing')
    for row in revisions.values():
        require_utc(row.observed_at)
        validate_payload(row.payload)
        lineage = [documents.get(UUID(identity).hex) for identity in row.payload['document_ids']]
        if (any(document is None for document in lineage) or row.observed_at > cutoff
                or row.calendar_id != row.payload['calendar_id'] or row.year != row.payload['year']
                or str(row.annual_document_id) != row.payload['annual_document_id']
                or any(document.captured_at > row.observed_at for document in lineage)
                or row.payload_hash != digest(row.payload)
                or row.payload != make_payload(row.calendar_id, row.year, lineage)):
            raise ValueError('Calendar revision archive lineage differs')
    for row in objects['market_calendarcheck'].values():
        # CalendarRevision.clean follows a live ORM query. Validate the check's
        # ordinary fields through its pure validator, then bind logical lineage
        # exclusively to objects in this archive.
        proxy = SimpleNamespace(**{name: getattr(row, name) for name in (
            'slot_at', 'source_key', 'request_url', 'request_key', 'status',
            'checked_at', 'reason', 'document_id', 'document')}, revision_id=None)
        validate_check(proxy)
        if row.checked_at > cutoff:
            raise ValueError('Calendar check lies after archive cutoff')
        if row.revision_id is not None:
            revision = revisions.get(row.revision_id.hex)
            if (revision is None or row.document_id is None
                    or str(row.document_id) not in revision.payload['document_ids']
                    or revision.observed_at > row.checked_at):
                raise ValueError('Calendar check revision lineage differs')


def validate_originals(objects, read_body):
    successful_listings = {check.document_id for check in objects['market_calendarcheck'].values()
        if check.request_url == NASDAQ_HEADLINES_RPC and check.status == 'SUCCESS'}
    for row in objects['market_calendardocument'].values():
        body = read_body(row.body_id)
        if (not isinstance(body, bytes) or sha256(body).hexdigest() != row.body_id
                or len(body) != row.body.size):
            raise RestoreInvalid('Calendar original hash or size differs')
        # Capture precedes parsing: the same original may legitimately have an
        # empty capture row and a later parsed row. An unparsed historical record
        # never participates in a revision and cannot establish calendar facts.
        if not row.metadata and row.pk not in successful_listings:
            continue
        from pam.market.calendar_sources import parse_document
        try:
            parsed = parse_document(row.source_key, row.request_url, body,
                at=row.captured_at, request=row.headers.get('request'))
            parsed = normalize_metadata(parsed, source_key=row.source_key, captured_on=row.captured_at)
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            raise RestoreInvalid('Calendar original cannot replay') from exc
        if parsed != row.metadata:
            raise RestoreInvalid('Calendar original metadata replay differs')
