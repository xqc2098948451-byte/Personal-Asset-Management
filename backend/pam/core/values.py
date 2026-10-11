"""Exact signed-64-bit values and explicit business dates, independent of Decimal context."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1
MAX_SCALE = 18
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
DECIMAL_TEXT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")


def require_identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid identifier.")
    return value


def require_utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("A UTC aware datetime is required.")
    return value


def utc_now():
    return datetime.now(timezone.utc)


def utc_text(value):
    return require_utc(value).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ValueUnit:
    """Currency scales explicitly use minor units; other scales are schema-supplied, 0..18."""

    kind: str
    scale: int
    currency_code: str | None = None

    def __post_init__(self):
        require_identifier(self.kind)
        if self.kind == "percent":
            raise ValueError("Rates are stored as fraction, not percent.")
        if type(self.scale) is not int or not 0 <= self.scale <= MAX_SCALE:
            raise ValueError("Invalid scale.")
        if self.kind == "currency":
            if not isinstance(self.currency_code, str) or not re.fullmatch(r"[A-Z]{3}", self.currency_code):
                raise ValueError("Explicit currency code is required.")
        elif self.currency_code is not None:
            raise ValueError("Currency metadata belongs to currency units.")

    @classmethod
    def currency(cls, code, *, minor_unit_scale):
        return cls("currency", minor_unit_scale, code)

    @classmethod
    def fraction(cls, scale):
        return cls("fraction", scale)


@dataclass(frozen=True)
class DecimalValue:
    value: Decimal
    unit: ValueUnit

    def __post_init__(self):
        if not isinstance(self.unit, ValueUnit):
            raise TypeError("Typed unit is required.")
        raw = self.value
        if isinstance(raw, str):
            if len(raw) > 256 or not DECIMAL_TEXT.fullmatch(raw):
                raise ValueError("Invalid decimal string.")
            raw = Decimal(raw)
        elif type(raw) is int:
            raw = Decimal(raw)
        elif not isinstance(raw, Decimal):
            raise TypeError("Use Decimal, integer or strict decimal text; floats are prohibited.")
        if not raw.is_finite():
            raise ValueError("Non-finite value.")
        object.__setattr__(self, "value", raw)
        # Validate exact scale and bounds at the value boundary, never round implicitly.
        self.to_scaled()

    def to_scaled(self):
        sign, digits, exponent = self.value.as_tuple()
        if not any(digits):
            return ScaledInteger(0, self.unit)
        shift = exponent + self.unit.scale
        if shift < 0:
            discarded = -shift
            if discarded >= len(digits) or any(digits[-discarded:]):
                raise ValueError("Excess precision; rounding is not authorized.")
            digits = digits[:-discarded]
            shift = 0
        if len(digits) + shift > 19:
            raise ValueError("Scaled integer overflow.")
        coefficient = int("".join(str(digit) for digit in digits))
        integer = coefficient * 10**shift
        return ScaledInteger(-integer if sign else integer, self.unit)

    @property
    def canonical(self):
        integer = self.to_scaled().integer
        if integer == 0:
            return "0"
        text = format(self.to_scaled().to_decimal_unchecked(), "f")
        return text.rstrip("0").rstrip(".") if "." in text else text

    def require_unit(self, expected):
        if self.unit != expected:
            raise ValueError("Unit mismatch.")
        return self


@dataclass(frozen=True)
class ScaledInteger:
    integer: int
    unit: ValueUnit

    def __post_init__(self):
        if type(self.integer) is not int or not isinstance(self.unit, ValueUnit):
            raise TypeError("Typed integer and unit are required.")
        if not INT64_MIN <= self.integer <= INT64_MAX:
            raise ValueError("Scaled integer overflow.")

    def to_decimal_unchecked(self):
        return Decimal((int(self.integer < 0), tuple(int(c) for c in str(abs(self.integer))), -self.unit.scale))

    def to_decimal(self):
        return DecimalValue(self.to_decimal_unchecked(), self.unit)


@dataclass(frozen=True)
class BusinessDate:
    as_of_date: date
    calendar_id: str | None = None
    source_timezone: str | None = None

    def __post_init__(self):
        if type(self.as_of_date) is not date:
            raise TypeError("BusinessDate requires an explicit date, never a timestamp.")
        if self.calendar_id is not None:
            require_identifier(self.calendar_id)
        if self.source_timezone is not None:
            if not isinstance(self.source_timezone, str):
                raise ValueError("Invalid source timezone.")
            try:
                ZoneInfo(self.source_timezone)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Invalid source timezone.") from exc

    def to_dict(self):
        return {"as_of_date": self.as_of_date.isoformat(), "calendar_id": self.calendar_id,
                "source_timezone": self.source_timezone}
