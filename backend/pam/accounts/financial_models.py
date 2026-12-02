"""Immutable personal investment evidence with concrete protected relations."""
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import ImmutableModel, UTCDateTimeField
from pam.core.values import INT64_MAX, utc_now
from .investment_settlement import KINDS


class InvestmentResolution(ImmutableModel):
    """Durable preview cancellation/fence; never an inverse financial trade."""
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False)
    owner=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    preview_id=models.UUIDField(unique=True)
    content_hash=models.CharField(max_length=64)
    base_generation=models.BigIntegerField()
    published_generation=models.BigIntegerField()
    created_at=UTCDateTimeField(default=utc_now,editable=False)

    class Meta:
        app_label='accounts'
        constraints=[models.CheckConstraint(condition=models.Q(base_generation__gte=0,
            published_generation__gt=models.F('base_generation'),published_generation__lte=INT64_MAX),name='accounts_resolution_generation')]

    def clean(self):
        super().clean()
        import re
        if not re.fullmatch(r'[0-9a-f]{64}',self.content_hash):raise ValidationError('Resolution hash differs.')
        from .models import AccountConfirmation, DatedFundCheck
        if (AccountConfirmation.objects.filter(preview_id=self.preview_id).exists()
                or DatedFundCheck.objects.filter(preview_id=self.preview_id).exists()):
            raise ValidationError('Completed preview cannot be abandoned.')


class FinancialStateRevision(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    previous_revision = models.OneToOneField('self', on_delete=models.PROTECT, null=True, blank=True)
    as_of_date = models.DateField()
    payload = models.JSONField()
    content_hash = models.CharField(max_length=64)
    published_generation = models.BigIntegerField()
    idempotency_key = models.CharField(max_length=100)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        app_label = 'accounts'
        constraints = [models.UniqueConstraint(fields=['owner','idempotency_key'], name='accounts_finance_idempotency'),
            models.UniqueConstraint(fields=['owner','published_generation'],name='accounts_finance_generation'),
            models.UniqueConstraint(fields=['owner'],condition=models.Q(previous_revision__isnull=True),name='accounts_finance_single_root')]

    def clean(self):
        super().clean()
        from .financial_state import normalize_financial_state, digest, recorded_beijing_day, valid_revision_date
        if (normalize_financial_state(self.payload)!=self.payload or digest(self.payload)!=self.content_hash
                or self.payload['as_of']!=self.as_of_date.isoformat()
                or type(self.published_generation) is not int or self.published_generation<1):
            raise ValidationError('Financial state payload/generation differs.')
        if self.previous_revision_id is None and type(self).objects.filter(owner_id=self.owner_id).exists():
            raise ValidationError('Financial state root already exists.')
        if self.previous_revision_id:
            prior = self.previous_revision
            day = recorded_beijing_day(self.created_at)
            floor = None
            if self.as_of_date < prior.as_of_date:
                floor = type(self).objects.filter(owner_id=self.owner_id, published_generation__lt=self.published_generation,
                    as_of_date__lte=day).order_by('-published_generation').values_list('as_of_date', flat=True).first()
            if (prior.owner_id != self.owner_id or prior.published_generation >= self.published_generation
                    or not valid_revision_date(prior.as_of_date, self.as_of_date, day, floor)):
                raise ValidationError('Financial state predecessor differs.')


class InvestmentSettlement(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    confirmation = models.OneToOneField('accounts.AccountConfirmation', on_delete=models.PROTECT)
    cash_event = models.OneToOneField('accounts.CashflowEvent', on_delete=models.PROTECT)
    cash_position_revision = models.OneToOneField('accounts.CashPositionRevision', on_delete=models.PROTECT, null=True, blank=True)
    fund_revision = models.OneToOneField('accounts.HoldingRevision', on_delete=models.PROTECT, null=True, blank=True)
    bond_revision = models.OneToOneField('accounts.BondHoldingRevision', on_delete=models.PROTECT, null=True, blank=True)
    kind = models.CharField(max_length=16, choices=[(value, value) for value in KINDS])
    amount_minor = models.BigIntegerField()
    quantity_delta = models.BigIntegerField()
    removed_cost_minor = models.BigIntegerField()
    realized_pl_minor = models.BigIntegerField()
    interest_minor = models.BigIntegerField()
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        app_label = 'accounts'
        constraints = [
            models.CheckConstraint(condition=models.Q(fund_revision__isnull=False, bond_revision__isnull=True)
                | models.Q(fund_revision__isnull=True, bond_revision__isnull=False), name='accounts_settlement_one_revision'),
            models.CheckConstraint(condition=models.Q(kind__in=KINDS), name='accounts_settlement_kind'),
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0, amount_minor__lte=INT64_MAX,
                removed_cost_minor__gte=0, removed_cost_minor__lte=INT64_MAX,
                interest_minor__gte=0, interest_minor__lte=INT64_MAX,
                quantity_delta__gte=-INT64_MAX, quantity_delta__lte=INT64_MAX,
                realized_pl_minor__gte=-INT64_MAX, realized_pl_minor__lte=INT64_MAX), name='accounts_settlement_bounds'),
        ]

    @property
    def holding_revision_id(self):
        return self.fund_revision_id or self.bond_revision_id

    def clean(self):
        super().clean()
        from .investment_settlement import fact_from_revision, settlement_effect, CASH_KINDS
        revision = self.fund_revision if self.fund_revision_id else self.bond_revision
        if (revision is None or revision.confirmation_id != self.confirmation_id
                or revision.holding.owner_id != self.owner_id or self.confirmation.owner_id != self.owner_id
                or self.cash_event.owner_id != self.owner_id or self.cash_event.actual_revision_id != revision.pk
                or self.cash_event.as_of_date != self.confirmation.as_of_date
                or self.cash_event.amount_minor != self.amount_minor
                or self.cash_event.kind != CASH_KINDS[KINDS.index(self.kind)]
                or self.cash_event.published_generation != self.confirmation.published_generation):
            raise ValidationError('Investment settlement owner/revision/cash closure differs.')
        effect = settlement_effect(fact_from_revision(revision.previous_revision) if revision.previous_revision_id else None,
            fact_from_revision(revision), self.kind, self.amount_minor)
        if any(getattr(self, key) != effect[key] for key in ('quantity_delta', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor')):
            raise ValidationError('Investment settlement amount/cost effect differs.')
        if self.cash_position_revision_id:
            cash = self.cash_position_revision
            previous = cash.previous_revision
            full_close = self.kind == 'SELL' and fact_from_revision(revision)['quantity'] == 0
            cash_confirmation = cash.confirmation
            if (self.kind not in ('BUY', 'SELL') or self.kind == 'SELL' and revision.operation != 'REVISE'
                    or previous is None or cash.operation != 'REVISE' or previous.operation == 'ARCHIVE'
                    or cash.position.owner_id != self.owner_id or cash.cash_kind == 'FIXED_EXPENSE'
                    or cash.amount_minor - previous.amount_minor != effect['cash_delta_minor']
                    or cash_confirmation.owner_id != self.owner_id or cash_confirmation.module != 'cash'
                    or cash_confirmation.as_of_date != self.confirmation.as_of_date
                    or cash_confirmation.confirmed_at != self.confirmation.confirmed_at
                    or cash_confirmation.published_generation != self.confirmation.published_generation + 1):
                raise ValidationError('Investment cash position closure differs.')
            if full_close:
                archived = revision.holding.revisions.filter(previous_revision=revision, operation='ARCHIVE').select_related('confirmation').first()
                if (archived is None or archived.confirmation.as_of_date != self.confirmation.as_of_date
                        or archived.confirmation.published_generation != self.confirmation.published_generation + 2
                        or revision.holding.archived_at != archived.created_at):
                    raise ValidationError('Full close archive closure differs.')

    def save(self, *args, **kwargs):
        if any(type(getattr(self, field)) is not int for field in (
                'amount_minor', 'quantity_delta', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor')):
            raise ValidationError('Exact investment settlement integers required.')
        return super().save(*args, **kwargs)
