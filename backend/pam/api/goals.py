"""Exact-version GoalDTO. All planning arithmetic remains in RC06 domain code."""
from datetime import date
from decimal import Decimal
import json
from uuid import UUID

from django.db.models import Q

from pam.calculation.allocation import AllocationResult
from pam.calculation.context import CalculatedMetric, EvaluationState, InputDate, Reason
from pam.calculation.goals import GoalDefinition, assess_goal
from pam.calculation.inputs import context_from
from pam.calculation.models import CurrentAssessment, ValuationRun
from pam.core.references import EntityRef, RevisionRef, SourceRef, require_uuid
from pam.strategy.models import StrategyVersion
from pam.strategy.service import configuration
from .metrics import compact_input_dates
from .common import AssetReadError, CurrentAssetReadContext, owner_get
from .metrics import metric_dto, public_value
from .risk import RISK_GOAL_READ_SCHEMA_VERSION

GOAL_METRICS = dict(current_assets='CNY', target_assets='CNY', completion='fraction',
    emergency_coverage_months='months', remaining_years='years', projected_assets='CNY')
PLANNING_BASIS = 'YEAR_END_CONTINUOUS_PLANNING_APPROXIMATION'


def _reference(value):
    value = value['$ref']
    kind = value['entity_type']
    cls = RevisionRef if kind.endswith('_revision') else SourceRef if kind == 'market_source' else EntityRef
    return cls.from_dict(value)


def _domain_metric(row, context):
    """Restore an immutable published metric, including its exact evidence/hash."""
    dates = tuple(InputDate(d['kind'], _reference(d['reference']), date.fromisoformat(d['as_of_date']['$date']))
                  for d in row.input_dates)
    row.clean()
    return CalculatedMetric(None if row.value is None else Decimal(row.value), row.unit, row.as_of_date,
        dates, tuple(_reference(r) for r in row.provenance), EvaluationState(row.state),
        None if row.not_evaluated_reason is None else Reason(row.not_evaluated_reason),
        context, row.input_manifest, row.input_hash)


def _goal_definition(version, assumptions):
    values = dict(assumptions)
    for name in ('target_assets', 'monthly_living_expense', 'planning_return', 'annual_contribution'):
        values[name] = None if values[name] is None else Decimal(values[name])
    for name in ('target_date', 'age_reference_date'):
        values[name] = None if values[name] is None else date.fromisoformat(values[name])
    return GoalDefinition(version.reference, **values)


def _path_dto(metric):
    return metric_dto(dict(metric_key='goal.path_assets', value=metric.value, unit=metric.unit,
        state=metric.state, as_of_date=metric.as_of_date,
        input_dates=compact_input_dates(dict(kind=d.kind, reference=d.reference.to_dict(), as_of_date=d.as_of_date) for d in metric.input_dates),
        provenance=[r.to_dict() for r in metric.provenance], not_evaluated_reason=metric.not_evaluated_reason))


def _from_run(owner_id, version, run, current, assumptions):
    """Read only: no capture, calculation publication, account or market lookups."""
    run.clean()
    run.capture.clean()
    run.assessment.clean()
    context = context_from(run.capture)
    manifest = json.loads(run.input_manifest)
    if (run.owner_id != owner_id or run.strategy_version_id != version.pk
            or context.input_hash != run.context_hash
            or run.capture.manifest != run.input_manifest
            or manifest['owner_id'] != owner_id
            or manifest['strategy_id'] != str(version.pk)
            or manifest['strategy_hash'] != version.content_hash
            or manifest['strategy_configuration'] != configuration(version)):
        raise ValueError('Inconsistent exact goal publication.')
    rows = {r.metric_key: r for r in run.metrics.all()}
    if any(r.context_hash != run.context_hash or r.calculator_version != run.calculator_version for r in rows.values()):
        raise ValueError('Inconsistent metric context.')
    allocation_fields = ('personal_total', 'strategic_base', 'equity', 'bond', 'gold',
                         'emergency_cash', 'active_cash', 'pending_cash')
    allocation = AllocationResult(**{name: _domain_metric(rows['allocation.' + name], context)
        for name in allocation_fields}, top_level_weights=(), equity_bucket_weights=(),
        # RC06 consumes only personal_total and emergency_cash; these allocation
        # metadata fields are not planning inputs and are not published here.
        coverage_complete=False,
        unavailable_revisions=(), intended_attributions=())
    goal = assess_goal(context, allocation, _goal_definition(version, assumptions),
        current_assets=_domain_metric(rows['goal.current_assets'], context) if manifest.get('financial_state_policy') else None)
    # WU021's six persisted metrics are authoritative. The reconstructed domain
    # result supplies only path/status/basis, which WU021 does not persist.
    metrics = {}
    for key, unit in GOAL_METRICS.items():
        row = rows.get('goal.' + key)
        if row is not None:
            row.clean()
        source = (None if row is None else {f.name: getattr(row, f.name) for f in row._meta.fields})
        metrics[key] = metric_dto(source, metric_key='goal.' + key, unit=unit)
    binding = (current.envelope({}) if current is not None else dict(run_id=str(run.pk),
        strategy_version_id=str(version.pk), data_generation=run.data_generation,
        valuation_date=run.valuation_date.isoformat(), calculated_at=run.created_at.isoformat(),
        input_dates=compact_input_dates(public_value(json.loads(run.compact_manifest)['date_vector']))))
    return binding, dict(**metrics, path_status=goal.path_status,
        not_evaluated_reason=goal.not_evaluated_reason,
        path_points=[dict(years=public_value(p.years), assets=_path_dto(p.assets)) for p in goal.path_points],
        planning_basis=goal.planning_basis, investment_risk_status=run.assessment.investment_risk_status,
        data_status=run.assessment.data_status)


@owner_get(selectors=('strategy_version_id',))
def goals(owner_id, query):
    explicit = query.get('strategy_version_id')
    current = None
    if explicit is None:
        current = CurrentAssetReadContext.load(owner_id)
        identity = UUID(current.strategy_version_id)
    else:
        try:
            identity = require_uuid(UUID(explicit))
            if str(identity) != explicit:
                raise ValueError('Noncanonical UUID.')
        except (ValueError, TypeError, AttributeError):
            raise AssetReadError('INVALID_REQUEST') from None
    scope = Q(created_by_id=owner_id) | Q(created_by__isnull=True, source='INITIAL')
    version = StrategyVersion.objects.filter(scope, pk=identity).first()
    if version is None:
        raise AssetReadError('NOT_FOUND', 404) if explicit else ValueError('Inconsistent current strategy ownership.')
    assumptions = configuration(version)['goal']
    if current is None:
        current_strategy = CurrentAssessment.objects.filter(owner_id=owner_id).values_list(
            'assessment__run__strategy_version_id', flat=True).first()
        if current_strategy == identity:
            current = CurrentAssetReadContext.load(owner_id)
    if current is not None:
        run = ValuationRun.objects.select_related('capture', 'assessment').get(pk=current.run_id, owner_id=owner_id)
    else:
        run = ValuationRun.objects.filter(owner_id=owner_id, strategy_version=version,
            assessment__isnull=False).select_related('capture', 'assessment').order_by(
                '-valuation_at', '-created_at', '-id').first()
    if run is None:
        reason = 'VALUATION_CONTEXT_UNAVAILABLE'
        body = dict(run_id=None, strategy_version_id=str(version.pk), data_generation=None,
                    valuation_date=None, calculated_at=None, input_dates=[])
        data = {key: metric_dto(None, metric_key='goal.' + key, unit=unit, reason=reason)
                for key, unit in GOAL_METRICS.items()}
        data.update(path_status='NOT_EVALUATED', path_points=[], planning_basis=PLANNING_BASIS,
            not_evaluated_reason=reason if assumptions['enabled'] else 'GOAL_DISABLED',
            investment_risk_status='NOT_EVALUATED', data_status='MISSING')
    else:
        body, data = _from_run(owner_id, version, run, current, assumptions)
    data.update(strategy_version_id=str(version.pk), strategy_hash=version.content_hash,
        source=version.source, effective_at=version.effective_at.isoformat(),
        strategy_created_at=version.created_at.isoformat(), assumptions=assumptions)
    body.update(data=public_value(data), schema_version=RISK_GOAL_READ_SCHEMA_VERSION)
    return body
