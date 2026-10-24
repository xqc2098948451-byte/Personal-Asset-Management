"""Original monthly history. No FK points to a GC-managed market row/body."""
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField
from pam.calculation.models import checked_manifest

SCHEMA_VERSION = 'wu022-snapshot-v1'
CANONICALIZATION_VERSION = 'sorted-ascii-json-v1'
HASH_VERSION = 'sha256-v1'


class MonthlySnapshot(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    period = models.CharField(max_length=7)
    snapshot_kind = models.CharField(max_length=16, default='INITIAL')
    period_end = BusinessDateField()
    captured_at = UTCDateTimeField()
    strategy_version = models.ForeignKey('strategy.StrategyVersion', on_delete=models.PROTECT, null=True, blank=True)
    strategy_hash = models.CharField(max_length=64, blank=True)
    valuation_run = models.ForeignKey('calculation.ValuationRun', on_delete=models.PROTECT, null=True, blank=True)
    risk_assessment = models.ForeignKey('calculation.RiskAssessment', on_delete=models.PROTECT, null=True, blank=True)
    coverage_status = models.CharField(max_length=16)
    payload = models.TextField()
    payload_hash = models.CharField(max_length=64)
    input_manifest = models.TextField()
    input_root = models.CharField(max_length=64)
    manifest_hash = models.CharField(max_length=64)
    selection_hash = models.CharField(max_length=64)
    schema_version = models.CharField(max_length=32, default=SCHEMA_VERSION)
    canonicalization_version = models.CharField(max_length=32, default=CANONICALIZATION_VERSION)
    hash_algorithm_version = models.CharField(max_length=16, default=HASH_VERSION)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('owner', 'period', 'snapshot_kind'), name='history_unique_initial_period'),
            models.CheckConstraint(condition=models.Q(snapshot_kind='INITIAL'), name='history_initial_kind'),
            models.CheckConstraint(condition=models.Q(coverage_status__in=('COMPLETE', 'INCOMPLETE')), name='history_coverage'),
            models.CheckConstraint(condition=(models.Q(valuation_run__isnull=True, risk_assessment__isnull=True) |
                models.Q(valuation_run__isnull=False, risk_assessment__isnull=False, strategy_version__isnull=False)),
                name='history_run_assessment_pair'),
        ]

    def clean(self):
        from .snapshots import period_bounds
        end, earliest = period_bounds(self.period)
        if self.period_end != end or self.captured_at < earliest:
            raise ValidationError('Invalid period/capture boundary.')
        checked_manifest(self.payload, self.payload_hash)
        checked_manifest(self.input_manifest, self.manifest_hash)
        if self.strategy_version_id and (self.strategy_version.content_hash != self.strategy_hash or
                self.strategy_version.created_by_id not in (None, self.owner_id)):
            raise ValidationError('Snapshot strategy binding differs.')
        if self.valuation_run_id and (self.valuation_run.owner_id != self.owner_id or
                self.valuation_run.strategy_version_id != self.strategy_version_id or
                self.valuation_run.valuation_date != self.period_end or
                self.risk_assessment.run_id != self.valuation_run_id):
            raise ValidationError('Snapshot publication/owner binding differs.')


class MonthlySnapshotItem(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot = models.ForeignKey(MonthlySnapshot, on_delete=models.PROTECT, related_name='items')
    item_key = models.CharField(max_length=256)
    item_type = models.CharField(max_length=32)
    status = models.CharField(max_length=32)
    frozen_value = models.JSONField(null=True, blank=True)
    unit = models.CharField(max_length=64, blank=True)
    reason = models.CharField(max_length=128, null=True, blank=True)
    business_dates = models.JSONField(default=list, blank=True)
    provenance = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    leaf_digest = models.CharField(max_length=64)

    class Meta:
        ordering = ('item_key',)
        constraints = [models.UniqueConstraint(fields=('snapshot', 'item_key'), name='history_item_key')]

    def clean(self):
        from pam.calculation.context import digest
        from pam.calculation.models import json_text
        from .snapshots import item_summary
        if digest(json_text(item_summary(self))) != self.leaf_digest:
            raise ValidationError('Snapshot item digest differs.')
