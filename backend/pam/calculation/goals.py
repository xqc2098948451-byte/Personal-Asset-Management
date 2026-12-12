"""Goal planning approximation, independent of investment risk and current time."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException

from pam.core.references import EntityRef

from .allocation import AllocationResult
from .context import (CalculationContext, CalculatedMetric, InputDate, Reason, YEAR_DAYS, MAX_YEARS,
                      arithmetic, display_cny, evaluate_decimal, make_metric, require_bool, require_date, require_decimal)

ZERO, ONE = Decimal(0), Decimal(1)


def cash_living_expense_coverage(context, cash_total, monthly_fixed_expense):
    """UDR-015 v2 coverage; legacy emergency goal metrics remain reproducible."""
    sources = tuple(source for source in (cash_total, monthly_fixed_expense) if source is not None)
    for source in sources:
        if not isinstance(source, CalculatedMetric) or source.context != context:
            raise ValueError('Cash coverage dependencies must share the captured context.')
    if cash_total is not None and cash_total.unit != 'CNY':
        raise ValueError('Available cash must be CNY.')
    if monthly_fixed_expense is not None and monthly_fixed_expense.unit != 'CNY_PER_MONTH':
        raise ValueError('Fixed expense must be CNY_PER_MONTH.')
    reason = ('CASH_BASELINE_UNSET' if cash_total is None else cash_total.not_evaluated_reason)
    if reason is None:
        reason = (Reason.EXPENSE_MISSING if monthly_fixed_expense is None
                  else monthly_fixed_expense.not_evaluated_reason or
                  (Reason.EXPENSE_NONPOSITIVE if monthly_fixed_expense.value <= ZERO else None))
    value = None
    if reason is None:
        value, reason = evaluate_decimal(lambda: cash_total.value / monthly_fixed_expense.value)
    return make_metric(context, value, 'months', tuple(d for source in sources for d in source.input_dates),
        tuple(ref for source in sources for ref in source.provenance),
        inputs={'purpose': 'cash_coverage_udr015_v2', 'dependencies': tuple(source.input_hash for source in sources)},
        reason=reason)


@dataclass(frozen=True)
class GoalDefinition:
    strategy_version_ref: EntityRef
    enabled: bool
    target_assets: Decimal | None
    monthly_living_expense: Decimal | None
    planning_return: Decimal | None
    annual_contribution: Decimal | None
    target_date: date | None
    target_age: int | None
    age_reference_age: int | None
    age_reference_date: date | None
    currency: str

    def __post_init__(self):
        if not isinstance(self.strategy_version_ref, EntityRef) or self.strategy_version_ref.entity_type != "strategy_version":
            raise TypeError("Explicit goal strategy version required.")
        require_bool(self.enabled)
        if self.currency != "CNY":
            raise ValueError("Goal currency must be explicit CNY.")
        for value in (self.target_assets, self.monthly_living_expense, self.planning_return, self.annual_contribution):
            if value is not None:
                require_decimal(value)
        if self.planning_return is not None and self.planning_return <= -ONE:
            raise ValueError("Planning return must exceed -1.")
        if self.annual_contribution is not None and self.annual_contribution < ZERO:
            raise ValueError("Annual contribution must be nonnegative.")
        for value in (self.target_date, self.age_reference_date):
            if value is not None:
                require_date(value)
        for value, minimum in ((self.target_age, 1), (self.age_reference_age, 0)):
            if value is not None and (type(value) is not int or not minimum <= value <= 150):
                raise ValueError("Age must match the frozen goal schema.")


def resolve_target_date(goal):
    age_fields = (goal.target_age, goal.age_reference_age, goal.age_reference_date)
    age_date = None
    if any(v is not None for v in age_fields):
        if any(v is None for v in age_fields):
            return None, Reason.TIME_CONFLICT if goal.target_date is not None else Reason.TIME_MISSING
        year = goal.age_reference_date.year + goal.target_age - goal.age_reference_age
        if not 1 <= year <= 9999:
            return None, Reason.NUMERIC_RANGE
        try:
            age_date = goal.age_reference_date.replace(year=year)
        except ValueError:
            # Only a leap-day anniversary can be invalid after validated year.
            age_date = date(year, 2, 28)
    if goal.target_date is not None and age_date is not None and goal.target_date != age_date:
        return None, Reason.TIME_CONFLICT
    target = goal.target_date or age_date
    return target, None if target is not None else Reason.TIME_MISSING


def _metric(context, goal, value, unit, sources=(), *, reason=None, purpose, extra=None, extra_dates=()):
    for source in sources:
        if not isinstance(source, CalculatedMetric) or source.context != context:
            raise ValueError("Goal dependency must belong to the same explicit context.")
    dates = (InputDate("valuation_reference", context.strategy_version_ref, context.valuation_date),
             *(d for s in sources for d in s.input_dates), *extra_dates)
    refs = tuple(r for s in sources for r in s.provenance)
    payload = {"goal": goal, "purpose": purpose,
               "dependencies": tuple({"input_hash": s.input_hash, "value": s.value, "unit": s.unit,
                                       "state": s.state, "reason": s.not_evaluated_reason} for s in sources), "extra": extra}
    return make_metric(context, value, unit, dates, refs, inputs=payload, reason=reason)


def _require_goal_strategy(context, goal):
    if not isinstance(context, CalculationContext) or not isinstance(goal, GoalDefinition):
        raise TypeError("Typed calculation context and goal required.")
    if goal.strategy_version_ref != context.strategy_version_ref:
        raise ValueError("Goal strategy differs from context strategy.")


def remaining_years(context: CalculationContext, goal: GoalDefinition) -> CalculatedMetric:
    _require_goal_strategy(context, goal)
    target, reason = resolve_target_date(goal)
    years = None
    if reason is None:
        with arithmetic():
            years = Decimal(max(0, (target - context.valuation_date).days)) / YEAR_DAYS
        if years > MAX_YEARS:
            years, reason = None, Reason.NUMERIC_RANGE
    age_dates = () if goal.age_reference_date is None else (InputDate("age_reference", context.strategy_version_ref, goal.age_reference_date),)
    return _metric(context, goal, years, "years", reason=reason, purpose="remaining_years", extra_dates=age_dates)


def project_assets(current_assets: Decimal, planning_return: Decimal, annual_contribution: Decimal, years: Decimal) -> Decimal:
    """RC-06: exact r=0 branch, otherwise Decimal continuous fractional scenario."""
    require_decimal(current_assets, calculated=True)
    require_decimal(planning_return)
    require_decimal(annual_contribution)
    require_decimal(years, calculated=True)
    if current_assets < ZERO or planning_return <= -ONE or annual_contribution < ZERO or not ZERO <= years <= MAX_YEARS:
        raise ValueError("Invalid goal assumptions or technical horizon.")
    try:
        with arithmetic() as local:
            if years == ZERO:
                result = current_assets
            elif planning_return == ZERO:
                result = current_assets + annual_contribution * years
            else:
                growth = local.power(ONE + planning_return, years)
                result = current_assets * growth + annual_contribution * ((growth - ONE) / planning_return)
        require_decimal(result, calculated=True)
        return result
    except DecimalException as exc:
        raise ValueError("Projection exceeds Decimal precision/range contract.") from exc


@dataclass(frozen=True)
class GoalPathPoint:
    years: Decimal
    assets: CalculatedMetric


@dataclass(frozen=True)
class GoalAssessment:
    current_assets: CalculatedMetric
    target_assets: CalculatedMetric
    completion: CalculatedMetric
    emergency_coverage_months: CalculatedMetric
    remaining_years: CalculatedMetric
    projected_assets: CalculatedMetric
    path_status: str
    not_evaluated_reason: Reason | None
    path_points: tuple[GoalPathPoint, ...]
    planning_basis: str
    assumptions: GoalDefinition


def assess_goal(context: CalculationContext, allocation: AllocationResult, goal: GoalDefinition, *, current_assets=None) -> GoalAssessment:
    _require_goal_strategy(context, goal)
    if not isinstance(goal, GoalDefinition) or not isinstance(allocation, AllocationResult):
        raise TypeError("Typed goal and allocation required.")
    current, emergency = current_assets if current_assets is not None else allocation.personal_total, allocation.emergency_cash
    for source in (current, emergency):
        if source.context != context or source.unit != "CNY":
            raise ValueError("Goal needs same-context CNY personal assets and emergency cash.")
    target_reason = (Reason.TARGET_MISSING if goal.target_assets is None else
                     Reason.TARGET_NONPOSITIVE if goal.target_assets <= ZERO else None)
    target = _metric(context, goal, goal.target_assets if target_reason is None else None, "CNY",
                     reason=target_reason, purpose="target_assets")
    completion_reason = current.not_evaluated_reason or target_reason
    completion_value = None
    if completion_reason is None:
        completion_value, completion_reason = evaluate_decimal(lambda: current.value / goal.target_assets)
    completion = _metric(context, goal, completion_value, "fraction", (current,),
                         reason=completion_reason, purpose="completion")
    expense_reason = (Reason.EXPENSE_MISSING if goal.monthly_living_expense is None else
                      Reason.EXPENSE_NONPOSITIVE if goal.monthly_living_expense <= ZERO else None)
    coverage_reason = emergency.not_evaluated_reason or expense_reason
    coverage_value = None
    if coverage_reason is None:
        coverage_value, coverage_reason = evaluate_decimal(lambda: emergency.value / goal.monthly_living_expense)
    coverage = _metric(context, goal, coverage_value, "months", (emergency,),
                       reason=coverage_reason, purpose="emergency_coverage")
    time = remaining_years(context, goal)
    reason = Reason.GOAL_DISABLED if not goal.enabled else current.not_evaluated_reason or target_reason or time.not_evaluated_reason
    # At/reached the target, future assumptions are not dependencies.
    if reason is None and time.value > ZERO:
        reason = (Reason.RETURN_MISSING if goal.planning_return is None else
                  Reason.CONTRIBUTION_MISSING if goal.annual_contribution is None else None)
    if reason is None and current.value < ZERO:
        reason = Reason.NEGATIVE_NET_ASSET_PATH
    projected, points = None, []
    if reason is None:
        try:
            projected = current.value if time.value == ZERO else project_assets(current.value, goal.planning_return, goal.annual_contribution, time.value)
        except ValueError:
            reason = Reason.NUMERIC_RANGE
    projected_metric = _metric(context, goal, projected, "CNY", (current, time), reason=reason,
                               purpose="goal_projection", extra={"years": time.value})
    if reason is None and time.value > ZERO:
        milestones = [Decimal(n) for n in range(int(time.value) + 1)]
        if milestones[-1] != time.value:
            milestones.append(time.value)
        try:
            for years in milestones:
                asset_value = project_assets(current.value, goal.planning_return, goal.annual_contribution, years)
                metric = projected_metric if years == time.value else _metric(context, goal, asset_value, "CNY", (current, time),
                            purpose="goal_projection", extra={"years": years})
                points.append(GoalPathPoint(years, metric))
        except ValueError:
            reason, points = Reason.NUMERIC_RANGE, []
            projected_metric = _metric(context, goal, None, "CNY", (current, time), reason=reason, purpose="goal_projection")
    if reason is not None:
        status = "NOT_EVALUATED"
    else:
        projected_display, target_display = display_cny(projected_metric.value), display_cny(goal.target_assets)
        status = "AHEAD" if projected_display > target_display else "BEHIND" if projected_display < target_display else "ON_TRACK"
    return GoalAssessment(current, target, completion, coverage, time, projected_metric, status, reason,
                          tuple(points), "YEAR_END_CONTINUOUS_PLANNING_APPROXIMATION", goal)


def downshift(phase, mode, net_assets, target, ratio, fresh):
    """Return the next phase and whether this valuation permits confirmation."""
    if mode == 'OFF':
        return 'ACTIVE', False
    if target is None or net_assets is None or not fresh:
        return phase, False
    if net_assets >= target and mode == 'AUTO':
        return 'DOWNSHIFT', False
    if phase != 'ACTIVE':
        if net_assets < target * ratio:
            return 'REARM_PENDING', True
        return 'DOWNSHIFT', False
    return phase, False
