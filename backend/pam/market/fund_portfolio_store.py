"""Public, immutable PDF facts. Network and parsing precede publication."""
from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256
import re
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from .contracts import canonical
from .eid_transport import DOCUMENT_PATH, FC_PATH, HOST, MAX_BYTES
from .fund_portfolio_parsers import parse_report, period
from .fund_portfolio_transport import PROFILE_HOST, check_code, DocumentRequest
from .models import (FundPortfolioAttempt, FundPortfolioDisclosure, FundPortfolioResult,
                     FundShareParentEvidence, RawMarketEvidence)
from .registry import SourceSpec, register_source

VERSION = 'FUND_PORTFOLIO_V1'
OWNER = 'fund-portfolio-disclosures'
PREFIX = 'fund-portfolio-'
LOCAL = ZoneInfo('Asia/Shanghai')


def source_spec(kind):
    host, path, mime = {
        'document': (HOST, DOCUMENT_PATH, 'application/pdf'),
        'catalog': (HOST, FC_PATH, 'application/json'),
    }.get(kind, (PROFILE_HOST, '/jbgk_' + kind + '.html', 'text/html'))
    if host == PROFILE_HOST:
        check_code(kind)
    return SourceSpec(PREFIX + kind, VERSION, host, (path,), (mime,),
                      MAX_BYTES if kind == 'document' else 2 * 1024 * 1024,
                      VERSION, 5.1, 'EID-DISCLOSURE-CALENDAR-UNKNOWN', 'Asia/Shanghai')


def validate_source(source):
    from .fund_disclosure_store import spec_dict
    spec = source_spec(source.identifier.removeprefix(PREFIX))
    if (source.spec != spec_dict(spec) or source.identifier != spec.identifier
            or source.version != VERSION or source.validation_status != 'NOT_VALIDATED'):
        raise ValueError('PORTFOLIO_SOURCE')


def validate_evidence(ev, kind):
    validate_source(ev.source)
    ev.clean()
    if (ev.source.identifier != PREFIX + kind or ev.parser_version != VERSION
            or ev.as_of_date is not None or ev.body.availability != 'PRESENT' or not ev.size):
        raise ValueError('PORTFOLIO_PROVENANCE')


def register_owner(owners):
    def resolve(reference):
        if reference == '__protection_scope__':
            return True
        try:
            return RawMarketEvidence.objects.filter(pk=UUID(reference),
                source__identifier__startswith=PREFIX).exists() or None
        except (ValueError, TypeError):
            return None
    owners.register(OWNER, resolve)


def archive_body(store, owners, kind, body, *, at, write_guard):
    from .evidence import archive
    from .retention import _pin_body

    if not body:
        raise ValueError('PORTFOLIO_EMPTY_BODY')
    spec = source_spec(kind)

    def prepare():
        write_guard()
        return register_source(spec)

    def commit(save):
        def protect():
            ev = save()
            register_owner(owners)
            _pin_body(OWNER, str(ev.pk), ev.body_id, pin_class='SOURCE_VALIDATION',
                      reason='Fund portfolio original', durable=True, group=uuid4())
            return ev
        return run_short_write(protect)

    return archive(run_short_write(prepare), store, body, fetched_at=at,
                   mime_type=spec.mime_types[0], request_path=spec.paths[0],
                   parser_version=VERSION, write_guard=write_guard, _commit=commit)


def replay(store, evidence, *, share_code, parent_code):
    validate_evidence(evidence, 'document')
    body = store.read(evidence.body_id)
    if sha256(body).hexdigest() != evidence.content_hash:
        raise ValueError('PORTFOLIO_HASH')
    return parse_report(body, share_code=share_code, parent_code=parent_code)


def digest(payload):
    return sha256(canonical(payload).encode()).hexdigest()


def position(item):
    if item is None:
        return None
    if type(item.weight_of_nav) is not Decimal:
        raise ValueError('PORTFOLIO_WEIGHT')
    weight = item.weight_of_nav
    if not weight.is_finite() or not 0 <= weight <= 1 or weight.as_tuple().exponent < -32:
        raise ValueError('PORTFOLIO_WEIGHT')
    value = format(item.weight_of_nav, 'f')
    if '.' in value:
        value = value.rstrip('0').rstrip('.')
    return dict(asdict(item), weight_of_nav=value)


def payload_for(report, body_hash, previous):
    return dict(holdings=[position(item) for item in report.holdings],
                target_etf=position(report.target_etf), share_codes=list(report.share_codes),
                body_sha256=body_hash, parser_version=VERSION, supersedes_id=previous)


def _validate_position(item):
    fields = {'instrument_kind', 'market', 'name', 'security_id', 'weight_of_nav'}
    if (type(item) is not dict or set(item) != fields or any(type(v) is not str for v in item.values())
            or item['instrument_kind'] not in ('FUND', 'EQUITY')
            or item['market'] not in ('CN', 'US', 'HK', 'FUND') or not item['security_id']
            or item['market'] == 'CN' and not re.fullmatch('[0-9]{6}', item['security_id'])
            or item['market'] == 'HK' and not re.fullmatch('[0-9]{5}', item['security_id'])
            or item['market'] == 'US' and not re.fullmatch('[A-Z]{1,6}(?:[.-][A-Z])?', item['security_id'])
            or item['market'] == 'FUND' and item['instrument_kind'] != 'FUND'
            or not re.fullmatch(r'0|1|0[.][0-9]{0,9}[1-9]', item['weight_of_nav'])):
        raise ValueError('PORTFOLIO_POSITION')


def validate(row):
    if isinstance(row, FundPortfolioAttempt):
        if (not re.fullmatch(r'[0-9]{6}/(?:LATEST|FB010|FB030)(?:/[0-9]{8})?', row.request_key)
                or row.claimed_at < row.slot_at):
            raise ValueError('PORTFOLIO_ATTEMPT')
        return
    if isinstance(row, FundPortfolioResult):
        if row.completed_at < row.attempt.claimed_at or (row.retry_at and row.retry_at <= row.completed_at):
            raise ValueError('PORTFOLIO_TIME')
        if row.status == 'SUCCEEDED':
            request = row.attempt.request_key.split('/')
            if (not row.disclosure_id or row.reason or row.retry_at or row.evidence_id != row.disclosure.evidence_id
                    or row.disclosure.observed_at > row.completed_at
                    or request[0] not in row.disclosure.payload['share_codes']
                    or request[1] not in ('LATEST', row.disclosure.report_type)
                    or len(request) > 2 and request[2] != row.disclosure.report_end_date.strftime('%Y%m%d')):
                raise ValueError('PORTFOLIO_SUCCESS')
        elif (row.status != 'FAILED' or row.disclosure_id
              or not re.fullmatch('PORTFOLIO_[A-Z_]{1,54}', row.reason)):
            raise ValueError('PORTFOLIO_FAILURE')
        if row.evidence_id and (row.evidence.fetched_at > row.completed_at
                                or not row.evidence.source.identifier.startswith(PREFIX)):
            raise ValueError('PORTFOLIO_RESULT_EVIDENCE')
        return
    check_code(row.parent_code)
    ev = row.evidence
    validate_evidence(ev, 'document')
    p = row.payload
    if (type(p) is not dict or not {'parser_version', 'body_sha256'} <= p.keys()
            or row.observed_at != ev.fetched_at or p['body_sha256'] != ev.body_id
            or p['parser_version'] != VERSION or row.payload_hash != digest(p)):
        raise ValueError('PORTFOLIO_BINDING')
    if isinstance(row, FundShareParentEvidence):
        check_code(row.share_code)
        DocumentRequest(row.verified_document_id)
        if (row.discovery_source != 'EID_PDF' or row.parser_version != VERSION
                or not re.fullmatch('[A-Z]?', row.share_class)
                or p != mapping_payload(row.share_code, row.parent_code, row.verified_document_id, ev, row.share_class)):
            raise ValueError('PORTFOLIO_MAPPING')
        return
    DocumentRequest(row.document_id)
    end = row.report_end_date
    if (row.source_id != ev.source_id or not end <= row.published_at <= row.observed_at.astimezone(LOCAL).date()
            or row.report_type not in ('FB010', 'FB030')
            or (end.month, end.day) not in ((3, 31), (6, 30), (9, 30), (12, 31))
            or row.report_type == 'FB010' and end.month not in (6, 12)):
        raise ValueError('PORTFOLIO_PERIOD')
    if row.catalog_evidence_id:
        validate_evidence(row.catalog_evidence, 'catalog')
        if row.catalog_evidence.fetched_at > row.observed_at:
            raise ValueError('PORTFOLIO_CATALOG_DATE')
    codes = p.get('share_codes')
    if (set(p) != {'holdings', 'target_etf', 'share_codes', 'parser_version', 'body_sha256', 'supersedes_id'}
            or type(codes) is not list or len(set(codes)) != len(codes) or row.parent_code not in codes
            or type(p['holdings']) is not list or not p['holdings']):
        raise ValueError('PORTFOLIO_PAYLOAD')
    if p['supersedes_id'] is not None and (type(p['supersedes_id']) is not str
            or str(UUID(p['supersedes_id'])) != p['supersedes_id'] or p['supersedes_id'] == str(row.pk)):
        raise ValueError('PORTFOLIO_SUPERSESSION')
    for code in codes:
        check_code(code)
    for item in p['holdings']:
        _validate_position(item)
    keys = {(item['instrument_kind'], item['market'], item['security_id']) for item in p['holdings']}
    if len(keys) != len(p['holdings']):
        raise ValueError('PORTFOLIO_DUPLICATE')
    target = p['target_etf']
    if target is not None:
        _validate_position(target)
        check_code(row.target_etf_code)
        if target not in p['holdings'] or (target['instrument_kind'], target['market'], target['security_id']) != (
                'FUND', 'CN', row.target_etf_code) or row.target_etf_code in codes:
            raise ValueError('PORTFOLIO_TARGET')
    elif row.target_etf_code is not None:
        raise ValueError('PORTFOLIO_TARGET')


def mapping_payload(share, parent, document, ev, share_class=''):
    return dict(share_code=share, share_class=share_class, parent_code=parent, document_id=document,
                body_sha256=ev.body_id, parser_version=VERSION)


def publish(item, evidence, *, catalog_evidence=None, write_guard, attempt=None):
    report, candidate = item.report, item.candidate
    if (evidence.body_id != item.sha256 or report.parent_code != candidate.parent_code
            or item.share_code not in report.share_codes or candidate.report_type != report.report_type
            or period(candidate.title) != (report.report_type, report.report_end_date)):
        raise ValueError('PORTFOLIO_DOCUMENT_MISMATCH')

    def finish(row):
        if attempt is not None:
            from pam.core.values import utc_now
            FundPortfolioResult.objects.create(attempt=attempt, status='SUCCEEDED',
                disclosure=row, evidence=row.evidence, completed_at=utc_now())
        return row

    def save():
        write_guard()
        key = dict(parent_code=report.parent_code, report_type=report.report_type,
                   report_end_date=report.report_end_date)
        previous = FundPortfolioDisclosure.objects.filter(**key).order_by('-observed_at').first()
        document = candidate.document.instance_id
        if previous and (previous.observed_at >= evidence.fetched_at or previous.published_at > candidate.published):
            raise ValueError('PORTFOLIO_STALE')
        p = payload_for(report, item.sha256, str(previous.pk) if previous else None)
        if previous and previous.document_id == document and previous.payload == dict(
                p, supersedes_id=previous.payload['supersedes_id']):
            return finish(previous)
        row = FundPortfolioDisclosure.objects.create(**key, source=evidence.source, evidence=evidence,
            catalog_evidence=catalog_evidence, published_at=candidate.published, observed_at=evidence.fetched_at,
            document_id=document, payload=p, payload_hash=digest(p),
            target_etf_code=report.target_etf.security_id if report.target_etf else None)
        for code in report.share_codes:
            mapping = mapping_payload(code, report.parent_code, document, evidence)
            FundShareParentEvidence.objects.create(share_code=code, parent_code=report.parent_code,
                share_class='', discovery_source='EID_PDF', verified_document_id=document,
                evidence=evidence, payload=mapping, payload_hash=digest(mapping), parser_version=VERSION,
                report_end_date=report.report_end_date, observed_at=evidence.fetched_at)
        return finish(row)
    return run_short_write(save)
