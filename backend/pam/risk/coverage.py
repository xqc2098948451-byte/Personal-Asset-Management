"""Coverage measures evaluation, independently of the final investment risk status."""

from dataclasses import dataclass

from pam.calculation.context import canonical_json
from .rules import FindingLifecycle, InvestmentRiskStatus, MAX_RULES, RuleEvaluation, RuleKey, _vector


@dataclass(frozen=True)
class EvaluationCoverage:
    current_rule_keys: tuple[RuleKey, ...]
    applicable_rule_keys: tuple[RuleKey, ...]
    evaluable_rule_keys: tuple[RuleKey, ...]
    unknown_rule_keys: tuple[RuleKey, ...]
    critical_unknown_rule_keys: tuple[RuleKey, ...]
    not_applicable_rule_keys: tuple[RuleKey, ...]

    @property
    def total_current_rules(self):
        return len(self.current_rule_keys)

    @property
    def applicable_rules(self):
        return len(self.applicable_rule_keys)

    @property
    def evaluable_applicable_rules(self):
        return len(self.evaluable_rule_keys)

    @property
    def critical_unknown_rules(self):
        return len(self.critical_unknown_rule_keys)

    @property
    def not_applicable_rules(self):
        return len(self.not_applicable_rule_keys)

    @property
    def complete(self):
        return bool(self.current_rule_keys) and not self.unknown_rule_keys


def current_rules(results):
    _vector(results, RuleEvaluation, limit=MAX_RULES)
    current = tuple(sorted((r for r in results if r.lifecycle == FindingLifecycle.CURRENT),
        key=lambda r: canonical_json(r.definition.key)))
    # Two versions of one current rule/scope are contradictory, not two independent rules.
    identities = [(r.rule_id, r.module, r.scope) for r in current]
    if len(set(identities)) != len(identities):
        raise ValueError("Duplicate current rule/scope identity.")
    return current


def evaluation_coverage(results: tuple[RuleEvaluation, ...]) -> EvaluationCoverage:
    current = current_rules(results)
    return EvaluationCoverage(
        tuple(r.definition.key for r in current),
        tuple(r.definition.key for r in current if r.applicable),
        tuple(r.definition.key for r in current if r.level is not None),
        tuple(r.definition.key for r in current if r.status == InvestmentRiskStatus.NOT_EVALUATED),
        tuple(r.definition.key for r in current if r.status == InvestmentRiskStatus.NOT_EVALUATED and r.critical),
        tuple(r.definition.key for r in current if not r.applicable),
    )
