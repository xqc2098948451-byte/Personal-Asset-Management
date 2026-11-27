"""Settled fund valuation and explicit single-owner in-transit validation."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException
import re

from pam.core.references import EntityRef, RevisionRef, SourceRef
from .context import (CalculationContext, CalculatedMetric, InputDate, Reason, arithmetic,
                      evaluate_decimal, make_metric, nonnegative, require_bool, require_date, require_decimal,
                      MAX_REFERENCES)

ASSET_CLASSES = ("equity", "bond", "gold", "cash")
EQUITY_BUCKETS = ("sp500", "nasdaq100", "china_low_vol_dividend")


def currency(value):
    if not isinstance(value, str) or not re.fullmatch("[A-Z]{3}", value):
        raise ValueError("Explicit ISO currency code required.")
    return value


@dataclass(frozen=True)
class InTransitInput:
    revision_ref: RevisionRef
    account_as_of_date: date
    kind: str
    value: Decimal
    attribution: str
    included_in_cash: str
    included_in_total_cost: str
    accounting_owner_ref: RevisionRef | None

    def __post_init__(self):
        if not isinstance(self.revision_ref, RevisionRef):
            raise TypeError("In-transit account revision required.")
        require_date(self.account_as_of_date)
        if self.kind not in ("AMOUNT", "UNITS") or self.attribution not in ("HOLDING", "CASH", "UNKNOWN", "CONFLICT"):
            raise ValueError("Explicit in-transit kind and attribution required.")
        if any(flag not in ("YES", "NO", "UNKNOWN") for flag in (self.included_in_cash, self.included_in_total_cost)):
            raise ValueError("Explicit inclusion facts required.")
        if self.accounting_owner_ref is not None and not isinstance(self.accounting_owner_ref, RevisionRef):
            raise TypeError("Typed accounting owner revision required.")
        nonnegative(self.value)


def ownership_reason(item):
    """A single owner is necessary; no inferred attribution or pending pricing."""
    if item.attribution in ("UNKNOWN", "CONFLICT") or "UNKNOWN" in (item.included_in_cash, item.included_in_total_cost):
        return Reason.IN_TRANSIT_UNRESOLVED
    if item.accounting_owner_ref is None:
        return Reason.IN_TRANSIT_OWNER_MISSING
    if (item.included_in_cash == item.included_in_total_cost == "YES"
            or item.attribution == "HOLDING" and item.included_in_cash == "YES"
            or item.attribution == "CASH" and item.included_in_total_cost == "YES"):
        return Reason.IN_TRANSIT_OWNER_CONFLICT
    if item.attribution == "CASH":
        if item.accounting_owner_ref.entity_type != "cash_position_revision":
            return Reason.IN_TRANSIT_OWNER_CONFLICT
        if item.included_in_cash != "YES":
            return Reason.IN_TRANSIT_NOT_REPRESENTED
    elif item.value:
        # Settled MV never prices pending units/amounts. Total-cost inclusion does
        # not prove a pending amount has a market-value representation.
        return Reason.IN_TRANSIT_NOT_REPRESENTED
    return None


def validate_in_transit(context, items, represented_cash):
    """Confirm declared cash owners actually occur once in allocation inputs.

    A cash-owned pending amount is already in Ce/Ci/Cp; it is NEVER added again.
    Pending units have no guessed price. Explicit cash inclusion is the caller's
    confirmed fact; monetary claims cannot exceed their owner's cash amount.
    """
    if not isinstance(items, tuple) or len(items) > MAX_REFERENCES:
        raise ValueError("Bounded immutable in-transit vector required.")
    seen, claims = set(), {}
    for item in items:
        if not isinstance(item, InTransitInput):
            raise TypeError("Typed in-transit input required.")
        context.require_ref(item.revision_ref)
        if item.accounting_owner_ref is not None:
            context.require_ref(item.accounting_owner_ref)
        identity = (item.revision_ref.entity_type, item.revision_ref.id)
        if identity in seen:
            return Reason.IN_TRANSIT_OWNER_CONFLICT
        seen.add(identity)
        reason = ownership_reason(item)
        if reason is not None:
            return reason
        if item.attribution == "CASH":
            if item.accounting_owner_ref not in represented_cash:
                return Reason.IN_TRANSIT_NOT_REPRESENTED
            if item.kind == "AMOUNT":
                with arithmetic():
                    claims[item.accounting_owner_ref] = claims.get(item.accounting_owner_ref, Decimal(0)) + item.value
    if any(value > represented_cash[owner] for owner, value in claims.items()):
        return Reason.IN_TRANSIT_OWNER_CONFLICT
    return None


@dataclass(frozen=True)
class FXReference:
    base_currency: str
    counter_currency: str
    rate: Decimal
    quoted_base_units: Decimal
    basis: str
    as_of_date: date | None
    observation_ref: EntityRef | None
    source_ref: SourceRef | None
    reliable: bool

    def __post_init__(self):
        currency(self.base_currency)
        currency(self.counter_currency)
        for value in (self.rate, self.quoted_base_units):
            require_decimal(value)
            if value <= 0:
                raise ValueError("Positive FX rate and quoted units required.")
        if not isinstance(self.basis, str) or len(self.basis) > 64:
            raise ValueError("Bounded explicit FX basis required.")
        if self.as_of_date is not None:
            require_date(self.as_of_date)
        if self.observation_ref is not None and (not isinstance(self.observation_ref, EntityRef) or self.observation_ref.entity_type != "fx_observation"):
            raise TypeError("Typed FX observation required.")
        if self.source_ref is not None and (not isinstance(self.source_ref, SourceRef) or self.source_ref.entity_type != "market_source"):
            raise TypeError("Typed FX market source required.")
        require_bool(self.reliable)

    def reason_for(self, nav_currency):
        if not self.reliable:
            return Reason.FX_UNRELIABLE
        if (self.base_currency, self.counter_currency) != (nav_currency, "CNY"):
            return Reason.FX_PAIR_MISMATCH
        if self.basis != "COUNTER_PER_BASE_UNITS":
            return Reason.FX_UNIT_MISMATCH
        if self.as_of_date is None:
            return Reason.FX_DATE_MISSING
        if self.observation_ref is None or self.source_ref is None:
            return Reason.FX_REFERENCE_MISSING
        return None


@dataclass(frozen=True)
class FundValuationInput:
    holding_revision_ref: RevisionRef
    account_as_of_date: date
    settled_units: Decimal
    confirmed_total_cost: Decimal | None
    cost_currency: str
    asset_class: str
    equity_bucket: str | None
    official_unit_nav: Decimal | None
    nav_currency: str
    nav_as_of_date: date | None
    nav_observation_ref: EntityRef | None
    nav_source_ref: SourceRef | None
    nav_reliable: bool
    fx: FXReference | None
    in_transit: InTransitInput | None

    def __post_init__(self):
        if not isinstance(self.holding_revision_ref, RevisionRef) or self.holding_revision_ref.entity_type not in (
                "holding_revision", "dca_deduction_revision"):
            raise TypeError("Fund holding revision required.")
        require_date(self.account_as_of_date)
        nonnegative(self.settled_units)
        if self.confirmed_total_cost is not None:
            nonnegative(self.confirmed_total_cost)
        if self.official_unit_nav is not None:
            require_decimal(self.official_unit_nav)
            if self.official_unit_nav <= 0:
                raise ValueError("Positive official unit NAV required.")
        if self.asset_class not in ("equity", "gold"):
            raise ValueError("Fund valuation supports equity/gold; bond is already-valued input.")
        if (self.asset_class == "equity" and self.equity_bucket not in EQUITY_BUCKETS) or (self.asset_class == "gold" and self.equity_bucket is not None):
            raise ValueError("Explicit compatible equity bucket required.")
        currency(self.cost_currency)
        currency(self.nav_currency)
        if self.nav_as_of_date is not None:
            require_date(self.nav_as_of_date)
        if self.nav_observation_ref is not None and (not isinstance(self.nav_observation_ref, EntityRef) or self.nav_observation_ref.entity_type != "nav_observation"):
            raise TypeError("NAV observation reference required.")
        if self.nav_source_ref is not None and (not isinstance(self.nav_source_ref, SourceRef) or self.nav_source_ref.entity_type != "market_source"):
            raise TypeError("NAV market source required.")
        require_bool(self.nav_reliable)
        if self.fx is not None and not isinstance(self.fx, FXReference):
            raise TypeError("Typed FX input required.")
        if self.in_transit is not None:
            if not isinstance(self.in_transit, InTransitInput) or self.in_transit.revision_ref != self.holding_revision_ref:
                raise ValueError("In-transit fact must belong to this holding revision.")
            if self.in_transit.account_as_of_date != self.account_as_of_date:
                raise ValueError("In-transit date must match holding account date.")


@dataclass(frozen=True)
class FundValuation:
    native_market_value: CalculatedMetric
    market_value: CalculatedMetric
    unrealized_pl: CalculatedMetric
    unrealized_return: CalculatedMetric
    aggregate_eligible: bool
    aggregate_reason: Reason | None
    fx_role: str | None
    inputs: FundValuationInput


def value_fund(context: CalculationContext, item: FundValuationInput, *, active_nav_only=False) -> FundValuation:
    if not isinstance(item, FundValuationInput):
        raise TypeError("FundValuationInput required.")
    dates = [InputDate("account", item.holding_revision_ref, item.account_as_of_date)]
    refs = [item.holding_revision_ref]
    for ref in (item.nav_observation_ref, item.nav_source_ref):
        if ref is not None:
            refs.append(ref)
    if item.nav_as_of_date is not None and item.nav_observation_ref is not None:
        dates.append(InputDate("nav", item.nav_observation_ref, item.nav_as_of_date))
    if item.in_transit is not None and item.in_transit.accounting_owner_ref is not None:
        # Ownership affects aggregate eligibility, not settled fund valuation.
        context.require_ref(item.in_transit.accounting_owner_ref)

    def metric(value, unit, reason=None):
        return make_metric(context, value, unit, tuple(dates), tuple(refs), inputs=item, reason=reason)

    reason = (Reason.NAV_MISSING if item.official_unit_nav is None else
              Reason.NAV_UNRELIABLE if not item.nav_reliable else
              Reason.NAV_DATE_MISSING if item.nav_as_of_date is None else
              Reason.INPUT_MISSING if item.nav_observation_ref is None or item.nav_source_ref is None else None)
    native_value = None
    if reason is None:
        native_value, reason = evaluate_decimal(lambda: item.settled_units * item.official_unit_nav)
    confirmed_zero = active_nav_only and item.settled_units == 0 and item.in_transit is None
    if confirmed_zero:
        native_value, reason = Decimal(0), None
    native = metric(native_value, item.nav_currency, reason)
    reason = native.not_evaluated_reason
    reporting = native.value
    role = None
    if item.nav_currency != "CNY" and not confirmed_zero:
        role = "VALUATION_REFERENCE_NOT_EXECUTABLE_RATE"
        fx_reason = Reason.FX_MISSING if item.fx is None else item.fx.reason_for(item.nav_currency)
        if item.fx is not None:
            refs.extend(r for r in (item.fx.observation_ref, item.fx.source_ref) if r is not None)
            if item.fx.as_of_date is not None and item.fx.observation_ref is not None:
                dates.append(InputDate("fx", item.fx.observation_ref, item.fx.as_of_date))
        reason = reason or fx_reason
        reporting = None
        if reason is None:
            reporting, reason = evaluate_decimal(lambda: native.value * item.fx.rate / item.fx.quoted_base_units)
    market = metric(reporting, "CNY", reason)
    cost_reason = (Reason.COST_MISSING if item.confirmed_total_cost is None else
                   Reason.UNIT_MISMATCH if item.cost_currency != "CNY" else
                   Reason.COST_BASIS_UNRESOLVED if item.in_transit is not None and item.in_transit.included_in_total_cost != "NO" else None)
    pl_reason = market.not_evaluated_reason or cost_reason
    pl_value = return_value = None
    if pl_reason is None:
        pl_value, pl_reason = evaluate_decimal(lambda: market.value - item.confirmed_total_cost)
    pl = metric(pl_value, "CNY", pl_reason)
    return_reason = pl.not_evaluated_reason
    if return_reason is None:
        if item.confirmed_total_cost == 0:
            return_reason = Reason.COST_ZERO
        else:
            return_value, return_reason = evaluate_decimal(lambda: pl.value / item.confirmed_total_cost)
    returned = metric(return_value, "fraction", return_reason)
    aggregate_reason = market.not_evaluated_reason or (ownership_reason(item.in_transit) if item.in_transit else None)
    return FundValuation(native, market, pl, returned, aggregate_reason is None, aggregate_reason, role, item)
