"""WU021 append-only publications. Market provenance deliberately has no live FK."""
import json
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField
from pam.core.values import utc_now
from .context import digest


def json_text(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def checked_manifest(text, expected):
    if digest(text) != expected or json_text(json.loads(text)) != text:
        raise ValidationError('Publication manifest/hash is not canonical.')


class InputCapture(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    strategy_version = models.ForeignKey('strategy.StrategyVersion', on_delete=models.PROTECT)
    generation = models.BigIntegerField()
    valuation_date = BusinessDateField()
    valuation_at = UTCDateTimeField()
    context_manifest = models.TextField()
    context_hash = models.CharField(max_length=64)
    manifest = models.TextField()
    input_hash = models.CharField(max_length=64)
    pin_groups = models.JSONField(default=list, blank=True)
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        checked_manifest(self.context_manifest, self.context_hash)
        checked_manifest(self.manifest, self.input_hash)


class CaptureClosure(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    capture = models.OneToOneField(InputCapture, on_delete=models.PROTECT)
    reason = models.CharField(max_length=128)
    created_at = UTCDateTimeField(default=utc_now)


class ValuationRun(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    strategy_version = models.ForeignKey('strategy.StrategyVersion', on_delete=models.PROTECT)
    capture = models.OneToOneField(InputCapture, on_delete=models.PROTECT)
    valuation_date = BusinessDateField()
    valuation_at = UTCDateTimeField()
    data_generation = models.BigIntegerField()
    calculator_name = models.CharField(max_length=128)
    calculator_version = models.CharField(max_length=128)
    context_manifest = models.TextField()
    context_hash = models.CharField(max_length=64)
    input_manifest = models.TextField()
    input_hash = models.CharField(max_length=64)
    compact_manifest = models.TextField()
    compact_hash = models.CharField(max_length=64)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('owner', 'strategy_version', 'data_generation',
            'valuation_date', 'context_hash'), name='calculation_run_identity')]

    def clean(self):
        for text, expected in ((self.context_manifest, self.context_hash),
                               (self.input_manifest, self.input_hash), (self.compact_manifest, self.compact_hash)):
            checked_manifest(text, expected)
        capture = self.capture
        if (self.owner_id, self.strategy_version_id, self.data_generation, self.context_hash, self.input_hash,
                self.valuation_date, self.valuation_at) != (capture.owner_id, capture.strategy_version_id,
                capture.generation, capture.context_hash, capture.input_hash, capture.valuation_date, capture.valuation_at):
            raise ValidationError('Run must bind its exact captured inputs.')


class CalculatedMetric(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    run = models.ForeignKey(ValuationRun, on_delete=models.PROTECT, related_name='metrics')
    metric_key = models.CharField(max_length=256)
    value = models.TextField(null=True, blank=True)
    unit = models.CharField(max_length=64)
    state = models.CharField(max_length=16)
    not_evaluated_reason = models.CharField(max_length=128, null=True, blank=True)
    as_of_date = BusinessDateField(null=True, blank=True)
    input_dates = models.JSONField(blank=True)
    provenance = models.JSONField(blank=True)
    input_manifest = models.TextField()
    input_hash = models.CharField(max_length=64)
    context_hash = models.CharField(max_length=64)
    calculator_version = models.CharField(max_length=128)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('run', 'metric_key'), name='calculation_metric_key'),
            models.CheckConstraint(condition=(models.Q(state='EVALUATED', value__isnull=False,
                not_evaluated_reason__isnull=True) | models.Q(state='NOT_EVALUATED', value__isnull=True,
                not_evaluated_reason__isnull=False)), name='calculation_metric_null_semantics')]

    def resolved_input_manifest(self):
        """Return the original canonical calculator input for either storage format."""
        checked_manifest(self.input_manifest, self.input_hash)
        if self.context_hash != self.run.context_hash:
            raise ValidationError('Metric context differs from its run.')
        checked_manifest(self.run.context_manifest, self.context_hash)
        payload = json.loads(self.input_manifest)
        if not isinstance(payload, dict):
            raise ValidationError('Invalid metric manifest.')
        if 'context' in payload:
            if json_text(payload['context']) != self.run.context_manifest:
                raise ValidationError('Embedded metric context differs from its run.')
            return self.input_manifest
        if (set(payload) != {'context_hash', 'inputs', 'unit', 'original_hash'}
                or payload.pop('context_hash') != self.context_hash):
            raise ValidationError('Invalid metric context reference.')
        expected = payload.pop('original_hash')
        payload['context'] = json.loads(self.run.context_manifest)
        original = json_text(payload)
        if digest(original) != expected:
            raise ValidationError('Reconstructed metric input hash differs.')
        return original

    def clean(self):
        self.resolved_input_manifest()
        if self.calculator_version != self.run.calculator_version:
            raise ValidationError('Metric calculator differs from its run.')


class RiskAssessment(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    run = models.OneToOneField(ValuationRun, on_delete=models.PROTECT, related_name='assessment')
    strategy_version = models.ForeignKey('strategy.StrategyVersion', on_delete=models.PROTECT)
    investment_risk_status = models.CharField(max_length=16)
    data_status = models.CharField(max_length=16)
    worst_known_risk = models.CharField(max_length=8, null=True, blank=True)
    coverage = models.JSONField(blank=True)
    data_evaluation = models.JSONField(blank=True)
    known_findings = models.JSONField(blank=True)
    unknown_rules = models.JSONField(blank=True)
    not_applicable_rules = models.JSONField(blank=True)
    info_items = models.JSONField(blank=True)
    rebalance = models.JSONField(blank=True)
    aggregate_manifest = models.TextField()
    aggregate_hash = models.CharField(max_length=64)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(investment_risk_status__in=(
            'RED', 'YELLOW', 'GREEN', 'NOT_EVALUATED')), name='calculation_risk_status'),
            models.CheckConstraint(condition=models.Q(data_status__in=('FRESH', 'STALE', 'MISSING', 'CONFLICT')),
                name='calculation_data_status')]

    def clean(self):
        checked_manifest(self.aggregate_manifest, self.aggregate_hash)
        if self.strategy_version_id != self.run.strategy_version_id:
            raise ValidationError('Assessment strategy differs from run.')


class Finding(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    assessment = models.ForeignKey(RiskAssessment, on_delete=models.PROTECT, related_name='findings')
    rule_id = models.CharField(max_length=128)
    rule_version = models.CharField(max_length=128)
    module = models.CharField(max_length=32)
    scope = models.CharField(max_length=128)
    lifecycle = models.CharField(max_length=16)
    status = models.CharField(max_length=16, null=True, blank=True)
    payload = models.JSONField(blank=True)
    input_hash = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('assessment', 'rule_id', 'rule_version', 'module', 'scope'),
            name='calculation_finding_identity'), models.UniqueConstraint(fields=('assessment', 'rule_id', 'module', 'scope'),
            condition=models.Q(lifecycle='CURRENT'), name='calculation_current_rule_scope')]


class ResolvedRiskEvent(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    previous_finding = models.ForeignKey(Finding, on_delete=models.PROTECT, related_name='resolution_events')
    new_assessment = models.ForeignKey(RiskAssessment, on_delete=models.PROTECT, related_name='resolutions')
    reason = models.CharField(max_length=32)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('previous_finding', 'new_assessment', 'reason'),
            name='calculation_resolution_identity'), models.CheckConstraint(condition=models.Q(reason__in=(
                'MARKET_RECOVERED', 'ACCOUNT_UPDATED', 'STRATEGY_SUPERSEDED')), name='calculation_resolution_reason')]


class CurrentAssessment(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    assessment = models.OneToOneField(RiskAssessment, on_delete=models.PROTECT)


class ExactReplayEvidence(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    run = models.ForeignKey(ValuationRun, on_delete=models.PROTECT)
    authorization_reference = models.CharField(max_length=256)
    pin_groups = models.JSONField(blank=True)
    created_at = UTCDateTimeField(default=utc_now)
