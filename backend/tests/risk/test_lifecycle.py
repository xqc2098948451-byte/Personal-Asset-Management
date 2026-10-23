"""Risk lifecycle integration preserves old findings and independent data status."""
from datetime import date
import pytest

from tests.collector.test_retention_foundation import env, market_template, add
from tests.calculation.test_publication import publication_env, calculate_publish
from tests.assessment_fixtures import controlled_strategy, fund, revise_fund


@pytest.mark.parametrize('reason', ['MARKET_RECOVERED', 'ACCOUNT_UPDATED', 'STRATEGY_SUPERSEDED'])
def test_resolution_reason_and_idempotency_and_current_exclusion(publication_env, reason):
    from pam.calculation.models import Finding, ResolvedRiskEvent, ValuationRun
    from pam.calculation.publication import publish, CurrentAssessmentView
    from pam.risk.lifecycle import append_resolutions
    from pam.core.transactions import run_short_write
    e = publication_env
    e['strategy'] = controlled_strategy(e)
    revision = fund(e)
    row = add(e, date(2020, 1, 1), '100')
    _, _, first = calculate_publish(e, observation_ids=(row.pk,))
    old_findings = list(Finding.objects.filter(assessment_id=first.assessment_id).values())
    if reason == 'MARKET_RECOVERED':
        row = add(e, date(2020, 1, 2), '10')
    elif reason == 'ACCOUNT_UPDATED':
        revise_fund(e, revision, 10000000)
    else:
        e['strategy'] = controlled_strategy(e, equity=('0.8', '1'), cash=('0', '0.2'))
    _, result, second = calculate_publish(e, observation_ids=(row.pk,))
    assert result.risk.investment_risk_status == 'GREEN'
    events = ResolvedRiskEvent.objects.filter(new_assessment_id=second.assessment_id)
    assert events.exists() and set(events.values_list('reason', flat=True)) == {reason}
    count = events.count()
    previous, new = ValuationRun.objects.get(pk=first.run_id).assessment, ValuationRun.objects.get(pk=second.run_id).assessment
    run_short_write(lambda: append_resolutions(previous, new))
    publish(result, owners=e['owners'])
    assert events.count() == count
    from django.db import connection, IntegrityError
    with connection.cursor() as cursor:
        for sql in ('UPDATE calculation_resolvedriskevent SET id=id', 'DELETE FROM calculation_resolvedriskevent'):
            with pytest.raises(IntegrityError, match='IMMUTABLE_RECORD'):
                cursor.execute(sql)
    assert old_findings == list(Finding.objects.filter(assessment_id=first.assessment_id).values())
    view = CurrentAssessmentView(e['owner'].pk).get()
    assert view['risk_evaluation']['investment_risk_status'] == 'GREEN'
    assert all(f['status'] not in ('RED', 'YELLOW') for f in view['risk_evaluation']['current_findings'])


def test_known_red_and_missing_coverage_remain_independent(publication_env):
    from pam.calculation.publication import capture_inputs, calculate, publish
    from pam.risk.rules import DataStatus
    from dataclasses import replace
    e = publication_env
    e['strategy'] = controlled_strategy(e)
    fund(e)
    row = add(e, date(2020, 1, 1), '100')
    _, result, published = calculate_publish(e, observation_ids=(row.pk,))
    # Execution is explicitly missing while allocation has reliable RED.
    assert result.risk.investment_risk_status == 'RED'
    assert result.risk.data_evaluation.data_status == DataStatus.MISSING
    assert result.risk.evaluation_coverage.unknown_rule_keys


def test_single_metric_failure_is_unknown_and_cannot_hide_green(publication_env, monkeypatch):
    from pam.calculation import assessment
    e = publication_env
    e['strategy'] = controlled_strategy(e)
    fund(e)
    row = add(e, date(2020, 1, 1), '10')
    def fail(*a, **k):
        raise ArithmeticError('INJECTED_METRIC_FAILURE')
    monkeypatch.setattr(assessment, 'value_fund', fail)
    _, result, published = calculate_publish(e, observation_ids=(row.pk,))
    assert result.risk.investment_risk_status == 'NOT_EVALUATED'
    assert dict(result.metrics)['allocation.personal_total'].value is None
    metric = next(m for k, m in result.metrics if k.startswith('fund.'))
    assert metric.state == 'NOT_EVALUATED' and metric.not_evaluated_reason == 'NUMERIC_RANGE'
