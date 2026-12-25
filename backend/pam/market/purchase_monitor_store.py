"""Immutable purchase monitor notices and exact replay of their public originals."""

from datetime import date
from decimal import Decimal
from hashlib import sha256
import re
from zoneinfo import ZoneInfo

from pam.core.values import require_utc
from .contracts import canonical
from .eid_transport import FC_PATH, HOST, MAX_BYTES, _HTML
from .fund_announcements import DOCUMENT_PATH, extract_pdf
from .fund_disclosure_store import (MONITOR_PAYLOAD_KIND as PAYLOAD_KIND, MONITOR_SOURCE_PREFIX as SOURCE_PREFIX,
                                    VERSION as RAW_PARSER, _publish, spec_dict)
from .purchase_monitor_parser import parse_notice
from .purchase_notices.contracts import (
    COMBINED_AGGREGATION, NOTICE_V7, NOTICE_V8, NOTICE_V9, NOTICE_V10, NOTICE_V11,
    PARSER_VERSION, REPLAY_PARSER_VERSIONS, SUPPORTED_PARSER_VERSIONS,
)
from .purchase_monitor_scope import decode_catalogue, universe, validate_catalogue
from .registry import SourceSpec


_CHANNEL_VERSIONS = (NOTICE_V9, NOTICE_V10, NOTICE_V11)
KIND = 'ANNOUNCEMENT'
VERSION = 'EID_PURCHASE_MONITOR_V1'
SHANGHAI = ZoneInfo('Asia/Shanghai')
_PATHS = {'DOCUMENT': DOCUMENT_PATH, 'CATALOG': FC_PATH}
_MIMES = {'DOCUMENT': ('application/pdf', 'text/html', 'text/plain'),
          'CATALOG': ('application/json', 'text/html', 'text/plain')}
_PAYLOAD = frozenset('schema_version kind parent_code instance_id source_date title body_sha256 '
                     'catalog_row_sha256 parser_version request_profile disposition reason events'.split())
_EVENT = frozenset('share_code operation customer channel effect effective_date end_date limit inclusive aggregation previous_effective_date'.split())


def latest_overrides(parents, *, at=None):
    from .models import PurchaseNoticeOverride

    rows = PurchaseNoticeOverride.objects.filter(parent_code__in=parents)
    if at is not None:
        rows = rows.filter(created_at__lte=at)
    latest = {}
    for row in rows.order_by('parent_code', 'document_id', '-created_at', '-id').iterator(chunk_size=500):
        latest.setdefault(row.parent_code, {}).setdefault(row.document_id, row)
    return latest


def latest_notices(parents, *, at, since=None, document=None):
    from .fund_disclosure_models import FundDisclosure

    rows = FundDisclosure.objects.filter(kind=KIND, parent_code__in=parents, observed_at__lte=at,
        source__identifier__startswith=SOURCE_PREFIX, payload__parser_version__in=SUPPORTED_PARSER_VERSIONS)
    if since is not None:
        rows = rows.filter(observed_at__gte=since)
    if document is not None:
        rows = rows.filter(document_id=document)
    seen = set()
    for parent, document, payload, observed in rows.order_by('parent_code', 'document_id', '-observed_at', '-id').values_list(
            'parent_code', 'document_id', 'payload', 'observed_at').iterator(chunk_size=500):
        key = parent, document
        if key not in seen:
            seen.add(key)
            yield parent, document, payload, observed


def override_events(override, shares):
    if override.disposition == 'SKIP':
        return
    limited = override.operation == 'LIMITED'
    for code in shares:
        yield dict(share_code=code, operation='PURCHASE', customer='PERSONAL', channel='ALL',
            effect=override.operation, effective_date=override.effective_date.isoformat(), end_date=None,
            limit=format(override.limit_amount, 'f') if limited else None, inclusive=True if limited else None,
            aggregation='DAILY_ACCOUNT_SHARE' if limited else None, previous_effective_date=None,
            document_id=override.document_id, published_on=override.published_on.isoformat(), override_id=str(override.pk))


def monitor_spec(kind, parent):
    if kind not in _PATHS or parent not in universe():
        raise ValueError('Exact purchase monitor EID route required.')
    return SourceSpec(SOURCE_PREFIX + kind.lower() + '-' + parent, VERSION, HOST, (_PATHS[kind],),
                      _MIMES[kind], MAX_BYTES, VERSION, 5.1,
                      'EID-DISCLOSURE-CALENDAR-UNKNOWN', 'Asia/Shanghai')


def validate_source(source):
    identity = re.fullmatch(SOURCE_PREFIX + r'(document|catalog)-([0-9]{6})', source.identifier)
    if identity is None:
        raise ValueError('Unexpected purchase monitor evidence source.')
    kind, parent = identity[1].upper(), identity[2]
    if (source.spec != spec_dict(monitor_spec(kind, parent)) or source.version != VERSION
            or source.validation_status != 'NOT_VALIDATED'):
        raise ValueError('Purchase monitor EID source binding differs.')
    return kind, parent


def validate_raw_evidence(evidence):
    kind, parent = validate_source(evidence.source)
    require_utc(evidence.fetched_at)
    evidence.clean()
    if (evidence.as_of_date is not None or evidence.parser_version != RAW_PARSER or evidence.size < 1
            or evidence.body.availability != 'PRESENT'):
        raise ValueError('Purchase monitor raw evidence bounds or profile differ.')
    return kind, parent


def _day(value):
    if not isinstance(value, str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', value):
        raise ValueError('Purchase monitor requires an explicit business date.')
    return date.fromisoformat(value)


def _check_evidence(parent, evidence, catalog_evidence):
    if (validate_raw_evidence(evidence) != ('DOCUMENT', parent)
            or validate_raw_evidence(catalog_evidence) != ('CATALOG', parent)
            or catalog_evidence.fetched_at > evidence.fetched_at):
        raise ValueError('Purchase monitor EID document/catalogue binding differs.')
    return catalog_evidence.fetched_at.astimezone(SHANGHAI).date()


class UnrelatedUmbrella(ValueError):
    """The manager published this document for a different fund."""


def _build_payload(parent, body, catalogue, *, evidence, catalog_evidence, parser_version=PARSER_VERSION):
    day = _check_evidence(parent, evidence, catalog_evidence)
    if not isinstance(body, bytes) or sha256(body).hexdigest() != evidence.body_id:
        raise ValueError('Retained purchase monitor document body differs.')
    validate_catalogue(parent, [catalogue], observed_on=day)
    is_pdf = evidence.mime_type == 'application/pdf'
    if is_pdf != (catalogue['tableName'] == 'PDF'):
        raise ValueError('Purchase monitor document MIME differs from its catalogue.')
    # Extraction can be interrupted by the collection deadline. Publishing a
    # deterministic PENDING event for that failure would make replay disagree.
    text = extract_pdf(body) if is_pdf else _HTML(body).root.text()
    if catalogue.get('fundCode') in (None, ''):
        from .fund_announcements import compact
        from .purchase_notices.us_equity import umbrella_identity
        if not umbrella_identity(parent, compact(text).removeprefix(compact(catalogue['reportName']))):
            raise UnrelatedUmbrella
    parsed = parse_notice(text, title=catalogue['reportName'], parent=parent,
                          shares=universe()[parent]['shares'], published_on=catalogue['reportSendDate'],
                          parser_version=parser_version)
    return dict(schema_version=1, kind=PAYLOAD_KIND, parent_code=parent, parser_version=parser_version,
                request_profile=VERSION, instance_id=str(catalogue['uploadInfoId']),
                source_date=catalogue['reportSendDate'], title=catalogue['reportName'],
                body_sha256=evidence.body_id, catalog_row_sha256=sha256(canonical(catalogue).encode()).hexdigest(),
                **parsed)


def _validate_event(event, shares, parser_version):
    combined = isinstance(event, dict) and event.get('aggregation') == COMBINED_AGGREGATION
    fields = _EVENT | {'aggregation_codes'} if combined else _EVENT
    if combined and parser_version in _CHANNEL_VERSIONS and 'notes' in event:
        if (set(shares) != {'019524', '019525', '022664'} or event['notes'] != {
                'out_of_pool_aggregation_codes': ['032048'], 'share_class': 'T'}):
            raise ValueError('Unverified external combined quota.')
        fields = fields | {'notes'}
    if (type(event) is not dict or event.keys() != fields or event['share_code'] not in shares
            or event['operation'] not in ('PURCHASE', 'DCA', 'TRANSFER_IN')
            or event['customer'] not in ('ALL', 'PERSONAL', 'INSTITUTION')
            or event['channel'] not in ('ALL', 'MANAGER_OWN_DIRECT') and not (
                parser_version in _CHANNEL_VERSIONS and event['channel'] in ('OTHER', 'DIRECT_ONLINE', 'DIRECT_COUNTER'))
            or event['effect'] not in ('OPEN', 'LIMITED', 'SUSPENDED', 'LIMIT_REMOVED')):
        raise ValueError('Purchase monitor event scope differs.')
    effective = _day(event['effective_date'])
    previous = event['previous_effective_date']
    if (event['effect'] == 'LIMIT_REMOVED' and (previous is None or _day(previous) >= effective)
            or event['effect'] != 'LIMIT_REMOVED' and previous is not None):
        raise ValueError('Purchase monitor removal lineage differs.')
    if event['end_date'] is not None and _day(event['end_date']) < effective:
        raise ValueError('Purchase monitor event ends before it starts.')
    limit = event['limit']
    if event['effect'] in ('LIMITED', 'LIMIT_REMOVED'):
        if (not isinstance(limit, str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,4})?', limit)
                or not 0 < Decimal(limit) < 10**15 or type(event['inclusive']) is not bool
                or event['aggregation'] not in ('DAILY_ACCOUNT_SHARE', COMBINED_AGGREGATION)):
            raise ValueError('Purchase monitor limit scope differs.')
    elif any(event[field] is not None for field in ('limit', 'inclusive', 'aggregation')):
        raise ValueError('Non-limit purchase event contains an amount.')
    if combined:
        codes = event['aggregation_codes']
        if (parser_version not in (NOTICE_V7, NOTICE_V8, NOTICE_V9, NOTICE_V10, NOTICE_V11) or type(codes) is not list or not 2 <= len(codes) <= len(shares)
                or any(not isinstance(code, str) or code not in shares for code in codes)
                or codes != sorted(set(codes)) or event['share_code'] not in codes
                # No reviewed combined template identifies a prior cap for removal.
                or event['effect'] != 'LIMITED' or event['customer'] != 'ALL' or parser_version not in _CHANNEL_VERSIONS and event['channel'] != 'ALL'
                or parser_version == NOTICE_V7 and (
                    event['operation'] not in ('PURCHASE', 'DCA') or not event['inclusive']
                    or event['end_date'] is not None)):
            raise ValueError('Purchase monitor joint limit scope differs.')
    return tuple(event[field] for field in ('share_code', 'operation', 'customer', 'channel'))


def validate_record(row):
    evidence = row.evidence
    day = _check_evidence(row.parent_code, evidence, row.catalog_evidence)
    row.source.clean()
    require_utc(row.observed_at)
    data = row.payload
    encoded = canonical(data).encode()
    if (row.kind != KIND or type(data) is not dict or data.keys() != _PAYLOAD
            or type(data['schema_version']) is not int or data['schema_version'] != 1
            or data['kind'] != PAYLOAD_KIND or data['request_profile'] != VERSION
            or data['parser_version'] not in REPLAY_PARSER_VERSIONS
            or data['parent_code'] != row.parent_code or data['instance_id'] != row.document_id
            or not isinstance(row.document_id, str) or not re.fullmatch(r'[1-9][0-9]{0,8}', row.document_id)
            or _day(data['source_date']) != row.source_date or row.source_date > day
            or row.observed_at != evidence.fetched_at or row.source_id != evidence.source_id
            or data['body_sha256'] != evidence.body_id or row.payload_hash != sha256(encoded).hexdigest()
            or len(encoded) > 512 * 1024 or not re.fullmatch(r'[0-9a-f]{64}', data['catalog_row_sha256'])
            or not isinstance(data['title'], str) or not 0 < len(data['title']) <= 2048
            or data['disposition'] not in ('PARSED', 'PENDING', 'IRRELEVANT')
            or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,99}', data['reason'])
            or type(data['events']) is not list or len(data['events']) > 120
            or bool(data['events']) != (data['disposition'] == 'PARSED')):
        raise ValueError('Purchase monitor disclosure provenance differs.')
    shares = universe()[row.parent_code]['shares']
    keys = [_validate_event(event, shares, data['parser_version']) for event in data['events']]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate purchase monitor event scope.')
    if data['parser_version'] in _CHANNEL_VERSIONS:
        for scope in {event['channel'] for event in data['events']}:
            _validate_combined([event for event in data['events'] if event['channel'] == scope])
    else:
        _validate_combined(data['events'])


def _validate_combined(events):
    combined = [event for event in events if event['aggregation'] == COMBINED_AGGREGATION]
    if not combined:
        return
    operations = {event['operation'] for event in combined}
    codes = combined[0]['aggregation_codes']
    # Individual rows have already passed version, membership and uniqueness checks.
    common = ('effect', 'effective_date', 'end_date', 'previous_effective_date', 'limit', 'inclusive', 'aggregation_codes')
    if (operations not in ({'PURCHASE', 'DCA'}, {'PURCHASE', 'DCA', 'TRANSFER_IN'})
            or len(combined) != len(events) or len(combined) != len(operations) * len(codes)
            or any(event[key] != combined[0][key] for event in combined for key in common)):
        raise ValueError('Purchase monitor joint limit is incomplete or inconsistent.')


def _catalogue_page(raw, evidence):
    if not isinstance(raw, bytes) or sha256(raw).hexdigest() != evidence.body_id:
        raise ValueError('Retained purchase monitor catalogue body differs.')

    return decode_catalogue(raw)[1]


def validate_original(row, body, raw_catalog):
    validate_record(row)
    day = row.catalog_evidence.fetched_at.astimezone(SHANGHAI).date()
    rows = _catalogue_page(raw_catalog, row.catalog_evidence)
    rows = validate_catalogue(row.parent_code, rows, observed_on=day)
    matches = [item for item in rows if str(item['uploadInfoId']) == row.document_id]
    if (len(matches) != 1 or _build_payload(row.parent_code, body, matches[0], evidence=row.evidence,
                                          catalog_evidence=row.catalog_evidence,
                                          parser_version=row.payload['parser_version']) != row.payload):
        raise ValueError('Purchase monitor disclosure differs from replayed originals.')


def publish_notice(parent, body, catalogue, *, evidence, catalog_evidence, owners, commit=None, reobserve=None):
    payload = _build_payload(parent, body, catalogue, evidence=evidence, catalog_evidence=catalog_evidence)
    if reobserve is not None:
        # Reparse the retained bytes first. A superseding immutable disclosure
        # still needs a real later observation, with the same scope and body.
        fresh_body, fresh_evidence = reobserve()
        if fresh_body == body and fresh_evidence.mime_type == evidence.mime_type:
            _check_evidence(parent, fresh_evidence, catalog_evidence)
            if fresh_evidence.body_id != evidence.body_id:
                raise ValueError('Reobserved purchase monitor document body differs.')
        else:
            payload = _build_payload(parent, fresh_body, catalogue, evidence=fresh_evidence,
                                     catalog_evidence=catalog_evidence)
        evidence = fresh_evidence
    return _publish(KIND, parent, payload, evidence=evidence, catalog_evidence=catalog_evidence,
                    owners=owners, commit=commit)
