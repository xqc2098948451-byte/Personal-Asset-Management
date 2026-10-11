from dataclasses import replace

from pam.calculation.context import InputDate, Reason, make_metric
from tests.calculation.helpers import ACCOUNT, DAY, D, STRATEGY, context


def definition(name="allocation", **changes):
    from pam.risk.rules import Applicability, RiskDomain, RuleDefinition
    return RuleDefinition(**(dict(rule_id=name, rule_version="v1", module=RiskDomain.ALLOCATION,
        scope="portfolio", critical=True, dependency_ids=("metric", "parameters"), unit="fraction",
        applicability=Applicability.APPLICABLE, applicability_reason=None) | changes))


def target(**changes):
    from pam.risk.rules import IntervalTarget
    return IntervalTarget(**(dict(lower=D("0.2"), upper=D("0.4"), lower_tolerance=D("0.05"),
        upper_tolerance=D("0.1"), unit="fraction") | changes))


def dependency(value="0.3", **changes):
    from pam.risk.rules import DataStatus, DependencyInput
    metric = make_metric(context(), None if value is None else D(value), "fraction",
        (InputDate("account", ACCOUNT, DAY),), (ACCOUNT,), inputs={"value": value},
        reason=Reason.INPUT_MISSING if value is None else None)
    return DependencyInput(**(dict(dependency_id="metric", metric=metric,
        data_status=DataStatus.FRESH, reliable_for_rule=True, reason=None,
        input_dates=(), provenance=()) | changes))


def evaluate(value="0.3", *, name="allocation", critical=True, lifecycle=None, dep=None, **changes):
    from pam.risk.rules import IntervalRule, evaluate_interval
    rule = IntervalRule(definition(name, critical=critical), target(), "metric", "parameters")
    values = dict(strategy_version_ref=STRATEGY, dependencies=(dep or dependency(value),))
    if lifecycle is not None:
        values["lifecycle"] = lifecycle
    return evaluate_interval(rule, **(values | changes))


def aggregate(results, status=None, **changes):
    from pam.risk.aggregate import aggregate_risk
    from pam.risk.rules import DataEvaluation, DataStatus
    return aggregate_risk(results, strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(status or DataStatus.FRESH, ()), **changes)
