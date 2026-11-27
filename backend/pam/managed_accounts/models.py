from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from pam.core.models import ImmutableModel, UTCDateTimeField


class ManagedAccount(models.Model):
    INVESTOR = 'INVESTOR'
    ACCOUNT_ADMIN = 'ACCOUNT_ADMIN'
    PENDING = 'PENDING'
    ACTIVE = 'ACTIVE'
    DISABLED = 'DISABLED'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, primary_key=True)
    role = models.CharField(max_length=16, default=INVESTOR, choices=[(INVESTOR, INVESTOR), (ACCOUNT_ADMIN, ACCOUNT_ADMIN)])
    state = models.CharField(max_length=10, choices=[(PENDING, PENDING), (ACTIVE, ACTIVE), (DISABLED, DISABLED)])
    activation_digest = models.CharField(max_length=64, unique=True, null=True, editable=False)
    activation_expires_at = models.DateTimeField(null=True)
    note = models.CharField(max_length=120, default='', blank=True)
    reset_digest = models.CharField(max_length=64, null=True, blank=True, unique=True)
    reset_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    activated_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(name='managed_account_reset_state', condition=(
            models.Q(reset_digest__isnull=True, reset_expires_at__isnull=True)
            | models.Q(state='ACTIVE', role='INVESTOR', reset_digest__isnull=False, reset_expires_at__isnull=False)
        )), models.CheckConstraint(name='managed_account_state', condition=(
            models.Q(state='PENDING', role='INVESTOR', activation_digest__isnull=False,
                     activation_expires_at__isnull=False, activated_at__isnull=True)
            | models.Q(state='ACTIVE', role__in=('INVESTOR', 'ACCOUNT_ADMIN'), activation_digest__isnull=True,
                       activation_expires_at__isnull=True, activated_at__isnull=False)
            | models.Q(state='DISABLED', role='INVESTOR', activation_digest__isnull=True,
                       activation_expires_at__isnull=True)))]


class ManagedAccountEvent(ImmutableModel):
    account = models.ForeignKey(ManagedAccount, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=24)
    created_at = models.DateTimeField(default=timezone.now, editable=False)


class ManagedStrategyActivation(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    strategy_version = models.ForeignKey('strategy.StrategyVersion', on_delete=models.PROTECT,
                                         related_name='managed_activations')
    previous_activation = models.OneToOneField('self', null=True, blank=True, on_delete=models.PROTECT)
    effective_at = UTCDateTimeField()
    created_at = UTCDateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ('-effective_at', '-id')
        constraints = [models.UniqueConstraint(fields=('owner', 'effective_at'), name='managed_strategy_effective')]

    def clean(self):
        super().clean()
        if not self.owner_id or not self.strategy_version_id:
            return
        version = self.strategy_version
        if version.created_by_id != self.owner_id or version.effective_at != self.effective_at:
            raise ValidationError('Invalid account strategy binding.')
        if self.previous_activation_id:
            previous = self.previous_activation
            if (previous.owner_id != self.owner_id or previous.effective_at >= self.effective_at
                    or version.parent_version_id != previous.strategy_version_id):
                raise ValidationError('Invalid account strategy chain.')
