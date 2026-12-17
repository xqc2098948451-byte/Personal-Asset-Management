"""Statement Draft v1. Only structured, pseudonymous values cross this boundary."""
from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal, localcontext
import re


SCHEMA_VERSION = 'statement-draft-v1'
CHANNEL = frozenset({'PDF_UPLOAD', 'EML_ATTACHMENT', 'WECHAT_DOWNLOAD'})
CUSTODY = frozenset({'CUSTODY_TRANSFER_IN', 'CUSTODY_TRANSFER_OUT'})
CANONICAL_TX_TYPE = CUSTODY | {'PURCHASE', 'DCA_PURCHASE', 'REDEMPTION', 'DIVIDEND_REINVEST',
                                'CASH_DIVIDEND', 'UNSUPPORTED'}
AMOUNT_BASIS = frozenset({'GROSS', 'NET', 'ZERO_AMOUNT', 'UNKNOWN'})
CONFIRM_STATUS = frozenset({'CONFIRMED', 'FAILED', 'PENDING', 'UNKNOWN'})
DIVIDEND_MODE = frozenset({'REINVEST', 'CASH', 'UNKNOWN'})


def _match(pattern, value, code):
    if type(value) is not str or not re.fullmatch(pattern, value):
        raise ValueError(code)
    return value


def _choice(value, choices):
    if type(value) is not str or value not in choices:
        raise ValueError('INVALID_ENUM')


def validate_decimal_string(value: str) -> Decimal:
    return Decimal(_match(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?', value, 'INVALID_DECIMAL'))


def _unsigned(*values):
    for value in values:
        if validate_decimal_string(value).is_signed():
            raise ValueError('NEGATIVE_QUANTITY')


def validate_date(value: str) -> date:
    _match(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value, 'INVALID_DATE')
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError('INVALID_DATE') from None


def validate_account_alias(value: str) -> str:
    return _match(r'ACCT_[A-Z0-9_]{1,32}', value, 'INVALID_ACCOUNT_ALIAS')


def validate_source(channel, digest):
    _choice(channel, CHANNEL)
    _match(r'[a-fA-F0-9]{64}', digest, 'INVALID_DIGEST')


def validate_parser_identity(company_id, parser_id, parser_version):
    for value in (company_id, parser_id):
        _match(r'[a-z][a-z0-9_]{0,47}', value, 'INVALID_PARSER_ID')
    _match(r'v?[0-9]{1,4}(?:\.[0-9]{1,4}){0,2}', parser_version, 'INVALID_VERSION')


def exact_sum(values) -> Decimal:
    """Allow all integer and fractional places, plus possible carries."""
    numbers = tuple(values)
    if not numbers:
        return Decimal(0)
    integer = max(0, max(n.adjusted() for n in numbers) + 1)
    scale = max(0, -min(n.as_tuple().exponent for n in numbers))
    with localcontext() as ctx:
        ctx.prec = integer + scale + len(str(len(numbers)))
        return sum(numbers, Decimal(0))


def _record(cls, value):
    if type(value) is cls:
        return value
    if type(value) is not dict or not value.keys() <= {f.name for f in fields(cls)}:
        raise ValueError('INVALID_FIELDS')
    try:
        return cls(**value)
    except TypeError:
        raise ValueError('INVALID_FIELDS') from None


def _rows(cls, values):
    if type(values) not in (tuple, list):
        raise ValueError('INVALID_ROWS')
    return tuple(_record(cls, row) for row in values)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Position:
    normalized_fund_key: str
    sales_agency: str

    def __post_init__(self):
        _match(r'(?:[0-9]{6}|FUND_[A-Z0-9_]{1,32})', self.normalized_fund_key, 'INVALID_FUND')
        _match(r'AGENCY_[A-Z0-9_]{1,32}', self.sales_agency, 'INVALID_AGENCY')


@dataclass(frozen=True, slots=True, kw_only=True)
class Holding(_Position):
    shares: str
    market_value: str
    unit_nav: str | None = None
    nav_date: str | None = None

    def __post_init__(self):
        _Position.__post_init__(self)
        _unsigned(self.shares, self.market_value)
        if self.unit_nav is not None:
            _unsigned(self.unit_nav)
        if self.nav_date is not None:
            validate_date(self.nav_date)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReportedTotals:
    market_value: str
    shares: str | None = None

    def __post_init__(self):
        _unsigned(self.market_value)
        if self.shares is not None:
            _unsigned(self.shares)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Movement(_Position):
    confirmation_date: str
    confirm_status: str
    confirmed_shares: str
    amount: str
    external_cashflow_effect: bool = False

    def __post_init__(self):
        _Position.__post_init__(self)
        validate_date(self.confirmation_date)
        _choice(self.confirm_status, CONFIRM_STATUS)
        _unsigned(self.confirmed_shares, self.amount)
        if type(self.external_cashflow_effect) is not bool:
            raise ValueError('INVALID_CASHFLOW_FLAG')


@dataclass(frozen=True, slots=True, kw_only=True)
class Transaction(_Movement):
    tx_type: str
    fee: str
    amount_basis: str
    unit_nav: str | None = None
    pairing_status: str | None = None
    pair_id: int | None = None

    def __post_init__(self):
        _Movement.__post_init__(self)
        _choice(self.tx_type, CANONICAL_TX_TYPE)
        _choice(self.amount_basis, AMOUNT_BASIS)
        _unsigned(self.fee)
        if self.unit_nav is not None:
            _unsigned(self.unit_nav)
        if self.amount_basis == 'ZERO_AMOUNT' and Decimal(self.amount):
            raise ValueError('NONZERO_AMOUNT')
        if self.tx_type == 'DIVIDEND_REINVEST' or (self.tx_type in CUSTODY and not Decimal(self.amount)):
            object.__setattr__(self, 'external_cashflow_effect', False)
        if self.pairing_status is not None:
            _choice(self.pairing_status, ('PENDING_PAIRING', 'PAIRED'))
            if self.tx_type not in CUSTODY:
                raise ValueError('INVALID_PAIRING')
        if self.pairing_status == 'PAIRED':
            if type(self.pair_id) is not int or self.pair_id < 1 or self.confirm_status != 'CONFIRMED':
                raise ValueError('INVALID_PAIRING')
            object.__setattr__(self, 'external_cashflow_effect', False)
        elif self.pair_id is not None:
            raise ValueError('INVALID_PAIRING')


@dataclass(frozen=True, slots=True, kw_only=True)
class Dividend(_Movement):
    mode: str

    def __post_init__(self):
        _Movement.__post_init__(self)
        _choice(self.mode, DIVIDEND_MODE)
        if self.mode == 'REINVEST':
            object.__setattr__(self, 'external_cashflow_effect', False)


@dataclass(frozen=True, slots=True)
class ParseWarning:
    code: str
    field: str
    computed: str | None = None
    reported: str | None = None

    def __post_init__(self):
        if self.code == 'UNMAPPED_FUND_CODE':
            _match(r'FUND_EXT_[0-9A-F]{16}', self.field, 'INVALID_FUND')
            if self.computed is not None or self.reported is not None:
                raise ValueError('INVALID_WARNINGS')
            return
        _choice(self.code, ('TOTAL_MISMATCH',))
        _choice(self.field, ('shares', 'market_value'))
        _unsigned(self.computed, self.reported)


@dataclass(frozen=True, slots=True, kw_only=True)
class StatementDraft:
    schema_version: str
    company_id: str
    parser_id: str
    parser_version: str
    channel: str
    source_digest: str
    account_alias: str
    period_start: str
    period_end: str
    holdings_snapshot: tuple[Holding, ...]
    reported_totals: ReportedTotals | None
    transactions: tuple[Transaction, ...]
    dividends: tuple[Dividend, ...]
    warnings: tuple[ParseWarning, ...] = ()

    def __post_init__(self):
        _choice(self.schema_version, (SCHEMA_VERSION,))
        validate_parser_identity(self.company_id, self.parser_id, self.parser_version)
        validate_source(self.channel, self.source_digest)
        validate_account_alias(self.account_alias)
        if validate_date(self.period_start) > validate_date(self.period_end):
            raise ValueError('INVALID_PERIOD')
        totals = _record(ReportedTotals, self.reported_totals) if self.reported_totals is not None else None
        object.__setattr__(self, 'reported_totals', totals)
        for name, cls in (('holdings_snapshot', Holding), ('transactions', Transaction), ('dividends', Dividend)):
            object.__setattr__(self, name, _rows(cls, getattr(self, name)))
        warnings = []
        for name in ('shares', 'market_value'):
            reported = getattr(totals, name, None)
            if reported is None:
                continue
            actual = exact_sum(Decimal(getattr(row, name)) for row in self.holdings_snapshot)
            if actual != Decimal(reported):
                warnings.append(ParseWarning('TOTAL_MISMATCH', name, format(actual, 'f'), reported))
        unmapped = {r.normalized_fund_key for r in (*self.transactions, *self.dividends)
                    if re.fullmatch(r'FUND_EXT_[0-9A-F]{16}', r.normalized_fund_key)}
        warnings.extend(ParseWarning('UNMAPPED_FUND_CODE', key) for key in sorted(unmapped))
        supplied = _rows(ParseWarning, self.warnings)
        if supplied and supplied != tuple(warnings):
            raise ValueError('INVALID_WARNINGS')
        object.__setattr__(self, 'warnings', tuple(warnings))


def validate_statement_draft(value: dict | StatementDraft) -> StatementDraft:
    return _record(StatementDraft, value)
