"""Exact-share CNY operating fees for the A-share dividend fund catalogue."""

from datetime import date

from .dividend_live_nav import catalog
from .eid_fee_document import fee_payload, publication_date, validate_fee_document
from .eid_product_summaries import comprehensive_fee, summary_identities as read_summary_identities


def summary_identities(text):
    return read_summary_identities(text, shares=catalog()['shares'])


def parse_fee(code, text, *, row, body_sha256):
    """Bind the fee to the exact dividend share and its official PDF."""
    shares = catalog()['shares']
    source = validate_fee_document(code, row, body_sha256, shares=shares, prefix='DIVIDEND_FEE')
    identities = read_summary_identities(text, shares=shares)
    if (code, 'CNY') not in identities:
        raise ValueError('DIVIDEND_FEE_SHARE_CURRENCY')
    publication = publication_date(text)
    if date.fromisoformat(row['reportSendDate']).isoformat() != publication:
        raise ValueError('DIVIDEND_FEE_PUBLICATION_DATE')
    comprehensive = comprehensive_fee(text, code=code, shares=shares)
    return fee_payload(text, identities=identities, row=row, source=source, body_sha256=body_sha256,
                       publication=publication, comprehensive=comprehensive)
