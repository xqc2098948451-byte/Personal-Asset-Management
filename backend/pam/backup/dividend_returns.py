"""Archive-local closure and original reparse for dividend report deviations."""
from hashlib import sha256

from .restore import RestoreInvalid

TABLES = {'market_dividendreturnobservation': tuple(
    'id share_code index_code period payload payload_hash evidence_id observed_at'.split())}


def validate_objects(objects, cutoff):
    evidence = objects['market_fundreturnevidence']
    for row in objects['market_dividendreturnobservation'].values():
        row.clean()
        if row.observed_at > cutoff or str(row.evidence_id).replace('-', '') not in evidence:
            raise ValueError('Dividend return evidence closure differs')


def _replay_payload(row, parsed, make_payload, *, legacy=False):
    actual = parsed.get(row.share_code)
    if actual is None:
        raise RestoreInvalid('Dividend report performance original differs')
    replay = make_payload(actual, row.payload['publication_date'])
    if (legacy and row.payload['reason'] == 'FULL_PERIOD_RETURN_MISSING'
            and replay['reason'] in ('REPORT_PERIOD_NOT_COVERED', 'REPORT_TABLE_LAYOUT_UNSUPPORTED')):
        replay['reason'] = 'FULL_PERIOD_RETURN_MISSING'
    return replay


def validate_originals(objects, read_body):
    from pam.market.dividend_live_nav import catalog
    from pam.market.dividend_return_store import make_payload
    from pam.market.fund_return_parsers import extract_report_pdf, parse_domestic_report

    share_scope = {code: dict(parent_code=row['parent_code'], share_class=row['share_class'],
                              target_index=row['index_code']) for code, row in catalog()['shares'].items()}
    parsed, legacy = {}, {}
    for row in objects['market_dividendreturnobservation'].values():
        evidence = row.evidence
        body = read_body(evidence.body_id)
        if sha256(body).hexdigest() != evidence.body_id:
            raise RestoreInvalid('Dividend return raw hash differs')
        key = (evidence.body_id, row.payload['parent_code'], row.period)
        if key not in parsed:
            parsed[key] = {value['share_code']: value for value in parse_domestic_report(
                row.payload['parent_code'], row.period, extract_report_pdf(body),
                shares=share_scope, include_benchmark=True, verify_annual_coverage=True)}
        replay = _replay_payload(row, parsed[key], make_payload)
        if replay != row.payload and (replay['reason'] == 'REPORT_PERIOD_NOT_COVERED'
                                      or row.payload['reason'] == 'FULL_PERIOD_RETURN_MISSING'):
            if key not in legacy:
                try:
                    legacy[key] = {value['share_code']: value for value in parse_domestic_report(
                        row.payload['parent_code'], row.period, extract_report_pdf(body),
                        shares=share_scope, include_benchmark=True)}
                except ValueError as exc:
                    raise RestoreInvalid('Dividend report performance original differs') from exc
            replay = _replay_payload(row, legacy[key], make_payload, legacy=True)
        if replay != row.payload:
            raise RestoreInvalid('Dividend report performance original differs')
