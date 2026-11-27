"""Cash bindings and status-tracked deductions, independent of manual revisions."""
from uuid import uuid4

from django.db import models

from pam.core.models import BusinessDateField, UTCDateTimeField
from pam.core.values import utc_now


class DCACashBinding(models.Model):
    plan = models.OneToOneField('DCAPlan', on_delete=models.PROTECT, primary_key=True)
    cash_position = models.ForeignKey('CashPosition', on_delete=models.PROTECT, null=True, blank=True)
    bound_at = UTCDateTimeField(default=utc_now)


class DCADeductionRecord(models.Model):
    class Status(models.TextChoices):
        PENDING_NAV = 'PENDING_NAV'
        CONFIRMED = 'CONFIRMED'
        REVERSED = 'REVERSED'
        SKIPPED = 'SKIPPED'

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    plan = models.ForeignKey('DCAPlan', on_delete=models.PROTECT)
    plan_revision = models.ForeignKey('DCAPlanRevision', on_delete=models.PROTECT)
    cash_position = models.ForeignKey('CashPosition', on_delete=models.PROTECT)
    deduction_date = BusinessDateField()
    amount_minor = models.BigIntegerField()
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.PENDING_NAV)
    skip_reason = models.CharField(max_length=40, blank=True)
    confirmation_nav_date = BusinessDateField(null=True)
    confirmation_observation_id = models.UUIDField(null=True)
    confirmed_units_micro = models.BigIntegerField(null=True)
    net_amount_minor = models.BigIntegerField(null=True)
    fee_minor = models.BigIntegerField(null=True)
    confirmed_at = UTCDateTimeField(null=True)
    reversed_at = UTCDateTimeField(null=True)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('plan', 'deduction_date'), name='accounts_dca_deduction_day'),
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name='accounts_dca_deduction_positive'),
            models.CheckConstraint(condition=models.Q(status__in=('PENDING_NAV', 'CONFIRMED', 'REVERSED', 'SKIPPED')),
                                   name='accounts_dca_deduction_status'),
        ]
