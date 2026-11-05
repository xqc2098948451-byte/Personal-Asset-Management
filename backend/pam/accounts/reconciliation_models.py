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
