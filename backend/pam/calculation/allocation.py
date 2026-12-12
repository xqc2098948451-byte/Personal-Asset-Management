"""CNY asset totals, with monthly fixed expenses recorded separately."""

from dataclasses import InitVar, dataclass, replace
from decimal import Decimal, DecimalException

from pam.core.references import EntityRef, RevisionRef, SourceRef
from .context import (CalculationContext, CalculatedMetric, InputDate, Reason, MAX_REFERENCES,
                      arithmetic, canonical_json, evaluate_decimal, make_metric, ordered_dates, ordered_refs,
                      require_bool, require_decimal, MAX_PROVENANCE_REFERENCES)
from .valuation import (ASSET_CLASSES, EQUITY_BUCKETS, InTransitInput, FundValuation,
                        validate_in_transit)

ZERO, ONE = Decimal(0), Decimal(1)


@dataclass(frozen=True)
class AllocationStrategy:
    strategy_version_ref: EntityRef
    include_emergency_in_strategic_denominator: bool

    def __post_init__(self):
        if not isinstance(self.strategy_version_ref, EntityRef) or self.strategy_version_ref.entity_type != "strategy_version":
            raise TypeError("Explicit strategy version required.")
        require_bool(self.include_emergency_in_strategic_denominator)


@dataclass(frozen=True)
class ValuedPosition:
    """Already-valued input. Bond value is supplied; no bond analytics here.

    Complete account coverage is declared separately in AllocationInput. A reliable
    position requires its actual account/market date vector, not calculation time.
    """
    revision_ref: RevisionRef
    asset_class: str
    value: Decimal | None
    unit: str
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]
    reliable: bool
    equity_bucket: str | None
    cash_kind: str | None
    intended_asset: str | None
    unavailable_reason: Reason | None = None
    in_transit: InTransitInput | None = None
    calculation_context_hash: str | None = None
    fund_input: InitVar[FundValuation | None] = None

    def __post_init__(self, fund_input):
        if not isinstance(self.revision_ref, RevisionRef) or self.asset_class not in ASSET_CLASSES:
            raise ValueError("Typed revision and asset class required.")
        if self.value is not None:
            require_decimal(self.value, calculated=True)
            if self.value < 0 and (self.asset_class != "cash" or self.cash_kind not in
                    ("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION")):
                raise ValueError("Nonnegative already-valued amount required.")
        if not isinstance(self.unit, str) or not self.unit or len(self.unit) > 64:
            raise ValueError("Bounded explicit amount unit required.")
        if not isinstance(self.input_dates, tuple) or not self.input_dates or len(self.input_dates) > MAX_REFERENCES or any(not isinstance(d, InputDate) for d in self.input_dates):
            raise ValueError("Nonempty bounded actual input date vector required.")
        if not isinstance(self.provenance, tuple) or len(self.provenance) > MAX_REFERENCES or any(not isinstance(r, EntityRef) for r in self.provenance):
            raise ValueError("Bounded typed provenance required.")
        require_bool(self.reliable)
        if (self.asset_class == "equity" and self.equity_bucket not in EQUITY_BUCKETS) or (self.asset_class != "equity" and self.equity_bucket is not None):
            raise ValueError("Equity bucket must match actual asset class.")
        if self.asset_class == "cash":
            if (self.cash_kind not in ("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE", "PENDING_INVESTMENT")
                    or (self.revision_ref.entity_type not in ("cash_position_revision", "cashflow_event_revision", "dca_deduction_revision")
                        and not (self.cash_kind=="FIXED_EXPENSE" and self.revision_ref.entity_type=="financial_state_revision"))
                    or self.cash_kind == "PENDING_INVESTMENT" and self.revision_ref.entity_type not in
                        ("cashflow_event_revision", "dca_deduction_revision")
                    or self.revision_ref.entity_type == "dca_deduction_revision" and self.cash_kind != "PENDING_INVESTMENT"):
                raise ValueError("Cash kind and cash revision required.")
        elif self.cash_kind is not None or self.intended_asset is not None:
            raise ValueError("Cash metadata belongs to cash only.")
        if self.intended_asset is not None and (self.cash_kind != "PENDING_ALLOCATION" or self.intended_asset not in (*EQUITY_BUCKETS, "equity", "bond", "gold")):
            raise ValueError("Compatible pending cash intent required.")
        if self.unavailable_reason is not None and not isinstance(self.unavailable_reason, Reason):
            raise TypeError("Typed unavailable reason required.")
        if self.reliable and self.value is not None and self.unavailable_reason is not None:
            raise ValueError("Available values cannot carry an unavailable reason.")
        own_dates = [d for d in self.input_dates if d.kind == "account" and d.reference == self.revision_ref]
        if not own_dates:
            raise ValueError("Own account fact date is required.")
        confirmed_empty = (
            fund_input is not None and fund_input.inputs.holding_revision_ref == self.revision_ref
            and fund_input.inputs.asset_class == self.asset_class and self.asset_class in ("equity", "gold")
            and fund_input.inputs.settled_units == 0 and fund_input.inputs.in_transit is None
            and self.in_transit is None and self.value == 0 and self.revision_ref in self.provenance
        )
        if self.reliable and self.value is not None and self.asset_class != "cash" and not confirmed_empty:
            if not any(d.reference.entity_type.endswith("_observation") for d in self.input_dates):
                raise ValueError("Reliable invested value requires market observation date.")
            if not any(isinstance(r, SourceRef) and r.entity_type == "market_source" for r in self.provenance):
                raise ValueError("Reliable invested value requires market source provenance.")
        object.__setattr__(self, "input_dates", ordered_dates(self.input_dates))
        object.__setattr__(self, "provenance", ordered_refs(self.provenance, limit=MAX_PROVENANCE_REFERENCES))
        if self.in_transit is not None and (not isinstance(self.in_transit, InTransitInput) or self.in_transit.revision_ref != self.revision_ref):
            raise ValueError("In-transit provenance must belong to position.")

    @classmethod
    def from_fund(cls, fund: FundValuation):
        if not isinstance(fund, FundValuation):
            raise TypeError("Typed fund valuation required.")
        metric, item = fund.market_value, fund.inputs
        return cls(item.holding_revision_ref, item.asset_class, metric.value, metric.unit,
                   metric.input_dates, metric.provenance, fund.aggregate_eligible,
                   item.equity_bucket, None, None, fund.aggregate_reason, item.in_transit,
                   metric.context.input_hash, fund_input=fund)


@dataclass(frozen=True)
class AllocationInput:
    strategy: AllocationStrategy
    positions: tuple[ValuedPosition, ...]
    in_transit: tuple[InTransitInput, ...]
    complete: bool
    cash_configured: bool = True
    cashflow_semantics: bool = False

    def __post_init__(self):
        if not isinstance(self.strategy, AllocationStrategy):
            raise TypeError("Typed strategy parameters required.")
        for items, cls in ((self.positions, ValuedPosition), (self.in_transit, InTransitInput)):
            if not isinstance(items, tuple) or len(items) > MAX_REFERENCES or any(not isinstance(i, cls) for i in items):
                raise ValueError("Bounded immutable typed input vector required.")
        require_bool(self.complete)
        require_bool(self.cash_configured)
        require_bool(self.cashflow_semantics)
        object.__setattr__(self, "positions", tuple(sorted(self.positions, key=canonical_json)))
        object.__setattr__(self, "in_transit", tuple(sorted(self.in_transit, key=canonical_json)))


@dataclass(frozen=True)
class AllocationResult:
    personal_total: CalculatedMetric
    strategic_base: CalculatedMetric
    equity: CalculatedMetric
    bond: CalculatedMetric
    gold: CalculatedMetric
    emergency_cash: CalculatedMetric
    active_cash: CalculatedMetric
    pending_cash: CalculatedMetric
    top_level_weights: tuple[tuple[str, CalculatedMetric], ...]
    equity_bucket_weights: tuple[tuple[str, CalculatedMetric], ...]
    coverage_complete: bool
    unavailable_revisions: tuple[RevisionRef, ...]
    intended_attributions: tuple[tuple[RevisionRef, str], ...]
    weight_convention: str = "DECIMAL_50_LARGEST_COMPONENT_ROUNDING_RESIDUAL"
    monthly_fixed_expense: CalculatedMetric | None = None
    cash_total: CalculatedMetric | None = None
    pending_investment: CalculatedMetric | None = None


def _weights(values, denominator):
    """Keep every exposure; assign only finite-precision residual to largest.

    No missing component is dropped or renormalized. Exact 1 is under the fixed
    arithmetic contract. A zero exposure remains exactly zero.
    """
    try:
        with arithmetic():
            weights = [value / denominator for value in values]
            largest = max(range(len(values)), key=lambda n: values[n])
            weights[largest] = ONE - sum((w for n, w in enumerate(weights) if n != largest), ZERO)
        for weight in weights:
            require_decimal(weight, calculated=True)
        return weights, None
    except (DecimalException, ValueError):
        return [None] * len(values), Reason.NUMERIC_RANGE


def calculate_allocation(context: CalculationContext, inputs: AllocationInput, *, independent_cash=False, floor=None) -> AllocationResult:
    if not isinstance(inputs, AllocationInput):
        raise TypeError("AllocationInput required.")
    if inputs.strategy.strategy_version_ref != context.strategy_version_ref:
        raise ValueError("Allocation strategy differs from context strategy.")
    positions = inputs.positions
    asset_positions = tuple(p for p in positions if p.cash_kind != "FIXED_EXPENSE")
    dates = tuple(d for p in asset_positions for d in p.input_dates)
    refs = tuple(r for p in asset_positions for r in (p.revision_ref, *p.provenance))
    for p in positions:
        if p.calculation_context_hash is not None and p.calculation_context_hash != context.input_hash:
            raise ValueError("Valued position belongs to a different calculation context.")
    reason = None if inputs.complete else Reason.HISTORY_INCOMPLETE
    counts = {}
    for p in positions:
        identity = (p.revision_ref.entity_type, p.revision_ref.id)
        counts[identity] = counts.get(identity, 0) + 1
    unavailable = []
    totals = {key: ZERO for key in ("equity", "bond", "gold", "EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE", "PENDING_INVESTMENT")}
    category_values = {key: [] for key in totals}
    category_issues = {key: None if inputs.complete else Reason.HISTORY_INCOMPLETE for key in totals}
    if independent_cash:
        for key in ('EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION', 'FIXED_EXPENSE', 'PENDING_INVESTMENT'):
            category_issues[key] = None
    if not inputs.cash_configured:
        reason = reason or Reason.INPUT_MISSING
        for key in ("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "PENDING_INVESTMENT"):
            category_issues[key] = category_issues[key] or Reason.INPUT_MISSING
    buckets = {key: ZERO for key in EQUITY_BUCKETS}
    represented_cash = {}
    transit = list(inputs.in_transit)
    for p in positions:
        identity = (p.revision_ref.entity_type, p.revision_ref.id)
        category = p.cash_kind if p.asset_class == "cash" else p.asset_class
        if counts[identity] > 1:
            issue = Reason.DUPLICATE_COMPONENT
        elif p.unit != "CNY":
            issue = Reason.UNIT_MISMATCH
        elif not p.reliable:
            issue = p.unavailable_reason or Reason.INPUT_UNRELIABLE
        elif p.value is None:
            issue = p.unavailable_reason or Reason.INPUT_MISSING
        else:
            issue = None
        if issue is not None:
            if category != "FIXED_EXPENSE":
                reason = reason or issue
                unavailable.append(p.revision_ref)
            category_issues[category] = category_issues[category] or issue
        else:
            category_values[category].append(p.value)
            if p.asset_class == "cash" and p.cash_kind != "FIXED_EXPENSE":
                represented_cash[p.revision_ref] = p.value
        if p.in_transit is not None and p.in_transit not in transit:
            transit.append(p.in_transit)
    # These facts determine aggregate availability even when supplied separately
    # from positions. Category amounts do not depend on this ownership check.
    refs += tuple(ref for item in transit for ref in (item.revision_ref, item.accounting_owner_ref) if ref is not None)
    dates += tuple(InputDate("account", item.revision_ref, item.account_as_of_date) for item in transit)
    transit_reason = validate_in_transit(context, tuple(transit), represented_cash)
    reason = reason or transit_reason
    for key, values in category_values.items():
        totals[key], numeric_reason = evaluate_decimal(lambda: sum(values, ZERO))
        category_issues[key] = category_issues[key] or numeric_reason
        if key != "FIXED_EXPENSE":
            reason = reason or numeric_reason

    def metric(value, unit="CNY", problem=None):
        return make_metric(context, value, unit, dates, refs,
            inputs=inputs if floor is None else {'allocation': inputs, 'survival': floor}, reason=problem)

    # A missing unrelated asset cannot invalidate reliable Emergency Cash coverage.
    # A category cannot report a known subset as its complete category total.
    category_metrics = {}
    for key, value in totals.items():
        members = tuple(p for p in positions if (p.cash_kind if p.asset_class == "cash" else p.asset_class) == key)
        if key == "FIXED_EXPENSE" and inputs.cashflow_semantics and not members:
            category_issues[key] = Reason.EXPENSE_MISSING
        category_metrics[key] = make_metric(context, value if category_issues[key] is None else None,
            "CNY_PER_MONTH" if key == "FIXED_EXPENSE" else "CNY",
            tuple(d for p in members for d in p.input_dates), tuple(r for p in members for r in (p.revision_ref, *p.provenance)),
            inputs={"category": key, "positions": members, "complete": inputs.complete}, reason=category_issues[key])
    cash_keys = ("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION")
    cash_issue = next((category_metrics[key].not_evaluated_reason for key in cash_keys
        if category_metrics[key].not_evaluated_reason is not None), None)
    cash_value = None
    if cash_issue is None:
        cash_value, cash_issue = evaluate_decimal(lambda: sum((totals[key] for key in cash_keys), ZERO))
    cash_members = tuple(p for p in asset_positions if p.asset_class == "cash")
    cash_total = make_metric(context, cash_value, "CNY",
        tuple(d for p in cash_members for d in p.input_dates),
        tuple(r for p in cash_members for r in (p.revision_ref, *p.provenance)),
        inputs={"categories": cash_keys, "positions": cash_members, "complete": inputs.complete}, reason=cash_issue)
    strategic_bonds = totals["bond"]
    personal = base = cash_numerator = None
    if reason is None:
        personal, numeric_reason = evaluate_decimal(lambda: sum((v for k, v in totals.items() if k != "FIXED_EXPENSE"), ZERO))
        reason = reason or numeric_reason
        cash_numerator, numeric_reason = evaluate_decimal(lambda: totals["INVESTMENT"] + totals["PENDING_ALLOCATION"] + totals["PENDING_INVESTMENT"] +
            (totals["EMERGENCY"] if inputs.strategy.include_emergency_in_strategic_denominator else ZERO))
        reason = reason or numeric_reason
        if floor and floor['state'] != 'UNKNOWN' and not inputs.strategy.include_emergency_in_strategic_denominator:
            cash_numerator += totals["EMERGENCY"] - Decimal(floor['cash_used_minor']) / 100
            strategic_bonds -= Decimal(floor['bond_used_minor']) / 100
        if cash_numerator is not None:
            base, numeric_reason = evaluate_decimal(lambda: totals["equity"] + strategic_bonds + totals["gold"] + cash_numerator)
            reason = reason or numeric_reason
    total_metric = metric(personal if reason is None else None, problem=reason)
    base_issue = reason or (Reason.INPUT_MISSING if floor and floor['state'] == 'UNKNOWN' else None)
    base_metric = metric(base if base_issue is None else None, problem=base_issue)
    reason = reason or total_metric.not_evaluated_reason or base_metric.not_evaluated_reason
    weight_reason = reason or (Reason.ZERO_STRATEGIC_BASE if base == 0 else None)
    values = [totals["equity"], strategic_bonds, totals["gold"], cash_numerator]
    if weight_reason:
        top_weights = [None] * 4
    else:
        top_weights, weight_reason = _weights(values, base)
    top = tuple((key, metric(value, "fraction", weight_reason)) for key, value in zip(ASSET_CLASSES, top_weights))
    bucket_reason = reason or (Reason.ZERO_EQUITY_BASE if totals["equity"] == 0 else None)
    if bucket_reason is None:
        for key in buckets:
            buckets[key], numeric_reason = evaluate_decimal(lambda: sum((p.value for p in positions if p.equity_bucket == key), ZERO))
            bucket_reason = bucket_reason or numeric_reason
    if bucket_reason:
        bucket_weights = [None] * 3
    else:
        bucket_weights, bucket_reason = _weights(list(buckets.values()), totals["equity"])
    bucket_metrics = tuple((key, metric(value, "fraction", bucket_reason)) for key, value in zip(EQUITY_BUCKETS, bucket_weights))
    intended = tuple((p.revision_ref, p.intended_asset) for p in positions if p.intended_asset is not None)
    return AllocationResult(total_metric, base_metric, category_metrics["equity"], category_metrics["bond"],
                            category_metrics["gold"], category_metrics["EMERGENCY"], category_metrics["INVESTMENT"],
                            category_metrics["PENDING_ALLOCATION"], top, bucket_metrics, reason is None,
                            tuple(unavailable), intended, monthly_fixed_expense=category_metrics["FIXED_EXPENSE"],
                            cash_total=cash_total, pending_investment=category_metrics["PENDING_INVESTMENT"])


def distance_to_interval(current: Decimal, lower: Decimal, upper: Decimal) -> Decimal:
    for value in (current, lower, upper):
        require_decimal(value, calculated=True)
    if lower > upper:
        raise ValueError("Ordered interval required.")
    with arithmetic():
        return lower - current if current < lower else current - upper if current > upper else ZERO
