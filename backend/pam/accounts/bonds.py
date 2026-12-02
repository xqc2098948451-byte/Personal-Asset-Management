"""Account identity and exact face balances only; no public bond metadata."""
from pam.core.values import ValueUnit, utc_text
from .errors import ConfirmationError
from .funds import CODE, MONEY, business_date, encoded, exact_keys, number, scaled

ORIGINAL_UNITS = ValueUnit("bond_units", 6)
UNIT_FACTOR = 10**ORIGINAL_UNITS.scale


def purchase_lots(value, face_minor, cost_minor, *, as_of=None):
    """Normalize exact cash paid; unknown historical settlement remains unknown."""
    if not isinstance(value, list) or not 1 <= len(value) <= 128:
        raise ConfirmationError('INVALID_PURCHASE_LOTS')
    result = []
    for item in value:
        exact_keys(item, ('settlement_date', 'face_amount', 'total_cost'))
        day = business_date(item['settlement_date']) if item['settlement_date'] is not None else None
        if day is not None and as_of is not None and day > as_of:
            raise ConfirmationError('SETTLEMENT_AFTER_AS_OF')
        result.append(dict(settlement_date=day, face_amount=number(item['face_amount'], MONEY),
            total_cost=number(item['total_cost'], MONEY)))
    if (sum(scaled(item['face_amount'], MONEY) for item in result) != face_minor
            or sum(scaled(item['total_cost'], MONEY) for item in result) != cost_minor):
        raise ConfirmationError('PURCHASE_LOTS_BALANCE_MISMATCH')
    return result


def quantity(value):
    if not isinstance(value, dict):
        raise ConfirmationError()
    basis = value.get("basis")
    keys = {"basis", "face_amount"}
    if basis == "UNITS_CONVERSION":
        keys |= {"original_units", "face_value_per_unit", "unit_source"}
    elif basis != "DIRECT_FACE_AMOUNT":
        raise ConfirmationError()
    exact_keys(value, keys)
    result = {"basis": basis, "face_amount": number(value["face_amount"], MONEY, field="quantity.face_amount")}
    if basis == "UNITS_CONVERSION":
        exact_keys(value["unit_source"], ("kind",))
        if value["unit_source"]["kind"] != "USER_MANUAL":
            raise ConfirmationError("INVALID_UNIT_SOURCE")
        units = number(value["original_units"], ORIGINAL_UNITS, field="quantity.original_units")
        per_unit = number(value["face_value_per_unit"], MONEY, field="quantity.face_value_per_unit")
        if scaled(units, ORIGINAL_UNITS) * scaled(per_unit, MONEY) != scaled(result["face_amount"], MONEY) * UNIT_FACTOR:
            raise ConfirmationError("QUANTITY_CONVERSION_MISMATCH", details={"field": "quantity.face_amount"})
        result.update(original_units=units, face_value_per_unit=per_unit, unit_source={"kind": "USER_MANUAL"})
    return result


def normalize_change(value):
    keys = {"operation", "holding_id", "quantity", "total_cost"}
    if 'purchase_lots' in value:
        keys.add('purchase_lots')
    if value.get("operation") == "CREATE":
        keys.add("bond_code")
    elif value.get("operation") != "REVISE":
        raise ConfirmationError()
    exact_keys(value, keys)
    if value["operation"] == "CREATE" and (not isinstance(value["bond_code"], str) or not CODE.fullmatch(value["bond_code"])):
        raise ConfirmationError("INVALID_BOND_IDENTITY")
    result = {k: v for k, v in value.items() if k != 'purchase_lots'}
    result.update(quantity=quantity(value['quantity']), total_cost=number(value['total_cost'], MONEY))
    if value.get('purchase_lots') is not None:
        result['purchase_lots'] = purchase_lots(value['purchase_lots'],
            scaled(result['quantity']['face_amount'], MONEY), scaled(result['total_cost'], MONEY))
    return result


def holding_fact(revision):
    value = {"basis": revision.quantity_basis, "face_amount": encoded(revision.face_amount_minor, MONEY)}
    if revision.quantity_basis == "UNITS_CONVERSION":
        value.update(original_units=encoded(revision.original_units_scaled, ORIGINAL_UNITS),
            face_value_per_unit=encoded(revision.face_value_per_unit_minor, MONEY), unit_source={"kind": revision.unit_source_kind})
    return {"quantity": value, "total_cost": encoded(revision.total_cost_minor, MONEY),
        **({'purchase_lots': revision.purchase_lots} if revision.purchase_lots is not None else {})}


def serialize_holding(revision):
    holding = revision.holding
    return {"holding_id": str(holding.pk), "revision_id": str(revision.pk),
        "previous_revision": str(revision.previous_revision_id) if revision.previous_revision_id else None,
        "instrument_id": str(holding.instrument_id), "bond_code": holding.instrument.bond_code, "module": "bond",
        "archived": revision.operation == "ARCHIVE", "archived_at": utc_text(revision.created_at) if revision.operation == "ARCHIVE" else None,
        "operation": revision.operation, "confirmation_id": str(revision.confirmation_id),
        "unit_source_confirmation_id": str(revision.unit_source_confirmation_id) if revision.unit_source_confirmation_id else None,
        "as_of_date": revision.as_of_date.isoformat(), "created_at": utc_text(revision.created_at), **holding_fact(revision)}


def resolve(candidate, bases, actor, *, check_current):
    """Bond content adapter; shared confirmation owns tokens, replay and transaction."""
    from .confirmation import current_revision
    from .models import BondHolding, BondHoldingRevision
    creates = {c["holding_id"]: c for c in candidate["changes"] if c["operation"] == "CREATE"}
    ids = {c["holding_id"] for collection in ("changes", "carry_forward") for c in candidate[collection]}
    if set(bases) != ids - set(creates) or any(b["dca_revision"] is not None for b in bases.values()):
        raise ConfirmationError("INVALID_BASE_REVISIONS")
    identities, old_holdings = {}, {}
    for identity in sorted(ids):
        if identity in creates:
            if check_current and BondHolding.objects.filter(pk=identity).exists():
                raise ConfirmationError("STALE_REVISION", 409, details={"field": "holding_id"})
            identities[identity] = old_holdings[identity] = None
            continue
        try:
            holding = BondHolding.objects.select_related("instrument").get(pk=identity, owner=actor)
        except BondHolding.DoesNotExist:
            raise ConfirmationError("NOT_FOUND", 404) from None
        try:
            old = holding.revisions.select_related("confirmation").get(pk=bases[identity]["holding_revision"])
        except BondHoldingRevision.DoesNotExist:
            raise ConfirmationError("STALE_REVISION", 409, details={"field": "holding_revision"}) from None
        if check_current:
            if holding.archived_at is not None:
                raise ConfirmationError("HOLDING_ARCHIVED", 409)
            leaf = current_revision(holding, BondHoldingRevision, "holding")
            if leaf is None or leaf.pk != old.pk:
                raise ConfirmationError("STALE_REVISION", 409, details={"field": "holding_revision"})
        identities[identity], old_holdings[identity] = holding, old
    changes, high, sources = [], [], {}
    for change in candidate["changes"]:
        identity, operation = change["holding_id"], change["operation"]
        old = old_holdings[identity]
        if operation == "CREATE" and check_current and BondHolding.objects.filter(owner=actor, instrument__bond_code=change["bond_code"]).exists():
            raise ConfirmationError("HOLDING_IDENTITY_CONFLICT", 409)
        fact = holding_fact(old) if operation == "ARCHIVE" else {k: change[k] for k in ("quantity", "total_cost")}
        lots = change.get('purchase_lots', old.purchase_lots if old else None)
        if lots is not None:
            fact['purchase_lots'] = purchase_lots(lots, scaled(fact['quantity']['face_amount'], MONEY),
                scaled(fact['total_cost'], MONEY), as_of=candidate['as_of'])
        classification = {"module": "bond", "bond_code": change["bond_code"] if operation == "CREATE" else identities[identity].instrument.bond_code}
        changes.append({"holding_id": identity, "operation": operation, "old_revision": str(old.pk) if old else None,
            "old": {**holding_fact(old), **classification, "archived": False} if old else None,
            "new": {**fact, **classification, "archived": operation == "ARCHIVE"}})
        if operation == "ARCHIVE":
            if check_current and (old.face_amount_minor or old.total_cost_minor):
                raise ConfirmationError("HOLDING_NOT_CLEARED", 409)
            high.append({"holding_id": identity, "reason": "ARCHIVE"})
        elif scaled(fact["quantity"]["face_amount"], MONEY) == 0:
            high.append({"holding_id": identity, "reason": "FACE_AMOUNT_ZERO"})
        if old and fact["total_cost"] != holding_fact(old)["total_cost"]:
            high.append({"holding_id": identity, "reason": "TOTAL_COST_CHANGE_REVIEW_REQUIRED"})
    for selection in candidate["carry_forward"]:
        identity = selection["holding_id"]
        old = old_holdings[identity]
        source = old.confirmation
        if str(source.pk) != selection["confirmation_id"] or source.period >= candidate["period"]:
            raise ConfirmationError("INVALID_CARRY_SOURCE", 409)
        sources[source.pk] = source
        fact = {**holding_fact(old), "bond_code": identities[identity].instrument.bond_code, "module": "bond", "archived": False}
        changes.append({"holding_id": identity, "operation": "REVISE", "old_revision": str(old.pk),
            "old": fact, "new": fact, "carry_forward": True})
        if old.face_amount_minor == 0:
            high.append({"holding_id": identity, "reason": "FACE_AMOUNT_ZERO"})
    parent = max(sources.values(), key=lambda c: (c.published_generation, c.pk.int)).pk if sources else None
    return {"holdings": sorted(changes, key=lambda c: c["holding_id"]), "dca_plans": []}, high, parent, identities, old_holdings, {i: None for i in ids}


def write_revision(identity, old, fact, confirmation, operation, *, carry=False):
    from .models import BondHoldingRevision
    value = fact["quantity"]
    converted = value["basis"] == "UNITS_CONVERSION"
    source = (old.unit_source_confirmation if carry or operation == "ARCHIVE" else confirmation) if converted else None
    return BondHoldingRevision.objects.create(holding=identity, logical_entity_type="bond_holding", logical_entity_id=identity.pk,
        previous_revision=old, confirmation=confirmation, created_at=confirmation.confirmed_at, as_of_date=confirmation.as_of_date,
        source_timezone="Asia/Shanghai", quantity_basis=value["basis"], face_amount_minor=scaled(value["face_amount"], MONEY),
        original_units_scaled=scaled(value["original_units"], ORIGINAL_UNITS) if converted else None,
        face_value_per_unit_minor=scaled(value["face_value_per_unit"], MONEY) if converted else None,
        unit_source_kind="USER_MANUAL" if converted else None, unit_source_confirmation=source,
        total_cost_minor=scaled(fact["total_cost"], MONEY), purchase_lots=fact.get('purchase_lots'), operation=operation)
