"""Archive-local closure and original replay for immutable dividend revisions."""
from hashlib import sha256
from zoneinfo import ZoneInfo

from .restore import RestoreInvalid

TABLES = {'market_dividenddatarevision': tuple(
    'id kind key payload payload_hash evidence_id observed_at'.split())}


def validate_objects(objects, cutoff):
    evidence = objects['market_fundreturnevidence']
    for row in objects['market_dividenddatarevision'].values():
        row.clean()
        if row.observed_at > cutoff or row.evidence_id.hex not in evidence:
            raise ValueError('Dividend revision evidence closure differs')


def validate_originals(objects, read_body):
    from pam.market.dividend_benchmarks import reparse
    from pam.market.dividend_data_store import profile_from_detail
    from pam.market.dividend_fee_parser import parse_fee
    from pam.market.fund_announcements import extract_pdf
    from pam.market.fund_return_parsers import extract_report_pdf

    texts = {}
    for row in objects['market_dividenddatarevision'].values():
        evidence = row.evidence
        body = read_body(evidence.body_id)
        if sha256(body).hexdigest() != evidence.body_id:
            raise RestoreInvalid('Dividend revision raw hash differs')
        observed_on = evidence.captured_at.astimezone(ZoneInfo('Asia/Shanghai')).date()
        try:
            if row.kind == 'PROFILE':
                expected = profile_from_detail(row.key, body, observed_on=observed_on,
                    legacy_manager='manager_parser_version' not in row.payload)
                if 'manager_name' not in row.payload:
                    expected.pop('manager_name')  # Original pre-manager schema, never rewrite history.
            elif row.kind == 'FEE':
                if evidence.body_id not in texts:
                    texts[evidence.body_id] = extract_pdf(body)
                version = row.payload.get('comprehensive_parser_version')
                expected = parse_fee(row.key, texts[evidence.body_id], row=row.payload['catalog_row'],
                    body_sha256=evidence.body_id, legacy=version is None, parser_version=version)
                if expected != row.payload:
                    # Some retained packages were produced using the earlier
                    # report extractor. Verify its exact result, including the
                    # quoted fee text, before accepting that historical record.
                    expected = parse_fee(row.key, extract_report_pdf(body), row=row.payload['catalog_row'],
                        body_sha256=evidence.body_id, legacy=version is None, parser_version=version)
            elif row.kind == 'BENCHMARK':
                expected = reparse(row.payload, body, observed_on=observed_on, request_url=evidence.request_url)
            else:
                raise ValueError('Unknown dividend revision kind')
            if expected != row.payload:
                raise ValueError('Dividend revision original payload differs')
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            raise RestoreInvalid('Dividend revision original replay differs') from exc
