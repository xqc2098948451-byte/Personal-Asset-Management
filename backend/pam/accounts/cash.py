"""Manually confirmed physical cash; intended use never creates investment facts."""

from datetime import date
from zoneinfo import ZoneInfo

from django.db.models import Exists, OuterRef

from pam.core.transactions import read_generation
from pam.core.values import utc_now, utc_text
from .errors import ConfirmationError, date_conflict
from .funds import BUCKETS, MONEY, encoded, exact_keys, number, scaled, uuid_text

CASH_KINDS = ("EMERGENCY", "INVESTMENT", "PENDING_ALLOCATION", "FIXED_EXPENSE")
INTENDED_CLASSES = ("equity", "bond", "gold")


def normalize_intended_asset(value):
    if value is None:
        return None
    exact_keys(value, ("asset_class", "equity_bucket"))
    asset, bucket = value["asset_class"], value["equity_bucket"]
    if asset not in INTENDED_CLASSES or (asset == "equity" and bucket not in BUCKETS
            or asset != "equity" and bucket is not None):
        raise ConfirmationError("INVALID_INTENDED_ASSET")
    return {"asset_class": asset, "equity_bucket": bucket}


def normalize_change(value):
    if not isinstance(value, dict):
        raise ConfirmationError()
    keys = {"operation", "position_id", "amount", "currency", "intended_asset"}
    if value.get("operation") == "CREATE":
        keys.add("cash_kind")
    elif value.get("operation") != "REVISE":
        raise ConfirmationError()
    keys.update(key for key in ("cash_kind", "storage_label", "planned_use") if key in value)
    exact_keys(value, keys)
    uuid_text(value["position_id"], field="position_id")
    intended = normalize_intended_asset(value["intended_asset"])
    if value["currency"] != "CNY":
        raise ConfirmationError("UNSUPPORTED_CASH_CURRENCY", details={"field": "currency", "expected_unit": "CNY"})
    if "cash_kind" in value and value["cash_kind"] not in CASH_KINDS:
        raise ConfirmationError("INVALID_CASH_CLASSIFICATION")
    if value.get("cash_kind") not in (None, "PENDING_ALLOCATION") and intended is not None:
        raise ConfirmationError("INVALID_INTENDED_ASSET")
    label = value.get("storage_label")
    if label is not None and (not isinstance(label, str) or len(label) > 160):
        raise ConfirmationError("INVALID_CASH_STORAGE_LABEL")
    purpose = value.get("planned_use")
    if purpose is not None and (not isinstance(purpose, str) or len(purpose) > 160):
        raise ConfirmationError("INVALID_CASH_PLANNED_USE")
    return {**value, "amount": number(value["amount"], MONEY, field="amount"), "intended_asset": intended,
        **({"storage_label": label} if "storage_label" in value else {}),
        **({"planned_use": purpose} if "planned_use" in value else {})}


def normalize_candidate(value, *, archive=False):
    """The shared normalizer has already validated the outer v1 envelope."""
    if value["dca_changes"]:
        raise ConfirmationError("CASH_DCA_NOT_SUPPORTED")
    if archive:
        if len(value["changes"]) != 1 or value["carry_forward"] or value["period"] != value["as_of"][:7]:
            raise ConfirmationError()
        change = value["changes"][0]
        exact_keys(change, ("operation", "position_id"))
        if change["operation"] != "ARCHIVE":
            raise ConfirmationError()
        uuid_text(change["position_id"])
        return value
    result = {**value, "changes": [], "carry_forward": [], "dca_changes": []}
    identities = set()
    for change in value["changes"]:
        normalized = normalize_change(change)
        identity = normalized["position_id"]
        if identity in identities:
            raise ConfirmationError()
        identities.add(identity)
        result["changes"].append(normalized)
    for selection in value["carry_forward"]:
        exact_keys(selection, ("position_id", "confirmation_id"))
        identity = uuid_text(selection["position_id"])
        uuid_text(selection["confirmation_id"])
        if identity in identities:
            raise ConfirmationError()
        identities.add(identity)
        result["carry_forward"].append(dict(selection))
    if not identities:
        raise ConfirmationError("EMPTY_CONFIRMATION")
    for field in ("changes", "carry_forward"):
        result[field].sort(key=lambda item: item["position_id"])
    return result


def normalize_bases(value):
    result = {}
    for identity, revisions in value.items():
        uuid_text(identity)
        exact_keys(revisions, ("cash_revision",))
        uuid_text(revisions["cash_revision"])
        result[identity] = dict(revisions)
    return result


def cash_fact(revision):
    intended = None if revision.intended_asset_class is None else {
        "asset_class": revision.intended_asset_class, "equity_bucket": revision.intended_equity_bucket}
    return {"amount": encoded(revision.amount_minor, MONEY), "currency": revision.currency,
        "cash_kind": revision.cash_kind, "storage_label": revision.storage_label,
        "planned_use": revision.planned_use, "intended_asset": intended}


def serialize_position(revision):
    return {"position_id": str(revision.position_id), "revision_id": str(revision.pk),
        "previous_revision": str(revision.previous_revision_id) if revision.previous_revision_id else None,
        "module": "cash", "operation": revision.operation,
        "confirmation_id": str(revision.confirmation_id), "as_of_date": revision.as_of_date.isoformat(),
        **({"archived": True} if revision.operation == "ARCHIVE" else {}),
        "created_at": utc_text(revision.created_at), **cash_fact(revision)}


def context(*, period, actor):
    """Called within the shared owner's consistent read-only transaction."""
    from .confirmation import current_revision, serialize_confirmation
    from .models import AccountConfirmation, CashPosition, CashPositionRevision
    start = date.fromisoformat(period + "-01")
    previous_period = f"{start.year - 1:04d}-12" if start.month == 1 else f"{start.year:04d}-{start.month - 1:02d}"
    positions, bases, candidates, historical = [], {}, [], []
    for position in CashPosition.objects.filter(owner=actor).order_by("id"):
        revision = current_revision(position, CashPositionRevision, "position")
        if revision and revision.operation != "ARCHIVE":
            positions.append(serialize_position(revision))
            bases[str(position.pk)] = {"cash_revision": str(revision.pk)}
            if revision.confirmation.period < period:
                candidates.append({"position_id": str(position.pk), "confirmation_id": str(revision.confirmation_id),
                    "draft_only": True})
        old = position.revisions.filter(confirmation__period=previous_period).order_by("-confirmation__published_generation").first()
        if old:
            historical.append(serialize_position(old))
    last = AccountConfirmation.objects.filter(owner=actor, module="cash").first()
    return {"schema_version": 1, "module": "cash", "period": period, "cash_positions": positions,
        "base_revisions": bases, "last_confirmation": serialize_confirmation(last, facts=False) if last else None,
        "previous_period": previous_period, "previous_period_facts": historical,
        "carry_forward_candidates": candidates, "data_generation": read_generation()}


def resolve(candidate, bases, actor, *, check_current):
    from .confirmation import current_revision
    from .models import CashPosition, CashPositionRevision, CashflowEvent
    creates = {change["position_id"]: change for change in candidate["changes"] if change["operation"] == "CREATE"}
    ids = {item["position_id"] for field in ("changes", "carry_forward") for item in candidate[field]}
    if set(bases) != ids - set(creates):
        raise ConfirmationError("INVALID_BASE_REVISIONS")
    identities, old_revisions = {}, {}
    for identity in sorted(ids):
        if identity in creates:
            if check_current and CashPosition.objects.filter(pk=identity).exists():
                raise ConfirmationError("STALE_REVISION", 409, details={"field": "position_id"})
            identities[identity] = old_revisions[identity] = None
            continue
        try:
            position = CashPosition.objects.get(pk=identity, owner=actor)
        except CashPosition.DoesNotExist:
            raise ConfirmationError("NOT_FOUND", 404) from None
        try:
            old = position.revisions.select_related("confirmation").get(pk=bases[identity]["cash_revision"])
        except CashPositionRevision.DoesNotExist:
            raise ConfirmationError("STALE_REVISION", 409, details={"field": "cash_revision"}) from None
        if check_current:
            current = current_revision(position, CashPositionRevision, "position")
            if current is None or current.pk != old.pk:
                raise ConfirmationError("STALE_REVISION", 409, details={"field": "cash_revision"})
        if old.operation == "ARCHIVE":
            raise ConfirmationError("CASH_ACCOUNT_ARCHIVED", 409)
        identities[identity], old_revisions[identity] = position, old
    changes, high, sources = [], [], {}
    for change in candidate["changes"]:
        identity, operation = change["position_id"], change["operation"]
        old = old_revisions[identity]
        if operation == "ARCHIVE":
            if check_current:
                from .dca_deduction import cash_account_is_bound, cash_has_unreconciled_deductions
                if cash_account_is_bound(identities[identity]):
                    raise ConfirmationError("CASH_ACCOUNT_BOUND_TO_DCA", 409)
                if cash_has_unreconciled_deductions(old):
                    raise ConfirmationError("CASH_PENDING_RECONCILIATION_REQUIRED", 409)
            if old.cash_kind == "FIXED_EXPENSE":
                raise ConfirmationError("CASH_ACCOUNT_REQUIRED", 409)
            if old.amount_minor != 0:
                raise ConfirmationError("CASH_ACCOUNT_NONZERO", 409)
            day = date.fromisoformat(candidate["as_of"])
            if day < old.as_of_date:
                raise date_conflict(old.as_of_date, day)
            if check_current:
                # Receipt replay uses the signed facts. Previews and new commits check the current ledger.
                if day > utc_now().astimezone(ZoneInfo("Asia/Shanghai")).date():
                    raise ConfirmationError("CASHFLOW_DATE_IN_FUTURE")
                terminal = CashflowEvent.objects.filter(owner=actor, simulation_id=OuterRef("pk"),
                    kind__in=("RECONCILE_INVESTMENT", "CANCEL_SIMULATION"))
                if CashflowEvent.objects.filter(owner=actor, kind="SIMULATED_INVESTMENT").filter(~Exists(terminal)).exists():
                    raise ConfirmationError("CASH_PENDING_RECONCILIATION_REQUIRED", 409)
            fact = {**cash_fact(old), "module": "cash"}
            changes.append({"position_id": identity, "operation": operation, "old_revision": str(old.pk),
                "old": {**fact, "archived": False}, "new": {**fact, "archived": True}})
            high.append({"position_id": identity, "reason": "ARCHIVE"})
            continue
        kind = change.get("cash_kind", old.cash_kind if old else None)
        storage = change.get("storage_label", old.storage_label if old else None)
        purpose = change.get("planned_use", old.planned_use if old else None)
        if kind != "PENDING_ALLOCATION" and change["intended_asset"] is not None:
            raise ConfirmationError("INVALID_INTENDED_ASSET")
        fact = {**{key: change[key] for key in ("amount", "currency", "intended_asset")},
            "cash_kind": kind, "storage_label": storage, "planned_use": purpose}
        classification = {"module": "cash"}
        changes.append({"position_id": identity, "operation": operation, "old_revision": str(old.pk) if old else None,
            "old": {**cash_fact(old), **classification} if old else None, "new": {**fact, **classification}})
        if old and scaled(fact["amount"], MONEY) != old.amount_minor:
            high.append({"position_id": identity, "reason": "CASH_AMOUNT_CHANGE_REVIEW_REQUIRED"})
    for selection in candidate["carry_forward"]:
        identity = selection["position_id"]
        old = old_revisions[identity]
        source = old.confirmation
        if str(source.pk) != selection["confirmation_id"] or source.period >= candidate["period"]:
            raise ConfirmationError("INVALID_CARRY_SOURCE", 409)
        sources[source.pk] = source
        fact = {**cash_fact(old), "module": "cash"}
        changes.append({"position_id": identity, "operation": "REVISE", "old_revision": str(old.pk),
            "old": fact, "new": fact, "carry_forward": True})
    parent = max(sources.values(), key=lambda source: (source.published_generation, source.pk.int)).pk if sources else None
    return {"cash_positions": sorted(changes, key=lambda item: item["position_id"])}, high, parent, identities, old_revisions, {}


def settlement_cash_revision(owner, position_id, day, revision_id=None):
    from .confirmation import current_revision
    from .models import CashPosition, CashPositionRevision

    position = CashPosition.objects.filter(pk=position_id, owner=owner).first()
    revision = current_revision(position, CashPositionRevision, 'position') if position else None
    if revision is None or revision.operation == 'ARCHIVE' or revision.cash_kind == 'FIXED_EXPENSE':
        raise ConfirmationError('SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE', 409, details={'field': 'cash_position_id'})
    if revision_id is not None and str(revision.pk) != revision_id:
        raise ConfirmationError('STALE_REVISION', 409, details={'field': 'cash_revision_id'})
    if revision.as_of_date > day:
        raise date_conflict(revision.as_of_date, day)
    return revision


def write_revision(position, old, fact, confirmation, operation):
    from .models import CashPositionRevision
    intended = fact["intended_asset"]
    return CashPositionRevision.objects.create(position=position, logical_entity_type="cash_position", logical_entity_id=position.pk,
        previous_revision=old, confirmation=confirmation, created_at=confirmation.confirmed_at, as_of_date=confirmation.as_of_date,
        source_timezone="Asia/Shanghai", amount_minor=scaled(fact["amount"], MONEY), currency=fact["currency"],
        cash_kind=fact["cash_kind"], storage_label=fact["storage_label"], planned_use=fact["planned_use"],
        intended_asset_class=intended["asset_class"] if intended else None,
        intended_equity_bucket=intended["equity_bucket"] if intended else None, operation=operation)
