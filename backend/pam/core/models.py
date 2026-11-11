"""Shared system state, reference-only audits and successful mutation receipts."""

import json
import re
from datetime import date
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from .audit import AuditChange
from .errors import ImmutableRecord
from .references import EntityRef, RevisionRef, SourceRef, EvidenceRef, require_uuid
from .values import BusinessDate, INT64_MAX, require_utc, utc_now

SYSTEM_STATE_ID = UUID("00000000-0000-0000-0000-000000000001")


class UTCDateTimeField(models.DateTimeField):
    def get_prep_value(self, value):
        if value is not None:
            require_utc(value)
        return super().get_prep_value(value)

    def validate(self, value, model_instance):
        super().validate(value, model_instance)
        if value is not None:
            require_utc(value)


class BusinessDateField(models.DateField):
    """Do not let DateField silently convert a system datetime to an as_of_date."""

    def to_python(self, value):
        if value is not None and type(value) is not date:
            raise ValidationError("An explicit business date is required.")
        return value


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableRecord()

    def delete(self):
        raise ImmutableRecord()

    def bulk_update(self, objs, fields, batch_size=None):
        raise ImmutableRecord()

    def bulk_create(self, objs, **kwargs):
        # Accepted inserts require save()/validation. Import batches need a later explicit protocol.
        raise ImmutableRecord()


class ImmutableModel(models.Model):
    objects = ImmutableQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding or args or kwargs.get("force_update"):
            raise ImmutableRecord()
        self.full_clean()
        kwargs["force_insert"] = True
        return super().save(**kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecord()


class SystemState(models.Model):
    id = models.UUIDField(primary_key=True, default=SYSTEM_STATE_ID, editable=False)
    data_generation = models.BigIntegerField(default=0)
    schema_version = models.PositiveSmallIntegerField(default=1)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=SYSTEM_STATE_ID), name="core_single_system_state"),
            models.CheckConstraint(condition=models.Q(data_generation__gte=0, data_generation__lte=INT64_MAX),
                                   name="core_generation_bounds"),
            models.CheckConstraint(condition=models.Q(schema_version=1), name="core_system_schema_v1"),
        ]


class DisplayEpoch(models.Model):
    """Rebuildable display invalidation only; never a financial generation."""
    scope = models.CharField(primary_key=True, max_length=8)
    revision = models.PositiveBigIntegerField(default=0)


class DisplaySnapshot(models.Model):
    """Mutable, disposable JSON projection; authoritative records remain separate."""
    key = models.CharField(primary_key=True, max_length=64)
    scope = models.CharField(max_length=8)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
    resource = models.CharField(max_length=128)
    query = models.JSONField(default=dict)
    schema = models.PositiveSmallIntegerField(default=1)
    payload = models.JSONField(null=True)
    content_hash = models.CharField(max_length=64, blank=True)
    source_token = models.CharField(max_length=64, blank=True)
    generated_at = UTCDateTimeField(null=True)
    error_code = models.CharField(max_length=40, blank=True)
    build_token = models.UUIDField(null=True)
    building_until = UTCDateTimeField(null=True)
    retry_after = UTCDateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=(
            models.Q(scope='ACCOUNT', owner__isnull=False) |
            models.Q(scope__in=('PUBLIC', 'SYSTEM'), owner__isnull=True)), name='display_snapshot_scope_owner')]


class AcceptedRevision(ImmutableModel):
    """Concrete models must define a UUID logical entity FK (PROTECT/RESTRICT) and install triggers.

    source/evidence identities do not pretend to be generic FKs. WU-012 and consuming
    schemas must add concrete source/evidence foreign keys once those tables exist.
    """

    reference_type = None
    entity_fk = "entity"
    revision_id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    logical_entity_type = models.CharField(max_length=64)
    logical_entity_id = models.UUIDField()
    previous_revision = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    as_of_date = BusinessDateField(null=True, blank=True)
    calendar_id = models.CharField(max_length=64, null=True, blank=True)
    source_timezone = models.CharField(max_length=64, null=True, blank=True)
    source_reference = models.TextField(null=True, blank=True, max_length=512)
    evidence_reference = models.TextField(null=True, blank=True, max_length=512)

    class Meta:
        abstract = True

    @property
    def business_date(self):
        return BusinessDate(self.as_of_date, self.calendar_id, self.source_timezone) if self.as_of_date else None

    @property
    def reference(self):
        return RevisionRef(self.reference_type, self.revision_id)

    def clean(self):
        super().clean()
        try:
            require_uuid(self.revision_id)
            EntityRef(self.logical_entity_type, self.logical_entity_id)
            self.reference
            field = self._meta.get_field(self.entity_fk)
            if not isinstance(field, models.ForeignKey) or field.remote_field.on_delete not in {models.PROTECT, models.RESTRICT}:
                raise ValueError("Concrete revision requires a protected entity FK.")
            if getattr(self, field.attname) != self.logical_entity_id:
                raise ValueError("Logical identity and FK must agree.")
            require_utc(self.created_at)
            if self.as_of_date is None and (self.calendar_id is not None or self.source_timezone is not None):
                raise ValueError("Business date metadata requires an explicit date.")
            self.business_date
            if self.previous_revision_id is not None:
                if self.previous_revision_id == self.pk:
                    raise ValueError("Revision cannot reference itself.")
                previous = type(self).objects.get(pk=self.previous_revision_id)
                if (previous.logical_entity_type, previous.logical_entity_id) != (self.logical_entity_type, self.logical_entity_id):
                    raise ValueError("Previous revision must belong to the same logical entity.")
            for text, ref_class in [(self.source_reference, SourceRef), (self.evidence_reference, EvidenceRef)]:
                if text is not None:
                    ref = ref_class.from_dict(json.loads(text))
                    if json.dumps(ref.to_dict(), sort_keys=True, separators=(",", ":")) != text:
                        raise ValueError("Source/evidence reference must be canonical.")
        except (ValueError, TypeError, self.DoesNotExist) as exc:
            raise ValidationError("Invalid accepted revision contract.") from exc


class CoreAudit(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    schema_version = models.PositiveSmallIntegerField(default=1)
    payload = models.TextField(max_length=4096)
    content_hash = models.CharField(max_length=64)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(schema_version=1), name="core_audit_schema_v1")]

    def clean(self):
        super().clean()
        try:
            require_uuid(self.id)
            change = AuditChange.from_json(self.payload)
            if change.timestamp != require_utc(self.created_at) or change.content_hash != self.content_hash:
                raise ValueError("Audit metadata does not match payload.")
        except (ValueError, TypeError) as exc:
            raise ValidationError("Invalid audit contract.") from exc


API_MUTATION_RESULT_KINDS = {
    'HISTORY_SNAPSHOT_AMENDMENT': 'SNAPSHOT_AMENDMENT',
    'HISTORY_REPORT_AMENDMENT': 'REPORT_AMENDMENT',
}
API_IDEMPOTENCY_KEY = re.compile(r'[A-Za-z0-9._:-]{1,128}')
API_SHA256 = re.compile(r'[0-9a-f]{64}')


class ApiMutationReceipt(ImmutableModel):
    """Successful atomic mutation proof; no request, response, secret or lifecycle state."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    mutation_kind = models.CharField(max_length=64)
    idempotency_key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    result_kind = models.CharField(max_length=32)
    result_id = models.UUIDField()
    result_hash = models.CharField(max_length=64)
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    schema_version = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('owner', 'mutation_kind', 'idempotency_key'),
                name='core_api_mutation_identity'),
            models.CheckConstraint(condition=models.Q(schema_version=1), name='core_api_receipt_schema_v1'),
            models.CheckConstraint(condition=(
                models.Q(mutation_kind='HISTORY_SNAPSHOT_AMENDMENT', result_kind='SNAPSHOT_AMENDMENT') |
                models.Q(mutation_kind='HISTORY_REPORT_AMENDMENT', result_kind='REPORT_AMENDMENT')),
                name='core_api_receipt_typed_pair'),
        ]

    def clean(self):
        super().clean()
        try:
            require_uuid(self.id)
            require_uuid(self.result_id)
            require_utc(self.created_at)
            if (API_MUTATION_RESULT_KINDS.get(self.mutation_kind) != self.result_kind or
                    type(self.schema_version) is not int or self.schema_version != 1 or
                    not isinstance(self.idempotency_key, str) or not API_IDEMPOTENCY_KEY.fullmatch(self.idempotency_key) or
                    any(not isinstance(h, str) or not API_SHA256.fullmatch(h)
                        for h in (self.request_hash, self.result_hash))):
                raise ValueError('Invalid receipt binding.')
        except (ValueError, TypeError) as exc:
            raise ValidationError('Invalid API mutation receipt contract.') from exc
