"""Versioned, category-specific market inputs; dates never derive from a fetch."""
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
import json
import re

from pam.core.values import DecimalValue, ValueUnit


CLASSIFICATION = {"account_history": "A", "strategy": "A", "audit": "A", "history": "A",
    "nav": "B", "fx": "B", "quote": "B", "index": "B", "gold": "B", "constraint": "B",
    "metadata_status": "B", "universe": "B", "instrument_identity": "C", "bond_contract": "C",
    "convention": "C", "source": "C", "calendar": "C"}


def classify(kind):
    try:
        return CLASSIFICATION[kind]
    except KeyError:
        raise ValueError("Unknown retention classification.") from None


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def positive(value):
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError("A positive finite Decimal is required.")
    decimal_text(value)


def decimal_text(value):
    """Use the existing exact int64/scale≤18 boundary; no context rounding or guessed unit scale."""
    if not isinstance(value, Decimal) or not value.is_finite() or len(str(value)) > 256:
        raise ValueError("Invalid public decimal.")
    _, digits, exponent = value.as_tuple()
    while len(digits) > 1 and digits[-1] == 0:
        digits, exponent = digits[:-1], exponent + 1
    return DecimalValue(value, ValueUnit("public_decimal", max(0, -exponent))).canonical


def currency(value):
    if not isinstance(value, str) or re.fullmatch("[A-Z]{3}", value) is None:
        raise ValueError("Explicit ISO currency is required.")


@dataclass(frozen=True)
class SemanticKey:
    kind: str
    fields: tuple[str, ...]

    def __post_init__(self):
        classify(self.kind)
        if not self.fields or any(not isinstance(s, str) or not s or len(s) > 128 for s in self.fields):
            raise ValueError("Incomplete semantic key.")
        expected = {"nav": 4, "fx": 4, "quote": 5, "index": 3, "gold": 3, "constraint": 5}
        if self.kind not in expected or len(self.fields) != expected[self.kind]:
            raise ValueError("Unknown or incomplete semantic schema.")

    def serialize(self):
        return canonical([self.kind, *self.fields])

    @classmethod
    def deserialize(cls, text):
        try:
            values = json.loads(text)
            if not isinstance(values, list) or len(values) < 2:
                raise ValueError()
            key = cls(values[0], tuple(values[1:]))
            if key.serialize() != text:
                raise ValueError()
            return key
        except (ValueError, TypeError):
            raise ValueError("Unknown semantic scope.") from None


class TypedInput:
    kind: str

    def validate(self, observed_on):
        if type(self.as_of_date) is not date or type(observed_on) is not date or self.as_of_date > observed_on:
            raise ValueError("Explicit non-future business date is required.")
        self.semantic_key()
        for name, value in asdict(self).items():
            if isinstance(value, Decimal):
                decimal_text(value)

    def payload(self):
        return {name: decimal_text(value) if isinstance(value, Decimal) else str(value) if isinstance(value, date) else value
                for name, value in asdict(self).items()}


@dataclass(frozen=True)
class NAV(TypedInput):
    instrument: str
    share_class: str
    currency: str
    as_of_date: date
    unit_nav: Decimal
    cumulative_nav: Decimal | None = None
    kind = "nav"

    def semantic_key(self):
        currency(self.currency)
        positive(self.unit_nav)
        if self.cumulative_nav is not None:
            positive(self.cumulative_nav)
        return SemanticKey(self.kind, (self.instrument, self.share_class, self.currency, "UNIT_NAV"))


@dataclass(frozen=True)
class FX(TypedInput):
    base: str
    counter: str
    as_of_date: date
    rate: Decimal
    quoted_unit: Decimal
    reference_type: str
    published_at: str | None = None
    source_url: str | None = None
    kind = "fx"

    def semantic_key(self):
        currency(self.base)
        currency(self.counter)
        positive(self.rate)
        positive(self.quoted_unit)
        if self.base == self.counter:
            raise ValueError("FX pair must be explicit and distinct.")
        if self.published_at is not None or self.source_url is not None:
            from .fx_rates import SOURCE_URL, publication_date

            if (self.source_url != SOURCE_URL or (self.base, self.counter, self.quoted_unit, self.reference_type)
                    != ("USD", "CNY", Decimal(1), "CENTRAL_PARITY")
                    or publication_date(self.published_at) != self.as_of_date):
                raise ValueError("Invalid CFETS publication identity.")
        return SemanticKey(self.kind, (self.base, self.counter, decimal_text(self.quoted_unit), self.reference_type))

    def payload(self):
        payload = super().payload()
        if self.published_at is None and self.source_url is None:
            del payload["published_at"], payload["source_url"]
        return payload


@dataclass(frozen=True)
class Index(TypedInput):
    instrument: str
    variant: str
    currency: str
    as_of_date: date
    value: Decimal
    kind = "index"

    def semantic_key(self):
        currency(self.currency)
        positive(self.value)
        if self.variant not in {"PRICE", "TOTAL_RETURN", "NET_TOTAL_RETURN"}:
            raise ValueError("Unknown index variant.")
        return SemanticKey(self.kind, (self.instrument, self.variant, self.currency))


@dataclass(frozen=True)
class Gold(TypedInput):
    instrument: str
    currency: str
    unit: str
    as_of_date: date
    value: Decimal
    kind = "gold"

    def semantic_key(self):
        currency(self.currency)
        positive(self.value)
        return SemanticKey(self.kind, (self.instrument, self.currency, self.unit))


@dataclass(frozen=True)
class Quote(TypedInput):
    instrument: str
    side: str
    basis: str
    currency: str
    face_unit: Decimal
    as_of_date: date
    price: Decimal | None
    yield_fraction: Decimal | None = None
    kind = "quote"

    def semantic_key(self):
        currency(self.currency)
        positive(self.face_unit)
        if self.price is not None:
            positive(self.price)
        if self.side not in {"CLIENT_BUY", "CLIENT_SELL"} or self.basis not in {"CLEAN", "DIRTY"}:
            raise ValueError("Explicit quote side and price basis are required.")
        return SemanticKey(self.kind, (self.instrument, self.side, self.basis, self.currency, decimal_text(self.face_unit)))


@dataclass(frozen=True)
class Constraint(TypedInput):
    instrument: str
    share_class: str
    channel: str
    scope: str
    currency: str
    as_of_date: date
    status: str
    limit: Decimal | None
    kind = "constraint"

    def semantic_key(self):
        currency(self.currency)
        if self.status not in {"OPEN", "LIMITED", "SUSPENDED", "UNKNOWN"}:
            raise ValueError("Unknown purchase constraint.")
        if self.limit is not None:
            positive(self.limit)
        if self.status == "LIMITED" and self.limit is None:
            raise ValueError("Limited constraint needs a declared limit.")
        return SemanticKey(self.kind, (self.instrument, self.share_class, self.channel, self.scope, self.currency))


TYPES = {t.kind: t for t in (NAV, FX, Index, Gold, Quote, Constraint)}


def from_payload(kind, payload):
    if kind not in TYPES:
        raise ValueError("Unknown typed observation schema.")
    values = dict(payload)
    try:
        values["as_of_date"] = date.fromisoformat(values["as_of_date"])
    except (KeyError, TypeError):
        raise ValueError("Typed parser result requires a business date.") from None
    for key in {"unit_nav", "cumulative_nav", "rate", "quoted_unit", "value", "face_unit", "price", "yield_fraction", "limit"} & values.keys():
        if values[key] is not None:
            values[key] = Decimal(values[key])
    return TYPES[kind](**values)
