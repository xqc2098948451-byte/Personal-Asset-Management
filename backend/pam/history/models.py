"""Original monthly history. No FK points to a GC-managed market row/body."""
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField
from pam.calculation.models import checked_manifest
from pam.core.values import utc_now

SCHEMA_VERSION = 'wu022-snapshot-v1'
CANONICALIZATION_VERSION = 'sorted-ascii-json-v1'
HASH_VERSION = 'sha256-v1'


class DailyAssetSnapshot(models.Model):
    """Owner valuation for a business date. Unknown amounts stay null."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    business_date = BusinessDateField()
    # Like CalculatedMetric, keep the published decimal exact on SQLite and PostgreSQL.
    total_assets = models.TextField(null=True)
    net_worth = models.TextField(null=True)
    debt_principal = models.TextField(null=True)
    equity = models.TextField(null=True)
    bond = models.TextField(null=True)
    gold = models.TextField(null=True)
    cash = models.TextField(null=True)
    updated_at = UTCDateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('owner', 'business_date'),
            name='history_unique_daily_asset_date')]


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


class HistoricalReport(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    report_kind = models.CharField(max_length=16)
    report_start_period = models.CharField(max_length=7)
    report_end_period = models.CharField(max_length=7)
    report_version = models.CharField(max_length=16, default='INITIAL')
    created_at = UTCDateTimeField()
    coverage_status = models.CharField(max_length=16)
    payload = models.TextField()
    payload_hash = models.CharField(max_length=64)
    input_manifest = models.TextField()
    input_root = models.CharField(max_length=64)
    manifest_hash = models.CharField(max_length=64)
    selection_hash = models.CharField(max_length=64)
    schema_version = models.CharField(max_length=32, default='wu023-report-v1')
    canonicalization_version = models.CharField(max_length=32, default=CANONICALIZATION_VERSION)
    hash_algorithm_version = models.CharField(max_length=16, default=HASH_VERSION)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('owner', 'report_kind', 'report_start_period',
                'report_end_period', 'report_version'), name='history_report_identity'),
            models.CheckConstraint(condition=models.Q(report_kind__in=('SEMIANNUAL', 'ANNUAL')),
                name='history_report_kind'),
            models.CheckConstraint(condition=models.Q(report_version='INITIAL'), name='history_report_initial'),
            models.CheckConstraint(condition=models.Q(coverage_status__in=('COMPLETE', 'INCOMPLETE')),
                name='history_report_coverage'),
        ]

    def clean(self):
        from .reports import expected_periods
        expected_periods(self.report_kind, self.report_start_period, self.report_end_period)
        checked_manifest(self.payload, self.payload_hash)
        checked_manifest(self.input_manifest, self.manifest_hash)


class HistoricalReportItem(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    report = models.ForeignKey(HistoricalReport, on_delete=models.PROTECT, related_name='items')
    period = models.CharField(max_length=7)
    snapshot = models.ForeignKey(MonthlySnapshot, on_delete=models.PROTECT)
    summary = models.JSONField()
    leaf_digest = models.CharField(max_length=64)

    class Meta:
        ordering = ('period',)
        constraints = [models.UniqueConstraint(fields=('report', 'period'), name='history_report_period')]

    def clean(self):
        from pam.calculation.context import digest
        from pam.calculation.models import json_text
        if (self.snapshot.owner_id != self.report.owner_id or self.snapshot.period != self.period or
                digest(json_text(self.summary)) != self.leaf_digest):
            raise ValidationError('Report item owner/period/digest differs.')


class HistoryCorrectionRun(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    artifact_kind = models.CharField(max_length=16)
    artifact_id = models.UUIDField()
    original_strategy_bindings = models.JSONField(blank=True)
    original_artifact_hash = models.CharField(max_length=64)
    base_amendment_id = models.UUIDField(null=True, blank=True)
    input_manifest = models.TextField()
    input_hash = models.CharField(max_length=64)
    calculator_versions = models.JSONField(blank=True)
    rule_versions = models.JSONField(blank=True)
    output_manifest = models.TextField()
    output_hash = models.CharField(max_length=64)
    replay_mode = models.CharField(max_length=32)
    schema_version = models.CharField(max_length=32, default='wu023-correction-v1')
    canonicalization_version = models.CharField(max_length=32, default=CANONICALIZATION_VERSION)
    hash_algorithm_version = models.CharField(max_length=16, default=HASH_VERSION)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(artifact_kind__in=('SNAPSHOT', 'REPORT')),
            name='history_correction_kind'), models.CheckConstraint(
                condition=models.Q(replay_mode__in=('VERIFIED_CORRECTION', 'FULL_REPLAY')),
                name='history_correction_mode')]

    def clean(self):
        checked_manifest(self.input_manifest, self.input_hash)
        checked_manifest(self.output_manifest, self.output_hash)
        from .amendments import validate_correction_run
        validate_correction_run(self)


class AmendmentFields(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    correction_run = models.OneToOneField(HistoryCorrectionRun, on_delete=models.PROTECT)
    corrected_at = UTCDateTimeField(default=utc_now)
    reason = models.CharField(max_length=512, blank=True)
    original_value_hash = models.CharField(max_length=64)
    corrected_payload = models.TextField()
    corrected_payload_hash = models.CharField(max_length=64)
    correction_manifest = models.TextField()
    manifest_hash = models.CharField(max_length=64)
    original_strategy_bindings = models.JSONField(blank=True)
    schema_version = models.CharField(max_length=32, default='wu023-correction-v1')
    canonicalization_version = models.CharField(max_length=32, default=CANONICALIZATION_VERSION)
    hash_algorithm_version = models.CharField(max_length=16, default=HASH_VERSION)

    class Meta:
        abstract = True

    def clean(self):
        from .amendments import validate_amendment_record
        validate_amendment_record(self)


class SnapshotAmendment(AmendmentFields):
    original_snapshot = models.ForeignKey(MonthlySnapshot, on_delete=models.PROTECT, related_name='amendments')
    previous_amendment = models.OneToOneField('self', on_delete=models.PROTECT, null=True, blank=True,
        related_name='next_amendment')

    class Meta:
        constraints = [models.UniqueConstraint(fields=('original_snapshot',),
            condition=models.Q(previous_amendment__isnull=True), name='history_snapshot_amendment_root')]


class ReportAmendment(AmendmentFields):
    original_report = models.ForeignKey(HistoricalReport, on_delete=models.PROTECT, related_name='amendments')
    previous_amendment = models.OneToOneField('self', on_delete=models.PROTECT, null=True, blank=True,
        related_name='next_amendment')

    class Meta:
        constraints = [models.UniqueConstraint(fields=('original_report',),
            condition=models.Q(previous_amendment__isnull=True), name='history_report_amendment_root')]


class HistoricalReplayEvidence(ImmutableModel):
    """Metadata only. Protection is exclusively in market.RetentionPin."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    snapshot = models.ForeignKey(MonthlySnapshot, on_delete=models.PROTECT)
    run = models.ForeignKey('calculation.ValuationRun', on_delete=models.PROTECT)
    authorization_reference = models.CharField(max_length=256)
    dependency_manifest = models.TextField()
    manifest_hash = models.CharField(max_length=64)
    pin_groups = models.JSONField(blank=True)
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        checked_manifest(self.dependency_manifest, self.manifest_hash)
        if (self.snapshot.owner_id != self.owner_id or self.run.owner_id != self.owner_id or
                self.snapshot.valuation_run_id != self.run_id):
            raise ValidationError('Replay evidence owner/publication mismatch.')


class HistoricalEvidenceRelease(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    evidence = models.OneToOneField(HistoricalReplayEvidence, on_delete=models.PROTECT)
    reason = models.CharField(max_length=512)
    created_at = UTCDateTimeField(default=utc_now)
