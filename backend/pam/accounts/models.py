"""Manual account facts. Accepted revisions inherit WU-003 audit/immutability contracts."""

from uuid import uuid4
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from pam.core.models import AcceptedRevision, BusinessDateField, ImmutableModel, UTCDateTimeField
from pam.core.references import EntityRef, require_uuid
from pam.core.values import INT64_MAX, utc_now
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK
from .funds import ATTRIBUTIONS, BUCKETS, CADENCES, CODE, FLAGS, HASH, KEY, MODULES, FUND_MODULES


def choices(values):
    return [(value, value) for value in values]


def bounds(field):
    return models.Q(**{field + "__gte": 0, field + "__lte": INT64_MAX})


class ExactRevision(AcceptedRevision):
    exact_fields = ()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        # Django IntegerField.full_clean() would coerce a float to int before clean().
        for field in self.exact_fields:
            value = getattr(self, field)
            if value is not None and (type(value) is not int or not 0 <= value <= INT64_MAX):
                raise ValidationError("Exact nonnegative scaled integer required; floats prohibited.")
        return super().save(*args, **kwargs)


class FundInstrument(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    fund_code = models.CharField(max_length=32, unique=True)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    def clean(self):
        super().clean()
        if not CODE.fullmatch(self.fund_code):
            raise ValidationError("Invalid account fund identity.")
        require_uuid(self.id)


class Holding(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fund = models.ForeignKey(FundInstrument, on_delete=models.PROTECT)
    module = models.CharField(max_length=6, choices=choices(FUND_MODULES))
    bucket = models.CharField(max_length=32, null=True, blank=True, choices=choices(BUCKETS))
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    archived_at = UTCDateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "fund", "module"), name="accounts_unique_holding"),
            models.CheckConstraint(condition=(models.Q(module="equity", bucket__in=BUCKETS) & models.Q(bucket__isnull=False)
                | models.Q(module="gold", bucket__isnull=True)), name="accounts_holding_classification"),
        ]

    @property
    def reference(self):
        return EntityRef("holding", self.id)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from pam.core.errors import ImmutableRecord
        raise ImmutableRecord()


class AccountConfirmation(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    module = models.CharField(max_length=6, choices=choices(MODULES))
    period = models.CharField(max_length=7)
    as_of_date = BusinessDateField()
    confirmed_at = UTCDateTimeField(default=utc_now, editable=False)
    source_kind = models.CharField(max_length=32, choices=choices(("USER_MANUAL", "USER_CARRY_FORWARD_CONFIRMATION")))
    carry_from = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    schema_version = models.PositiveSmallIntegerField(default=1)
    content_hash = models.CharField(max_length=64)
    preview_id = models.UUIDField(unique=True)
    idempotency_key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    published_generation = models.BigIntegerField()
    purpose = models.CharField(max_length=24, choices=choices(("MANUAL_CONFIRMATION_V1", "HOLDING_ARCHIVE_V1")))

    class Meta:
        ordering = ("-published_generation",)
        constraints = [
            models.UniqueConstraint(fields=("owner", "idempotency_key"), name="accounts_confirmation_key"),
            models.CheckConstraint(condition=models.Q(module__in=MODULES), name="accounts_confirmation_module"),
            models.CheckConstraint(condition=models.Q(schema_version=1), name="accounts_confirmation_v1"),
            models.CheckConstraint(condition=bounds("published_generation"), name="accounts_confirmation_generation"),
            models.CheckConstraint(condition=(models.Q(source_kind="USER_MANUAL", carry_from__isnull=True)
                | models.Q(source_kind="USER_CARRY_FORWARD_CONFIRMATION", carry_from__isnull=False)), name="accounts_confirmation_source"),
            models.CheckConstraint(condition=models.Q(purpose__in=("MANUAL_CONFIRMATION_V1", "HOLDING_ARCHIVE_V1")), name="accounts_confirmation_purpose"),
        ]
        indexes = [models.Index(fields=("owner", "module", "period"), name="accounts_confirmation_period")]

    @property
    def reference(self):
        return EntityRef("account_confirmation", self.id, self.schema_version)

    def clean(self):
        super().clean()
        from .funds import module_period
        from .errors import ConfirmationError
        try:
            require_uuid(self.id)
            require_uuid(self.preview_id)
            module_period(self.module, self.period)
            if self.module == "cash" and self.purpose == "HOLDING_ARCHIVE_V1":
                # The signed commit selects the specific position after inserting this header.
                successors = CashPositionRevision.objects.filter(previous_revision_id=models.OuterRef("pk"))
                eligible = CashPositionRevision.objects.filter(
                    position__owner_id=self.owner_id, amount_minor=0, as_of_date__lte=self.as_of_date,
                ).exclude(operation="ARCHIVE").exclude(cash_kind="FIXED_EXPENSE").filter(~models.Exists(successors))
                if self.source_kind != "USER_MANUAL" or not eligible.exists():
                    raise ValueError("Cash archive requires an eligible position and manual confirmation.")
            if not HASH.fullmatch(self.content_hash) or not HASH.fullmatch(self.request_hash) or not KEY.fullmatch(self.idempotency_key):
                raise ValueError()
            if self.source_kind not in {"USER_MANUAL", "USER_CARRY_FORWARD_CONFIRMATION"} or (
                (self.source_kind == "USER_CARRY_FORWARD_CONFIRMATION") != (self.carry_from_id is not None)
            ):
                raise ValueError()
            if self.carry_from_id:
                previous = self.carry_from
                if (previous.owner_id, previous.module) != (self.owner_id, self.module) or previous.period >= self.period:
                    raise ValueError()
        except (ValueError, TypeError, ConfirmationError) as exc:
            raise ValidationError("Invalid confirmation binding.") from exc


class HoldingRevision(ExactRevision):
    reference_type = "holding_revision"
    entity_fk = "holding"
    exact_fields = ("units_scaled", "total_cost_minor", "pending_amount_minor", "pending_units_scaled")
    holding = models.ForeignKey(Holding, on_delete=models.PROTECT, related_name="revisions")
    confirmation = models.ForeignKey(AccountConfirmation, on_delete=models.PROTECT, related_name="holding_revisions")
    units_scaled = models.BigIntegerField()
    total_cost_minor = models.BigIntegerField()
    pending_kind = models.CharField(max_length=6, choices=choices(("NONE", "AMOUNT", "UNITS")))
    pending_amount_minor = models.BigIntegerField(null=True, blank=True)
    pending_units_scaled = models.BigIntegerField(null=True, blank=True)
    included_in_total_cost = models.CharField(max_length=7, null=True, blank=True, choices=choices(FLAGS))
    included_in_cash = models.CharField(max_length=7, null=True, blank=True, choices=choices(FLAGS))
    attribution = models.CharField(max_length=8, null=True, blank=True, choices=choices(ATTRIBUTIONS))
    conflict_status = models.CharField(max_length=8, choices=choices(("CLEAR", "CONFLICT")))
    operation = models.CharField(max_length=7, choices=choices(("CREATE", "REVISE", "ARCHIVE")))

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("holding",), condition=models.Q(previous_revision__isnull=True), name="accounts_holding_root"),
            models.UniqueConstraint(fields=("previous_revision",), condition=models.Q(previous_revision__isnull=False), name="accounts_holding_linear"),
            models.CheckConstraint(condition=bounds("units_scaled") & bounds("total_cost_minor"), name="accounts_holding_values"),
            models.CheckConstraint(condition=models.Q(logical_entity_type="holding"), name="accounts_holding_ref_type"),
            models.CheckConstraint(condition=(models.Q(pending_kind="NONE", pending_amount_minor__isnull=True, pending_units_scaled__isnull=True,
                included_in_total_cost__isnull=True, included_in_cash__isnull=True, attribution__isnull=True, conflict_status="CLEAR")
                | ((models.Q(pending_kind="AMOUNT", pending_units_scaled__isnull=True, pending_amount_minor__isnull=False) & bounds("pending_amount_minor")
                   | models.Q(pending_kind="UNITS", pending_amount_minor__isnull=True, pending_units_scaled__isnull=False) & bounds("pending_units_scaled"))
                   & models.Q(included_in_total_cost__in=FLAGS, included_in_cash__in=FLAGS, attribution__in=ATTRIBUTIONS,
                       included_in_total_cost__isnull=False, included_in_cash__isnull=False, attribution__isnull=False,
                       conflict_status__in=("CLEAR", "CONFLICT")))), name="accounts_pending_shape"),
            models.CheckConstraint(condition=(models.Q(operation="CREATE", previous_revision__isnull=True)
                | models.Q(operation__in=("REVISE", "ARCHIVE"), previous_revision__isnull=False)), name="accounts_holding_operation"),
        ]

    def clean(self):
        super().clean()
        from .confirmation import holding_fact
        from .funds import conflict_status
        if (self.confirmation.owner_id, self.confirmation.module) != (self.holding.owner_id, self.holding.module) or self.as_of_date != self.confirmation.as_of_date:
            raise ValidationError("Confirmation and holding must agree.")
        if self.conflict_status != conflict_status(holding_fact(self)["in_transit"]):
            raise ValidationError("Uncertain pending attribution must remain conflict.")


class DCAPlan(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    holding = models.OneToOneField(Holding, on_delete=models.PROTECT, related_name="dca_plan", null=True, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    module = models.CharField(max_length=6, choices=choices(("equity", "gold")))
    fund = models.ForeignKey(FundInstrument, on_delete=models.PROTECT)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("owner", "module", "fund"), name="accounts_unique_dca_fund")]

    def clean(self):
        super().clean()
        if self.module not in ("equity", "gold"):
            raise ValidationError("Invalid DCA module.")
        if self.holding_id and (self.holding.owner_id, self.holding.module, self.holding.fund_id) != (self.owner_id, self.module, self.fund_id):
            raise ValidationError("DCA plan and holding must agree.")

    @property
    def reference(self):
        return EntityRef("dca_plan", self.id)


class DCAPlanRevision(ExactRevision):
    reference_type = "dca_plan_revision"
    entity_fk = "plan"
    exact_fields = ("amount_minor",)
    plan = models.ForeignKey(DCAPlan, on_delete=models.PROTECT, related_name="revisions")
    confirmation = models.ForeignKey(AccountConfirmation, on_delete=models.PROTECT, related_name="dca_revisions")
    amount_minor = models.BigIntegerField()
    frequency_kind = models.CharField(max_length=7, choices=choices(CADENCES))
    frequency_schema_version = models.PositiveSmallIntegerField(default=1)
    active = models.BooleanField()
    effective_date = BusinessDateField()
    purchase_terms = models.JSONField(null=True, blank=True)
    removed = models.BooleanField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("plan",), condition=models.Q(previous_revision__isnull=True), name="accounts_dca_root"),
            models.UniqueConstraint(fields=("previous_revision",), condition=models.Q(previous_revision__isnull=False), name="accounts_dca_linear"),
            models.CheckConstraint(condition=bounds("amount_minor"), name="accounts_dca_amount"),
            models.CheckConstraint(condition=models.Q(frequency_kind__in=CADENCES, frequency_schema_version=1), name="accounts_dca_frequency"),
            models.CheckConstraint(condition=models.Q(logical_entity_type="dca_plan"), name="accounts_dca_ref_type"),
            models.CheckConstraint(condition=(models.Q(removed__isnull=True) |
                models.Q(removed=True, removed__isnull=False, active=False, previous_revision__isnull=False)),
                name="accounts_dca_removal"),
        ]

    def clean(self):
        super().clean()
        plan = self.plan
        if (self.confirmation.owner_id, self.confirmation.module) != (plan.owner_id, plan.module) or self.as_of_date != self.confirmation.as_of_date:
            raise ValidationError("Confirmation and DCA identity must agree.")
        if self.removed is True and self.previous_revision_id:
            previous = self.previous_revision
            fields = ("amount_minor", "frequency_kind", "frequency_schema_version", "effective_date", "purchase_terms")
            if (previous.removed or previous.plan_id != self.plan_id or previous.as_of_date > self.as_of_date or
                    any(getattr(previous, field) != getattr(self, field) for field in fields)):
                raise ValidationError("Removal must preserve the current plan terms.")
        if self.purchase_terms is not None:
            from .dca_purchase import normalize_terms, purchase_quote
            from decimal import Decimal
            try:
                if normalize_terms(self.purchase_terms) != self.purchase_terms:
                    raise ValueError('Noncanonical purchase terms.')
                if self.purchase_terms['channel']=='OTHER' and self.purchase_terms['official_summary']['code']!=plan.fund.fund_code:
                    raise ValueError('Fee/share mismatch.')
                purchase_quote(format(Decimal(self.amount_minor)/100,'f'),self.purchase_terms)
            except (ValueError,TypeError,KeyError,ArithmeticError) as error:
                raise ValidationError('Invalid exact DCA purchase terms.') from error


class BondInstrument(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    bond_code = models.CharField(max_length=32, unique=True)
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    def clean(self):
        super().clean()
        require_uuid(self.id)
        if not CODE.fullmatch(self.bond_code):
            raise ValidationError("Invalid account bond identity.")


class BondHolding(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    instrument = models.ForeignKey(BondInstrument, on_delete=models.PROTECT)
    bank_code = models.CharField(max_length=5, choices=choices(BANK_PROFILES), default=DEFAULT_BOND_BANK)
    created_at = UTCDateTimeField(default=utc_now, editable=False)
    archived_at = UTCDateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "instrument", "bank_code"), name="accounts_unique_bond_holding_bank"),
            models.CheckConstraint(condition=models.Q(bank_code__in=tuple(BANK_PROFILES)), name="accounts_bond_holding_bank"),
        ]

    @property
    def reference(self):
        return EntityRef("bond_holding", self.pk)

    def save(self, *args, **kwargs):
        from pam.core.errors import ImmutableRecord
        if not self._state.adding:
            raise ImmutableRecord()
        self.full_clean()
        require_uuid(self.id)
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        from pam.core.errors import ImmutableRecord
        raise ImmutableRecord()


class BondHoldingRevision(ExactRevision):
    reference_type = "bond_holding_revision"
    entity_fk = "holding"
    exact_fields = ("face_amount_minor", "original_units_scaled", "face_value_per_unit_minor", "total_cost_minor")
    holding = models.ForeignKey(BondHolding, on_delete=models.PROTECT, related_name="revisions")
    confirmation = models.ForeignKey(AccountConfirmation, on_delete=models.PROTECT, related_name="bond_holding_revisions")
    face_amount_minor = models.BigIntegerField()
    quantity_basis = models.CharField(max_length=18, choices=choices(("DIRECT_FACE_AMOUNT", "UNITS_CONVERSION")))
    original_units_scaled = models.BigIntegerField(null=True, blank=True)
    face_value_per_unit_minor = models.BigIntegerField(null=True, blank=True)
    unit_source_kind = models.CharField(max_length=11, null=True, blank=True, choices=choices(("USER_MANUAL",)))
    unit_source_confirmation = models.ForeignKey(AccountConfirmation, on_delete=models.PROTECT, null=True, blank=True, related_name="bond_unit_sources")
    total_cost_minor = models.BigIntegerField()
    purchase_lots = models.JSONField(null=True, blank=True)
    operation = models.CharField(max_length=7, choices=choices(("CREATE", "REVISE", "ARCHIVE")))

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("holding",), condition=models.Q(previous_revision__isnull=True), name="accounts_bond_root"),
            models.UniqueConstraint(fields=("previous_revision",), condition=models.Q(previous_revision__isnull=False), name="accounts_bond_linear"),
            models.CheckConstraint(condition=bounds("face_amount_minor") & bounds("total_cost_minor"), name="accounts_bond_values"),
            models.CheckConstraint(condition=models.Q(logical_entity_type="bond_holding"), name="accounts_bond_ref_type"),
            models.CheckConstraint(condition=(models.Q(operation="CREATE", previous_revision__isnull=True)
                | models.Q(operation__in=("REVISE", "ARCHIVE"), previous_revision__isnull=False)), name="accounts_bond_operation"),
            models.CheckConstraint(condition=(models.Q(quantity_basis="DIRECT_FACE_AMOUNT", original_units_scaled__isnull=True,
                face_value_per_unit_minor__isnull=True, unit_source_kind__isnull=True, unit_source_confirmation__isnull=True)
                | (models.Q(quantity_basis="UNITS_CONVERSION", original_units_scaled__isnull=False,
                    face_value_per_unit_minor__isnull=False, unit_source_kind="USER_MANUAL", unit_source_kind__isnull=False,
                    unit_source_confirmation__isnull=False) & bounds("original_units_scaled") & bounds("face_value_per_unit_minor"))),
                name="accounts_bond_quantity_shape"),
        ]

    def clean(self):
        super().clean()
        from .bonds import UNIT_FACTOR, purchase_lots
        from .errors import ConfirmationError
        if self.purchase_lots is not None:
            try:
                normalized = purchase_lots(self.purchase_lots, self.face_amount_minor, self.total_cost_minor,
                    as_of=self.as_of_date.isoformat())
            except ConfirmationError as exc:
                raise ValidationError(str(exc)) from exc
            if normalized != self.purchase_lots:
                raise ValidationError('Canonical purchase lots required.')
        elif self.previous_revision_id and self.previous_revision.purchase_lots is not None:
            raise ValidationError('Known purchase lots must be retained.')
        if self.confirmation.module != "bond" or self.confirmation.owner_id != self.holding.owner_id or self.as_of_date != self.confirmation.as_of_date:
            raise ValidationError("Bond confirmation and identity must agree.")
        if self.quantity_basis == "UNITS_CONVERSION":
            if self.original_units_scaled is None or self.face_value_per_unit_minor is None or self.unit_source_confirmation_id is None:
                raise ValidationError("Explicit original units and manual unit source required.")
            if self.original_units_scaled * self.face_value_per_unit_minor != self.face_amount_minor * UNIT_FACTOR:
                raise ValidationError("Exact quantity conversion required.")
            source = self.unit_source_confirmation
            if source.module != "bond" or source.owner_id != self.holding.owner_id or source.published_generation > self.confirmation.published_generation:
                raise ValidationError("Invalid protected unit source.")


class CashPosition(ImmutableModel):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    cash_kind = models.CharField(max_length=18, choices=choices(("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE")))
    created_at = UTCDateTimeField(default=utc_now, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(cash_kind__in=("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE")),
                name="accounts_cash_kind"),
        ]

    @property
    def reference(self):
        return EntityRef("cash_position", self.id)

    def clean(self):
        super().clean()
        require_uuid(self.id)


class CashPositionRevision(ExactRevision):
    reference_type = "cash_position_revision"
    entity_fk = "position"
    exact_fields = ("amount_minor",)
    position = models.ForeignKey(CashPosition, on_delete=models.PROTECT, related_name="revisions")
    confirmation = models.ForeignKey(AccountConfirmation, on_delete=models.PROTECT, related_name="cash_position_revisions")
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3, choices=choices(("CNY",)))
    cash_kind = models.CharField(max_length=18, choices=choices(("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE")))
    storage_label = models.CharField(max_length=160, null=True, blank=True)
    planned_use = models.CharField(max_length=160, null=True, blank=True)
    intended_asset_class = models.CharField(max_length=6, null=True, blank=True, choices=choices(("equity", "bond", "gold")))
    intended_equity_bucket = models.CharField(max_length=32, null=True, blank=True, choices=choices(BUCKETS))
    operation = models.CharField(max_length=7, choices=choices(("CREATE", "REVISE", "ARCHIVE")))

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("position",), condition=models.Q(previous_revision__isnull=True), name="accounts_cash_root"),
            models.UniqueConstraint(fields=("previous_revision",), condition=models.Q(previous_revision__isnull=False), name="accounts_cash_linear"),
            models.CheckConstraint(condition=bounds("amount_minor"), name="accounts_cash_amount"),
            models.CheckConstraint(condition=models.Q(currency="CNY"), name="accounts_cash_currency"),
            models.CheckConstraint(condition=models.Q(cash_kind__in=("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE")),
                name="accounts_cash_revision_kind"),
            models.CheckConstraint(condition=models.Q(logical_entity_type="cash_position"), name="accounts_cash_ref_type"),
            models.CheckConstraint(condition=(models.Q(operation="CREATE", previous_revision__isnull=True)
                | models.Q(operation__in=("REVISE", "ARCHIVE"), previous_revision__isnull=False)), name="accounts_cash_operation"),
            models.CheckConstraint(condition=(models.Q(intended_asset_class__isnull=True, intended_equity_bucket__isnull=True)
                | models.Q(intended_asset_class="equity", intended_asset_class__isnull=False,
                    intended_equity_bucket__in=BUCKETS, intended_equity_bucket__isnull=False)
                | models.Q(intended_asset_class__in=("bond", "gold"), intended_asset_class__isnull=False,
                    intended_equity_bucket__isnull=True)), name="accounts_cash_intended_shape"),
        ]

    def clean(self):
        super().clean()
        accepted = self.confirmation
        purpose = "HOLDING_ARCHIVE_V1" if self.operation == "ARCHIVE" else "MANUAL_CONFIRMATION_V1"
        if (accepted.module != "cash" or accepted.owner_id != self.position.owner_id
            or accepted.purpose != purpose or self.as_of_date != accepted.as_of_date
            or self.created_at != accepted.confirmed_at or self.source_timezone != "Asia/Shanghai"
            or self.calendar_id is not None or self.source_reference is not None or self.evidence_reference is not None):
            raise ValidationError("Cash confirmation, identity and date metadata must agree.")
        if self.cash_kind != "PENDING_ALLOCATION" and (
            self.intended_asset_class is not None or self.intended_equity_bucket is not None):
            raise ValidationError("Intended asset is allowed only for pending allocation cash.")
        previous = self.previous_revision
        if previous is not None and (previous.operation == "ARCHIVE"
                or previous.confirmation.published_generation >= accepted.published_generation):
            raise ValidationError("Cash revision must advance an active confirmation.")
        if self.operation == "ARCHIVE":
            fact_fields = ("amount_minor", "currency", "cash_kind", "storage_label", "planned_use",
                "intended_asset_class", "intended_equity_bucket")
            if (previous is None or previous.amount_minor != 0 or previous.cash_kind == "FIXED_EXPENSE"
                    or self.as_of_date < previous.as_of_date
                    or any(getattr(self, field) != getattr(previous, field) for field in fact_fields)):
                raise ValidationError("Cash archive must preserve the previous zero-balance account fact.")


from .cashflow_models import CashflowEvent  # noqa: E402,F401
from .dca_deduction_models import DCACashBinding, DCADeductionRecord  # noqa: E402,F401
from .reconciliation_models import DatedFundCheck, FundCalculationCheck  # noqa: E402,F401
from .financial_models import InvestmentSettlement, FinancialStateRevision, InvestmentResolution  # noqa: E402,F401
