"""Archive-local portfolio checks. Never consult live holdings or the network."""
from hashlib import sha256
import json

from .restore import RestoreInvalid

MIGRATION = ('market', '0039_fund_portfolio_disclosures')
SHARE = 'market_fundshareparentevidence'
REPORT = 'market_fundportfoliodisclosure'
ATTEMPT = 'market_fundportfolioattempt'
RESULT = 'market_fundportfolioresult'
TABLES = {
    SHARE: tuple(('id share_code parent_code share_class report_end_date discovery_source verified_document_id '
                  'evidence_id payload payload_hash parser_version observed_at').split()),
    REPORT: tuple(('id parent_code report_type report_end_date published_at observed_at document_id source_id '
                   'evidence_id catalog_evidence_id target_etf_code payload payload_hash').split()),
    ATTEMPT: tuple('id request_key slot_at claimed_at'.split()),
    RESULT: tuple('id attempt_id status reason evidence_id disclosure_id completed_at retry_at'.split()),
}


def originals(objects):
    from pam.market.fund_portfolio_store import PREFIX
    for ev in objects['market_rawmarketevidence'].values():
        if ev.source.identifier.startswith(PREFIX):
            yield ev


def validate_objects(objects, cutoff):
    from pam.market.fund_portfolio_store import OWNER, PREFIX, validate_evidence
    pins = set()
    released = {r.group for r in objects.get('market_pinrelease', {}).values()}
    for pin in objects.get('market_retentionpin', {}).values():
        if pin.owner_id == OWNER:
            if (pin.group in released or not pin.durable or pin.target_kind != 'body'
                    or pin.pin_class != 'SOURCE_VALIDATION'):
                raise ValueError('PORTFOLIO_PROTECTION')
            pins.add((pin.reference, pin.target_identity))
    expected = set()
    for ev in originals(objects):
        validate_evidence(ev, ev.source.identifier.removeprefix(PREFIX))
        if ev.fetched_at > cutoff:
            raise ValueError('PORTFOLIO_CUTOFF')
        expected.add((str(ev.pk), ev.body_id))
    if 'market_retentionpin' in objects and pins != expected:
        raise ValueError('PORTFOLIO_PINS')
    for name, stamp in ((SHARE, 'observed_at'), (REPORT, 'observed_at'),
                        (ATTEMPT, 'claimed_at'), (RESULT, 'completed_at')):
        for row in objects.get(name, {}).values():
            row.clean()
            if getattr(row, stamp) > cutoff:
                raise ValueError('PORTFOLIO_CUTOFF')
    last, mappings = {}, set()
    for row in sorted(objects.get(REPORT, {}).values(), key=lambda r: r.observed_at):
        key = (row.parent_code, row.report_type, row.report_end_date)
        prior = last.get(key)
        if (row.payload['supersedes_id'] != (str(prior.pk) if prior else None)
                or prior and (prior.observed_at >= row.observed_at or prior.published_at > row.published_at)):
            raise ValueError('PORTFOLIO_SUPERSESSION')
        last[key] = row
        for code in row.payload['share_codes']:
            mappings.add((code, row.parent_code, row.document_id, row.report_end_date, row.evidence_id))
    for row in objects.get(SHARE, {}).values():
        mappings.remove((row.share_code, row.parent_code, row.verified_document_id,
                         row.report_end_date, row.evidence_id))
    if mappings:
        raise ValueError('PORTFOLIO_SHARE_CLOSURE')
    attempts = list(objects.get(ATTEMPT, {}).values())
    results = list(objects.get(RESULT, {}).values())
    if (len({(r.request_key, r.slot_at) for r in attempts}) != len(attempts)
            or len({r.attempt_id for r in results}) != len(results)):
        raise ValueError('PORTFOLIO_DUPLICATE')


def validate_originals(objects, read_body):
    from pam.market.fund_portfolio_store import payload_for, parse_report, period
    try:
        for ev in originals(objects):
            body = read_body(ev.body_id)
            if len(body) != ev.size or sha256(body).hexdigest() != ev.content_hash:
                raise ValueError('PORTFOLIO_BODY_HASH')
        for row in objects.get(REPORT, {}).values():
            report = parse_report(read_body(row.evidence.body_id), share_code=row.parent_code,
                                  parent_code=row.parent_code)
            if ((report.report_type, report.report_end_date) != (row.report_type, row.report_end_date)
                    or payload_for(report, row.evidence.body_id, row.payload['supersedes_id']) != row.payload):
                raise ValueError('PORTFOLIO_REPLAY')
            if row.catalog_evidence_id:
                entries = json.loads(read_body(row.catalog_evidence.body_id))['aaData']
                matches = [r for r in entries if r['uploadInfoId'] == int(row.document_id)]
                if len(matches) != 1:
                    raise ValueError('PORTFOLIO_DOCUMENT')
                entry = matches[0]
                if (entry['fundCode'] != row.parent_code or entry['tableName'] != 'PDF'
                        or entry['reportSendDate'] != row.published_at.isoformat()
                        or not entry['reportCode'].startswith(row.report_type)
                        or period(entry['reportName']) != (row.report_type, row.report_end_date)):
                    raise ValueError('PORTFOLIO_CATALOG')
    except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise RestoreInvalid('Portfolio original differs') from exc
