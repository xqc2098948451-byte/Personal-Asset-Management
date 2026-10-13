"""Market-only typed records, immutable provenance and independent operational lifecycle."""
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models

from pam.core.models import ImmutableModel, UTCDateTimeField, BusinessDateField
from pam.core.values import utc_now


class MarketSource(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    identifier = models.CharField(max_length=128)
    version = models.CharField(max_length=64)
    spec = models.JSONField()
    validation_status = models.CharField(max_length=24, default="NOT_VALIDATED")

    class Meta:
        constraints = [models.UniqueConstraint(fields=("identifier", "version"), name="market_source_version"),
            models.CheckConstraint(condition=models.Q(validation_status="NOT_VALIDATED"), name="market_fixture_not_validated")]

    def clean(self):
        from .registry import SourceSpec
        try:
            SourceSpec(**self.spec)
            if (self.spec["identifier"], self.spec["version"]) != (self.identifier, self.version):
                raise ValueError("Source identity mismatch.")
        except (ValueError, TypeError, KeyError) as exc:
            raise ValidationError("Invalid approved source specification.") from exc


class RetentionPolicy(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    version = models.CharField(max_length=64, unique=True)
    payload = models.JSONField()
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .retention import Policy
        try:
            policy = Policy(**self.payload)
            policy.validate()
            if policy.version != self.version:
                raise ValueError("Policy version mismatch.")
        except (ValueError, TypeError) as exc:
            raise ValidationError("Invalid typed retention policy.") from exc


class MarketState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    data_generation = models.PositiveBigIntegerField(default=0)
    protection_generation = models.PositiveBigIntegerField(default=0)
    policy = models.ForeignKey(RetentionPolicy, null=True, on_delete=models.PROTECT)
    integrity_ok = models.BooleanField(default=True)
    migration_complete = models.BooleanField(default=True)
    # Only a future owner's atomic publication contract can establish business
    # coverage. An empty owner registry never proves completeness.
    protection_complete = models.BooleanField(default=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="market_single_state")]


class RawBody(models.Model):
    content_hash = models.CharField(primary_key=True, max_length=64)
    size = models.PositiveIntegerField()
    availability = models.CharField(max_length=8, default="PRESENT")
    prune_intent = models.UUIDField(null=True)
    intent_policy = models.UUIDField(null=True)
    intent_data_generation = models.PositiveBigIntegerField(null=True)
    intent_protection_generation = models.PositiveBigIntegerField(null=True)
    intent_core_generation = models.PositiveBigIntegerField(null=True)
    intent_started_at = UTCDateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(availability__in=("PRESENT", "PRUNING", "PRUNED")),
                                              name="market_body_availability")]


class RawMarketEvidence(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    body = models.ForeignKey(RawBody, on_delete=models.PROTECT)
    content_hash = models.CharField(max_length=64)
    request_path = models.CharField(max_length=512)
    fetched_at = UTCDateTimeField()
    as_of_date = BusinessDateField(null=True, blank=True)
    parser_version = models.CharField(max_length=64)
    mime_type = models.CharField(max_length=64)
    size = models.PositiveIntegerField()

    def clean(self):
        from .registry import SourceSpec
        spec = SourceSpec(**self.source.spec)
        if (self.content_hash != self.body_id or self.size != self.body.size or self.size > spec.max_bytes
                or self.mime_type not in spec.mime_types or self.request_path not in spec.paths or not self.parser_version):
            raise ValidationError("Evidence provenance/body identity mismatch.")


class Observation(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    evidence = models.ForeignKey(RawMarketEvidence, on_delete=models.PROTECT)
    kind = models.CharField(max_length=24)
    retention_class = models.CharField(max_length=1, default="B")
    semantic_key = models.TextField(max_length=1024)
    as_of_date = BusinessDateField()
    calendar_id = models.CharField(max_length=64)
    source_timezone = models.CharField(max_length=64)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    schema_version = models.PositiveSmallIntegerField(default=1)
    created_at = UTCDateTimeField(default=utc_now)
    # Immutable logical correction provenance; does not silently create a permanent live FK.
    previous_identity = models.UUIDField(null=True, blank=True)
    # Distinct official NAV correction events may legitimately return to an old value.
    nav_revision = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("source", "semantic_key", "as_of_date", "payload_hash", "nav_revision"),
                                               name="market_observation_identity"),
            models.CheckConstraint(condition=models.Q(kind='nav') | models.Q(nav_revision=0), name='market_nav_revision_only'),
            models.CheckConstraint(condition=models.Q(kind__in=("nav", "fx", "quote", "index", "gold", "constraint")),
                                   name="market_typed_kind"),
            models.CheckConstraint(condition=models.Q(retention_class="B", schema_version=1), name="market_typed_schema_v1")]
        indexes = [models.Index(fields=("source", "kind", "as_of_date"), name="market_source_date")]

    def clean(self):
        import hashlib
        from .contracts import canonical, from_payload
        try:
            typed = from_payload(self.kind, self.payload)
            if type(self.nav_revision) is not int or not 0 <= self.nav_revision <= 2147483647:
                raise ValueError('Invalid NAV revision sequence.')
            typed.validate(self.created_at.date())
            if (typed.semantic_key().serialize() != self.semantic_key or typed.as_of_date != self.as_of_date
                or canonical(typed.payload()) != canonical(self.payload)
                or self.payload_hash != hashlib.sha256(canonical(self.payload).encode()).hexdigest()
                or self.evidence.source_id != self.source_id or self.evidence.as_of_date != self.as_of_date
                or self.calendar_id != self.source.spec["calendar_id"] or self.source_timezone != self.source.spec["timezone"]):
                raise ValueError("Typed observation provenance mismatch.")
        except (ValueError, TypeError, KeyError) as exc:
            raise ValidationError("Invalid typed observation.") from exc


class EvidenceParse(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    evidence = models.OneToOneField(RawMarketEvidence, on_delete=models.PROTECT)
    observation_identity = models.UUIDField()
    parsed_at = UTCDateTimeField(default=utc_now)


class BodyReference(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    body = models.ForeignKey(RawBody, on_delete=models.PROTECT)
    observation = models.ForeignKey(Observation, on_delete=models.PROTECT)
    evidence = models.ForeignKey(RawMarketEvidence, on_delete=models.PROTECT)


class ProtectionOwner(ImmutableModel):
    name = models.CharField(primary_key=True, max_length=128)
    version = models.CharField(max_length=64)


PIN_CLASSES = ("CURRENT_CALCULATION", "REQUIRED_HISTORY_WINDOW", "LATEST_ACCEPTED_FALLBACK",
               "UNRESOLVED_CONFLICT", "SOURCE_VALIDATION", "EXPLICIT_HISTORICAL_EVIDENCE")


class RetentionPin(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    group = models.UUIDField()
    owner = models.ForeignKey(ProtectionOwner, on_delete=models.PROTECT)
    reference = models.CharField(max_length=256)
    pin_class = models.CharField(max_length=40, choices=[(c, c) for c in PIN_CLASSES])
    reason = models.CharField(max_length=512)
    target_kind = models.CharField(max_length=16)
    # Logical identities preserve release audit after eligible target deletion.
    target_identity = models.CharField(max_length=128)
    scope = models.JSONField(default=dict, blank=True)
    durable = models.BooleanField()
    created_at = UTCDateTimeField(default=utc_now)
    expires_at = UTCDateTimeField(null=True, blank=True)
    policy_version = models.CharField(max_length=64)
    protection_version = models.PositiveBigIntegerField()

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(target_kind__in=("observation", "body", "window")),
                                              name="market_pin_target")]


class PinRelease(ImmutableModel):
    group = models.UUIDField(primary_key=True)
    owner = models.ForeignKey(ProtectionOwner, on_delete=models.PROTECT)
    reason = models.CharField(max_length=512)
    released_at = UTCDateTimeField(default=utc_now)


class ActiveScope(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(ProtectionOwner, on_delete=models.PROTECT)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    semantic_key = models.TextField(max_length=1024)
    reference = models.CharField(max_length=256)


class SourceValidationRecord(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    evidence = models.ForeignKey(RawMarketEvidence, null=True, blank=True, on_delete=models.PROTECT)
    recorded_at = UTCDateTimeField(default=utc_now)
    access_success = models.BooleanField()
    parse_success = models.BooleanField()
    new_data_date = BusinessDateField(null=True, blank=True)
    validation_status = models.CharField(max_length=24, default="NOT_VALIDATED")

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(validation_status="NOT_VALIDATED"),
                                              name="market_validation_no_gate_claim")]


class SourceAdmission(ImmutableModel):
    """SOURCE review is distinct from immutable per-attempt NOT_VALIDATED/Gate records."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.OneToOneField(MarketSource, on_delete=models.PROTECT)
    status = models.CharField(max_length=24, default='PASS')
    contract_hash = models.CharField(max_length=64)
    review_sha256 = models.CharField(max_length=64)
    reviewed_candidate = models.CharField(max_length=40)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(status='PASS'), name='market_admission_pass')]

    def clean(self):
        from .funds import NAV_CONTRACTS, SOURCE_REVIEW_SHA256, require_contract
        try:
            contract = next(require_contract(c) for c in NAV_CONTRACTS.values() if c.spec.identifier == self.source.identifier)
            from dataclasses import asdict
            expected = asdict(contract.spec)
            expected['paths'], expected['mime_types'] = list(expected['paths']), list(expected['mime_types'])
            if (self.source.spec != expected or self.contract_hash != contract.digest
                    or self.review_sha256 != SOURCE_REVIEW_SHA256
                    or self.reviewed_candidate != '0548ce8f3a5417c80543c888fda5f1a92250489e'):
                raise ValueError('Admission must bind the exact independently reviewed source contract.')
        except (ValueError, StopIteration) as exc:
            raise ValidationError('Unreviewed source admission.') from exc


class FundMetadataRevision(ImmutableModel):
    """C identity/selected-document revision, with exact field-level provenance."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    admission = models.ForeignKey(SourceAdmission, on_delete=models.PROTECT)
    evidence = models.ForeignKey(RawMarketEvidence, on_delete=models.PROTECT)
    code = models.CharField(max_length=16)
    share_class = models.CharField(max_length=16)
    currency = models.CharField(max_length=3)
    retention_class = models.CharField(max_length=1, default='C')
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('source','code','share_class','currency','payload_hash'),
                                               name='market_fund_metadata_revision'),
            models.CheckConstraint(condition=models.Q(retention_class='C'), name='market_fund_identity_c')]

    def clean(self):
        from hashlib import sha256
        from .contracts import canonical
        from .funds import NAV_CONTRACTS, require_contract
        try:
            contract = require_contract(NAV_CONTRACTS[self.code])
            self.admission.clean()
            if (self.source_id != self.admission.source_id or self.source_id != self.evidence.source_id
                    or self.source.identifier != contract.spec.identifier or self.source.version != contract.spec.version
                    or (self.share_class,self.currency) != (contract.share_class,contract.currency)
                    or self.payload != contract.metadata or self.payload_hash != sha256(canonical(self.payload).encode()).hexdigest()):
                raise ValueError('Metadata identity/field provenance mismatch.')
        except (ValueError, KeyError) as exc:
            raise ValidationError('Invalid fund identity revision.') from exc
