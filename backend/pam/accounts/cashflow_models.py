"""Append-only personal cash events; existing accepted account facts are retained."""
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField
from pam.core.values import INT64_MAX, utc_now
from .cashflow import KINDS


class CashflowEvent(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=24, choices=[(kind, kind) for kind in KINDS])
    as_of_date = BusinessDateField()
    amount_minor = models.BigIntegerField()
    label = models.CharField(max_length=160, null=True, blank=True)
    simulation = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True)
    actual_revision_id = models.UUIDField(null=True, blank=True)
    plan = models.ForeignKey('accounts.DCAPlan', on_delete=models.PROTECT, null=True, blank=True)
    plan_revision = models.ForeignKey('accounts.DCAPlanRevision', on_delete=models.PROTECT, null=True, blank=True)
    idempotency_key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    published_generation = models.BigIntegerField()
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    cash_position_revision = models.ForeignKey('accounts.CashPositionRevision', on_delete=models.PROTECT,
        null=True, blank=True, db_index=False, related_name='linked_cashflow_events')
    deduplication_key = models.CharField(max_length=128, null=True, blank=True)

    class Meta:
        app_label = 'accounts'
        ordering = ('published_generation',)
        constraints = [
            models.UniqueConstraint(fields=('owner', 'idempotency_key'), name='accounts_cashflow_key'),
            models.UniqueConstraint(fields=('owner', 'deduplication_key'), condition=models.Q(deduplication_key__isnull=False),
                                    name='accounts_cashflow_deduplication'),
            models.UniqueConstraint(fields=('cash_position_revision',), condition=models.Q(cash_position_revision__isnull=False),
                                    name='accounts_cashflow_cash_revision'),
            models.UniqueConstraint(fields=('owner', 'published_generation'), name='accounts_cashflow_generation'),
            models.UniqueConstraint(fields=('simulation',), condition=models.Q(simulation__isnull=False),
                                    name='accounts_cashflow_settlement'),
            models.UniqueConstraint(fields=('owner', 'actual_revision_id'),
                                    condition=models.Q(actual_revision_id__isnull=False), name='accounts_cashflow_actual'),
            models.UniqueConstraint(fields=('plan', 'as_of_date'), condition=models.Q(kind='SIMULATED_INVESTMENT'),
                                    name='accounts_cashflow_simulated_date'),
            models.CheckConstraint(condition=models.Q(kind__in=KINDS), name='accounts_cashflow_kind'),
            models.CheckConstraint(condition=models.Q(amount_minor__gte=0, amount_minor__lte=INT64_MAX),
                                   name='accounts_cashflow_amount'),
            models.CheckConstraint(condition=models.Q(published_generation__gt=0, published_generation__lte=INT64_MAX),
                                   name='accounts_cashflow_generation_bounds'),
            models.CheckConstraint(condition=(models.Q(kind='RECONCILE_INVESTMENT', simulation__isnull=False,
                                                       actual_revision_id__isnull=False)
                | models.Q(kind='CANCEL_SIMULATION', simulation__isnull=False, actual_revision_id__isnull=True)
                | models.Q(kind__in=('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION'),
                           simulation__isnull=True, actual_revision_id__isnull=False)
                | ~models.Q(kind__in=('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION', 'INVESTMENT_BUY',
                    'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION')) & models.Q(simulation__isnull=True,
                                                                  actual_revision_id__isnull=True)),
                                   name='accounts_cashflow_reference_shape'),
        ]

    def clean(self):
        super().clean()
        from .funds import HASH, KEY
        if (type(self.amount_minor) is not int or not 0 <= self.amount_minor <= INT64_MAX
                or type(self.published_generation) is not int or not 0 < self.published_generation <= INT64_MAX
                or not HASH.fullmatch(self.request_hash) or not KEY.fullmatch(self.idempotency_key)):
            raise ValidationError('Exact cashflow amount, generation and request binding required.')
        if self.simulation_id and (self.simulation.owner_id != self.owner_id
                or self.simulation.kind != 'SIMULATED_INVESTMENT'
                or self.simulation.amount_minor != self.amount_minor
                or self.simulation.as_of_date > self.as_of_date):
            raise ValidationError('Cashflow settlement must match the owner simulation.')
        if self.plan_id and (self.plan.owner_id != self.owner_id or self.plan_revision is None
                or self.plan_revision.plan_id != self.plan_id):
            raise ValidationError('Cashflow plan must match the owner and captured revision.')
        self.clean_account_payment()

    def clean_account_payment(self):
        from .cashflow_settlement import valid_payment_key

        if self.deduplication_key is None and self.cash_position_revision_id is None:
            return
        if (self.amount_minor <= 0 or not valid_payment_key(self.kind, self.as_of_date, self.deduplication_key)
                or self.kind == 'SALARY' and self.cash_position_revision_id is None):
            raise ValidationError('Cashflow payment identity differs.')
        if self.cash_position_revision_id:
            cash = self.cash_position_revision
            previous = cash.previous_revision
            confirmation = cash.confirmation
            delta = self.amount_minor if self.kind == 'SALARY' else -self.amount_minor
            if (previous is None or cash.position_id != previous.position_id or previous.operation == 'ARCHIVE'
                    or cash.operation != 'REVISE' or cash.cash_kind == 'FIXED_EXPENSE'
                    or cash.position.owner_id != self.owner_id or cash.amount_minor - previous.amount_minor != delta
                    or confirmation.owner_id != self.owner_id or confirmation.module != 'cash'
                    or confirmation.purpose != 'MANUAL_CONFIRMATION_V1'
                    or confirmation.idempotency_key != f'payment-cash:{self.pk}'
                    or confirmation.request_hash != self.request_hash
                    or confirmation.as_of_date != self.as_of_date or confirmation.confirmed_at != self.created_at
                    or confirmation.published_generation != self.published_generation
                    or any(getattr(cash, field) != getattr(previous, field) for field in (
                        'cash_kind', 'currency', 'storage_label', 'planned_use', 'intended_asset_class',
                        'intended_equity_bucket'))):
                raise ValidationError('Cashflow account revision binding differs.')

    def save(self, *args, **kwargs):
        if type(self.amount_minor) is not int or type(self.published_generation) is not int:
            raise ValidationError('Exact cashflow integers required.')
        return super().save(*args, **kwargs)
