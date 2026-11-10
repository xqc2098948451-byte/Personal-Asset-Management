"""SOURCE05 raw-validated candidates; no source admission or business publication.

All projected numeric values remain exact source strings: no Decimal/float
conversion, rounding, unit inference or financial validity claim. Request date
is query context only; row date stays null, time and original tenor stay raw.
"""
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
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


def _checked_profile(quotation_date):
    profile=registered_profile('CHINABOND_ABC_0002')
    if (profile.profile_id,profile.version,profile.source_id,profile.scheme,profile.port,
            profile.method,profile.host,profile.path,profile.validator_binding)!= (
            'CHINABOND_ABC_0002','1','SOURCE05','https',443,'POST','www.chinabond.com.cn',
            '/dbiw/getCashAndNewIssueBondQuotation','S05-REAL-OBSERVED-STRICT-v2'):
        raise ValueError()
    profile.request_body(quotation_date)
    return profile


def _project_rows(value):
    return tuple(ChinaBondQuoteRowCandidate(
        bond_code=row['bondCode'], bond_name=row['bondNameAbbr'], bond_type=row['bondFeature'],
        coupon_rate=row['couponIntrstRate'], remaining_maturity=row['remTerm'],
        client_buy_full_price=row['sellDirtyPrice'], client_sell_full_price=row['buyDirtyPrice'],
        original_tenor=row['bondMaturityStr'], raw_quote_time=row['curTimeStr'])
        for row in value['cashBondList'])


def verify_stored_candidate(candidate, store):
    """Offline identity/projection check; no fetch or new wire/storage authority."""
    try:
        if type(candidate) is not ChinaBondQuoteCandidate or type(store) is not BodyStore:
            raise ValueError()
        evidence = RawMarketEvidence.objects.select_related('source','body').get(pk=candidate.raw_evidence_id)
        evidence.clean()
        intent = RawBodyWriteIntent.objects.get(published_evidence=evidence, state='PUBLISHED')
        intent.clean()
        if ((evidence.source.identifier,evidence.source.version,evidence.source.spec.get('spec_kind'),
                evidence.parser_version,evidence.content_hash,evidence.fetched_at,evidence.body.availability) !=
                ('SOURCE05','2','RAW_EVIDENCE_V1',candidate.validator_version,candidate.raw_sha256,
                 candidate.captured_at,'PRESENT')
                or (candidate.source_id,candidate.profile_id,candidate.profile_version,candidate.validator_version) !=
                   ('SOURCE05','CHINABOND_ABC_0002','1','S05-REAL-OBSERVED-STRICT-v2')
                or intent.source_id != evidence.source_id or intent.response_sha256 != candidate.raw_sha256
                or intent.request_context != {'quotationDate':candidate.request_context_date}
                or intent.captured_at != candidate.captured_at):
            raise ValueError()
        profile = registered_profile(candidate.profile_id)
        body = store.read(candidate.raw_sha256)
        verdict = source05_security.validate_source05_response(body,
            endpoint=f'{profile.scheme}://{profile.host}{profile.path}',method=profile.method,
            request=json.loads(profile.request_body(candidate.request_context_date)),mime=evidence.mime_type,
            schema_version=candidate.validator_version)
        if not verdict.accepted or _project_rows(source05_security._parse_json(body)) != candidate.rows:
            raise ValueError()
        return evidence
    except Exception:
        raise ChinaBondAdapterRejected('SOURCE05_CANDIDATE_BINDING_FAILED') from None


class ChinaBondABCAdapter:
    def __init__(self, transport: GenericOfficialSourceTransport, store: BodyStore):
        if type(transport) is not GenericOfficialSourceTransport or type(store) is not BodyStore:
            raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_DEPENDENCY')
        self._transport, self._store = transport, store

    def fetch(self, *, quotation_date: str) -> ChinaBondQuoteCandidate:
        try:
            _checked_profile(quotation_date)
            response=self._transport.request('CHINABOND_ABC_0002',quotation_date=quotation_date)
            return self.accept_captured(response,quotation_date=quotation_date)
        except Exception:
            raise ChinaBondAdapterRejected('SOURCE05_ADAPTER_FAILED') from None

    def accept_captured(self, response, *, quotation_date: str) -> ChinaBondQuoteCandidate:
        """Archive one already guarded actual response; performs zero network IO."""
        try:
            profile = _checked_profile(quotation_date)
            request = profile.request_body(quotation_date)
            request_sha256 = hashlib.sha256(request).hexdigest()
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
                    profile.source_id, '2', 'RAW_EVIDENCE_V1', 'NOT_VALIDATED',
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
            rows = _project_rows(value)
            return ChinaBondQuoteCandidate(profile.source_id, profile.profile_id, profile.version,
                profile.validator_binding, evidence.pk, evidence.content_hash, quotation_date,
                evidence.fetched_at, rows)
        except Exception as cause:
            # Neither arbitrary exception strings nor raw source structures escape
            # this boundary. No fallback, partial candidate or empty fake success.
            error=ChinaBondAdapterRejected('SOURCE05_ADAPTER_FAILED')
            import sqlite3,errno
            from django.db import DatabaseError
            from pam.core.errors import PersistenceBusy
            if isinstance(cause,PersistenceBusy):
                error.diagnostic_code='DB_LOCKED'
            elif type(cause)is ValueError and str(cause)in('BODY_ROOT_INTEGRITY_STOP','BODY_COORDINATION_BUSY'):
                error.diagnostic_code=str(cause)
            elif isinstance(cause,(sqlite3.Error,DatabaseError)):
                error.diagnostic_code='DB_LOCKED'if str(cause).lower()in('database is locked','database table is locked')else'DATABASE_ERROR'
            elif isinstance(cause,OSError):
                error.diagnostic_code='STORAGE_FULL'if cause.errno in(errno.ENOSPC,errno.EDQUOT)else'FILE_IO'
            raise error from None
