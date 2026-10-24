"""RiskDTO: publish WU021 persisted assessments/findings, never aggregate."""
from pam.calculation.models import Finding, ResolvedRiskEvent, RiskAssessment
from pam.risk.rules import DataStatus, InvestmentRiskStatus, RiskLevel
from .common import AssetReadError, CurrentAssetReadContext, owner_get, pagination_query
from .metrics import public_value

RISK_GOAL_READ_SCHEMA_VERSION = 'risk-goal-read-v1'


def finding_dto(payload, *, identity=None):
    """Explicit public fields; internal canonical input manifests stay private."""
    fields = ('definition', 'strategy_version_ref', 'lifecycle', 'applicable', 'status',
              'current', 'target', 'reason', 'missing_dependency_ids', 'input_dates', 'provenance', 'input_hash')
    result = public_value({key: payload[key] for key in fields})
    definition = result['definition']
    dates = result['input_dates']
    result.update(rule_id=definition['rule_id'], rule_version=definition['rule_version'],
        module=definition['module'], scope=definition['scope'], critical=definition['critical'],
        level=result['status'] if result['status'] in RiskLevel else None,
        target_or_threshold=result['target'], data_date=min((d['as_of_date'] for d in dates), default=None))
    if identity is not None:
        result['finding_id'] = str(identity)
    return result


def _current(owner_id):
    ctx = CurrentAssetReadContext.load(owner_id)
    assessment = RiskAssessment.objects.get(run_id=ctx.run_id, run__owner_id=owner_id)
    assessment.clean()
    InvestmentRiskStatus(assessment.investment_risk_status)
    DataStatus(assessment.data_status)
    if assessment.worst_known_risk is not None:
        RiskLevel(assessment.worst_known_risk)
    rows = {tuple(getattr(f, k) for k in ('rule_id', 'rule_version', 'module', 'scope')): f
            for f in Finding.objects.filter(assessment=assessment, lifecycle='CURRENT')}
    def findings(payloads):
        result = []
        for payload in payloads:
            definition = payload['definition']
            row = rows[tuple(definition[k] for k in ('rule_id', 'rule_version', 'module', 'scope'))]
            if row.payload != payload or row.status != payload['status']:
                raise ValueError('Inconsistent persisted finding.')
            result.append(finding_dto(row.payload, identity=row.pk))
        return result
    stored = ctx.assessment['risk_evaluation']
    data = dict(current_or_resolved='current', assessment_id=str(assessment.pk),
        investment_risk_status=assessment.investment_risk_status, data_status=assessment.data_status,
        worst_known_risk=assessment.worst_known_risk, evaluation_coverage=assessment.coverage,
        unknown_rules=findings(assessment.unknown_rules), known_findings=findings(assessment.known_findings),
        not_applicable_rules=findings(assessment.not_applicable_rules), info_items=assessment.info_items,
        data_evaluation=assessment.data_evaluation, data_issues=assessment.data_evaluation['data_issues'],
        reason=stored['reason'], input_hash=assessment.aggregate_hash)
    body = ctx.envelope(data)
    body['schema_version'] = RISK_GOAL_READ_SCHEMA_VERSION
    return body


def _resolved(owner_id, query):
    events = ResolvedRiskEvent.objects.filter(new_assessment__run__owner_id=owner_id,
        previous_finding__assessment__run__owner_id=owner_id).select_related(
            'previous_finding__assessment__run', 'new_assessment__run').order_by('created_at', 'id')
    count = events.count()
    result = []
    for event in events[query['offset']:query['offset'] + query['limit']]:
        old, new = event.previous_finding, event.new_assessment
        old_run, new_run = old.assessment.run, new.run
        result.append(dict(id=str(event.pk), previous_finding_id=str(old.pk),
            previous_assessment_id=str(old.assessment_id), previous_run_id=str(old_run.pk),
            previous_strategy_version_id=str(old_run.strategy_version_id),
            rule_id=old.rule_id, rule_version=old.rule_version, module=old.module, scope=old.scope,
            finding=finding_dto(old.payload, identity=old.pk), resolution_reason=event.reason,
            resolved_at=event.created_at.isoformat(), created_at=event.created_at.isoformat(),
            new_assessment_id=str(new.pk), new_run_id=str(new_run.pk),
            new_strategy_version_id=str(new_run.strategy_version_id),
            valuation_date=new_run.valuation_date.isoformat(), calculated_at=new_run.created_at.isoformat()))
    return dict(data=public_value(dict(current_or_resolved='resolved', resolved_findings=result)),
        schema_version=RISK_GOAL_READ_SCHEMA_VERSION, run_id=None, strategy_version_id=None,
        calculated_at=None, valuation_date=None, input_dates=[],
        pagination=dict(limit=query['limit'], offset=query['offset'], count=count))


@owner_get(selectors=('current_or_resolved', 'limit', 'offset'))
def risk(owner_id, query):
    mode = query.get('current_or_resolved', 'current')
    if mode not in ('current', 'resolved') or mode == 'current' and {'limit', 'offset'} & query.keys():
        raise AssetReadError('INVALID_REQUEST')
    if mode == 'current':
        return _current(owner_id)
    return _resolved(owner_id, pagination_query(query))
