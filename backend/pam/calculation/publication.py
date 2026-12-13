"""Atomic publication boundary and read service for future WU024/WU025 consumers."""
from dataclasses import dataclass
import json
from uuid import uuid4

from pam.authentication import managed_accounts
from pam.core.transactions import compare_generation, run_short_write
from pam.core.errors import StaleGeneration
from pam.jobs.scheduler import BatchResult, _check_context, commit_batch
from pam.market.models import MarketState
from pam.risk.aggregate import aggregate_risk
from pam.risk.lifecycle import append_findings, append_resolutions
from .assessment import AssessmentCalculation, calculate, packed
from .context import CalculatedMetric as DomainMetric, canonical_json, digest
from .inputs import (capture_inputs, context_from, register_owners, release_superseded,
    release_capture, account_inputs, confirmation_inputs, exact_replay_available, pin_exact_replay,
    market_leaf_business_date, validate_managed_strategy)
from .models import (InputCapture, CaptureClosure, ValuationRun, CalculatedMetric, RiskAssessment,
    CurrentAssessment, json_text)


class StaleGenerationRetryable(StaleGeneration):
    code = 'STALE_GENERATION_RETRYABLE'


@dataclass(frozen=True)
class PublicationResult:
    run_id: object
    assessment_id: object
    replayed: bool
    protection_release_pending: bool = False


def _validate(calculation):
    if not isinstance(calculation, AssessmentCalculation):
        raise TypeError('Typed assessment calculation required.')
    capture = InputCapture.objects.get(pk=calculation.capture_id)
    ctx = context_from(capture)
    if calculation.context != ctx or calculation.input_hash != capture.input_hash:
        raise ValueError('CAPTURE_CONTEXT_MISMATCH')
    names, metric_hashes = set(), set()
    for name, metric in calculation.metrics:
        if name in names or not isinstance(metric, DomainMetric) or metric.context != ctx:
            raise ValueError('METRIC_CONTEXT_MISMATCH')
        metric.__post_init__()
        names.add(name); metric_hashes.add(metric.input_hash)
    for rule in calculation.rules:
        rule.__post_init__()
        if rule.strategy_version_ref != ctx.strategy_version_ref:
            raise ValueError('RULE_STRATEGY_MISMATCH')
        for dep in rule.dependencies:
            metric = getattr(dep, 'metric', None)
            if metric is not None and (metric.context != ctx or metric.input_hash not in metric_hashes):
                raise ValueError('RULE_DEPENDENCY_CONTEXT_MISMATCH')
        for r in rule.provenance:
            ctx.require_ref(r)
    expected = aggregate_risk(calculation.rules, strategy_version_ref=ctx.strategy_version_ref,
        data_evaluation=calculation.risk.data_evaluation, info_items=calculation.risk.info_items)
    if expected != calculation.risk:
        raise ValueError('AGGREGATE_INTEGRITY_MISMATCH')
    rebalance = json.loads(calculation.rebalance_manifest)
    if (rebalance['context_hash'] != ctx.input_hash or rebalance['strategy_version_id'] != str(ctx.strategy_version_ref.id)
            or rebalance['funding_order'] != (['NEW_CASH', 'COUPON_OR_MATURITY'] if capture.strategy_version.schema_version == 4
                else ['NEW_CASH', 'COUPON_OR_MATURITY', 'EXISTING_ASSETS'])
            or rebalance['assessment_only'] is not True):
        raise ValueError('REBALANCE_CONTEXT_MISMATCH')
    # Input hashes identify dependencies, not their calculated values or the
    # caller's rule configuration. Reconstruct the complete trusted result from
    # the immutable capture outside the writer transaction before accepting it.
    if calculation != calculate(capture):
        raise ValueError('CALCULATION_INTEGRITY_MISMATCH')
    return capture


def _check_generations(capture, manifest):
    try:
        compare_generation(capture.generation)
    except StaleGeneration:
        raise StaleGenerationRetryable() from None
    if MarketState.objects.values_list('data_generation', flat=True).get(pk=1) != manifest['market_generation']:
        raise StaleGenerationRetryable()


def _prepare(calculation, capture):
    """Serialization/hash preparation is outside the database writer boundary."""
    identity = uuid4()
    manifest = json.loads(capture.manifest)
    risk = calculation.risk
    metric_rows, assessment_row = assessment_outputs(calculation, capture.strategy_version_id)
    # Split restore verifies the digest of the actual stored text. Keep the
    # calculator digest in the reference and in the public view.
    for row in metric_rows:
        payload = json.loads(row['input_manifest'])
        if json_text(payload.pop('context')) != capture.context_manifest:
            raise ValueError('METRIC_CONTEXT_MISMATCH')
        row['input_manifest'] = json_text(dict(payload, context_hash=capture.context_hash,
                                               original_hash=row['input_hash']))
        row['input_hash'] = digest(row['input_manifest'])
    stored_hashes = {row['metric_key']: row['input_hash'] for row in metric_rows}
    compact = json_text(dict(original_metric_hashes={name: m.input_hash for name, m in calculation.metrics},
            version='wu021-compact-v1', run_id=str(identity),
            strategy_version_id=str(capture.strategy_version_id), valuation_date=capture.valuation_date.isoformat(),
            calculator=dict(name=calculation.context.calculator_name, version=calculation.context.calculator_version),
            component_versions={'pure_calculation': 'wu-008.v1', 'risk_evaluator': 'wu-009.v2',
                'bond_dirty_price': 'wu010-dirty-price-v1', 'publication': 'wu021.v1'},
            rule_versions=sorted({r.rule_version for r in calculation.rules}),
            leaves=[dict(model=l['model'], identity=l['identity'], digest=l['leaf_hash'],
                source_identity=l.get('source_identity') or dict(id=l.get('source_id', l['data'].get('source_id'))),
                semantic_key=l['data'].get('semantic_key', [l['data'].get(k) for k in
                    ('instrument_code', 'side', 'price_basis', 'currency', 'face_unit')]),
                payload_hash=l['data'].get('payload_hash'), version=l['data'].get('schema_version', 1),
                business_date=market_leaf_business_date(l))
                for l in manifest['market']], accounts=[dict(reference=a['reference'], digest=digest(json_text(a)))
                for a in manifest['accounts']],
            date_vector=packed(tuple(d for _, m in calculation.metrics for d in m.input_dates)),
            summary=dict(investment_risk_status=risk.investment_risk_status, data_status=risk.data_evaluation.data_status,
                aggregate_reason=risk.reason,
                aggregate_hash=risk.input_hash, metrics={name:dict(value=packed(m.value), state=m.state,
                    reason=m.not_evaluated_reason, unit=m.unit, input_hash=stored_hashes[name]) for name, m in calculation.metrics}),
            context_hash=capture.context_hash, input_hash=capture.input_hash,
            market_generation=manifest['market_generation'], windows=manifest['windows'],
            cashflow=json.loads(calculation.cashflow_manifest), financial=json.loads(calculation.financial_manifest)))
    return identity, manifest, compact, digest(compact), metric_rows, assessment_row, tuple(packed(r) for r in calculation.rules)


def assessment_outputs(calculation, strategy_version_id):
    risk = calculation.risk
    metric_rows = [dict(metric_key=name, value=None if metric.value is None else
        json.loads(canonical_json(metric.value))['$decimal'], unit=metric.unit, state=metric.state,
        not_evaluated_reason=metric.not_evaluated_reason, as_of_date=metric.as_of_date,
        input_dates=packed(metric.input_dates), provenance=packed(metric.provenance),
        input_manifest=metric.input_manifest, input_hash=metric.input_hash,
        context_hash=metric.context.input_hash, calculator_version=metric.context.calculator_version)
        for name, metric in calculation.metrics]
    assessment_row = dict(strategy_version_id=strategy_version_id,
        investment_risk_status=risk.investment_risk_status, data_status=risk.data_evaluation.data_status,
        worst_known_risk=risk.worst_known_risk, coverage=packed(risk.evaluation_coverage) | {
            'complete': risk.evaluation_coverage.complete,
            'total_current_rules': risk.evaluation_coverage.total_current_rules,
            'applicable_rules': risk.evaluation_coverage.applicable_rules,
            'evaluable_applicable_rules': risk.evaluation_coverage.evaluable_applicable_rules,
            'critical_unknown_rules': risk.evaluation_coverage.critical_unknown_rules},
        data_evaluation=packed(risk.data_evaluation), known_findings=packed(risk.known_findings),
        unknown_rules=packed(risk.unknown_rules), not_applicable_rules=packed(risk.not_applicable_rules),
        info_items=packed(risk.info_items), rebalance=json.loads(calculation.rebalance_manifest),
        aggregate_manifest=risk.canonical_manifest, aggregate_hash=risk.input_hash)
    return metric_rows, assessment_row


def publish(calculation, *, owners, job_context=None):
    capture = _validate(calculation)
    identity, manifest, compact, compact_hash, metric_rows, assessment_row, finding_payloads = _prepare(calculation, capture)
    previous_capture = None
    published = None
    replayed = False
    def write():
        nonlocal previous_capture, published, replayed
        # commit_batch can retry a rolled-back callback. Derive these from the
        # current attempt before recording any post-commit protection work.
        previous_capture, published, replayed = None, None, False
        if job_context is not None:
            _check_context(job_context)
        validate_managed_strategy(capture.owner_id, capture.strategy_version_id)
        _check_generations(capture, manifest)
        if account_inputs(capture.owner_id) != manifest['accounts']:
            raise ValueError('ACCOUNT_REVISION_MISMATCH')
        from .liabilities import COVERAGE_POLICY
        bond_cutoff = ((capture.valuation_date, capture.valuation_at, capture.generation)
                       if manifest.get('coverage_evidence_policy') == COVERAGE_POLICY else None)
        if confirmation_inputs(capture.owner_id, bond_cutoff=bond_cutoff) != manifest['confirmations']:
            raise ValueError('ACCOUNT_CONFIRMATION_MISMATCH')
        if CaptureClosure.objects.filter(capture=capture).exists():
            raise ValueError('CAPTURE_ALREADY_CLOSED')
        pointer = CurrentAssessment.objects.select_related('assessment__run').filter(owner_id=capture.owner_id).first()
        previous = pointer.assessment if pointer else None
        existing = ValuationRun.objects.filter(owner_id=capture.owner_id, strategy_version_id=capture.strategy_version_id,
            data_generation=capture.generation, valuation_date=capture.valuation_date,
            context_hash=capture.context_hash).first()
        if existing:
            if existing.input_hash != capture.input_hash:
                raise ValueError('LOGICAL_CONTEXT_IDENTITY_COLLISION')
            if not hasattr(existing, 'assessment') or existing.metrics.count() != len(calculation.metrics):
                raise ValueError('INCOMPLETE_EXISTING_PUBLICATION')
            if existing.capture_id != capture.pk:
                CaptureClosure.objects.create(capture=capture, reason='IDEMPOTENT_DUPLICATE')
            published, replayed = existing, True
            return BatchResult(skipped=1)
        if previous and previous.run.valuation_at > capture.valuation_at:
            raise ValueError('NEWER_CURRENT_ASSESSMENT_EXISTS')
        run = ValuationRun.objects.create(id=identity, owner_id=capture.owner_id,
            strategy_version_id=capture.strategy_version_id, capture=capture, valuation_date=capture.valuation_date,
            valuation_at=capture.valuation_at, data_generation=capture.generation,
            calculator_name=calculation.context.calculator_name, calculator_version=calculation.context.calculator_version,
            context_manifest=capture.context_manifest, context_hash=capture.context_hash,
            input_manifest=capture.manifest, input_hash=capture.input_hash,
            compact_manifest=compact, compact_hash=compact_hash)
        for payload in metric_rows:
            CalculatedMetric.objects.create(run=run, **payload)
        assessment = RiskAssessment.objects.create(run=run, **assessment_row)
        append_findings(assessment, calculation.rules, payloads=finding_payloads)
        append_resolutions(previous, assessment)
        capital = json.loads(calculation.financial_manifest).get('capital')
        if capital:
            from .capital_state import publish_capital
            publish_capital(capture.owner_id, assessment.pk, capital)
        CurrentAssessment.objects.update_or_create(owner_id=capture.owner_id, defaults={'assessment': assessment})
        if job_context is not None:
            _check_context(job_context)
        _check_generations(capture, manifest)
        previous_capture = previous.run.capture_id if previous else None
        published = run
        return BatchResult(accepted=1)
    if job_context is None:
        run_short_write(write)
    else:
        checkpoint = {'input_hash': capture.input_hash, 'context_hash': capture.context_hash}
        if managed_accounts.enabled():
            checkpoint['owner_id'] = capture.owner_id
        commit_batch(job_context, 'valuation-' + capture.input_hash, checkpoint, write)
        committed = ValuationRun.objects.get(owner_id=capture.owner_id,
            strategy_version_id=capture.strategy_version_id, data_generation=capture.generation,
            valuation_date=capture.valuation_date, context_hash=capture.context_hash, input_hash=capture.input_hash)
        if published is None or published.pk != committed.pk:
            previous_capture, published, replayed = None, committed, True
        if replayed and published.capture_id != capture.pk and not CaptureClosure.objects.filter(capture=capture).exists():
            run_short_write(lambda: CaptureClosure.objects.get_or_create(capture=capture,
                defaults={'reason': 'IDEMPOTENT_JOB_BATCH_DUPLICATE'}))
    # This code is reached only after the root publication/checkpoint committed.
    # Release failures retain excess protection and cannot undo durable history.
    pending = False
    for identity in (previous_capture, capture.pk if replayed and published.capture_id != capture.pk else None):
        if identity:
            try:
                release_superseded(identity, owners)
            except Exception:
                pending = True
    try:
        from pam.history.daily_assets import record_published_daily_snapshot
        record_published_daily_snapshot(published)
    except Exception:
        pass
    return PublicationResult(published.pk, published.assessment.pk, replayed, pending)


class CurrentAssessmentView:
    def __init__(self, owner_id):
        self.owner_id = owner_id

    def get(self):
        pointer = CurrentAssessment.objects.select_related('assessment__run').filter(owner_id=self.owner_id).first()
        if pointer is None:
            return None
        a, run = pointer.assessment, pointer.assessment.run
        compact = json.loads(run.compact_manifest)
        current = list(a.findings.filter(lifecycle='CURRENT').values('rule_id', 'rule_version', 'module', 'scope', 'status', 'payload'))
        metrics = list(run.metrics.values('metric_key', 'value', 'unit', 'state', 'not_evaluated_reason', 'as_of_date',
                'input_dates', 'provenance', 'input_hash', 'context_hash', 'calculator_version'))
        if 'original_metric_hashes' in compact:
            for row in metrics:
                row['input_hash'] = compact['original_metric_hashes'][row['metric_key']]
        return dict(run_id=str(run.pk), strategy_version_id=str(run.strategy_version_id),
            valuation_date=run.valuation_date.isoformat(), valuation_date_vector=compact['date_vector'],
            metrics=metrics,
            risk_evaluation=dict(investment_risk_status=a.investment_risk_status, worst_known_risk=a.worst_known_risk,
                strategy_version_ref=json.loads(run.context_manifest)['strategy_version_ref'],
                data_evaluation=a.data_evaluation, evaluation_coverage=a.coverage,
                reason=compact['summary']['aggregate_reason'], canonical_manifest=a.aggregate_manifest,
                input_hash=a.aggregate_hash,
                known_findings=a.known_findings, unknown_rules=a.unknown_rules,
                not_applicable_rules=a.not_applicable_rules, info_items=a.info_items, current_findings=current),
            data_evaluation=a.data_evaluation, coverage=a.coverage, rebalance_assessment=a.rebalance,
            cashflow=compact.get('cashflow', {}), financial=compact.get('financial', {}))
