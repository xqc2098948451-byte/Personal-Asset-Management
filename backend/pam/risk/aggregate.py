"""RC-02 ordered aggregation. Unknown evaluation is never a severity."""

from dataclasses import dataclass

from pam.calculation.context import canonical_json, digest
from pam.core.references import EntityRef
from .coverage import EvaluationCoverage, current_rules, evaluation_coverage
from .rules import (DataEvaluation, DataIssue, DataStatus, InfoItem, InvestmentRiskStatus,
                    MAX_ITEMS, RiskLevel, RuleEvaluation, _strategy, _vector, aggregate_data_status)


@dataclass(frozen=True)
class RiskEvaluation:
    investment_risk_status: InvestmentRiskStatus
    data_evaluation: DataEvaluation
    evaluation_coverage: EvaluationCoverage
    unknown_rules: tuple[RuleEvaluation, ...]
    known_findings: tuple[RuleEvaluation, ...]
    worst_known_risk: RiskLevel | None
    info_items: tuple[InfoItem, ...]
    not_applicable_rules: tuple[RuleEvaluation, ...]
    strategy_version_ref: EntityRef
    reason: str
    canonical_manifest: str
    input_hash: str


def aggregate_risk(results: tuple[RuleEvaluation, ...], *, strategy_version_ref: EntityRef,
                   data_evaluation: DataEvaluation, info_items: tuple[InfoItem, ...] = ()) -> RiskEvaluation:
    _strategy(strategy_version_ref)
    if not isinstance(data_evaluation, DataEvaluation):
        raise TypeError("Explicit independent DataEvaluation required.")
    current = current_rules(results)
    if any(r.strategy_version_ref != strategy_version_ref for r in current):
        raise ValueError("Current results belong to a different explicit strategy version.")
    _vector(info_items, InfoItem)
    infos = tuple(sorted(set(info_items), key=canonical_json))
    coverage = evaluation_coverage(current)
    known = tuple(r for r in current if r.level is not None)
    unknown = tuple(r for r in current if r.status == InvestmentRiskStatus.NOT_EVALUATED)
    # This map deliberately contains only known RiskLevel values.
    severity = {RiskLevel.GREEN: 0, RiskLevel.YELLOW: 1, RiskLevel.RED: 2}
    worst = max((r.level for r in known), key=severity.__getitem__, default=None)
    known = tuple(sorted(known, key=lambda r: (-severity[r.level], canonical_json(r.definition.key))))
    if worst == RiskLevel.RED:
        status, reason = InvestmentRiskStatus.RED, "RELIABLE_RED"
    elif coverage.critical_unknown_rules:
        status, reason = InvestmentRiskStatus.NOT_EVALUATED, "CRITICAL_RULE_UNKNOWN"
    elif worst == RiskLevel.YELLOW:
        status, reason = InvestmentRiskStatus.YELLOW, "RELIABLE_YELLOW"
    elif known:
        status, reason = InvestmentRiskStatus.GREEN, "RELIABLE_GREEN"
    else:
        status, reason = InvestmentRiskStatus.NOT_EVALUATED, "NO_KNOWN_EVALUATION"
    issues = list(data_evaluation.data_issues)
    data_status = data_evaluation.data_status
    for result in current:
        for dep in result.dependencies:
            data_status = aggregate_data_status((data_status, dep.data_status))
            if dep.data_status != DataStatus.FRESH or not dep.reliable_for_rule:
                issues.append(DataIssue(dep.dependency_id, dep.data_status,
                    dep.reason or ("INPUT_UNRELIABLE" if not dep.reliable_for_rule else dep.data_status.value), (result.definition.key,),
                    dep.input_dates, dep.provenance, dep.reliable_for_rule))
                if len(issues) > MAX_ITEMS:
                    raise ValueError("Data issue vector exceeds technical bound.")
    data = DataEvaluation(data_status, tuple(issues))
    manifest = canonical_json({"aggregator_version": "wu-009.v2", "strategy_version_ref": strategy_version_ref,
        "current_rules": tuple((r.definition.key, r.input_hash, r.status, r.current,
            r.missing_dependency_ids, r.applicable) for r in current),
        "data_evaluation": data, "info_items": infos})
    return RiskEvaluation(status, data, coverage, unknown, known, worst, infos,
        tuple(r for r in current if not r.applicable), strategy_version_ref, reason, manifest, digest(manifest))
