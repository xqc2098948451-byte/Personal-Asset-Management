"""Pure typed risk rules. Configuration and input reliability are always explicit."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from pam.calculation.context import (
    CalculatedMetric, EvaluationState, InputDate, MAX_REFERENCES, MAX_PROVENANCE_REFERENCES,
    arithmetic, canonical_json, digest, ordered_dates, ordered_refs, require_bool, require_decimal,
)
from pam.core.references import EntityRef
from pam.core.values import require_identifier

MAX_RULES = MAX_REFERENCES
MAX_DEPENDENCIES = 64
MAX_ITEMS = MAX_PROVENANCE_REFERENCES
RULE_EVALUATOR_VERSION = "wu-009.v2"


class RiskLevel(StrEnum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    RED = "RED"


class InvestmentRiskStatus(StrEnum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    RED = "RED"
    NOT_EVALUATED = "NOT_EVALUATED"


class DataStatus(StrEnum):
    FRESH = "FRESH"
    STALE = "STALE"
    MISSING = "MISSING"
    CONFLICT = "CONFLICT"


class RiskDomain(StrEnum):
    ALLOCATION = "ALLOCATION"
    BOND_DURATION = "BOND_DURATION"
    BOND_YTM = "BOND_YTM"
    LIQUIDITY = "LIQUIDITY"
    EXECUTION = "EXECUTION"


class Applicability(StrEnum):
    APPLICABLE = "APPLICABLE"
    NO_EXPOSURE = "NO_EXPOSURE"
    DISABLED = "DISABLED"


class FindingLifecycle(StrEnum):
    CURRENT = "CURRENT"
    RESOLVED = "RESOLVED"
    HISTORICAL = "HISTORICAL"
    INACTIVE = "INACTIVE"


class YTMMode(StrEnum):
    DISABLED = "DISABLED"
    FIXED_RANGE = "FIXED_RANGE"
    MARKET_MEDIAN = "MARKET_MEDIAN"
    WEIGHTED_BENCHMARK = "WEIGHTED_BENCHMARK"


class ExecutionState(StrEnum):
    NORMAL = "NORMAL"
    CONSTRAINED = "CONSTRAINED"
    SUSPENDED = "SUSPENDED"


def _text(value, *, limit=4096):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Nonempty bounded text required.")
    return value


def _enum(value, kind):
    if not isinstance(value, kind):
        raise TypeError("Explicit typed " + kind.__name__ + " required.")


def _vector(items, kind, *, limit=MAX_ITEMS):
    if not isinstance(items, tuple) or len(items) > limit:
        raise ValueError("Bounded immutable tuple required.")
    if any(not isinstance(item, kind) for item in items):
        raise TypeError("Typed tuple items required.")
    return items


def aggregate_data_status(statuses: tuple[DataStatus, ...]) -> DataStatus:
    """MD-04 priority over explicit data classifications, independent of risk."""
    _vector(statuses, DataStatus, limit=MAX_ITEMS + 1)
    if not statuses:
        raise ValueError("At least one explicit data status required.")
    priority = {DataStatus.FRESH: 0, DataStatus.STALE: 1,
                DataStatus.MISSING: 2, DataStatus.CONFLICT: 3}
    return max(statuses, key=priority.__getitem__)


def _ids(items):
    _vector(items, str, limit=MAX_DEPENDENCIES)
    for item in items:
        require_identifier(item)
    if len(set(items)) != len(items):
        raise ValueError("Duplicate dependency identity.")
    return tuple(sorted(items))


def _strategy(ref):
    if not isinstance(ref, EntityRef) or ref.entity_type != "strategy_version" or ref.version is None:
        raise ValueError("Explicit versioned strategy reference required.")


def _evidence(dates, refs):
    _vector(dates, InputDate, limit=MAX_REFERENCES)
    refs = ordered_refs(refs, limit=MAX_PROVENANCE_REFERENCES)
    dates = ordered_dates(dates)
    if any(item.reference not in refs for item in dates):
        raise ValueError("Dates must retain their actual provenance references.")
    return dates, refs


@dataclass(frozen=True)
class RuleKey:
    rule_id: str
    rule_version: str
    module: RiskDomain
    scope: str

    def __post_init__(self):
        require_identifier(self.rule_id)
        _text(self.rule_version, limit=128)
        _enum(self.module, RiskDomain)
        require_identifier(self.scope)


@dataclass(frozen=True)
class RuleDefinition(RuleKey):
    critical: bool
    dependency_ids: tuple[str, ...]
    unit: str
    applicability: Applicability
    applicability_reason: str | None

    def __post_init__(self):
        super().__post_init__()
        require_bool(self.critical)
        object.__setattr__(self, "dependency_ids", _ids(self.dependency_ids))
        if not self.dependency_ids:
            raise ValueError("Explicit dependency identities required.")
        _text(self.unit, limit=64)
        _enum(self.applicability, Applicability)
        if self.applicability != Applicability.APPLICABLE:
            _text(self.applicability_reason)
        elif self.applicability_reason is not None:
            raise ValueError("Applicable rules cannot carry a non-applicability reason.")

    @property
    def key(self):
        return RuleKey(self.rule_id, self.rule_version, self.module, self.scope)


@dataclass(frozen=True)
class IntervalTarget:
    lower: Decimal | None
    upper: Decimal | None
    lower_tolerance: Decimal | None
    upper_tolerance: Decimal | None
    unit: str

    def __post_init__(self):
        _text(self.unit, limit=64)
        for value in (self.lower, self.upper, self.lower_tolerance, self.upper_tolerance):
            if value is not None:
                require_decimal(value)
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("Lower target exceeds upper target.")
        if any(v is not None and v < 0 for v in (self.lower_tolerance, self.upper_tolerance)):
            raise ValueError("Tolerance must be nonnegative.")

    @property
    def complete(self):
        return all(v is not None for v in (self.lower, self.upper, self.lower_tolerance, self.upper_tolerance))


@dataclass(frozen=True)
class IntervalRule:
    definition: RuleDefinition
    target: IntervalTarget | None
    current_dependency_id: str
    configuration_dependency_id: str

    def __post_init__(self):
        if not isinstance(self.definition, RuleDefinition):
            raise TypeError("Typed rule definition required.")
        if self.definition.module == RiskDomain.EXECUTION:
            raise ValueError("Execution consumes its own typed state and policy.")
        if self.target is not None:
            if not isinstance(self.target, IntervalTarget):
                raise TypeError("Typed target required.")
            if self.target.unit != self.definition.unit:
                raise ValueError("Target/rule unit mismatch.")
        _rule_dependency_ids(self.definition, self.current_dependency_id, self.configuration_dependency_id)


def _rule_dependency_ids(definition, current, configuration):
    if current == configuration or any(i not in definition.dependency_ids for i in (current, configuration)):
        raise ValueError("Distinct current/configuration dependencies must belong to rule identity.")


@dataclass(frozen=True)
class DependencyInput:
    dependency_id: str
    metric: CalculatedMetric | None
    data_status: DataStatus
    reliable_for_rule: bool
    reason: str | None
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]

    def __post_init__(self):
        require_identifier(self.dependency_id)
        if self.metric is not None and not isinstance(self.metric, CalculatedMetric):
            raise TypeError("Typed CalculatedMetric required.")
        _enum(self.data_status, DataStatus)
        require_bool(self.reliable_for_rule)
        if self.reason is not None:
            _text(self.reason)
        dates, refs = self.input_dates, self.provenance
        if self.metric is not None:
            _vector(dates, InputDate, limit=MAX_REFERENCES)
            _vector(refs, EntityRef, limit=MAX_PROVENANCE_REFERENCES)
            dates = tuple(set((*dates, *self.metric.input_dates)))
            refs = tuple(set((*refs, *self.metric.provenance)))
        dates, refs = _evidence(dates, refs)
        object.__setattr__(self, "input_dates", dates)
        object.__setattr__(self, "provenance", refs)


@dataclass(frozen=True)
class ExecutionInput:
    dependency_id: str
    state: ExecutionState | None
    data_status: DataStatus
    reliable_for_rule: bool
    reason: str | None
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]

    def __post_init__(self):
        require_identifier(self.dependency_id)
        if self.state is not None:
            _enum(self.state, ExecutionState)
        _enum(self.data_status, DataStatus)
        require_bool(self.reliable_for_rule)
        if self.reason is not None:
            _text(self.reason)
        dates, refs = _evidence(self.input_dates, self.provenance)
        object.__setattr__(self, "input_dates", dates)
        object.__setattr__(self, "provenance", refs)


@dataclass(frozen=True)
class ExecutionPolicy:
    """Caller-defined state-to-level policy; deliberately no business defaults."""

    levels: tuple[tuple[ExecutionState, RiskLevel], ...]

    def __post_init__(self):
        _vector(self.levels, tuple, limit=len(ExecutionState))
        for pair in self.levels:
            if len(pair) != 2:
                raise ValueError("Typed execution state/level pair required.")
            _enum(pair[0], ExecutionState)
            _enum(pair[1], RiskLevel)
        if len({state for state, _ in self.levels}) != len(self.levels):
            raise ValueError("Duplicate execution policy state.")
        object.__setattr__(self, "levels", tuple(sorted(self.levels, key=lambda p: p[0].value)))


@dataclass(frozen=True)
class ExecutionRule:
    definition: RuleDefinition
    policy: ExecutionPolicy | None
    current_dependency_id: str
    configuration_dependency_id: str

    def __post_init__(self):
        if not isinstance(self.definition, RuleDefinition):
            raise TypeError("Typed rule definition required.")
        if self.definition.module != RiskDomain.EXECUTION or self.definition.unit != "execution_state":
            raise ValueError("Execution rule requires its domain and state unit.")
        if self.policy is not None and not isinstance(self.policy, ExecutionPolicy):
            raise TypeError("Typed execution policy required.")
        _rule_dependency_ids(self.definition, self.current_dependency_id, self.configuration_dependency_id)


@dataclass(frozen=True)
class DataIssue:
    dependency_id: str
    data_status: DataStatus
    reason: str
    affected_rule_keys: tuple[RuleKey, ...]
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]
    reliable_for_rule: bool | None

    def __post_init__(self):
        require_identifier(self.dependency_id)
        _enum(self.data_status, DataStatus)
        _text(self.reason)
        _vector(self.affected_rule_keys, RuleKey, limit=MAX_RULES)
        object.__setattr__(self, "affected_rule_keys", tuple(sorted(set(self.affected_rule_keys), key=canonical_json)))
        dates, refs = _evidence(self.input_dates, self.provenance)
        object.__setattr__(self, "input_dates", dates)
        object.__setattr__(self, "provenance", refs)
        if self.reliable_for_rule is not None:
            require_bool(self.reliable_for_rule)


@dataclass(frozen=True)
class DataEvaluation:
    data_status: DataStatus
    data_issues: tuple[DataIssue, ...]

    def __post_init__(self):
        _enum(self.data_status, DataStatus)
        _vector(self.data_issues, DataIssue)
        object.__setattr__(self, "data_issues", tuple(sorted(set(self.data_issues), key=canonical_json)))
        object.__setattr__(self, "data_status", aggregate_data_status(
            (self.data_status, *(issue.data_status for issue in self.data_issues))))


@dataclass(frozen=True)
class InfoItem:
    item_id: str
    reason: str
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]

    def __post_init__(self):
        require_identifier(self.item_id)
        _text(self.reason)
        dates, refs = _evidence(self.input_dates, self.provenance)
        object.__setattr__(self, "input_dates", dates)
        object.__setattr__(self, "provenance", refs)


@dataclass(frozen=True)
class RuleEvaluation:
    definition: RuleDefinition
    strategy_version_ref: EntityRef
    lifecycle: FindingLifecycle
    applicable: bool
    status: InvestmentRiskStatus | None
    current: Decimal | ExecutionState | None
    target: IntervalTarget | ExecutionPolicy | None
    reason: str
    missing_dependency_ids: tuple[str, ...]
    dependencies: tuple[DependencyInput | ExecutionInput, ...]
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]
    rule_input_manifest: str
    source_rule: IntervalRule | ExecutionRule
    ytm_mode: YTMMode | None

    def __post_init__(self):
        if not isinstance(self.definition, RuleDefinition):
            raise TypeError("Typed rule definition required.")
        _strategy(self.strategy_version_ref)
        _enum(self.lifecycle, FindingLifecycle)
        require_bool(self.applicable)
        _text(self.reason)
        if self.status is not None:
            _enum(self.status, InvestmentRiskStatus)
        if (self.status is not None) != self.applicable:
            raise ValueError("Not applicable is separate from NOT_EVALUATED.")
        if self.current is not None and not isinstance(self.current, ExecutionState):
            require_decimal(self.current, calculated=True)
        if self.target is not None and not isinstance(self.target, (IntervalTarget, ExecutionPolicy)):
            raise TypeError("Typed target/policy required.")
        ids = _ids(self.missing_dependency_ids)
        if any(i not in self.definition.dependency_ids for i in ids):
            raise ValueError("Unknown dependencies must belong to the rule.")
        if bool(ids) != (self.status == InvestmentRiskStatus.NOT_EVALUATED):
            raise ValueError("Unknown rules require explicit unavailable dependencies.")
        object.__setattr__(self, "missing_dependency_ids", ids)
        _vector(self.dependencies, (DependencyInput, ExecutionInput), limit=MAX_DEPENDENCIES)
        dates, refs = _evidence(self.input_dates, self.provenance)
        if self.strategy_version_ref not in refs:
            raise ValueError("Rule provenance requires its strategy version.")
        if dates != self.input_dates or refs != self.provenance:
            raise ValueError("Canonical evidence required.")
        if not isinstance(self.rule_input_manifest, str) or len(self.rule_input_manifest) > 2_000_000:
            raise ValueError("Bounded canonical rule input manifest required.")
        if isinstance(self.source_rule, IntervalRule):
            expected = _interval_values(self.source_rule, strategy_version_ref=self.strategy_version_ref,
                dependencies=self.dependencies, lifecycle=self.lifecycle, ytm_mode=self.ytm_mode)
        elif isinstance(self.source_rule, ExecutionRule):
            if self.ytm_mode is not None:
                raise ValueError("Execution rules do not consume YTM mode.")
            expected = _execution_values(self.source_rule, strategy_version_ref=self.strategy_version_ref,
                dependencies=self.dependencies, lifecycle=self.lifecycle)
        else:
            raise TypeError("Typed source rule required.")
        if any(getattr(self, name) != value for name, value in expected.items()):
            raise ValueError("Result contradicts its explicit source rule/dependencies/evidence.")

    @property
    def rule_id(self):
        return self.definition.rule_id

    @property
    def rule_version(self):
        return self.definition.rule_version

    @property
    def module(self):
        return self.definition.module

    @property
    def scope(self):
        return self.definition.scope

    @property
    def critical(self):
        return self.definition.critical

    @property
    def unit(self):
        return self.definition.unit

    @property
    def level(self):
        return None if self.status in (None, InvestmentRiskStatus.NOT_EVALUATED) else RiskLevel(self.status.value)

    @property
    def data_date(self):
        return min((d.as_of_date for d in self.input_dates), default=None)

    @property
    def input_hash(self):
        return digest(self.rule_input_manifest)


def _dependencies(items, strategy_version_ref):
    _vector(items, (DependencyInput, ExecutionInput), limit=MAX_DEPENDENCIES)
    if len({d.dependency_id for d in items}) != len(items):
        raise ValueError("Duplicate input dependency identity.")
    for dep in items:
        if isinstance(dep, DependencyInput) and dep.metric is not None and dep.metric.context.strategy_version_ref != strategy_version_ref:
            raise ValueError("Metric belongs to a different explicit strategy version.")
    return tuple(sorted(items, key=lambda d: d.dependency_id))


def _missing(definition, dependencies, configuration_id):
    supplied = {d.dependency_id: d for d in dependencies}
    missing, reasons = [], []
    for identity in definition.dependency_ids:
        dep = supplied.get(identity)
        if identity == configuration_id:
            if dep is not None and (not dep.reliable_for_rule or
                (isinstance(dep, DependencyInput) and dep.metric is not None and dep.metric.state == EvaluationState.NOT_EVALUATED)):
                missing.append(identity)
                reasons.append(identity + ":" + (dep.reason or "CONFIGURATION_UNRELIABLE"))
            continue
        if dep is None or (isinstance(dep, DependencyInput) and dep.metric is None) or (isinstance(dep, ExecutionInput) and dep.state is None):
            missing.append(identity)
            reasons.append(identity + ":" + (dep.reason if dep is not None and dep.reason else "INPUT_MISSING"))
        elif not dep.reliable_for_rule or (isinstance(dep, DependencyInput) and dep.metric.state == EvaluationState.NOT_EVALUATED):
            missing.append(identity)
            metric_reason = dep.metric.not_evaluated_reason if isinstance(dep, DependencyInput) else None
            reasons.append(identity + ":" + (metric_reason or dep.reason or "INPUT_UNRELIABLE"))
    return missing, reasons


def _dependency_manifest(dep):
    """Reference WU-008's manifest hash instead of copying its potentially large tree."""
    value = {"dependency_id": dep.dependency_id, "data_status": dep.data_status,
        "reliable_for_rule": dep.reliable_for_rule, "reason": dep.reason,
        "input_dates": dep.input_dates, "provenance": dep.provenance}
    if isinstance(dep, DependencyInput):
        m = dep.metric
        value["metric"] = None if m is None else {"input_hash": m.input_hash,
            "context_hash": m.context.input_hash, "value": m.value, "unit": m.unit,
            "state": m.state, "not_evaluated_reason": m.not_evaluated_reason,
            "as_of_date": m.as_of_date}
    else:
        value["execution_state"] = dep.state
    return value


def _result_values(definition, strategy, lifecycle, dependencies, target, status, current, reasons, missing, *, inputs, applicable=True):
    dates = ordered_dates(tuple(set(d for dep in dependencies for d in dep.input_dates)))
    refs = ordered_refs(tuple(set((strategy, *(r for dep in dependencies for r in dep.provenance)))),
                        limit=MAX_PROVENANCE_REFERENCES)
    manifest = canonical_json({"evaluator_version": RULE_EVALUATOR_VERSION, "definition": definition, "strategy_version_ref": strategy,
        "dependencies": tuple(_dependency_manifest(d) for d in dependencies), "inputs": inputs, "lifecycle": lifecycle})
    if missing:
        status = InvestmentRiskStatus.NOT_EVALUATED
    return dict(definition=definition, strategy_version_ref=strategy, lifecycle=lifecycle,
        applicable=applicable, status=status, current=current, target=target,
        reason="; ".join(sorted(set(reasons))), missing_dependency_ids=tuple(sorted(set(missing))),
        dependencies=dependencies, input_dates=dates, provenance=refs, rule_input_manifest=manifest,
        source_rule=inputs["rule"] if isinstance(inputs, dict) else inputs,
        ytm_mode=inputs["ytm_mode"] if isinstance(inputs, dict) else None)


def _rule_dependencies(strategy, lifecycle, dependencies, *, ytm_mode=None):
    _strategy(strategy)
    _enum(lifecycle, FindingLifecycle)
    if ytm_mode is not None:
        _enum(ytm_mode, YTMMode)
    return _dependencies(dependencies, strategy)


def _interval_values(rule: IntervalRule, *, strategy_version_ref: EntityRef,
                      dependencies: tuple[DependencyInput, ...],
                      lifecycle: FindingLifecycle = FindingLifecycle.CURRENT,
                      ytm_mode: YTMMode | None = None):
    if not isinstance(rule, IntervalRule):
        raise TypeError("Typed interval rule required.")
    dependencies = _rule_dependencies(strategy_version_ref, lifecycle, dependencies, ytm_mode=ytm_mode)
    if any(not isinstance(d, DependencyInput) for d in dependencies):
        raise TypeError("Interval dependencies must be typed metric inputs.")
    definition, target = rule.definition, rule.target
    payload = {"rule": rule, "ytm_mode": ytm_mode}
    if definition.applicability != Applicability.APPLICABLE:
        return _result_values(definition, strategy_version_ref, lifecycle, dependencies, target, None, None,
            [definition.applicability_reason], [], inputs=payload, applicable=False)
    if definition.module == RiskDomain.BOND_YTM and ytm_mode == YTMMode.DISABLED:
        return _result_values(definition, strategy_version_ref, lifecycle, dependencies, target, None, None,
            ["YTM_DISABLED"], [], inputs=payload, applicable=False)
    current_dep = next((d for d in dependencies if d.dependency_id == rule.current_dependency_id), None)
    metric = current_dep.metric if current_dep is not None else None
    if metric is not None and metric.unit != definition.unit:
        raise ValueError("Metric/rule unit mismatch.")
    missing, reasons = _missing(definition, dependencies, rule.configuration_dependency_id)
    if definition.module == RiskDomain.BOND_YTM and ytm_mode is None:
        missing.append(rule.configuration_dependency_id)
        reasons.append("YTM_MODE_MISSING")
    if target is None or not target.complete:
        missing.append(rule.configuration_dependency_id)
        reasons.append("TARGET_OR_TOLERANCE_MISSING")
    value = metric.value if metric is not None else None
    status = None
    if not missing:
        with arithmetic():
            if target.lower <= value <= target.upper:
                status = InvestmentRiskStatus.GREEN
            elif target.lower - target.lower_tolerance <= value <= target.upper + target.upper_tolerance:
                status = InvestmentRiskStatus.YELLOW
            else:
                status = InvestmentRiskStatus.RED
        reasons = ["WITHIN_TARGET" if status == InvestmentRiskStatus.GREEN else "MANUAL_REVIEW_DEVIATION"]
    return _result_values(definition, strategy_version_ref, lifecycle, dependencies, target, status, value,
                   reasons, missing, inputs=payload)


def _execution_values(rule: ExecutionRule, *, strategy_version_ref: EntityRef,
                       dependencies: tuple[DependencyInput | ExecutionInput, ...],
                       lifecycle: FindingLifecycle = FindingLifecycle.CURRENT):
    if not isinstance(rule, ExecutionRule):
        raise TypeError("Typed execution rule required.")
    dependencies = _rule_dependencies(strategy_version_ref, lifecycle, dependencies)
    definition, policy = rule.definition, rule.policy
    if definition.applicability != Applicability.APPLICABLE:
        return _result_values(definition, strategy_version_ref, lifecycle, dependencies, policy, None, None,
            [definition.applicability_reason], [], inputs=rule, applicable=False)
    dep = next((d for d in dependencies if d.dependency_id == rule.current_dependency_id), None)
    if dep is not None and not isinstance(dep, ExecutionInput):
        raise TypeError("Typed execution state input required.")
    missing, reasons = _missing(definition, dependencies, rule.configuration_dependency_id)
    state = dep.state if dep is not None else None
    levels = dict(policy.levels) if policy is not None else {}
    if not levels or (state is not None and state not in levels):
        missing.append(rule.configuration_dependency_id)
        reasons.append("EXECUTION_POLICY_MISSING")
    status = None
    if not missing:
        status = InvestmentRiskStatus(levels[state].value)
        reasons = ["EXECUTION_STATE_" + state.value if status == InvestmentRiskStatus.GREEN
            else "MANUAL_REVIEW_EXECUTION_CONSTRAINT:" + state.value]
    return _result_values(definition, strategy_version_ref, lifecycle, dependencies, policy, status, state,
        reasons, missing, inputs=rule)


def evaluate_interval(rule: IntervalRule, *, strategy_version_ref: EntityRef,
                      dependencies: tuple[DependencyInput, ...],
                      lifecycle: FindingLifecycle = FindingLifecycle.CURRENT,
                      ytm_mode: YTMMode | None = None) -> RuleEvaluation:
    return RuleEvaluation(**_interval_values(rule, strategy_version_ref=strategy_version_ref,
        dependencies=dependencies, lifecycle=lifecycle, ytm_mode=ytm_mode))


def evaluate_execution(rule: ExecutionRule, *, strategy_version_ref: EntityRef,
                       dependencies: tuple[DependencyInput | ExecutionInput, ...],
                       lifecycle: FindingLifecycle = FindingLifecycle.CURRENT) -> RuleEvaluation:
    return RuleEvaluation(**_execution_values(rule, strategy_version_ref=strategy_version_ref,
        dependencies=dependencies, lifecycle=lifecycle))
