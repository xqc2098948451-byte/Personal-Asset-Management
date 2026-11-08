"""Immutable inputs/results, canonical identities and fixed Decimal conventions."""

from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime
from decimal import (Context, Decimal, DecimalException, DivisionByZero, InvalidOperation,
                     Overflow, Underflow, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext)
from enum import StrEnum
import hashlib
import json
from collections.abc import Mapping

from pam.core.references import EntityRef, RevisionRef, SourceRef
from pam.core.values import require_utc

MAX_REFERENCES = 1024
MAX_PROVENANCE_REFERENCES = 4096
MAX_POINTS = 10000
MAX_TREE_DEPTH = 16
MAX_TREE_NODES = 100000
MAX_CONTAINER_ITEMS = 10000
MAX_TEXT = 4096
MAX_YEARS = 400
PRECISION = 50
YEAR_DAYS = Decimal("365.25")
CNY_QUANTUM = Decimal("0.01")


class EvaluationState(StrEnum):
    EVALUATED = "EVALUATED"
    NOT_EVALUATED = "NOT_EVALUATED"


class Reason(StrEnum):
    NAV_MISSING = "NAV_MISSING"
    NAV_UNRELIABLE = "NAV_UNRELIABLE"
    NAV_DATE_MISSING = "NAV_DATE_MISSING"
    COST_MISSING = "COST_MISSING"
    COST_ZERO = "COST_ZERO"
    COST_BASIS_UNRESOLVED = "COST_BASIS_UNRESOLVED"
    AMBIGUOUS_CASHFLOWS = "AMBIGUOUS_CASHFLOWS"
    FX_MISSING = "FX_MISSING"
    FX_UNRELIABLE = "FX_UNRELIABLE"
    FX_PAIR_MISMATCH = "FX_PAIR_MISMATCH"
    FX_UNIT_MISMATCH = "FX_UNIT_MISMATCH"
    FX_DATE_MISSING = "FX_DATE_MISSING"
    FX_REFERENCE_MISSING = "FX_REFERENCE_MISSING"
    INPUT_AFTER_VALUATION = "INPUT_AFTER_VALUATION"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    INPUT_UNRELIABLE = "INPUT_UNRELIABLE"
    INPUT_MISSING = "INPUT_MISSING"
    NUMERIC_RANGE = "NUMERIC_RANGE"
    NEGATIVE_NET_ASSET_PATH = "NEGATIVE_NET_ASSET_PATH"
    IN_TRANSIT_UNRESOLVED = "IN_TRANSIT_UNRESOLVED"
    IN_TRANSIT_OWNER_MISSING = "IN_TRANSIT_OWNER_MISSING"
    IN_TRANSIT_OWNER_CONFLICT = "IN_TRANSIT_OWNER_CONFLICT"
    IN_TRANSIT_NOT_REPRESENTED = "IN_TRANSIT_NOT_REPRESENTED"
    DUPLICATE_COMPONENT = "DUPLICATE_COMPONENT"
    EQUITY_BUCKET_MISSING = "EQUITY_BUCKET_MISSING"
    ZERO_STRATEGIC_BASE = "ZERO_STRATEGIC_BASE"
    ZERO_EQUITY_BASE = "ZERO_EQUITY_BASE"
    TARGET_MISSING = "TARGET_MISSING"
    TARGET_NONPOSITIVE = "TARGET_NONPOSITIVE"
    EXPENSE_MISSING = "EXPENSE_MISSING"
    EXPENSE_NONPOSITIVE = "EXPENSE_NONPOSITIVE"
    GOAL_DISABLED = "GOAL_DISABLED"
    RETURN_MISSING = "RETURN_MISSING"
    CONTRIBUTION_MISSING = "CONTRIBUTION_MISSING"
    TIME_MISSING = "TIME_MISSING"
    TIME_CONFLICT = "TIME_CONFLICT"
    SERIES_UNRELIABLE = "SERIES_UNRELIABLE"
    HISTORY_INCOMPLETE = "HISTORY_INCOMPLETE"
    ADJUSTMENT_UNKNOWN = "ADJUSTMENT_UNKNOWN"
    WINDOW_INCOMPLETE = "WINDOW_INCOMPLETE"
    DUPLICATE_SERIES_DATE = "DUPLICATE_SERIES_DATE"
    INVALID_SERIES_VALUE = "INVALID_SERIES_VALUE"
    INELIGIBLE_SERIES = "INELIGIBLE_SERIES"


def require_date(value):
    if type(value) is not date:
        raise TypeError("Explicit calendar date required.")
    return value


def require_bool(value):
    if type(value) is not bool:
        raise TypeError("Explicit boolean required.")
    return value


def require_decimal(value, *, calculated=False):
    if not isinstance(value, Decimal):
        raise TypeError("Decimal required; float conversion is prohibited.")
    if not value.is_finite():
        raise ValueError("Non-finite Decimal.")
    _, digits, exponent = value.as_tuple()
    max_digits, limit = (PRECISION, 100) if calculated else (28, 24)
    if len(digits) > max_digits or not -limit <= exponent <= limit or (value and abs(value.adjusted()) > limit):
        raise ValueError("Decimal exceeds technical precision/exponent contract.")
    return value


def nonnegative(value):
    require_decimal(value)
    if value < 0:
        raise ValueError("Nonnegative Decimal required.")
    return value


def arithmetic():
    # A NEW Context ignores ambient precision, rounding, exponent bounds and traps.
    return localcontext(_decimal_context(PRECISION, ROUND_HALF_EVEN))


def _decimal_context(precision, rounding):
    return Context(prec=precision, rounding=rounding, Emin=-100, Emax=100,
                   capitals=1, clamp=0, flags=[], traps=[InvalidOperation, DivisionByZero, Overflow, Underflow])


def evaluate_decimal(operation):
    """Bounded arithmetic failure is unknown, never a fabricated zero."""
    try:
        with arithmetic():
            value = operation()
        require_decimal(value, calculated=True)
        return value, None
    except (DecimalException, ValueError):
        return None, Reason.NUMERIC_RANGE


def display_cny(value):
    require_decimal(value, calculated=True)
    # 128 digits cover the accepted adjusted exponent (100) plus CNY cents.
    # This display context does not change the internal 50-digit calculation.
    with localcontext(_decimal_context(128, ROUND_HALF_UP)):
        return value.quantize(CNY_QUANTUM, rounding=ROUND_HALF_UP)


def canonical_json(value):
    """Bounded canonical JSON. Sets are unordered, sequences ordered, Decimal tagged.

    Reserved '$' keys prevent a plain mapping from impersonating a tagged value.
    Dataclasses are traversed without asdict/deepcopy, so bounds apply before work.
    """
    nodes = 0

    def encode(item, depth):
        nonlocal nodes
        nodes += 1
        if nodes > MAX_TREE_NODES or depth > MAX_TREE_DEPTH:
            raise ValueError("Canonical input exceeds node/depth bound.")
        if item is None or type(item) is bool:
            return item
        if isinstance(item, StrEnum):
            return item.value
        if type(item) is int:
            if abs(item).bit_length() > 128:
                raise ValueError("Integer exceeds technical bound.")
            return item
        if isinstance(item, Decimal):
            require_decimal(item, calculated=True)
            text = format(item, "f") if item else "0"
            if "." in text:
                text = text.rstrip("0").rstrip(".")
            return {"$decimal": text}
        if isinstance(item, str):
            if len(item) > MAX_TEXT:
                raise ValueError("Text exceeds technical bound.")
            return item
        if isinstance(item, EntityRef):
            return {"$ref": item.to_dict()}
        if isinstance(item, datetime):
            return {"$utc": require_utc(item).isoformat().replace("+00:00", "Z")}
        if type(item) is date:
            return {"$date": item.isoformat()}
        if is_dataclass(item) and not isinstance(item, type):
            return {f.name: encode(getattr(item, f.name), depth + 1) for f in fields(item)}
        if isinstance(item, Mapping):
            if len(item) > MAX_CONTAINER_ITEMS:
                raise ValueError("Mapping exceeds technical bound.")
            if any(not isinstance(k, str) or k.startswith("$") or len(k) > MAX_TEXT for k in item):
                raise ValueError("Canonical mapping keys must be bounded nonreserved text.")
            return {k: encode(v, depth + 1) for k, v in sorted(item.items())}
        if isinstance(item, (tuple, list, frozenset, set)):
            if len(item) > MAX_CONTAINER_ITEMS:
                raise ValueError("Sequence exceeds technical bound.")
            values = [encode(v, depth + 1) for v in item]
            if isinstance(item, (set, frozenset)):
                values.sort(key=lambda v: json.dumps(v, sort_keys=True, separators=(",", ":")))
                return {"$set": values}
            return values
        raise TypeError("Unsupported canonical input type.")

    return json.dumps(encode(value, 0), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def digest(manifest):
    return hashlib.sha256(manifest.encode("ascii")).hexdigest()


def ordered_refs(refs, *, limit=MAX_REFERENCES):
    if not isinstance(refs, tuple) or len(refs) > limit:
        raise ValueError("References must be a bounded immutable tuple.")
    if any(not isinstance(r, EntityRef) for r in refs):
        raise TypeError("Typed references required.")
    identities = {}
    for ref in refs:
        identity = (ref.entity_type, ref.id)
        if identity in identities and identities[identity] != ref.version:
            raise ValueError("Contradictory versions for one immutable reference identity.")
        identities[identity] = ref.version
    return tuple(sorted(set(refs), key=lambda r: (r.entity_type, str(r.id), r.version or 0)))


@dataclass(frozen=True)
class TechnicalConventions:
    fractional_year: str = "ACT_365_25"
    age_anniversary: str = "CALENDAR_ANNIVERSARY_FEB28"
    contribution_timing: str = "YEAR_END_CONTINUOUS_APPROXIMATION"
    calculation_precision: int = PRECISION
    calculation_rounding: str = "ROUND_HALF_EVEN"
    cny_display_scale: int = 2
    cny_display_rounding: str = "ROUND_HALF_UP"
    reporting_currency: str = "CNY"
    numeric_contract: str = "INPUT_28_DIGITS_EXP24_OUTPUT_50_DIGITS_EXP100"

    def __post_init__(self):
        expected = ("ACT_365_25", "CALENDAR_ANNIVERSARY_FEB28", "YEAR_END_CONTINUOUS_APPROXIMATION",
                    PRECISION, "ROUND_HALF_EVEN", 2, "ROUND_HALF_UP", "CNY",
                    "INPUT_28_DIGITS_EXP24_OUTPUT_50_DIGITS_EXP100")
        if tuple(getattr(self, f.name) for f in fields(self)) != expected:
            raise ValueError("Unsupported calculator conventions.")


@dataclass(frozen=True)
class CalculationContext:
    strategy_version_ref: EntityRef
    account_revision_refs: tuple[RevisionRef | EntityRef, ...]
    market_observation_refs: tuple[EntityRef, ...]
    conventions: TechnicalConventions
    valuation_date: date
    valuation_at: datetime | None
    calculator_name: str
    calculator_version: str

    def __post_init__(self):
        if not isinstance(self.strategy_version_ref, EntityRef) or self.strategy_version_ref.entity_type != "strategy_version":
            raise ValueError("Explicit StrategyVersion reference required.")
        accounts = ordered_refs(self.account_revision_refs)
        markets = ordered_refs(self.market_observation_refs)
        if any(not (isinstance(r, RevisionRef) or type(r) is EntityRef
                and r.entity_type == "account_confirmation" and r.version == 1) for r in accounts):
            raise TypeError("Account revisions or exact account confirmations required.")
        if any(not (r.entity_type.endswith("_observation") or r.entity_type.endswith("_series")) for r in markets):
            raise ValueError("Market observation/series references required.")
        if not isinstance(self.conventions, TechnicalConventions):
            raise TypeError("Explicit typed technical conventions required.")
        require_date(self.valuation_date)
        if self.valuation_at is not None:
            require_utc(self.valuation_at)
        for name in (self.calculator_name, self.calculator_version):
            if not isinstance(name, str) or not name.strip() or len(name) > 128:
                raise ValueError("Explicit bounded calculator identity/version required.")
        object.__setattr__(self, "account_revision_refs", accounts)
        object.__setattr__(self, "market_observation_refs", markets)

    @property
    def manifest(self):
        return {f.name: (self.valuation_date.isoformat() if f.name == "valuation_date" else getattr(self, f.name)) for f in fields(self)}

    @property
    def canonical_manifest(self):
        return canonical_json(self.manifest)

    @property
    def input_hash(self):
        return digest(self.canonical_manifest)

    def require_ref(self, ref):
        if not isinstance(ref, EntityRef):
            raise TypeError("Typed input reference required.")
        if isinstance(ref, SourceRef):
            return
        if ref not in (self.strategy_version_ref, *self.account_revision_refs, *self.market_observation_refs):
            raise ValueError("Input reference is absent from explicit context.")


@dataclass(frozen=True)
class InputDate:
    kind: str
    reference: EntityRef
    as_of_date: date

    def __post_init__(self):
        if not isinstance(self.kind, str) or not self.kind or len(self.kind) > 64 or not isinstance(self.reference, EntityRef):
            raise ValueError("Bounded date kind and typed reference required.")
        require_date(self.as_of_date)


def ordered_dates(dates):
    if not isinstance(dates, tuple) or len(dates) > MAX_POINTS:
        raise ValueError("Bounded immutable date vector required.")
    identities = {}
    for item in dates:
        if not isinstance(item, InputDate):
            raise TypeError("Typed input dates required.")
        ref = item.reference
        key = (item.kind, ref) if ref.entity_type == "strategy_version" else ref
        if not ref.entity_type.endswith("_series") and key in identities and identities[key] != item.as_of_date:
            raise ValueError("One immutable fact cannot have contradictory as_of dates.")
        identities[key] = item.as_of_date
        if item.kind == "account" and not isinstance(item.reference, RevisionRef):
            raise ValueError("Account date requires an account revision.")
    return tuple(sorted(set(dates), key=lambda d: (d.kind, d.reference.entity_type, str(d.reference.id), d.as_of_date)))


@dataclass(frozen=True)
class CalculatedMetric:
    value: Decimal | None
    unit: str
    as_of_date: date | None
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]
    state: EvaluationState
    not_evaluated_reason: Reason | None
    context: CalculationContext
    input_manifest: str
    input_hash: str

    def __post_init__(self):
        if not isinstance(self.state, EvaluationState) or not isinstance(self.context, CalculationContext):
            raise TypeError("Typed evaluation state and context required.")
        provenance = ordered_refs(self.provenance, limit=MAX_PROVENANCE_REFERENCES)
        if self.provenance != provenance:
            raise ValueError("Canonical deduplicated provenance required.")
        if self.context.strategy_version_ref not in provenance:
            raise ValueError("Metric provenance must include its context strategy version.")
        for ref in provenance:
            self.context.require_ref(ref)
        if (self.value is None) != (self.state == EvaluationState.NOT_EVALUATED):
            raise ValueError("Null must mean NOT_EVALUATED.")
        if (self.value is None) != (isinstance(self.not_evaluated_reason, Reason)):
            raise ValueError("Null requires a stable reason; known values cannot have a reason.")
        if self.value is not None and self.not_evaluated_reason is not None:
            raise ValueError("Known values cannot carry a not-evaluated reason.")
        if self.value is not None:
            require_decimal(self.value, calculated=True)
        if not isinstance(self.unit, str) or not self.unit or len(self.unit) > 64:
            raise ValueError("Explicit unit required.")
        if self.input_dates != ordered_dates(self.input_dates) or self.as_of_date != min((d.as_of_date for d in self.input_dates), default=None):
            raise ValueError("Canonical dates and conservative as_of summary required.")
        if any(item.reference not in provenance for item in self.input_dates):
            raise ValueError("Metric provenance must include its actual date dependencies.")
        if self.input_hash != digest(self.input_manifest):
            raise ValueError("Metric hash does not match manifest.")


def make_metric(context, value, unit, dates, refs, *, inputs, reason=None):
    if not isinstance(context, CalculationContext):
        raise TypeError("CalculationContext required.")
    dates = ordered_dates(dates)
    for item in dates:
        if not isinstance(item, InputDate):
            raise TypeError("Typed input dates required.")
        context.require_ref(item.reference)
    if not isinstance(refs, tuple) or len(refs) > MAX_TREE_NODES:
        raise ValueError("Bounded provenance vector required.")
    for ref in refs:
        context.require_ref(ref)
    if any(item.as_of_date > context.valuation_date for item in dates):
        value, reason = None, Reason.INPUT_AFTER_VALUATION
    # The full run stays in context/manifest; field provenance is its actual refs.
    provenance = ordered_refs(tuple(set((context.strategy_version_ref, *refs,
                                        *(item.reference for item in dates)))), limit=MAX_PROVENANCE_REFERENCES)
    manifest = canonical_json({"context": context.manifest, "inputs": inputs, "unit": unit})
    return CalculatedMetric(value, unit, min((d.as_of_date for d in dates), default=None), dates, provenance,
                            EvaluationState.NOT_EVALUATED if value is None else EvaluationState.EVALUATED,
                            reason, context, manifest, digest(manifest))
