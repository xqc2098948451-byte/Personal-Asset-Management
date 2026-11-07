"""Append-only official calendar originals, complete revisions and check audits."""
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import BusinessDateField, ImmutableModel, UTCDateTimeField


class CalendarValidated(ImmutableModel):
    class Meta:
        abstract = True

    def clean(self):
        from . import calendar_store
        try:
            getattr(calendar_store, 'validate_' + self._meta.model_name.removeprefix('calendar'))(self)
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            raise ValidationError('Invalid official calendar record.') from exc


class CalendarDocument(CalendarValidated):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source_key = models.CharField(max_length=32)
    request_url = models.CharField(max_length=4096)
    body = models.ForeignKey('market.RawBody', on_delete=models.PROTECT)
    captured_at = UTCDateTimeField()
    published_on = BusinessDateField(null=True, blank=True)
    headers = models.JSONField(default=dict, blank=True)
    metadata = models.JSONField(default=list, blank=True)
    metadata_hash = models.CharField(max_length=64)

    class Meta:
        app_label = 'market'
        constraints = [models.UniqueConstraint(fields=('source_key', 'request_url', 'body', 'metadata_hash'), name='calendar_document_identity')]


class CalendarRevision(CalendarValidated):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    calendar_id = models.CharField(max_length=64)
    year = models.PositiveSmallIntegerField()
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    annual_document = models.ForeignKey(CalendarDocument, on_delete=models.PROTECT)
    observed_at = UTCDateTimeField()

    class Meta:
        app_label = 'market'
        indexes = [models.Index(fields=('calendar_id', 'year', 'observed_at'), name='calendar_revision_latest')]
        constraints = [models.UniqueConstraint(fields=('calendar_id', 'year', 'observed_at'), name='calendar_revision_instant')]


class CalendarCheck(CalendarValidated):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    slot_at = UTCDateTimeField()
    source_key = models.CharField(max_length=32)
    request_url = models.CharField(max_length=4096)
    request_key = models.CharField(max_length=64, blank=True, default='')
    status = models.CharField(max_length=16)
    checked_at = UTCDateTimeField()
    reason = models.CharField(max_length=160, blank=True)
    document = models.ForeignKey(CalendarDocument, null=True, blank=True, on_delete=models.PROTECT)
    revision = models.ForeignKey(CalendarRevision, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        app_label = 'market'
        constraints = [
            models.UniqueConstraint(fields=('slot_at', 'source_key', 'request_url', 'request_key', 'status'), name='calendar_check_slot_status'),
            models.UniqueConstraint(fields=('slot_at', 'source_key', 'request_url', 'request_key'),
                condition=~models.Q(status='ATTEMPT'), name='calendar_check_terminal'),
        ]
        indexes = [models.Index(fields=('source_key', 'checked_at'), name='calendar_check_latest')]
