from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import ImmutableModel, UTCDateTimeField
from pam.core.values import utc_now
from .funds import digest
from .dca_confirmation import RULE_VERSION
from .errors import ConfirmationError


class FundCalculationCheck(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    holding_revision = models.OneToOneField('accounts.HoldingRevision', on_delete=models.PROTECT)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        app_label = 'accounts'

    def clean(self):
        super().clean()
        value = self.payload
        revision = self.holding_revision
        if (type(value) is not dict or value.get('schema_version') != 1 or value.get('policy') != 'monthly-fund-check-v1'
                or value.get('rule_version') != RULE_VERSION
                or value.get('holding_revision_id') != str(revision.pk)
                or value.get('as_of_date') != revision.as_of_date.isoformat()
                or value.get('period') != revision.confirmation.period
                or value.get('fund_code') != revision.holding.fund.fund_code
                or value.get('module') != revision.holding.module
                or value.get('baseline_revision_id') != (str(revision.previous_revision_id) if revision.previous_revision_id else None)
                or self.created_at != revision.created_at or digest(value) != self.payload_hash):
            raise ValidationError('Fund check must bind the exact accepted holding and immutable input payload.')
        if 'date_basis' in value:
            basis = value['date_basis']
            if (digest(dict(**basis, prediction=value['prediction'])) != value.get('date_basis_hash')
                    or basis['as_of_date'] != value['as_of_date'] or basis['mode'] != 'CURRENT'
                    or basis['latest_revision_id'] != str(revision.previous_revision_id)):
                raise ValidationError('Dated prediction source differs.')
        try:
            from .fund_reconciliation import actual_values, compare, reported_values
            report = value['reported']
            if report is not None:
                cost = dict(value=str(revision.total_cost_minor // 100) + '.' + str(revision.total_cost_minor % 100).zfill(2), unit='CNY', scale=2)
                if report != reported_values(report, cost) or report['nav_date'] and report['nav_date'] > value['as_of_date']:
                    raise ValueError('Reported inputs differ')
            actual = actual_values(revision, report)
            if (set(value['prediction']['expected']) != set(actual)
                    or compare(value['prediction'], actual) != value['comparison']):
                raise ValueError('Reported comparison differs')
        except (KeyError, TypeError, ValueError, ArithmeticError, ConfirmationError) as exc:
            raise ValidationError('Fund check must preserve exact reported inputs and comparison.') from exc

class DatedFundCheck(ImmutableModel):
    """A signed historical observation independent of the current revision chain."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    holding = models.ForeignKey('accounts.Holding', on_delete=models.PROTECT)
    anchor_revision = models.ForeignKey('accounts.HoldingRevision', on_delete=models.PROTECT)
    as_of_date = models.DateField()
    preview_id = models.UUIDField(unique=True)
    idempotency_key = models.CharField(max_length=128)
    content_hash = models.CharField(max_length=64)
    request_hash = models.CharField(max_length=64)
    published_generation = models.PositiveBigIntegerField()
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        app_label = 'accounts'
        indexes = [models.Index(fields=('holding', 'as_of_date'), name='dated_fund_check_day')]
        constraints = [models.UniqueConstraint(fields=('holding', 'idempotency_key'), name='dated_fund_check_key')]

    def clean(self):
        super().clean()
        if (self.anchor_revision.holding_id != self.holding_id or self.as_of_date >= self.anchor_revision.as_of_date
                or digest(self.payload) != self.payload_hash or digest(self.payload['candidate']) != self.content_hash):
            raise ValidationError('Historical check must bind the signed candidate and later revision.')
        from .models import AccountConfirmation, InvestmentResolution
        if (AccountConfirmation.objects.filter(preview_id=self.preview_id).exists()
                or InvestmentResolution.objects.filter(preview_id=self.preview_id).exists()):
            raise ValidationError('Preview already resolved.')
