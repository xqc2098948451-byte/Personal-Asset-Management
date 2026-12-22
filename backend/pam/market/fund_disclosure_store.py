"""Current disclosure publication/read paths with retained raw and old-v1 fallback."""
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import re
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from .contracts import canonical
from .eid_transport import HOST, DETAIL_PATH, FC_PATH, MAX_BYTES
from .fund_announcements import (DOCUMENT_PATH, DOCUMENT_URL_PREFIX, PARSER_VERSION as ANN_PARSER,
                                 SCOPE_PARSER_VERSIONS, SUPPORTED_PARSER_VERSIONS,
                                 extract_pdf, parse_announcement)
from .fund_disclosures import parse_metadata, select_constraint_events
from .fund_metadata_fields import MANAGER_PARSER_VERSION
from .registry import SourceSpec

VERSION = 'FUND_LIVE_CNY_V3'
OWNER = 'fund-live-disclosures'
MONITOR_SOURCE_PREFIX = 'eid-purchase-monitor-'
MONITOR_PAYLOAD_KIND = 'PURCHASE_MONITOR'


def live_spec(kind, parent):
    from .confirmed_funds import catalog
    if parent not in catalog()['parents'] or kind not in ('METADATA','CATALOG','ANNOUNCEMENT'):
        raise ValueError('Exact current CNY parent/kind required.')
    path = {'METADATA':DETAIL_PATH, 'CATALOG':FC_PATH, 'ANNOUNCEMENT':DOCUMENT_PATH}[kind]
    mimes = ('application/pdf','text/html','text/plain') if kind == 'ANNOUNCEMENT' else ('text/html','application/json','text/plain')
    return SourceSpec('eid-live-' + kind.lower() + '-' + parent, VERSION, HOST, (path,), mimes,
        MAX_BYTES, 'OWNER_CNY_FUND_DISCLOSURE_20261102', 5.1, 'EID-DISCLOSURE-CALENDAR-UNKNOWN', 'Asia/Shanghai')


def spec_dict(spec):
    value = asdict(spec); value['paths'] = list(spec.paths); value['mime_types'] = list(spec.mime_types)
    return value


def validate_record(row):
    if row.source.identifier.startswith(MONITOR_SOURCE_PREFIX):
        from .purchase_monitor_store import validate_record as validate_monitor_record
        return validate_monitor_record(row)
    from .confirmed_funds import catalog
    p, ev = row.payload, row.evidence
    require_utc(row.observed_at); ev.clean(); row.source.clean()
    if (row.kind not in ('METADATA','ANNOUNCEMENT') or row.source.spec != spec_dict(live_spec(row.kind,row.parent_code))
        or ev.source_id != row.source_id or ev.parser_version != VERSION or ev.as_of_date is not None
        or row.observed_at != ev.fetched_at or p['parent_code'] != row.parent_code
        or p['body_sha256'] != ev.body_id or row.payload_hash != sha256(canonical(p).encode()).hexdigest()
        or len(canonical(p).encode()) > 512*1024):
        raise ValueError('Disclosure source/raw/hash mismatch.')
    expected = {c for c in catalog()['parents'][row.parent_code]['share_codes'] if catalog()['shares'][c]['currency']=='CNY'}
    if row.kind == 'METADATA':
        if (row.catalog_evidence_id is not None or row.document_id is not None or row.source_date is not None
            or p['kind'] != 'FUND_METADATA' or p['parser_version'] != VERSION or set(p['shares']) != expected
            or p['schema_version'] != 2 or not p['fund_name']
            or ('manager_parser_version' in p and
                (p['manager_parser_version'] != MANAGER_PARSER_VERSION or 'manager_name' not in p))):
            raise ValueError('Exact CNY metadata identity mismatch.')
        for code, share in p['shares'].items():
            original = catalog()['shares'][code]
            if (share['currency'], share['share_class']) != ('CNY',original['share_class']):
                raise ValueError('Metadata changed frozen code/class/currency.')
    else:
        cat = row.catalog_evidence
        cat.clean()
        if (row.document_id != p['instance_id'] or re.fullmatch(r'[1-9][0-9]{0,8}', row.document_id) is None
            or p['kind'] != 'PURCHASE_ANNOUNCEMENT' or p['schema_version'] != 3
            or p['parser_version'] not in SUPPORTED_PARSER_VERSIONS
            or p['parse_status'] not in ('PARSED','PENDING','IRRELEVANT')
            or cat.source.spec != spec_dict(live_spec('CATALOG',row.parent_code))
            or cat.parser_version != VERSION or cat.fetched_at > row.observed_at
            or row.source_date is None or str(row.source_date) != p['source_date']
            or row.source_date > row.observed_at.astimezone(ZoneInfo('Asia/Shanghai')).date()):
            raise ValueError('Announcement/catalog/date mismatch.')
        if p['parse_status'] == 'IRRELEVANT':
            if p['events']: raise ValueError('Irrelevant announcement cannot supply a rule.')
        elif (not p['events'] or len(p['events']) != len({(e['share_code'], e['channel']) for e in p['events']})):
            raise ValueError('Incomplete exact CNY announcement event set.')
        for e in p['events']:
            if (e['currency'] != 'CNY' or e['share_code'] not in expected or e['body_sha256'] != ev.body_id
                or e['parser_version'] != p['parser_version']
                or e['source_url'] != DOCUMENT_URL_PREFIX + row.document_id
                or e['channel'] not in ('ALL_CHANNELS', 'MANAGER_OWN_DIRECT', 'OTHER')
                or e['revision'] != sha256(canonical({k:v for k,v in e.items() if k!='revision'}).encode()).hexdigest()
                or e['source_date'] != p['source_date'] or e['status'] not in ('OPEN','LIMITED','SUSPENDED','UNKNOWN')):
                raise ValueError('Announcement exact event differs.')


def register_owner(owners):
    from .models import FundDisclosure
    def resolve(reference):
        if reference == '__protection_scope__': return True
        try: return True if FundDisclosure.objects.filter(pk=UUID(reference)).exists() else None
        except (ValueError, TypeError): return None
    owners.register(OWNER, resolve)


def _publish(kind, parent, payload, *, evidence, owners, catalog_evidence=None, commit=None):
    from .models import FundDisclosure
    from .retention import _pin_body
    digest = sha256(canonical(payload).encode()).hexdigest()
    def save():
        register_owner(owners)
        qs = FundDisclosure.objects.filter(kind=kind, parent_code=parent)
        if kind == 'ANNOUNCEMENT':
            qs = qs.filter(source_id=evidence.source_id, document_id=payload['instance_id'])
        current = qs.order_by('-observed_at','-id').first()
        from pam.jobs.collection_context import current as worker_context
        if current and kind=='METADATA' and worker_context() is not None:
            from .source_check import compare
            # Already parsed above: equal bytes can acquire corrected semantics
            # after a parser repair. Compare business values, not the raw fast path.
            decision=compare({'raw_sha256':None,'business':current.payload},
                {'status':200,'raw_sha256':evidence.body_id},lambda _:payload)
            if decision.status=='UNCHANGED':current.clean();return current
        if current and current.payload_hash == digest:
            current.clean(); return current
        if current and evidence.fetched_at <= current.observed_at:
            raise ValueError('Current disclosure cannot rewind observed order.')
        row = FundDisclosure.objects.create(kind=kind, parent_code=parent, source=evidence.source, evidence=evidence,
            catalog_evidence=catalog_evidence, document_id=payload.get('instance_id'),
            source_date=date.fromisoformat(payload['source_date']) if payload.get('source_date') else None,
            payload=payload, payload_hash=digest, observed_at=evidence.fetched_at)
        group = uuid4()
        for body in {evidence.body_id, *([catalog_evidence.body_id] if catalog_evidence else [])}:
            _pin_body(OWNER,str(row.pk),body,pin_class='SOURCE_VALIDATION',
                reason='Exact immutable CNY disclosure and catalog originals',durable=True,group=group)
        return row
    return commit(save) if commit else run_short_write(save)


def publish_metadata(parent, body, *, evidence, owners, commit=None):
    if sha256(body).hexdigest() != evidence.body_id: raise ValueError('Retained metadata body differs.')
    parsed = dict(parse_metadata(parent,body), body_sha256=evidence.body_id, parser_version=VERSION)
    return _publish('METADATA',parent,parsed,evidence=evidence,owners=owners,commit=commit)


def announcement_payload(parent, body, catalog_row, *, evidence, parser_version):
    """Reproduce a publication payload from the exact original and parser version."""
    if sha256(body).hexdigest() != evidence.body_id: raise ValueError('Retained announcement body differs.')
    from .eid_transport import _HTML
    extraction_issue=None
    try: text = extract_pdf(body) if evidence.mime_type == 'application/pdf' else _HTML(body).root.text()
    except ValueError as exc:
        from .fund_data_status import failure_code
        text='';extraction_issue=failure_code(exc,'EID_NOTICE')
    if 'fundCode' in catalog_row and catalog_row['fundCode'] is None:
        from .purchase_notices.us_equity import umbrella_identity
        from .fund_announcements import CURRENT_PARSER_VERSION, compact
        if (parser_version != CURRENT_PARSER_VERSION or evidence.mime_type != 'application/pdf'
                or not umbrella_identity(parent, compact(text).removeprefix(compact(catalog_row['reportName'])))):
            raise ValueError('Manager notice body does not identify the target fund.')
    parsed = parse_announcement(parent,title=catalog_row['reportName'],text=text,
        source_date=catalog_row['reportSendDate'],instance_id=str(catalog_row['uploadInfoId']),
        body_sha256=evidence.body_id,observed_on=evidence.fetched_at.astimezone(ZoneInfo('Asia/Shanghai')).date(),
        parser_version=parser_version)
    if extraction_issue and parsed['parse_status']=='PENDING':parsed['reason']=extraction_issue
    parsed['catalog_row_sha256'] = sha256(canonical(catalog_row).encode()).hexdigest()
    return parsed


def publish_announcement(parent, body, catalog_row, *, evidence, catalog_evidence, owners, commit=None,
                         parser_version=ANN_PARSER):
    parsed = announcement_payload(parent, body, catalog_row, evidence=evidence, parser_version=parser_version)
    return _publish('ANNOUNCEMENT',parent,parsed,evidence=evidence,catalog_evidence=catalog_evidence,owners=owners,commit=commit)


def current_metadata():
    from .models import FundDisclosure
    result = {}
    for row in FundDisclosure.objects.filter(kind='METADATA').select_related('source','evidence__source','evidence__body').order_by('observed_at','id'):
        result[row.parent_code] = row
    return result


def current_events(*, at=None):
    from .models import FundDisclosure
    rows = FundDisclosure.objects.filter(kind='ANNOUNCEMENT').exclude(
        source__identifier__startswith=MONITOR_SOURCE_PREFIX).select_related('source','evidence__source',
        'evidence__body','catalog_evidence__source','catalog_evidence__body').order_by('observed_at','id')
    if at is not None: rows = rows.filter(observed_at__lte=at)
    return list(rows)


def notice_identity(payload):
    return payload['parent_code'], payload['instance_id'], payload['source_date']


def is_scope_correction(payload):
    return (payload.get('parser_version') in SCOPE_PARSER_VERSIONS
            and payload.get('parse_status') == 'IRRELEVANT'
            and payload.get('reason') in ('OUTSIDE_CNY_QUERY_SCOPE', 'FOREIGN_HOLIDAY_CALENDAR_ONLY'))


def _notice_records(disclosures):
    from datetime import datetime

    for row in disclosures:
        if hasattr(row, 'payload'):
            yield row.payload, str(row.pk), row.observed_at
        else:
            yield row['data']['payload'], row['identity'], datetime.fromisoformat(row['data']['observed_at'])


def _notice_resolutions(records, on_date):
    resolutions = {}
    day = on_date.isoformat()
    for payload, _, observed in records:
        if payload.get('parser_version') not in SCOPE_PARSER_VERSIONS:
            continue
        if is_scope_correction(payload):
            scopes = (None,)
        elif payload['parse_status'] == 'PARSED':
            scopes = {event['share_code'] for event in payload['events'] if event['effective_date'] <= day}
        else:
            continue
        for code in scopes:
            key = (notice_identity(payload), code)
            resolutions[key] = max(resolutions.get(key, observed), observed)
    return resolutions


def _resolved_notice(payload, observed, resolutions, code=None):
    identity = notice_identity(payload)
    return any(resolutions.get((identity, scope), observed) > observed for scope in (None, code))


def has_pending_announcements(disclosures, *, on_date):
    records = list(_notice_records(disclosures))
    resolutions = _notice_resolutions(records, on_date)
    return any(payload['parse_status'] == 'PENDING' and any(
        not _resolved_notice(payload, observed, resolutions, code)
        for code in ({event['share_code'] for event in payload['events']} or {None}))
        for payload, _, observed in records)


def disclosure_index(disclosures, on_date):
    records = list(_notice_records(disclosures))
    resolutions = _notice_resolutions(records, on_date)
    index = {}
    for payload, identity, observed in records:
        if payload.get('kind') == MONITOR_PAYLOAD_KIND:
            continue
        for event in payload.get('events', ()):
            code = event['share_code']
            if payload.get('parse_status') == 'PENDING' and _resolved_notice(payload, observed, resolutions, code):
                continue
            index.setdefault(code, []).append(dict(event, disclosure_identity=identity, input_kind='fund_disclosure'))
    return index


def select_current_constraint(code, *, on_date, baseline=None, disclosures=(), indexed=None, channel='MANAGER_OWN_DIRECT'):
    from .confirmed_funds import catalog
    if code not in catalog()['shares'] or catalog()['shares'][code]['currency'] != 'CNY': return None
    events = []
    if baseline is not None:
        p = dict(baseline.payload if hasattr(baseline,'payload') else baseline['data']['payload'])
        p['disclosure_identity'] = str(baseline.pk) if hasattr(baseline,'pk') else baseline['identity']
        p['input_kind'] = 'purchase_constraint'; events.append(p)
    index = indexed if indexed is not None else disclosure_index(disclosures, on_date)
    events.extend(index.get(code, ()))
    if not events: return None
    return select_constraint_events(events,code=code,currency='CNY',on_date=on_date,channel=channel)


def select_current_channels(code, *, on_date, baseline=None, disclosures=(), indexed=None):
    if indexed is None:
        indexed = disclosure_index(disclosures, on_date)
    return {key: select_current_constraint(code, on_date=on_date, baseline=baseline,
                                          indexed=indexed, channel=channel)
            for key, channel in (('direct', 'MANAGER_OWN_DIRECT'), ('agent', 'OTHER'))}
