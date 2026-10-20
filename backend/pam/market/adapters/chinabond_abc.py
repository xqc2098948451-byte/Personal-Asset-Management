"""SOURCE05 raw-validated candidates; no source admission or business publication.

All projected numeric values remain exact source strings: no Decimal/float
conversion, rounding, unit inference or financial validity claim. Request date
is query context only; row date stays null, time and original tenor stay raw.
"""
from dataclasses import dataclass
from datetime import datetime
import hashlib
from uuid import UUID

from .. import source05_evidence, source05_security
from ..evidence import BodyStore
from ..models import RawBodyWriteIntent, RawMarketEvidence
from ..official_profiles import registered_profile
from ..official_transport import GenericOfficialSourceTransport


@dataclass(frozen=True, slots=True)
class ChinaBondQuoteRowCandidate:
    bond_code: str
    bond_name: str
    bond_type: str
    coupon_rate: str
    remaining_maturity: str
    client_buy_full_price: str
    client_sell_full_price: str
    original_tenor: str
    raw_quote_time: str
    raw_row_quote_date: None = None


@dataclass(frozen=True, slots=True)
class ChinaBondQuoteCandidate:
    source_id: str
    profile_id: str
    profile_version: str
    validator_version: str
    raw_evidence_id: UUID
    raw_sha256: str
    request_context_date: str
    captured_at: datetime
    rows: tuple[ChinaBondQuoteRowCandidate, ...]


class ChinaBondAdapterRejected(ValueError):
    """Closed local failure, without upstream body/fields or dependency text."""


class ChinaBondABCAdapter:
    def __init__(self, transport: GenericOfficialSourceTransport, store: BodyStore):
        if type(transport) is not GenericOfficialSourceTransport or type(store) is not BodyStore:
            raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_DEPENDENCY')
        self._transport, self._store = transport, store

    def fetch(self, *, quotation_date: str) -> ChinaBondQuoteCandidate:
        try:
            profile = registered_profile('CHINABOND_ABC_0002')
            if (profile.profile_id, profile.version, profile.source_id, profile.scheme, profile.port,
                    profile.method, profile.host, profile.path, profile.validator_binding) != (
                    'CHINABOND_ABC_0002', '1', 'SOURCE05', 'https', 443, 'POST',
                    'www.chinabond.com.cn', '/dbiw/getCashAndNewIssueBondQuotation',
                    'S05-REAL-OBSERVED-STRICT-v1'):
                raise ValueError()
            request = profile.request_body(quotation_date)
            request_sha256 = hashlib.sha256(request).hexdigest()
            response = self._transport.request(profile.profile_id, quotation_date=quotation_date)
            evidence = source05_evidence.store_source05(response, store=self._store,
                quotation_date=quotation_date, request_bytes=request, request_sha256=request_sha256,
                method=profile.method, host=profile.host, path=profile.path)

            # Verify the returned publication belongs to this exact call, including
            # its independent request context when another query shares the body.
            if type(evidence) is not RawMarketEvidence:
                raise ValueError()
            evidence.clean()
            if (evidence.source.identifier, evidence.source.version,
                    evidence.source.spec.get('spec_kind'), evidence.source.validation_status,
                    evidence.content_hash, evidence.body_id, evidence.size, evidence.fetched_at,
                    evidence.mime_type, evidence.parser_version, evidence.request_path, evidence.as_of_date) != (
                    profile.source_id, profile.version, 'RAW_EVIDENCE_V1', 'NOT_VALIDATED',
                    response.sha256, response.sha256, len(response.body), response.captured_at,
                    response.mime_type, profile.validator_binding, profile.path, None):
                raise ValueError()
            intent = RawBodyWriteIntent.objects.get(published_evidence_id=evidence.pk, state='PUBLISHED')
            intent.clean()
            if (intent.source_id, intent.profile_id, intent.profile_version, intent.validator_binding,
                    intent.request_sha256, intent.request_context, intent.response_sha256,
                    intent.expected_size, intent.mime_type, intent.captured_at) != (
                    evidence.source_id, profile.profile_id, profile.version, profile.validator_binding,
                    request_sha256, {'quotationDate': quotation_date}, response.sha256,
                    len(response.body), response.mime_type, response.captured_at):
                raise ValueError()

            # Reuse the admitted validator's strict UTF-8/duplicate-key-reject
            # parser on these exact validated bytes; do not duplicate its schema.
            value = source05_security._parse_json(response.body)
            rows = tuple(ChinaBondQuoteRowCandidate(
                bond_code=row['bondCode'], bond_name=row['bondNameAbbr'], bond_type=row['bondFeature'],
                coupon_rate=row['couponIntrstRate'], remaining_maturity=row['remTerm'],
                client_buy_full_price=row['sellDirtyPrice'], client_sell_full_price=row['buyDirtyPrice'],
                original_tenor=row['bondMaturityStr'], raw_quote_time=row['curTimeStr'])
                for row in value['cashBondList'])
            return ChinaBondQuoteCandidate(profile.source_id, profile.profile_id, profile.version,
                profile.validator_binding, evidence.pk, evidence.content_hash, quotation_date,
                evidence.fetched_at, rows)
        except Exception:
            # Neither arbitrary exception strings nor raw source structures escape
            # this boundary. No fallback, partial candidate or empty fake success.
            raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_FAILED') from None
