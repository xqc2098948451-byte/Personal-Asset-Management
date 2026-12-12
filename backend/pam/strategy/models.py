"""Immutable strategies and owner-scoped capital operations."""

import json
import re
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField
from pam.core.references import EntityRef, require_uuid
from pam.core.values import INT64_MAX, ScaledInteger, ValueUnit, utc_now
from .schema import (GOAL_REGISTRY, MONEY_UNIT, ALL_PARAMETERS, canonical_json,
                     normalize_goal, normalize_parameter)


class StrategyVersion(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    schema_version = models.PositiveSmallIntegerField(default=4)
    parent_version = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    content_hash = models.CharField(max_length=64)
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    effective_at = UTCDateTimeField()
    change_summary = models.JSONField()
    source = models.CharField(max_length=16, choices=[("INITIAL", "INITIAL"), ("USER_CHANGE", "USER_CHANGE")])
    authority = models.CharField(max_length=64, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    preview_id = models.UUIDField(null=True, blank=True, unique=True)
    idempotency_key = models.CharField(max_length=128, null=True, blank=True, unique=True)
    request_hash = models.CharField(max_length=64, null=True, blank=True)
    published_generation = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(schema_version__in=(1, 2, 3, 4)), name="strategy_version_schema_v1_v2_v3_v4"),
            models.CheckConstraint(condition=models.Q(published_generation__gte=0, published_generation__lte=INT64_MAX), name="strategy_generation_bounds"),
            models.CheckConstraint(condition=(models.Q(source="INITIAL", parent_version__isnull=True,
                preview_id__isnull=True, idempotency_key__isnull=True, request_hash__isnull=True, authority="PRODUCT_BASELINE_V1")
                | models.Q(source="USER_CHANGE", parent_version__isnull=False, preview_id__isnull=False,
                    idempotency_key__isnull=False, request_hash__isnull=False)), name="strategy_source_binding"),
        ]

    @property
    def reference(self):
        return EntityRef("strategy_version", self.id, self.schema_version)

    def clean(self):
        super().clean()
        try:
            require_uuid(self.id)
            if not re.fullmatch(r"[0-9a-f]{64}", self.content_hash):
                raise ValueError("Invalid hash.")
            if self.parent_version_id == self.id:
                raise ValueError("Self parent.")
            if self.preview_id is not None:
                require_uuid(self.preview_id)
            if self.source == "USER_CHANGE" and (not re.fullmatch(r"[0-9a-f]{64}", self.request_hash or "")
                    or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", self.idempotency_key or "")):
                raise ValueError("Invalid request binding.")
            if not isinstance(self.change_summary, dict) or set(self.change_summary) != {"kind", "changes"}:
                raise ValueError("Invalid summary.")
            if not isinstance(self.change_summary["changes"], list):
                raise ValueError("Invalid summary changes.")
        except (ValueError, TypeError) as exc:
            raise ValidationError("Invalid strategy version.") from exc


class StrategyParameter(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    strategy_version = models.ForeignKey(StrategyVersion, on_delete=models.PROTECT, related_name="parameters")
    key = models.CharField(max_length=96)
    value_type = models.CharField(max_length=16)
    unit = models.CharField(max_length=32)
    canonical_value = models.TextField(max_length=256)
    scaled_value = models.BigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["key"]
        constraints = [models.UniqueConstraint(fields=["strategy_version", "key"], name="strategy_parameter_key")]

    @property
    def typed_value(self):
        return {"value": json.loads(self.canonical_value), "type": self.value_type, "unit": self.unit}

    def clean(self):
        super().clean()
        try:
            require_uuid(self.id)
            normalized = normalize_parameter(self.key, self.typed_value)
            if canonical_json(normalized["value"]) != self.canonical_value:
                raise ValueError("Noncanonical value.")
            spec = ALL_PARAMETERS[self.key]
            expected = None
            if spec.type == "decimal" and normalized["value"] is not None:
                from pam.core.values import DecimalValue
                expected = DecimalValue(normalized["value"], ValueUnit(spec.unit, spec.scale)).to_scaled().integer
            if self.scaled_value != expected:
                raise ValueError("Scaled value mismatch.")
        except (ValueError, TypeError, KeyError) as exc:
            raise ValidationError("Invalid typed strategy parameter.") from exc


class GoalDefinition(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    strategy_version = models.OneToOneField(StrategyVersion, on_delete=models.PROTECT, related_name="goal")
    enabled = models.BooleanField(default=False)
    target_age = models.PositiveSmallIntegerField(null=True, blank=True)
    age_reference_age = models.PositiveSmallIntegerField(null=True, blank=True)
    age_reference_date = BusinessDateField(null=True, blank=True)
    target_date = BusinessDateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="CNY")
    target_assets_minor = models.BigIntegerField(null=True, blank=True)
    monthly_living_expense_minor = models.BigIntegerField(null=True, blank=True)
    planning_return_scaled = models.BigIntegerField(null=True, blank=True)
    annual_contribution_minor = models.BigIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(currency="CNY"), name="strategy_goal_currency"),
            models.CheckConstraint(condition=models.Q(target_assets_minor__isnull=True) | models.Q(target_assets_minor__gt=0), name="strategy_goal_positive_target"),
            models.CheckConstraint(condition=models.Q(monthly_living_expense_minor__isnull=True) | models.Q(monthly_living_expense_minor__gte=0), name="strategy_goal_expense_bounds"),
            models.CheckConstraint(condition=models.Q(annual_contribution_minor__isnull=True) | models.Q(annual_contribution_minor__gte=0), name="strategy_goal_contribution_bounds"),
            models.CheckConstraint(condition=models.Q(planning_return_scaled__isnull=True) | models.Q(planning_return_scaled__gte=-999999), name="strategy_goal_return_bounds"),
            models.CheckConstraint(condition=models.Q(target_age__isnull=True) | models.Q(target_age__gte=1, target_age__lte=150), name="strategy_goal_target_age_bounds"),
            models.CheckConstraint(condition=models.Q(age_reference_age__isnull=True) | models.Q(age_reference_age__lte=150), name="strategy_goal_reference_age_bounds"),
            models.CheckConstraint(condition=(models.Q(age_reference_age__isnull=True, age_reference_date__isnull=True)
                | models.Q(age_reference_age__isnull=False, age_reference_date__isnull=False)), name="strategy_goal_age_reference_pair"),
        ]

    def configuration(self):
        result = {"enabled": self.enabled, "currency": self.currency, "target_age": self.target_age,
                  "age_reference_age": self.age_reference_age,
                  "age_reference_date": self.age_reference_date.isoformat() if self.age_reference_date else None,
                  "target_date": self.target_date.isoformat() if self.target_date else None}
        for key, field in (("target_assets", "target_assets_minor"), ("monthly_living_expense", "monthly_living_expense_minor"),
                           ("planning_return", "planning_return_scaled"), ("annual_contribution", "annual_contribution_minor")):
            integer = getattr(self, field)
            unit = ValueUnit.fraction(6) if key == "planning_return" else MONEY_UNIT
            result[key] = ScaledInteger(integer, unit).to_decimal().canonical if integer is not None else None
        return result

    def clean(self):
        super().clean()
        try:
            require_uuid(self.id)
            normalize_goal(self.configuration())
        except (ValueError, TypeError) as exc:
            raise ValidationError("Invalid goal definition.") from exc


class StrategyActivation(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    strategy_version = models.ForeignKey(StrategyVersion, on_delete=models.PROTECT, related_name="activations")
    effective_at = UTCDateTimeField(unique=True)
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    previous_activation = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="successor")

    class Meta:
        ordering = ["-effective_at", "-id"]

    def clean(self):
        super().clean()
        try:
            require_uuid(self.id)
            if self.previous_activation_id is not None:
                if self.previous_activation_id == self.id or self.previous_activation.effective_at >= self.effective_at:
                    raise ValueError("Invalid activation chain.")
        except (ValueError, TypeError) as exc:
            raise ValidationError("Invalid strategy activation.") from exc


class CapitalState(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    phase = models.CharField(max_length=20, default='ACTIVE')
    assessment_id = models.UUIDField(null=True)
    can_confirm = models.BooleanField(default=False)
    queue = models.JSONField(default=dict)


class SavingsReservation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    event_key = models.CharField(max_length=128)
    split = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('owner', 'event_key'), name='unique_savings_event')]


class AlertDelivery(models.Model):
    id = models.BigAutoField(primary_key=True)
    rule_key = models.CharField(max_length=180, db_index=True)
    created_at = models.DateTimeField()
    due_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=12, default='PENDING')
    attempts = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=64, blank=True)
    sent_at = models.DateTimeField(null=True)


class FmsaSnapshot(models.Model):
    class Meta:
        indexes = [models.Index(fields=['fetched_at', 'id'], name='fmsa_fetched_id_idx')]

    id = models.BigAutoField(primary_key=True)
    fetched_at = models.DateTimeField()
    signals = models.JSONField()
    valuation = models.JSONField()
