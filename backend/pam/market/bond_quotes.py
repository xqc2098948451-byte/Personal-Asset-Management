"""WU017 business boundary. Endpoint field names belong exclusively to the adapter."""
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from types import MappingProxyType
from uuid import UUID
import re
import json
import QuantLib as ql

from pam.core.values import require_utc
from pam.calculation.bonds import BondCalculationInput, BondQuote, PriceBasis, QuoteSide, PRICE_UNIT_PER_100
from pam.calculation.bonds.contracts import MAX_PRICE_PER_100
from pam.calculation.bonds.quantlib_adapter import solve_ytm, _calendar, _business_day, _ql_date, _py_date
from .adapters.chinabond_abc import ChinaBondQuoteCandidate, ChinaBondQuoteRowCandidate
from .bond_conventions import validate_code
from .contracts import decimal_text
from .official_profiles import QUOTE_SOURCE_VERSION, candidate_quote_profile, quote_profile


def source_binding(source_id=None):
    profile = quote_profile(source_id=source_id)
    return profile.source_id, QUOTE_SOURCE_VERSION, profile.validator_binding


SOURCE_BINDING = source_binding()
PRODUCER = 'WU017_SOURCE05_V2'
TIMEZONE_BASIS = 'OWNER_CONFIRMED_BEIJING_TIME_V1'
BEIJING = timezone(timedelta(hours=8), 'Asia/Shanghai')
CATEGORIES = MappingProxyType({'记账式国债':'TREASURY', '地方政府债':'LOCAL_GOVERNMENT',
    '国开债':'CDB', '农发债':'ADBC', '进出口债':'EXIMBANK'})


@dataclass(frozen=True, slots=True)
class DateBindingEvidence:
    request_context_date: date | None
    ui_title_date: date | None
    query_identity: str
    ui_query_identity: str
    response_query_identity: str
    raw_evidence_id: UUID
    raw_sha256: str
    validator_binding: str
    validation_pass: bool
    date_conflict_status: str
    explicit_date_count: int = 1

    def validate(self, candidate, observed_on):
        day = self.request_context_date
        if (type(observed_on) is not date or type(day) is not date or day > observed_on
                or self.explicit_date_count != 1 or type(self.explicit_date_count) is not int
                or type(self.ui_title_date) is not date or self.ui_title_date != day
                or type(self.query_identity) is not str or not 0 < len(self.query_identity) <= 128
                or self.ui_query_identity != self.query_identity or self.response_query_identity != self.query_identity
                or self.raw_evidence_id != candidate.raw_evidence_id or self.raw_sha256 != candidate.raw_sha256
                or self.validator_binding != SOURCE_BINDING[2] or self.validation_pass is not True
                or self.date_conflict_status != 'CONFLICT_FREE' or candidate.request_context_date != day.isoformat()):
            raise ValueError('DATE_BINDING_NOT_ACCEPTED')
        return day

    def payload(self):
        return {k: v.isoformat() if type(v) is date else str(v) if isinstance(v, UUID) else v
                for k, v in asdict(self).items()}


@dataclass(frozen=True, slots=True)
class OwnerTimezonePolicy:
    effective_from: date
    effective_until: date | None
    revoked: bool = False
    version: str = TIMEZONE_BASIS

    def active(self, day):
        return (self.version == TIMEZONE_BASIS and self.revoked is False
            and type(self.effective_from) is date and self.effective_from <= day
            and (self.effective_until is None or type(self.effective_until) is date and day <= self.effective_until))


def exact_number(value, *, positive=False, maximum=MAX_PRICE_PER_100):
    if type(value) is not str or len(value) > 128 or re.fullmatch(r'\d+(?:\.\d+)?', value) is None:
        raise ValueError('INVALID_EXACT_DECIMAL')
    number = Decimal(value)
    if not number.is_finite() or number < 0 or positive and number == 0 or number > maximum:
        raise ValueError('DECIMAL_OUT_OF_TECHNICAL_BOUNDS')
    return decimal_text(number)


@dataclass(frozen=True, slots=True)
class NormalizedSide:
    instrument_code: str
    bond_name: str
    source_bond_type: str
    category: str
    side: str
    price: str
    coupon: str
    remaining_maturity: str
    original_tenor: str
    raw_quote_time: str
    quote_timestamp: str | None
    provenance_json: str
    ytm_value: str | None = None
    ytm_status: str = 'NOT_EVALUATED'
    ytm_reason: str = 'CURRENT_CONVENTIONS_UNPROVEN'
    ytm_origin: str = 'SYSTEM_CALCULATED'

    @property
    def provenance(self):
        return MappingProxyType(json.loads(self.provenance_json))

    def payload(self):
        payload = asdict(self)
        payload['provenance'] = json.loads(payload.pop('provenance_json'))
        return payload


@dataclass(frozen=True, slots=True)
class NormalizedQuotes:
    quote_date: date
    sides: tuple[NormalizedSide, ...]
    exclusions: tuple[tuple[str, str], ...]


def normalize(candidate, *, date_binding, observed_on, timezone_policy=None):
    if (type(candidate) is not ChinaBondQuoteCandidate or type(candidate.rows) is not tuple
            or len(candidate.rows) > 10000 or not isinstance(candidate.raw_evidence_id, UUID)
            or re.fullmatch('[0-9a-f]{64}', candidate.raw_sha256) is None):
        raise ValueError('UNADMITTED_QUOTE_CANDIDATE')
    try:
        candidate_quote_profile(candidate)
    except ValueError:
        raise ValueError('UNADMITTED_QUOTE_CANDIDATE') from None
    require_utc(candidate.captured_at)
    if type(date_binding) is not DateBindingEvidence:
        raise ValueError('TYPED_DATE_BINDING_REQUIRED')
    day = date_binding.validate(candidate, observed_on)
    if day > candidate.captured_at.astimezone(BEIJING).date():
        raise ValueError('FUTURE_QUOTE_DATE')
    sides, exclusions, seen = [], [], set()
    for row in candidate.rows:
        if type(row) is not ChinaBondQuoteRowCandidate or row.raw_row_quote_date is not None:
            raise ValueError('INVALID_NORMALIZED_ROW')
        validate_code(row.bond_code)
        if row.bond_code in seen:
            raise ValueError('DUPLICATE_INSTRUMENT_IN_RESULT_SET')
        seen.add(row.bond_code)
        for value in (row.bond_name, row.bond_type, row.remaining_maturity, row.original_tenor, row.raw_quote_time):
            if type(value) is not str or len(value) > 256:
                raise ValueError('INVALID_BOUNDED_OBSERVED_FIELD')
        category = CATEGORIES.get(row.bond_type)
        if category is None:
            exclusions.append((row.bond_code, 'BOND002_OUT_OF_SCOPE'))
            continue
        if not row.bond_name:
            raise ValueError('MISSING_INSTRUMENT_NAME')
        coupon = exact_number(row.coupon_rate, maximum=Decimal('100'))
        stamp = None
        active_policy = type(timezone_policy) is OwnerTimezonePolicy and timezone_policy.active(day)
        if active_policy and re.fullmatch(r'\d{2}:\d{2}:\d{2}', row.raw_quote_time):
            try:
                stamp = datetime.combine(day, time.fromisoformat(row.raw_quote_time), BEIJING).isoformat()
            except ValueError:
                pass
        for side, value in (('CLIENT_BUY', row.client_buy_full_price), ('CLIENT_SELL', row.client_sell_full_price)):
            if value is None or value == '':
                continue
            price = exact_number(value, positive=True)
            provenance = {name: 'SOURCE_OBSERVED' for name in ('instrument_code', 'bond_name',
                'source_bond_type', 'coupon', 'remaining_maturity', 'price', 'original_tenor', 'raw_quote_time')}
            provenance.update(category='REVIEWED_SOURCE_BOND_TYPE_MAPPING',
                price_basis='PUBLISHED_SOURCE05_BUSINESS_SEMANTICS_DIRTY',
                currency='PUBLISHED_SOURCE05_BUSINESS_SEMANTICS_CNY',
                face_unit='PUBLISHED_SOURCE05_BUSINESS_SEMANTICS_PER_100',
                quote_date='VALIDATED_RESULT_SET_CONTEXT', row_source_quotation_date=None,
                timezone='Asia/Shanghai', timezone_basis=TIMEZONE_BASIS if active_policy else None,
                timestamp_status='EVALUATED' if stamp else 'NOT_EVALUATED',
                official_source_timezone_claim=False, ytm_origin='SYSTEM_CALCULATED',
                suspension_semantics='UNKNOWN_UNLESS_SOURCE_EXPLICIT')
            sides.append(NormalizedSide(row.bond_code, row.bond_name, row.bond_type, category, side, price,
                coupon, row.remaining_maturity, row.original_tenor, row.raw_quote_time, stamp,
                json.dumps(provenance,sort_keys=True,separators=(',',':'))))
    return NormalizedQuotes(day, tuple(sides), tuple(exclusions))


# This boundary can exercise a complete, explicitly accepted synthetic contract.
# Production WU018 dated listings cannot construct this role; the publisher calls
# calculation_readiness and never accepts a caller-supplied calculation contract.
MANDATORY_INPUTS = ('maturity_date', 'coupon_schedule', 'principal_schedule', 'face_amount', 'currency',
    'day_count', 'yield_compounding', 'yield_frequency', 'settlement_convention', 'settlement_days',
    'payment_calendar', 'business_day_convention', 'ex_coupon', 'include_settlement_date_flows',
    'issue_accrual_date', 'irregular_reference_periods', 'current_contract_effectivity', 'accepted_conventions_revision')


@dataclass(frozen=True, slots=True)
class ExactCalculationContract:
    instrument_code: str
    calculation_input: BondCalculationInput
    convention_version: str
    accepted_fields: frozenset[str]
    current_contract_effectivity: str
    principal_schedule: tuple[tuple[date, Decimal], ...]
    settlement_quote_date: date
    settlement_convention: str


def evaluate_ytm(side, quote_date, contract, *, calculated_at):
    require_utc(calculated_at)
    result = dict(value=None, status='NOT_EVALUATED', reason='CURRENT_CONVENTIONS_UNPROVEN',
        origin='SYSTEM_CALCULATED', contract_revision_id=None, convention_version=None, calculated_at=None,
        input_hash=None, input_manifest=None)
    if contract is None:
        return result
    if type(contract) is not ExactCalculationContract or contract.instrument_code != side.instrument_code:
        raise ValueError('WRONG_INSTRUMENT_CALCULATION_CONTRACT')
    if type(contract.accepted_fields) is not frozenset or contract.accepted_fields-set(MANDATORY_INPUTS):
        result['reason'] = 'INCOMPLETE_OR_UNSUPPORTED_CONTRACT'
        return result
    for field in MANDATORY_INPUTS:
        if field not in contract.accepted_fields:
            result['reason'] = 'MISSING_' + field.upper()
            return result
    template = contract.calculation_input
    if (type(template) is not BondCalculationInput or not contract.convention_version
            or contract.current_contract_effectivity != 'ACCEPTED_CURRENT'
            or template.terms.schedule_dates is None or template.terms.currency != 'CNY'
            or template.evaluation_date != quote_date or contract.settlement_quote_date != quote_date
            or contract.settlement_convention != 'ACCEPTED_EXPLICIT_SETTLEMENT_DATE'
            or template.settlement_date < quote_date
            or contract.principal_schedule != ((template.terms.maturity_date, template.terms.redemption_per_100),)):
        result['reason'] = 'INCOMPLETE_OR_UNSUPPORTED_CONTRACT'
        return result
    try:
        expected_settlement = _py_date(_calendar(template.conventions.payment_calendar).advance(
            _ql_date(quote_date),template.conventions.settlement_days,ql.Days,
            _business_day(template.conventions.business_day_convention)))
        if template.settlement_date != expected_settlement:
            result['reason'] = 'SETTLEMENT_CONVENTION_MISMATCH'
            return result
        value_input = BondCalculationInput(template.face_amount, template.terms, template.conventions,
            BondQuote(QuoteSide(side.side), PriceBasis.DIRTY, Decimal(side.price), PRICE_UNIT_PER_100, None, quote_date),
            template.settlement_date, quote_date, template.conventions_revision_ref)
        result.update(contract_revision_id=str(template.conventions_revision_ref.id),
            convention_version=contract.convention_version, input_hash=value_input.input_hash,
            input_manifest=value_input.canonical_manifest)
        value = solve_ytm(value_input, Decimal(side.price))
        if not isinstance(value, Decimal) or not value.is_finite():
            raise ValueError('INVALID_SOLVER_RESULT')
        result.update(value=str(value), status='CALCULATED', reason='', calculated_at=calculated_at.isoformat())
    except Exception:
        result.update(value=None, status='NOT_EVALUATED', reason='SOLVER_FAILED', calculated_at=None)
    return result
