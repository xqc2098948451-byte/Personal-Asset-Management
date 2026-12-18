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
        from .registry import validate_market_source_spec
        try:
            validate_market_source_spec(self.spec)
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
        from .registry import validate_market_source_spec, raw_evidence_json_mime
        spec = validate_market_source_spec(self.source.spec)
        if isinstance(spec, dict):
            self.source.clean()
            if (self.as_of_date is not None or self.request_path != spec['path']
                    or self.parser_version != spec['validator_binding']
                    or not raw_evidence_json_mime(self.mime_type)
                    or self.content_hash != self.body_id or self.size != self.body.size
                    or self.size > spec['max_bytes']):
                raise ValidationError('Raw evidence provenance mismatch.')
            return
        if (self.content_hash != self.body_id or self.size != self.body.size or self.size > spec.max_bytes
                or self.mime_type not in spec.mime_types or self.request_path not in spec.paths or not self.parser_version):
            raise ValidationError("Evidence provenance/body identity mismatch.")


class RawBodyWriteIntent(ImmutableModel):
    """Immutable prewrite provenance; lifecycle updates require the guarded service."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    profile_id = models.CharField(max_length=100)
    profile_version = models.CharField(max_length=64)
    validator_binding = models.CharField(max_length=100)
    http_method = models.CharField(max_length=8)
    host = models.CharField(max_length=253)
    path = models.CharField(max_length=512)
    request_sha256 = models.CharField(max_length=64)
    request_context = models.JSONField()
    response_sha256 = models.CharField(max_length=64, db_index=True)
    expected_size = models.PositiveIntegerField()
    mime_type = models.CharField(max_length=128)
    captured_at = UTCDateTimeField()
    prepared_at = UTCDateTimeField(default=utc_now)
    state = models.CharField(max_length=17, default='PREPARED')
    published_evidence = models.OneToOneField(RawMarketEvidence, null=True, blank=True, on_delete=models.PROTECT)
    reconciliation_reason = models.CharField(max_length=256, blank=True, default='')

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(state__in=('PREPARED','PUBLISHED','CLOSED_NO_BODY','BLOCKED_INTEGRITY')),
                                   name='market_write_intent_state'),
            models.CheckConstraint(condition=(models.Q(state='PUBLISHED',published_evidence__isnull=False)
                | (~models.Q(state='PUBLISHED') & models.Q(published_evidence__isnull=True))), name='market_write_intent_link'),
            models.CheckConstraint(condition=models.Q(expected_size__lte=2097152),name='market_write_intent_size'),
        ]

    def clean(self):
        import hashlib
        import re
        from .official_profiles import registered_profile
        from .registry import validate_market_source_spec, raw_evidence_json_mime
        from pam.core.values import require_utc
        try:
            spec = validate_market_source_spec(self.source.spec)
            self.source.clean()
            profile = registered_profile(self.profile_id)
            if (not isinstance(spec,dict) or self.source.validation_status != 'NOT_VALIDATED'
                    or (self.profile_id,self.profile_version,self.validator_binding,self.http_method,self.host,self.path) !=
                       (spec['profile_id'],spec['profile_version'],spec['validator_binding'],spec['method'],spec['host'],spec['path'])
                    or type(self.request_context) is not dict or set(self.request_context) != {'quotationDate'}
                    or self.request_sha256 != hashlib.sha256(profile.request_body(self.request_context['quotationDate'])).hexdigest()
                    or type(self.expected_size) is not int or not 0 <= self.expected_size <= spec['max_bytes']
                    or type(self.response_sha256) is not str or re.fullmatch('[0-9a-f]{64}',self.response_sha256) is None
                    or not raw_evidence_json_mime(self.mime_type)
                    or len(self.mime_type) > RawMarketEvidence._meta.get_field('mime_type').max_length):
                raise ValueError('Invalid write intent provenance.')
            require_utc(self.captured_at)
            require_utc(self.prepared_at)
        except (ValueError,TypeError,KeyError) as exc:
            raise ValidationError('Invalid raw body write intent.') from exc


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
        if self.source.spec.get('spec_kind') == 'RAW_EVIDENCE_V1':
            raise ValidationError('Raw evidence cannot back an Observation.')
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


class BondSourceAdmission(ImmutableModel):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    source = models.OneToOneField(MarketSource,on_delete=models.PROTECT)
    contract_hash = models.CharField(max_length=64)
    review_sha256 = models.CharField(max_length=64)
    reviewed_candidate = models.CharField(max_length=40)
    status = models.CharField(max_length=24,default='PASS')

    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(status='PASS'),name='market_bond_admission_pass')]

    def clean(self):
        from dataclasses import asdict
        from .bond_conventions import DOCUMENTS,SOURCE_REVIEW,SOURCE_CANDIDATE,require_contract
        try:
            contract=require_contract(DOCUMENTS[self.source.identifier]);expected=asdict(contract.spec)
            expected['paths'],expected['mime_types']=list(expected['paths']),list(expected['mime_types'])
            if (self.source.spec!=expected or self.contract_hash!=contract.digest or self.review_sha256!=SOURCE_REVIEW
                    or self.reviewed_candidate!=SOURCE_CANDIDATE or self.status!='PASS'):
                raise ValueError('Exact reviewed bond source binding required.')
        except (ValueError,KeyError) as exc:raise ValidationError('Unreviewed bond source admission.') from exc


class BondInstrumentRevision(ImmutableModel):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    source = models.ForeignKey(MarketSource,on_delete=models.PROTECT)
    admission = models.ForeignKey(BondSourceAdmission,on_delete=models.PROTECT)
    evidence = models.ForeignKey(RawMarketEvidence,on_delete=models.PROTECT)
    code = models.CharField(max_length=16)
    document_date = BusinessDateField()
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    retention_class = models.CharField(max_length=1,default='C')
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints=[models.UniqueConstraint(fields=('source','code','payload_hash'),name='market_bond_fact_revision'),
          models.CheckConstraint(condition=models.Q(retention_class='C'),name='market_bond_revision_c')]

    def clean(self):
        from hashlib import sha256
        from .contracts import canonical
        from .bond_conventions import DOCUMENTS,ROLE,PARSER_VERSION,LABELS,EVENT_LABELS,require_contract,validate_code
        try:
            contract=require_contract(DOCUMENTS[self.source.identifier]);self.admission.clean();self.evidence.clean()
            p=self.payload;validate_code(self.code)
            if (self.admission.source_id!=self.source_id or self.evidence.source_id!=self.source_id
                    or (p['code'],p['legal_name'],p['issuer'],p['category'])!=(contract.code,contract.legal_name,contract.issuer,contract.category)
                    or p['retention_class']!='C' or self.retention_class!='C'
                    or p['document_date']!=self.document_date.isoformat() or p['revision_id']!=self.evidence.body_id
                    or p['effectivity']!='DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN'
                    or self.payload_hash!=sha256(canonical(p).encode()).hexdigest()
                    or self.evidence.parser_version!=PARSER_VERSION
                    or self.evidence.request_path not in contract.spec.paths):raise ValueError('Bond provenance mismatch.')
            fields=p['fields']
            if set(fields)-set(LABELS) or not set(LABELS)-set(EVENT_LABELS)<=set(fields):raise ValueError('Invalid fact field set.')
            for label,field in fields.items():
                if (not isinstance(field['value'],str) or not field['value'] or len(field['value'])>2048
                        or field['provider']!='CFETS' or field['role']!=ROLE or field['source_url']!=contract.url
                        or field['body_sha256']!=self.evidence.body_id or field['parser_version']!=PARSER_VERSION
                        or field['document_date']!=p['document_date'] or field['current_contract_effectivity']!='UNKNOWN'
                        or ('label='+label+' / ') not in field['locator']):raise ValueError('Invalid field provenance.')
            if (fields['证券代码']['value'],fields['证券名称']['value'],fields['发行人']['value'])!=(self.code,contract.legal_name,contract.issuer):
                raise ValueError('Cross-instrument field identity.')
        except (ValueError,KeyError,TypeError,AttributeError) as exc:raise ValidationError('Invalid bond fact revision.') from exc


class BondRevisionEvidence(ImmutableModel):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    evidence = models.OneToOneField(RawMarketEvidence,on_delete=models.PROTECT)
    revision = models.ForeignKey(BondInstrumentRevision,on_delete=models.PROTECT)

    def clean(self):
        self.revision.clean();self.evidence.clean()
        if (self.evidence.source_id!=self.revision.source_id or self.evidence.body_id!=self.revision.payload['revision_id']
                or self.evidence.parser_version!=self.revision.evidence.parser_version):
            raise ValidationError('Bond parse must refer to the exact same-source body revision.')


class BondEnrichmentRequest(ImmutableModel):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    code = models.CharField(max_length=16)
    origin = models.CharField(max_length=24)
    reference = models.CharField(max_length=256)
    quote_identities = models.JSONField(default=list,blank=True)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints=[models.UniqueConstraint(fields=('code','origin','reference'),name='market_bond_request_identity'),
          models.CheckConstraint(condition=models.Q(origin__in=('PROTECTED','VALIDATION','ABC_QUOTE')),name='market_bond_queue_origin')]

    def clean(self):
        from .bond_conventions import validate_code
        try:
            validate_code(self.code)
            if not self.reference or self.origin not in ('PROTECTED','VALIDATION','ABC_QUOTE'):raise ValueError('Unknown work origin.')
            if self.origin=='ABC_QUOTE':
                if not isinstance(self.quote_identities,list) or not self.quote_identities:raise ValueError('Accepted quote references required.')
                for identity in self.quote_identities:
                    from .bond_quote_store import accepted_quote
                    row=accepted_quote(identity)
                    if row.instrument_code!=self.code:raise ValueError('Unadmitted ABC quote.')
            elif self.quote_identities:raise ValueError('Protected/validation is not accepted ABC data.')
        except (ValueError,TypeError) as exc:raise ValidationError('Invalid enrichment origin/code.') from exc


from .reference_models import BondReferenceSnapshot  # Additive model shared by the sealed test overlay.
from .metric_models import BondMetricSnapshot
from .fund_disclosure_models import FundDisclosure


class PurchaseNoticeOverride(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    parent_code = models.CharField(max_length=6)
    document_id = models.CharField(max_length=9)
    disposition = models.CharField(max_length=10, choices=[(code, code) for code in ('SKIP', 'APPLICABLE')])
    operation = models.CharField(max_length=9, choices=[(code, code) for code in ('OPEN', 'LIMITED', 'SUSPENDED', 'NONE')])
    # Django's SQLite DecimalField converter retains 15 significant digits.
    limit_amount = models.DecimalField(max_digits=15, decimal_places=4, null=True, blank=True)
    effective_date = models.DateField(null=True, blank=True)
    # A download failure may have only a catalogue receipt, which can later roll out of the queue.
    published_on = models.DateField(editable=False)
    note = models.CharField(max_length=500)
    operator_id = models.PositiveBigIntegerField(editable=False)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        indexes = [models.Index(fields=['parent_code', 'document_id', '-created_at', '-id'],
                                name='purchase_override_latest')]
        constraints = [models.CheckConstraint(name='purchase_override_effect', condition=(
            models.Q(disposition='SKIP', operation='NONE', limit_amount__isnull=True, effective_date__isnull=True)
            | (models.Q(disposition='APPLICABLE', effective_date__isnull=False) & (
                models.Q(operation__in=('OPEN', 'SUSPENDED'), limit_amount__isnull=True)
                | models.Q(operation='LIMITED', limit_amount__isnull=False, limit_amount__gt=0)))))]


class BondCollectionFailure(ImmutableModel):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    source = models.ForeignKey(MarketSource,on_delete=models.PROTECT)
    evidence = models.ForeignKey(RawMarketEvidence,null=True,blank=True,on_delete=models.PROTECT)
    code = models.CharField(max_length=16)
    reason = models.CharField(max_length=32)
    recorded_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(reason__in=('REFRESH_FAILED','SOURCE_IDENTITY_CONFLICT')),name='market_bond_failure_reason')]

    def clean(self):
        from .bond_conventions import DOCUMENTS
        try:
            contract=DOCUMENTS[self.source.identifier]
            if self.code!=contract.code or self.reason not in ('REFRESH_FAILED','SOURCE_IDENTITY_CONFLICT'):
                raise ValueError('Failure identity mismatch.')
            if self.evidence_id and self.evidence.source_id!=self.source_id:raise ValueError('Failure source mismatch.')
        except (KeyError,ValueError) as exc:raise ValidationError('Invalid bond failure provenance.') from exc


class FundUniverseSnapshot(ImmutableModel):
    """An accepted, compact manifest. Only a complete publication can be current."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot_version = models.CharField(max_length=100, unique=True)
    manifest_hash = models.CharField(max_length=64)
    manifest = models.JSONField()
    assessment_cutoff = BusinessDateField()
    publication_version_date = BusinessDateField()
    publication_version_date_semantics = models.CharField(max_length=64)
    source_version = models.CharField(max_length=100)
    acceptance = models.JSONField()
    official_dates = models.JSONField()
    coverage = models.JSONField()
    coverage_state = models.CharField(max_length=24, default='COMPLETE')
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .universe import validate_manifest, digest, POLICY_DATE
        from zoneinfo import ZoneInfo
        try:
            validate_manifest(self.manifest)
            if (digest(self.manifest) != self.manifest_hash or self.snapshot_version != self.manifest['snapshot_version']
                    or self.assessment_cutoff.isoformat() != self.manifest['assessment_cutoff']
                    or self.publication_version_date.isoformat() != self.manifest['publication_version_date']
                    or self.publication_version_date_semantics != self.manifest['publication_version_date_semantics']
                    or self.source_version != self.manifest['source_version'] or self.acceptance != self.manifest['acceptance']
                    or self.coverage != self.manifest['coverage'] or self.coverage_state != self.manifest['coverage_state']
                    or self.created_at.astimezone(ZoneInfo('Asia/Shanghai')).date() < POLICY_DATE):
                raise ValueError('Snapshot dates/manifest/acceptance mismatch.')
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValidationError('Invalid accepted universe manifest.') from exc


class FundUniverseMember(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot = models.ForeignKey(FundUniverseSnapshot, related_name='members', on_delete=models.PROTECT)
    share_code = models.CharField(max_length=6)
    parent_code = models.CharField(max_length=6)
    share_class = models.CharField(max_length=32)
    currency = models.CharField(max_length=3)
    target_index = models.CharField(max_length=16)
    business_state = models.CharField(max_length=32)
    availability_evidence_basis = models.CharField(max_length=80)
    direct_sales_evidence_basis = models.CharField(max_length=64)
    policy_id = models.CharField(max_length=64, null=True, blank=True)
    policy_version = models.CharField(max_length=16, null=True, blank=True)
    policy_effective_date = BusinessDateField(null=True, blank=True)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('snapshot', 'share_code'), name='market_universe_exact_share')]

    def clean(self):
        from .universe import validate_member_payload, digest
        try:
            member = validate_member_payload(self.payload)
            direct = member.field('DIRECT_SALES_ELIGIBILITY')
            expected = dict(share_code=member.share_code, parent_code=member.parent_code, share_class=member.share_class,
                currency=member.currency, target_index=member.target_index, business_state=member.business_state,
                availability_evidence_basis=member.availability_evidence_basis,
                direct_sales_evidence_basis=member.direct_sales_evidence_basis, policy_id=direct.policy_id,
                policy_version=direct.policy_version, policy_effective_date=direct.policy_effective_date)
            if digest(self.payload) != self.payload_hash or any(getattr(self, k) != v for k, v in expected.items()):
                raise ValueError('Member index/provenance mismatch.')
        except (ValueError, TypeError, KeyError) as exc:
            raise ValidationError('Invalid accepted universe member.') from exc


class FundUniverseArtifact(ImmutableModel):
    """Truthful offline artifact origins, distinct from HTTP RawMarketEvidence."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot = models.ForeignKey(FundUniverseSnapshot, related_name='artifacts', on_delete=models.PROTECT)
    body = models.ForeignKey(RawBody, on_delete=models.PROTECT)
    path = models.CharField(max_length=512)
    provenance_kind = models.CharField(max_length=32)
    retention_date = BusinessDateField()
    provenance_json = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('snapshot', 'path'), name='market_universe_artifact_path')]

    def clean(self):
        from .universe import canonical, ArtifactBinding
        from zoneinfo import ZoneInfo
        try:
            snapshot = self.snapshot
            if self.provenance_kind == 'NORMALIZED_LOCAL_MANIFEST':
                if (self.body_id != snapshot.manifest_hash or self.path != 'wu014:manifest:'+snapshot.manifest_hash
                        or self.retention_date != snapshot.created_at.astimezone(ZoneInfo('Asia/Shanghai')).date()
                        or self.provenance_json != canonical(dict(official_source_claim=False,
                            snapshot_version=snapshot.snapshot_version, manifest_hash=snapshot.manifest_hash))
                        or self.body.size != len(canonical(snapshot.manifest).encode())):
                    raise ValueError('Local manifest origin mismatch.')
            else:
                binding = ArtifactBinding(self.path, self.body_id, self.body.size, self.provenance_kind,
                    self.retention_date, self.provenance_json).payload()
                if binding not in snapshot.manifest['artifacts']:
                    raise ValueError('Unaccepted artifact origin/hash.')
        except (ValueError, TypeError, KeyError) as exc:
            raise ValidationError('Invalid WU014 artifact provenance.') from exc


class FundUniversePublication(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot = models.OneToOneField(FundUniverseSnapshot, related_name='publication', on_delete=models.PROTECT)
    previous_snapshot = models.ForeignKey(FundUniverseSnapshot, null=True, blank=True, on_delete=models.PROTECT)
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .universe_store import validate_persisted_snapshot
        try:
            validate_persisted_snapshot(self.snapshot, require_present=True)
        except ValueError as exc:
            raise ValidationError('Only a complete validated universe may be published.') from exc


class FundUniverseCurrent(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    publication = models.ForeignKey(FundUniversePublication, on_delete=models.PROTECT)
    previous_snapshot = models.ForeignKey(FundUniverseSnapshot, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name='market_universe_single_current')]


class FundUniverseValidationWindow(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    review_sha256 = models.CharField(max_length=64, unique=True)
    opened_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .universe import _ACCEPTANCE
        import json
        if self.review_sha256 != json.loads(_ACCEPTANCE)['review_sha256']:
            raise ValidationError('Unaccepted SOURCE02 validation window.')


class FundUniverseValidationClosure(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    window = models.OneToOneField(FundUniverseValidationWindow, on_delete=models.PROTECT)
    reason = models.CharField(max_length=512)
    authorization_reference = models.CharField(max_length=512)
    closed_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        if not self.reason.strip() or not self.authorization_reference.strip():
            raise ValidationError('Explicit Owner authorization/reference and closure reason required.')


class PurchaseConstraintObservation(ImmutableModel):
    """B-class exact public fact; offline origin is separate from HTTP evidence."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    upstream_snapshot = models.ForeignKey(FundUniverseSnapshot, on_delete=models.PROTECT)
    snapshot_version = models.CharField(max_length=100)
    manifest_hash = models.CharField(max_length=64)
    source_id = models.CharField(max_length=64)
    semantic_key = models.TextField(max_length=1024)
    share_code = models.CharField(max_length=6)
    share_class = models.CharField(max_length=32)
    currency = models.CharField(max_length=3)
    channel = models.CharField(max_length=64)
    constraint_scope = models.CharField(max_length=128)
    status = models.CharField(max_length=16)
    limit_text = models.CharField(max_length=64, null=True, blank=True)
    limit_unit = models.CharField(max_length=32, null=True, blank=True)
    effective_date = BusinessDateField(null=True, blank=True)
    source_date = BusinessDateField(null=True, blank=True)
    source_url = models.CharField(max_length=512)
    fetched_at = UTCDateTimeField()
    checked_at = UTCDateTimeField()
    evidence_hash = models.CharField(max_length=64)
    parser_version = models.CharField(max_length=64)
    revision = models.CharField(max_length=64)
    validation_status = models.CharField(max_length=16, default='ACCEPTED')
    retention_class = models.CharField(max_length=1, default='B')
    payload = models.JSONField()
    # Truthful normalized artifact body; original EID document hashes/locators
    # remain in the fact and separately bound PurchaseConstraintArtifact rows.
    body = models.ForeignKey(RawBody, on_delete=models.PROTECT)
    created_at = UTCDateTimeField(default=utc_now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('snapshot_version','source_id','semantic_key','revision'),
                            name='market_purchase_exact_revision'),
            models.CheckConstraint(condition=models.Q(retention_class='B', validation_status='ACCEPTED'),
                            name='market_purchase_accepted_b'),
            models.CheckConstraint(condition=models.Q(status__in=('OPEN','LIMITED','SUSPENDED','UNKNOWN')),
                            name='market_purchase_status')]

    def clean(self):
        from hashlib import sha256
        from .contracts import canonical
        from .adapters.purchase_constraints import load_packaged, validate_fact_payload
        try:
            fact = validate_fact_payload(self.payload)
            candidate = load_packaged(snapshot_version=self.snapshot_version)
            expected = dict(source_id=fact.source_id, semantic_key=fact.semantic_key().serialize(),
                share_code=fact.share_code, share_class=fact.share_class, currency=fact.currency,
                channel=fact.channel, constraint_scope=fact.scope, status=fact.status,
                limit_text=fact.payload()['limit'], limit_unit=fact.limit_unit,
                effective_date=fact.effective_date, source_date=fact.source_date, source_url=fact.source_url,
                fetched_at=fact.fetched_at, checked_at=fact.checked_at, evidence_hash=fact.evidence_hash,
                parser_version=fact.parser_version, revision=fact.revision)
            if (any(getattr(self, k) != v for k,v in expected.items())
                    or self.manifest_hash != candidate.manifest_hash or self.retention_class != 'B'
                    or self.validation_status != 'ACCEPTED'
                    or self.upstream_snapshot.manifest_hash != candidate.upstream_manifest_hash
                    or self.upstream_snapshot.snapshot_version != candidate.upstream_snapshot_version
                    or self.body_id != sha256(canonical(self.payload).encode()).hexdigest()
                    or self.body.size != len(canonical(self.payload).encode())):
                raise ValueError('Constraint identity/provenance mismatch.')
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValidationError('Invalid accepted purchase constraint.') from exc


class PurchaseConstraintArtifact(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot_version = models.CharField(max_length=100)
    manifest_hash = models.CharField(max_length=64)
    body = models.ForeignKey(RawBody, on_delete=models.PROTECT)
    path = models.CharField(max_length=512)
    provenance_kind = models.CharField(max_length=32)
    retention_date = BusinessDateField()
    provenance_json = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('snapshot_version','path'), name='market_purchase_artifact_path')]

    def clean(self):
        from .adapters.purchase_constraints import load_packaged
        from .universe import ArtifactBinding
        candidate = load_packaged(snapshot_version=self.snapshot_version)
        binding = ArtifactBinding(self.path, self.body_id, self.body.size, self.provenance_kind,
            self.retention_date, self.provenance_json)
        if candidate.manifest_hash != self.manifest_hash or binding not in candidate.artifacts:
            raise ValidationError('Invalid SOURCE04 original/normalized artifact binding.')


class PurchaseConstraintValidationWindow(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot_version = models.CharField(max_length=100, unique=True)
    manifest_hash = models.CharField(max_length=64)
    opened_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .adapters.purchase_constraints import load_packaged
        if self.manifest_hash != load_packaged(snapshot_version=self.snapshot_version).manifest_hash:
            raise ValidationError('Unaccepted SOURCE04 validation checkpoint.')


class PurchaseConstraintValidationClosure(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    window = models.OneToOneField(PurchaseConstraintValidationWindow, on_delete=models.PROTECT)
    reason = models.CharField(max_length=512)
    authorization_reference = models.CharField(max_length=512)
    closed_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        if not self.reason.strip() or not self.authorization_reference.strip():
            raise ValidationError('Explicit Owner authorization and SOURCE04 closure reason required.')


class BondQuoteSnapshot(ImmutableModel):
    """Dedicated WU017 business publication; raw sources never back Observation."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    raw_evidence = models.ForeignKey(RawMarketEvidence, on_delete=models.PROTECT)
    validator_binding = models.CharField(max_length=64)
    request_context_date = BusinessDateField()
    quote_date = BusinessDateField()
    date_binding = models.JSONField()
    manifest = models.JSONField()
    snapshot_hash = models.CharField(max_length=64, unique=True)
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .bond_quote_store import validate_snapshot
        try:
            validate_snapshot(self)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValidationError('Invalid WU017 snapshot.') from exc


class BondQuoteSide(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot = models.ForeignKey(BondQuoteSnapshot, related_name='sides', on_delete=models.PROTECT)
    instrument_code = models.CharField(max_length=16)
    bond_name = models.CharField(max_length=256)
    source_bond_type = models.CharField(max_length=256)
    category = models.CharField(max_length=24)
    side = models.CharField(max_length=16)
    price_basis = models.CharField(max_length=8, default='DIRTY')
    currency = models.CharField(max_length=3, default='CNY')
    face_unit = models.PositiveSmallIntegerField(default=100)
    # SQLite decimal NUMERIC affinity loses precision; canonical exact text is intentional.
    price = models.CharField(max_length=128)
    coupon = models.CharField(max_length=128)
    remaining_maturity = models.CharField(max_length=256, blank=True)
    original_tenor = models.CharField(max_length=256, blank=True)
    raw_quote_time = models.CharField(max_length=256, blank=True)
    quote_timestamp = models.DateTimeField(null=True, blank=True)
    maturity_date = BusinessDateField(null=True, blank=True)
    maturity_revision = models.ForeignKey(BondInstrumentRevision, null=True, blank=True, on_delete=models.PROTECT)
    ytm_value = models.CharField(max_length=128, null=True, blank=True)
    ytm_origin = models.CharField(max_length=24, default='SYSTEM_CALCULATED')
    ytm_status = models.CharField(max_length=24, default='NOT_EVALUATED')
    ytm_reason = models.CharField(max_length=64, default='CURRENT_CONVENTIONS_UNPROVEN')
    field_provenance = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('snapshot','instrument_code','side','price_basis','currency','face_unit'),
                name='market_bond_quote_semantic_version'),
            models.CheckConstraint(condition=models.Q(side__in=('CLIENT_BUY','CLIENT_SELL')), name='market_bond_quote_side'),
            models.CheckConstraint(condition=models.Q(price_basis='DIRTY',currency='CNY',face_unit=100), name='market_bond_quote_units'),
            models.CheckConstraint(condition=models.Q(category__in=('TREASURY','LOCAL_GOVERNMENT','CDB','ADBC','EXIMBANK')),
                name='market_bond_quote_category'),
            models.CheckConstraint(condition=models.Q(ytm_origin='SYSTEM_CALCULATED') & (
                models.Q(ytm_status='NOT_EVALUATED',ytm_value__isnull=True) & ~models.Q(ytm_reason='') |
                models.Q(ytm_status='CALCULATED',ytm_value__isnull=False,ytm_reason='',maturity_revision__isnull=False)),
                name='market_bond_quote_ytm'),
            models.CheckConstraint(condition=(models.Q(maturity_date__isnull=True,maturity_revision__isnull=True) |
                models.Q(maturity_date__isnull=False,maturity_revision__isnull=False)), name='market_bond_quote_maturity'),
        ]

    def clean(self):
        from .bond_quote_store import validate_side
        try:
            validate_side(self)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ValidationError('Invalid WU017 quote side.') from exc


class BondQuotePublication(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    snapshot = models.OneToOneField(BondQuoteSnapshot, on_delete=models.PROTECT)
    created_at = UTCDateTimeField(default=utc_now)

    def clean(self):
        from .bond_quote_store import validate_complete
        try:
            validate_complete(self.snapshot)
        except (ValueError, TypeError, KeyError) as exc:
            raise ValidationError('Incomplete WU017 publication.') from exc


class CurrentBondQuotes(models.Manager):
    """Public current pointers expire at maturity. The base manager retains lineage."""

    def as_of(self, at):
        from .bond_quotes import BEIJING

        day = at.astimezone(BEIJING).date()
        return super().get_queryset().filter(
            models.Q(quote__maturity_date__isnull=True) | models.Q(quote__maturity_date__gt=day))

    def get_queryset(self):
        return self.as_of(utc_now())


class BondQuoteCurrent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    source = models.ForeignKey(MarketSource, on_delete=models.PROTECT)
    instrument_code = models.CharField(max_length=16)
    side = models.CharField(max_length=16)
    price_basis = models.CharField(max_length=8, default='DIRTY')
    currency = models.CharField(max_length=3, default='CNY')
    face_unit = models.PositiveSmallIntegerField(default=100)
    quote = models.ForeignKey(BondQuoteSide, on_delete=models.PROTECT)
    previous_quote = models.ForeignKey(BondQuoteSide, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    objects = CurrentBondQuotes()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('source','instrument_code','side','price_basis','currency','face_unit'),
            name='market_bond_quote_current_identity')]


class BondQuoteRefreshState(models.Model):
    """Latest attempt provenance, independent of immutable accepted quote dates."""
    source = models.OneToOneField(MarketSource, primary_key=True, on_delete=models.PROTECT)
    snapshot = models.ForeignKey(BondQuoteSnapshot, null=True, blank=True, on_delete=models.PROTECT)
    raw_evidence = models.ForeignKey(RawMarketEvidence, null=True, blank=True, on_delete=models.PROTECT)
    request_context_date = BusinessDateField(null=True, blank=True)
    outcome = models.CharField(max_length=40)
    attempted_at = UTCDateTimeField()


class SourceRefreshPolicy(models.Model):
    """Operational configuration only; never a StrategyVersion or source admission."""
    policy_id = models.CharField(max_length=80, primary_key=True)
    version = models.PositiveBigIntegerField(default=1)
    timezone = models.CharField(max_length=40, default='Asia/Shanghai')
    active_start = models.CharField(max_length=8, default='08:00:00')
    active_end = models.CharField(max_length=8, default='19:00:00')
    min_interval_seconds = models.PositiveIntegerField(default=3600)
    max_opportunities_per_day = models.PositiveSmallIntegerField(default=12)
    enabled = models.BooleanField(default=False)


class SourceRefreshState(models.Model):
    """Closed operational metadata for a policy, source or shared host."""
    key = models.CharField(max_length=200, primary_key=True)
    scope = models.CharField(max_length=12)
    identifier = models.CharField(max_length=180)
    generation = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=12, default='READY')
    pending_id = models.UUIDField(null=True)
    payload = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('scope', 'identifier'), name='source_refresh_scope_identity')]


class SourceRefreshAttempt(models.Model):
    """Spent identity and durable CAS phase, independent of Python object ownership."""
    opportunity_id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    policy = models.ForeignKey(SourceRefreshPolicy, on_delete=models.PROTECT)
    policy_version = models.PositiveBigIntegerField()
    profile_id = models.CharField(max_length=100)
    profile_version = models.CharField(max_length=40)
    source_id = models.CharField(max_length=100)
    host_id = models.CharField(max_length=180)
    local_date = BusinessDateField()
    local_hour = models.PositiveSmallIntegerField()
    reserved_at = UTCDateTimeField()
    claimed_at = UTCDateTimeField(null=True)
    completed_at = UTCDateTimeField(null=True)
    phase = models.CharField(max_length=12, default='RESERVED')
    outcome = models.CharField(max_length=32, default='')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('policy', 'local_date', 'local_hour'), name='source_refresh_spent_hour'),
            models.CheckConstraint(condition=models.Q(local_hour__lte=23), name='source_refresh_valid_hour'),
        ]


from .yield_models import YieldBenchmarkSnapshot, YieldCollectionAttempt, YieldWireReceipt, YieldCollectionResult
from .daily_reference_models import DailyReferenceAttempt, DailyReferenceSnapshot, DailyReferenceResult
from .intraday_reference_models import IntradayReferenceAttempt, IntradayReferenceSnapshot, IntradayReferenceResult
from .fund_fee_models import FundFeeAttempt, FundFeeSnapshot, FundFeeResult
from .fund_product_summary_models import (FundProductSummaryAttempt, FundProductSummaryEvidence,
    FundProductSummarySnapshot, FundProductSummaryResult)
from .fund_return_models import FundReturnEvidence, FundReturnInput, FundReturnComparison, FundReturnAttempt, FundReturnResult
from .dividend_return_models import DividendReturnObservation
from .dividend_data_models import DividendDataRevision
from .gold_data_models import GoldFundDataRevision
from .calendar_models import CalendarDocument, CalendarRevision, CalendarCheck

from .fund_portfolio_models import (FundPortfolioAttempt, FundPortfolioDisclosure,
                                    FundPortfolioResult, FundShareParentEvidence)
