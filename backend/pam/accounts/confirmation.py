"""Shared manual protocol for independent equity, gold, bond and cash account facts."""

from dataclasses import dataclass
from datetime import date
import hmac
from uuid import UUID, uuid4
from pam.core.clock import business_date

from pam.authentication.owner import is_owner
from pam.core.audit import record_audit
from pam.core.errors import StaleGeneration
from pam.core.references import EntityRef
from pam.core.transactions import (bump_generation, check_read_generation, compare_generation, read_generation,
                                   read_transaction, run_short_write)
from pam.core.values import utc_now, utc_text
from . import challenge, bonds, cash
from .errors import ConfirmationError
from .funds import (HASH, KEY, MONEY, UNITS, conflict_status, digest, encoded, module_period,
                    normalize_bases, normalize_candidate, scaled, uuid_text)
from .investment_settlement import TRADE_COMPANION_KEY_PREFIXES
from .models import (AccountConfirmation, DatedFundCheck, DCAPlan, DCAPlanRevision, FundInstrument, Holding, HoldingRevision,
                     BondInstrument, BondHolding, BondHoldingRevision)

MANUAL = "MANUAL_CONFIRMATION_V1"
ARCHIVE = "HOLDING_ARCHIVE_V1"


@dataclass(frozen=True)
class CommitResult:
    confirmation: AccountConfirmation | DatedFundCheck
    replayed: bool


def current_revision(identity, model, field):
    # Immutable unique root/successor constraints ensure a single leaf.
    chain = model.objects.filter(**{field: identity})
    return chain.exclude(pk__in=chain.exclude(previous_revision__isnull=True).values("previous_revision_id")).first()


def resolve_single_revision_bases(candidate, bases, actor, model, revision_model, *, relation,
                                  identity_key, revision_key, check_current, select_related=()):
    """Resolve the CASH or BOND shape, each of which binds a single revision."""
    ids = {change[identity_key] for field in ('changes', 'carry_forward') for change in candidate[field]}
    creates = {change[identity_key] for change in candidate['changes'] if change['operation'] == 'CREATE'}
    if set(bases) != ids - creates or (
            relation == 'holding' and any(base['dca_revision'] is not None for base in bases.values())):
        raise ConfirmationError('INVALID_BASE_REVISIONS')
    identities, revisions = {}, {}
    entities = model.objects.select_related(*select_related) if select_related else model.objects
    for identity in sorted(ids):
        if identity in creates:
            if check_current and model.objects.filter(pk=identity).exists():
                raise ConfirmationError('STALE_REVISION', 409, details={'field': identity_key})
            identities[identity] = revisions[identity] = None
            continue
        try:
            entity = entities.get(pk=identity, owner=actor)
        except model.DoesNotExist:
            raise ConfirmationError('NOT_FOUND', 404) from None
        try:
            revision = entity.revisions.select_related('confirmation').get(pk=bases[identity][revision_key])
        except revision_model.DoesNotExist:
            raise ConfirmationError('STALE_REVISION', 409, details={'field': revision_key}) from None
        if check_current:
            if relation == 'holding' and entity.archived_at is not None:
                raise ConfirmationError('HOLDING_ARCHIVED', 409)
            current = current_revision(entity, revision_model, relation)
            if current is None or current.pk != revision.pk:
                raise ConfirmationError('STALE_REVISION', 409, details={'field': revision_key})
        if relation == 'position' and revision.operation == 'ARCHIVE':
            raise ConfirmationError('CASH_ACCOUNT_ARCHIVED', 409)
        identities[identity], revisions[identity] = entity, revision
    return identities, revisions


def confirmed_revision_values(entity_type, entity, previous, confirmation):
    return dict(logical_entity_type=entity_type, logical_entity_id=entity.pk,
        previous_revision=previous, confirmation=confirmation, created_at=confirmation.confirmed_at,
        as_of_date=confirmation.as_of_date, source_timezone='Asia/Shanghai')


def carry_source(candidate, selection, revision, sources):
    source = revision.confirmation
    if str(source.pk) != selection['confirmation_id'] or source.period >= candidate['period']:
        raise ConfirmationError('INVALID_CARRY_SOURCE', 409)
    sources[source.pk] = source


def latest_carry_id(sources):
    return max(sources.values(), key=lambda source: (source.published_generation, source.pk.int)).pk if sources else None


def holding_fact(revision):
    pending = {"kind": revision.pending_kind}
    if revision.pending_kind != "NONE":
        pending.update(value=encoded(revision.pending_amount_minor, MONEY) if revision.pending_kind == "AMOUNT" else encoded(revision.pending_units_scaled, UNITS),
            included_in_total_cost=revision.included_in_total_cost, included_in_cash=revision.included_in_cash,
            attribution=revision.attribution)
    return {"units": encoded(revision.units_scaled, UNITS), "total_cost": encoded(revision.total_cost_minor, MONEY),
            "in_transit": pending, "conflict_status": revision.conflict_status}


def dca_fact(revision):
    return {"amount": encoded(revision.amount_minor, MONEY),
        "frequency": {"schema_version": revision.frequency_schema_version, "kind": revision.frequency_kind},
        "active": revision.active, "effective_date": revision.effective_date.isoformat(),
        **({"removed": True} if revision.removed else {}),
        **({'purchase_terms':revision.purchase_terms} if revision.purchase_terms is not None else {})}


def serialize_holding(revision):
    if isinstance(revision, BondHoldingRevision):
        return bonds.serialize_holding(revision)
    holding = revision.holding
    return {"holding_id": str(holding.pk), "revision_id": str(revision.pk),
        "previous_revision": str(revision.previous_revision_id) if revision.previous_revision_id else None,
        "fund_id": str(holding.fund_id), "fund_code": holding.fund.fund_code, "module": holding.module,
        "bucket": holding.bucket, "archived": revision.operation == "ARCHIVE",
        "archived_at": utc_text(revision.created_at) if revision.operation == "ARCHIVE" else None,
        "operation": revision.operation, "confirmation_id": str(revision.confirmation_id),
        "as_of_date": revision.as_of_date.isoformat(), "created_at": utc_text(revision.created_at), **holding_fact(revision)}


def serialize_dca(revision):
    plan = revision.plan
    return {"plan_id": str(revision.plan_id), "holding_id": str(plan.holding_id) if plan.holding_id else None,
        "fund_code": plan.fund.fund_code, "module": plan.module,
        "revision_id": str(revision.pk), "previous_revision": str(revision.previous_revision_id) if revision.previous_revision_id else None,
        "confirmation_id": str(revision.confirmation_id), "as_of_date": revision.as_of_date.isoformat(),
        "created_at": utc_text(revision.created_at), **dca_fact(revision)}


def serialize_confirmation(record, *, facts=True):
    if isinstance(record, DatedFundCheck):
        from .dated_fund_checks import receipt
        return receipt(record)
    result = {"id": str(record.pk), "module": record.module, "period": record.period,
        "as_of_date": record.as_of_date.isoformat(), "confirmed_at": utc_text(record.confirmed_at),
        "source_kind": record.source_kind, "carry_from": str(record.carry_from_id) if record.carry_from_id else None,
        "schema_version": record.schema_version, "content_hash": record.content_hash,
        "preview_id": str(record.preview_id), "purpose": record.purpose,
        "published_generation": record.published_generation}
    if facts:
        if record.module == "cash":
            result["cash_positions"] = [cash.serialize_position(revision) for revision in
                record.cash_position_revisions.select_related("position").order_by("position_id")]
            return result
        revisions = record.bond_holding_revisions.select_related("holding__instrument") if record.module == "bond" else record.holding_revisions.select_related("holding__fund")
        result.update(holdings=[serialize_holding(r) for r in revisions.order_by("holding_id")],
            dca_plans=[serialize_dca(r) for r in record.dca_revisions.select_related("plan__fund").order_by("plan_id")])
    return result


def context(*, module, period, actor):
    module_period(module, period)
    if not is_owner(actor):
        raise ConfirmationError("OWNER_REQUIRED", 403)
    with read_transaction():
        if module == "cash":
            return cash.context(period=period, actor=actor)
        is_bond = module == "bond"
        revision_model = BondHoldingRevision if is_bond else HoldingRevision
        identities = (BondHolding.objects.filter(owner=actor).select_related("instrument") if is_bond else
            Holding.objects.filter(owner=actor, module=module).select_related("fund")).order_by("id")
        holdings, plans, removed_plans, bases, candidates, historical = [], [], [], {}, [], []
        start = date.fromisoformat(period + "-01")
        previous_period = f"{start.year - 1:04d}-12" if start.month == 1 else f"{start.year:04d}-{start.month - 1:02d}"
        for holding in identities:
            revision = current_revision(holding, revision_model, "holding")
            plan = None if is_bond else DCAPlan.objects.filter(holding=holding).first()
            dca = current_revision(plan, DCAPlanRevision, "plan") if plan else None
            if revision:
                holdings.append(serialize_holding(revision))
                bases[str(holding.pk)] = {"holding_revision": str(revision.pk), "dca_revision": str(dca.pk) if dca else None}
                if holding.archived_at is None and revision.confirmation.period < period:
                    candidates.append({"holding_id": str(holding.pk), "confirmation_id": str(revision.confirmation_id),
                        "include_dca_available": dca is not None and not dca.removed and dca.confirmation.period < period,
                        "draft_only": True})
            if dca:
                (removed_plans if dca.removed else plans).append(serialize_dca(dca))
                if not dca.removed and holding.archived_at is None:
                    bases[str(plan.pk)] = {"holding_revision": None, "dca_revision": str(dca.pk)}
            old = holding.revisions.filter(confirmation__period=previous_period).order_by("-confirmation__published_generation").first()
            if old:
                historical.append(serialize_holding(old))
        if not is_bond:
            for plan in DCAPlan.objects.filter(owner=actor, module=module, holding__isnull=True).select_related("fund").order_by("id"):
                dca = current_revision(plan, DCAPlanRevision, "plan")
                if dca:
                    (removed_plans if dca.removed else plans).append(serialize_dca(dca))
                    bases[str(plan.pk)] = {"holding_revision": None, "dca_revision": str(dca.pk)}
        last = AccountConfirmation.objects.filter(owner=actor, module=module).first()
        from .holding_funding import funding_options
        return {"schema_version": 1, "module": module, "period": period, "holdings": holdings, "dca_plans": plans,
            **({"removed_dca_plans": removed_plans} if removed_plans else {}),
            "base_revisions": bases, "last_confirmation": serialize_confirmation(last, facts=False) if last else None,
            "previous_period": previous_period, "previous_period_facts": historical,
            "carry_forward_candidates": candidates, "funding_options": funding_options(actor, module),
            "data_generation": read_generation()}


def _holding(identity, actor, module):
    try:
        return Holding.objects.select_related("fund").get(pk=identity, owner=actor, module=module)
    except Holding.DoesNotExist:
        raise ConfirmationError("NOT_FOUND", 404) from None


def resolve(candidate, bases, actor, *, check_current):
    """Resolve explicit operations against immutable base facts; omissions are UNCHANGED."""
    if candidate["module"] == "cash":
        return cash.resolve(candidate, bases, actor, check_current=check_current)
    if candidate["module"] == "bond":
        return bonds.resolve(candidate, bases, actor, check_current=check_current)
    creates = {c["holding_id"]: c for c in candidate["changes"] if c["operation"] == "CREATE"}
    ids = {c["holding_id"] for collection in ("changes", "carry_forward", "dca_changes") for c in candidate[collection] if "holding_id" in c}
    standalone = {c["plan_id"]: c for c in candidate["dca_changes"] if "plan_id" in c}
    standalone_creates = {identity for identity, change in standalone.items()
                          if change["operation"] == "CREATE" and identity not in bases}
    if set(bases) != (ids - set(creates)) | (set(standalone) - standalone_creates):
        raise ConfirmationError("INVALID_BASE_REVISIONS")
    old_holdings, old_plans, identities = {}, {}, {}
    for identity in sorted(ids):
        if identity in creates:
            if check_current and Holding.objects.filter(pk=identity).exists():
                raise ConfirmationError("STALE_REVISION", 409, details={"field": "holding_id"})
            old_holdings[identity] = old_plans[identity] = None
            identities[identity] = None
            continue
        holding = _holding(identity, actor, candidate["module"])
        identities[identity] = holding
        try:
            old = holding.revisions.get(pk=bases[identity]["holding_revision"])
            dca = DCAPlanRevision.objects.select_related("plan").get(pk=bases[identity]["dca_revision"], plan__holding=holding) if bases[identity]["dca_revision"] else None
        except (HoldingRevision.DoesNotExist, DCAPlanRevision.DoesNotExist):
            raise ConfirmationError("STALE_REVISION", 409, details={"field": "base_revisions"}) from None
        if (check_current and old.as_of_date > date.fromisoformat(candidate['as_of']) and 'fund_check_basis' not in candidate
                and any(item.get('holding_id') == identity for key in ('changes', 'carry_forward') for item in candidate[key])):
            raise ConfirmationError('HISTORICAL_FUND_CHECK_REQUIRED', 409)
        if check_current:
            if holding.archived_at is not None:
                raise ConfirmationError("HOLDING_ARCHIVED", 409)
            current = current_revision(holding, HoldingRevision, "holding")
            plan = DCAPlan.objects.filter(holding=holding).first()
            current_dca = current_revision(plan, DCAPlanRevision, "plan") if plan else None
            if current is None or current.pk != old.pk or (str(current_dca.pk) if current_dca else None) != bases[identity]["dca_revision"]:
                raise ConfirmationError("STALE_REVISION", 409, details={"field": "base_revisions"})
        old_holdings[identity], old_plans[identity] = old, dca
    for identity, change in sorted(standalone.items()):
        if identity in standalone_creates:
            if check_current and (DCAPlan.objects.filter(pk=identity).exists() or
                DCAPlan.objects.filter(owner=actor, module=candidate["module"], fund__fund_code=change["fund_code"]).exists()):
                raise ConfirmationError("DCA_IDENTITY_CONFLICT", 409)
            old_plans[identity] = None
            continue
        operation = change["operation"]
        try:
            plan = DCAPlan.objects.select_related("holding", "fund").get(pk=identity, owner=actor, module=candidate["module"],
                **({"holding__isnull": True} if operation != "REMOVE" else {}))
            old = DCAPlanRevision.objects.get(pk=bases[identity]["dca_revision"], plan=plan)
        except (DCAPlan.DoesNotExist, DCAPlanRevision.DoesNotExist):
            raise ConfirmationError("STALE_REVISION", 409) from None
        if bases[identity]["holding_revision"] is not None:
            raise ConfirmationError("INVALID_BASE_REVISIONS")
        if check_current:
            if plan.holding_id and plan.holding.archived_at is not None:
                raise ConfirmationError("HOLDING_ARCHIVED", 409)
            if current_revision(plan, DCAPlanRevision, "plan").pk != old.pk:
                raise ConfirmationError("STALE_REVISION", 409)
        old_plans[identity] = old
    changes, dca_changes, high, carry_sources = [], [], [], {}
    for change in candidate["changes"]:
        identity = change["holding_id"]
        old = old_holdings[identity]
        operation = change["operation"]
        if operation == "CREATE":
            if check_current and Holding.objects.filter(owner=actor, module=candidate["module"], fund__fund_code=change["fund_code"]).exists():
                raise ConfirmationError("HOLDING_IDENTITY_CONFLICT", 409)
        new = holding_fact(old) if operation == "ARCHIVE" else {key: change[key] for key in ("units", "total_cost", "in_transit")}
        new = {**new, "conflict_status": conflict_status(new["in_transit"])}
        classification = {"fund_code": change["fund_code"] if operation == "CREATE" else identities[identity].fund.fund_code,
            "module": candidate["module"], "bucket": change["bucket"] if operation == "CREATE" else identities[identity].bucket}
        changes.append({"holding_id": identity, "operation": operation,
            "old_revision": str(old.pk) if old else None,
            "old": {**holding_fact(old), **classification, "archived": False} if old else None,
            "new": {**new, **classification, "archived": operation == "ARCHIVE"}})
        if operation == "ARCHIVE":
            if check_current:
                if old.units_scaled or old.total_cost_minor or old.pending_kind != "NONE":
                    raise ConfirmationError("HOLDING_NOT_CLEARED", 409)
                from .investment_settlement import require_fund_archive_dependencies
                require_fund_archive_dependencies(old.holding, actor)
            high.append({"holding_id": identity, "reason": "ARCHIVE"})
            if old_plans[identity] and not old_plans[identity].removed:
                old_dca = dca_fact(old_plans[identity])
                dca_changes.append({"holding_id": identity, "operation": "REVISE", "old": old_dca, "new": {**old_dca, "active": False}})
        elif scaled(new["units"], UNITS) == 0:
            high.append({"holding_id": identity, "reason": "UNITS_ZERO"})
        if old and new["total_cost"] != holding_fact(old)["total_cost"]:
            high.append({"holding_id": identity, "reason": "TOTAL_COST_CHANGE_REVIEW_REQUIRED"})
    for selection in candidate["carry_forward"]:
        identity = selection["holding_id"]
        old = old_holdings[identity]
        carry_source(candidate, selection, old, carry_sources)
        fact = holding_fact(old)
        classification = {"fund_code": identities[identity].fund.fund_code, "module": candidate["module"],
            "bucket": identities[identity].bucket, "archived": False}
        changes.append({"holding_id": identity, "operation": "REVISE", "old_revision": str(old.pk),
            "old": {**fact, **classification}, "new": {**fact, **classification}, "carry_forward": True})
        if old.units_scaled == 0:
            high.append({"holding_id": identity, "reason": "UNITS_ZERO"})
        if selection["include_dca"]:
            dca = old_plans[identity]
            if dca is None or dca.removed or dca.confirmation.period >= candidate["period"]:
                raise ConfirmationError("INVALID_CARRY_SOURCE", 409)
            carry_sources[dca.confirmation_id] = dca.confirmation
            fact = dca_fact(dca)
            dca_changes.append({"holding_id": identity, "operation": "REVISE", "old": fact, "new": fact, "carry_forward": True})
    new_plan_codes = set()
    for change in candidate["dca_changes"]:
        if change["operation"] == "CREATE":
            code = (change["fund_code"] if "plan_id" in change else
                creates[change["holding_id"]]["fund_code"] if change["holding_id"] in creates else
                identities[change["holding_id"]].fund.fund_code)
            old = old_plans[change.get("plan_id", change.get("holding_id"))]
            if code in new_plan_codes or (check_current and DCAPlan.objects.filter(
                    owner=actor, module=candidate["module"], fund__fund_code=code)
                    .exclude(pk=old.plan_id if old and old.removed else None).exists()):
                raise ConfirmationError("DCA_IDENTITY_CONFLICT", 409)
            new_plan_codes.add(code)
    for change in candidate["dca_changes"]:
        key = "plan_id" if "plan_id" in change else "holding_id"
        identity, operation = change[key], change["operation"]
        old = old_plans[identity]
        if (operation == "CREATE") != (old is None or old.removed is True):
            raise ConfirmationError("DCA_PLAN_REMOVED" if old and old.removed else "STALE_REVISION", 409)
        if old and (operation == "REMOVE" or old.removed) and old.as_of_date.isoformat() > candidate["as_of"]:
            raise ConfirmationError("DCA_DATE_BEFORE_CURRENT", 409)
        if operation == "REMOVE" and candidate["as_of"] > business_date(utc_now()).isoformat():
            raise ConfirmationError("DCA_DATE_IN_FUTURE")
        if key == "plan_id":
            code = old.plan.fund.fund_code if old else change["fund_code"]
            if operation == "CREATE" and change["fund_code"] != code:
                raise ConfirmationError("DCA_IDENTITY_CONFLICT", 409)
        else:
            code = creates[identity]["fund_code"] if identity in creates else identities[identity].fund.fund_code
        old_fact = dca_fact(old) if old else None
        if operation == "REMOVE":
            new = {**old_fact, "active": False, "removed": True}
        else:
            new = {field: change[field] for field in ("amount", "frequency", "active", "effective_date")}
            _project_purchase_terms(new, change, old if operation == "REVISE" else None, code)
        dca_changes.append({key: identity, "operation": operation, "old": old_fact, "new": new,
            **({"fund_code": code} if key == "plan_id" else {})})
    summary = {"holdings": sorted(changes, key=lambda c: c["holding_id"]),
        "dca_plans": sorted(dca_changes, key=lambda c: c.get("holding_id", c.get("plan_id", "")))}
    # Only actual carried facts participate; exact per-fact provenance stays in each revision chain.
    carry_parent = latest_carry_id(carry_sources)
    return summary, high, carry_parent, identities, old_holdings, old_plans


def _binding(candidate, bases, generation, preview_id, content_hash, high, actor, session_key, purpose):
    return {"purpose": purpose, "preview_id": preview_id, "module": candidate["module"], "period": candidate["period"],
        "as_of": candidate["as_of"], "schema_version": 1, "content_hash": content_hash,
        "base_revisions_hash": digest(bases), "base_generation": generation, "high_impact_hash": digest(high),
        **challenge.identity(actor, session_key)}


def _funding_effects(candidate, summary, actor, previous, plans, dated):
    from .holding_funding import as_cash_settlement, resolve_funding
    from .investment_settlement import public_effect, validate_settlement

    trade = as_cash_settlement(candidate, summary)
    if trade is not None:
        identity = trade['changes'][0]['holding_id']
        settlement = validate_settlement(trade, summary, actor, check_cash=True,
            holding_revision=previous[identity], plan_revision=plans[identity])
        summary['cash_settlement'] = public_effect(settlement)
        return settlement, None, None
    funding, identity = resolve_funding(candidate, summary, actor, historical_check=bool(dated and dated['mode'] == 'HISTORICAL'))
    if funding is not None:
        summary['funding_source'] = funding
    return None, funding, identity


def _facts_hash(summary, dated):
    # Dated checks bind their explicit basis separately. Other effects are
    # compared under the write lock before any ledger rows are appended.
    return digest(dict(summary=summary, fund_check=dated))


def preview(*, candidate, base_revisions, base_generation, actor, session_key, purpose=MANUAL):
    normalized = normalize_candidate(candidate, archive=purpose == ARCHIVE)
    bases = normalize_bases(base_revisions, base_generation, module=normalized["module"])
    with read_transaction():
        check_read_generation(base_generation)
        summary, high, _, _, previous, plans = resolve(normalized, bases, actor, check_current=True)
        dated = None
        if 'fund_check_basis' in normalized:
            from .dated_fund_checks import check_candidate
            dated = check_candidate(normalized, previous[normalized['changes'][0]['holding_id']])
        _funding_effects(normalized, summary, actor, previous, plans, dated)
    preview_id, content_hash = str(uuid4()), digest(normalized)
    binding = _binding(normalized, bases, base_generation, preview_id, content_hash, high, actor, session_key, purpose)
    binding['facts_hash'] = _facts_hash(summary, dated)
    funding = summary.pop('funding_source', None)
    binding["expires_at"] = int(challenge.utc_now().timestamp()) + challenge.PREVIEW_SECONDS
    return {"candidate": normalized, "base_revisions": bases, "base_generation": base_generation,
        "preview_id": preview_id, "content_hash": content_hash, "change_summary": summary,
        **({'fund_check': dated} if dated else {}), **({'funding_source': funding} if funding else {}),
        "high_impact": high, "expires_at": binding["expires_at"],
        "preview_binding": challenge.token(binding, "account-preview-v1"),
        "challenge": challenge.token(binding, "account-high-impact-v1") if high else None}


def _write_holding(identity, old, fact, confirmation, operation):
    pending = fact["in_transit"]
    values = {"pending_kind": pending["kind"], "pending_amount_minor": None, "pending_units_scaled": None,
        "included_in_total_cost": None, "included_in_cash": None, "attribution": None}
    if pending["kind"] != "NONE":
        values.update({key: pending[key] for key in ("included_in_total_cost", "included_in_cash", "attribution")})
        field = "pending_amount_minor" if pending["kind"] == "AMOUNT" else "pending_units_scaled"
        values[field] = scaled(pending["value"], MONEY if pending["kind"] == "AMOUNT" else UNITS)
    return HoldingRevision.objects.create(holding=identity, **confirmed_revision_values('holding', identity, old, confirmation),
        units_scaled=scaled(fact["units"], UNITS), total_cost_minor=scaled(fact["total_cost"], MONEY),
        conflict_status=fact["conflict_status"], operation=operation, **values)


def _project_purchase_terms(fact, change, old, code):
    terms=change.get('purchase_terms',old.purchase_terms if old else None)
    if terms is None: return
    from .dca_purchase import purchase_quote
    try:
        if terms['channel']=='OTHER' and terms['official_summary']['code']!=code:
            raise ValueError('Fee/share mismatch.')
        if terms['channel']=='OTHER' and (old is None or old.purchase_terms!=terms):
            from pam.market.fund_product_summary_store import has_verified_summary
            summary=terms['official_summary']
            old_summary=old.purchase_terms.get('official_summary') if old and old.purchase_terms else None
            if summary != old_summary and not has_verified_summary(summary):
                raise ValueError('Official EID original not verified.')
        purchase_quote(fact['amount']['value'],terms)
    except (ValueError,TypeError,KeyError,ArithmeticError):
        raise ConfirmationError('INVALID_DCA_PURCHASE_TERMS') from None
    fact['purchase_terms']=terms


def _write_dca(plan, old, fact, confirmation):
    return DCAPlanRevision.objects.create(plan=plan, **confirmed_revision_values('dca_plan', plan, old, confirmation),
        amount_minor=scaled(fact["amount"], MONEY), frequency_kind=fact["frequency"]["kind"],
        frequency_schema_version=1, active=fact["active"], effective_date=date.fromisoformat(fact["effective_date"]),
        purchase_terms=fact.get('purchase_terms'), removed=fact.get('removed'))


def commit(*, candidate, base_revisions, base_generation, preview_id, content_hash, preview_binding,
           challenge: str | None, idempotency_key, actor, session_key, purpose=MANUAL):
    normalized = normalize_candidate(candidate, archive=purpose == ARCHIVE)
    bases = normalize_bases(base_revisions, base_generation, module=normalized["module"])
    uuid_text(preview_id)
    from .models import InvestmentResolution
    if InvestmentResolution.objects.filter(preview_id=preview_id,owner=actor).exists():
        raise ConfirmationError('PREVIEW_ABANDONED',409)
    if (not isinstance(idempotency_key, str) or not KEY.fullmatch(idempotency_key)
            or idempotency_key.startswith((*TRADE_COMPANION_KEY_PREFIXES, 'payment-cash:'))):
        raise ConfirmationError("INVALID_IDEMPOTENCY_KEY")
    computed = digest(normalized)
    if not isinstance(content_hash, str) or not HASH.fullmatch(content_hash) or not hmac.compare_digest(computed, content_hash):
        raise ConfirmationError("CONTENT_HASH_MISMATCH", 409)
    summary, high, carry_from, _, _, _ = resolve(normalized, bases, actor, check_current=False)
    binding = _binding(normalized, bases, base_generation, preview_id, computed, high, actor, session_key, purpose)
    from . import challenge as security
    verified = security.verify(preview_binding, binding, "account-preview-v1", optional={'facts_hash'})
    if 'facts_hash' in verified:
        binding['facts_hash'] = verified['facts_hash']
    if high:
        if challenge is None:
            raise ConfirmationError("CHALLENGE_REQUIRED", 409)
        if security.verify(challenge, binding, "account-high-impact-v1") != verified:
            raise ConfirmationError("INVALID_CHALLENGE", 409)
    elif challenge is not None:
        raise ConfirmationError("INVALID_CHALLENGE", 409)
    request_hash = digest({"preview_id": preview_id, "content_hash": computed, "base_revisions": bases,
        "base_generation": base_generation, "owner": actor.pk, "purpose": purpose})

    def mutate():
        security.identity(actor, session_key)
        replay = AccountConfirmation.objects.filter(owner=actor, idempotency_key=idempotency_key).first()
        if replay is None:
            replay = DatedFundCheck.objects.filter(holding__owner=actor, idempotency_key=idempotency_key).first()
        if replay:
            if replay.request_hash != request_hash:
                raise ConfirmationError("IDEMPOTENCY_CONFLICT", 409)
            return CommitResult(replay, True)
        if InvestmentResolution.objects.filter(preview_id=preview_id).exists():
            raise ConfirmationError('PREVIEW_ABANDONED',409)
        if AccountConfirmation.objects.filter(preview_id=preview_id).exists() or DatedFundCheck.objects.filter(preview_id=preview_id).exists():
            raise ConfirmationError("PREVIEW_CONSUMED", 409)
        # Recheck after waiting for the writer lock, preserving idempotent replay above.
        security.verify(preview_binding, binding, "account-preview-v1", optional={'facts_hash'})
        try:
            compare_generation(base_generation)
        except StaleGeneration:
            # A simulation posted since preview blocks archiving even after refreshing.
            if purpose == ARCHIVE and normalized["module"] == "cash":
                cash.require_reconciled_simulations(actor)
            raise
        summary, _, carry_from, identities, old_holdings, old_plans = resolve(normalized, bases, actor, check_current=True)
        dated = None
        if 'fund_check_basis' in normalized:
            from .dated_fund_checks import check_candidate
            selected = normalized['changes'][0]['holding_id']
            dated = check_candidate(normalized, old_holdings[selected])
        settlement, funding, funded_holding = _funding_effects(normalized, summary, actor, old_holdings, old_plans, dated)
        if 'facts_hash' in binding and _facts_hash(summary, dated) != binding['facts_hash']:
            raise ConfirmationError('STALE_PREVIEW_FACTS', 409)
        generation = bump_generation(base_generation)
        if dated and dated['mode'] == 'HISTORICAL':
            holding = identities[selected]
            check = dict(**dated, module=holding.module, fund_code=holding.fund.fund_code,
                as_of_date=normalized['as_of'], period=normalized['period'])
            payload = dict(schema_version=1, candidate=normalized, check=check, base_revisions=bases, base_generation=base_generation)
            evidence = DatedFundCheck.objects.create(holding=holding, anchor_revision=old_holdings[selected],
                as_of_date=date.fromisoformat(normalized['as_of']), preview_id=preview_id, idempotency_key=idempotency_key,
                content_hash=computed, request_hash=request_hash, published_generation=generation,
                payload=payload, payload_hash=digest(payload))
            return CommitResult(evidence, False)
        confirmation = AccountConfirmation.objects.create(owner=actor, module=normalized["module"], period=normalized["period"],
            as_of_date=date.fromisoformat(normalized["as_of"]), confirmed_at=utc_now(),
            source_kind="USER_CARRY_FORWARD_CONFIRMATION" if normalized["carry_forward"] else "USER_MANUAL", carry_from_id=carry_from,
            content_hash=computed, preview_id=preview_id, idempotency_key=idempotency_key, request_hash=request_hash,
            published_generation=generation, purpose=purpose)
        new_facts = []
        is_cash = normalized["module"] == "cash"
        identity_field = "position_id" if is_cash else "holding_id"
        fact_field = "cash_positions" if is_cash else "holdings"
        for change in summary[fact_field]:
            identity = change[identity_field]
            holding = identities[identity]
            if change["operation"] == "CREATE":
                source = next(item for item in normalized["changes"] if item[identity_field] == identity)
                if is_cash:
                    from .models import CashPosition
                    holding = CashPosition.objects.create(id=identity, owner=actor, cash_kind=source["cash_kind"])
                elif normalized["module"] == "bond":
                    instrument, _ = BondInstrument.objects.get_or_create(bond_code=source["bond_code"])
                    bank = {"bank_code": source["bank_code"]} if "bank_code" in source else {}
                    holding = BondHolding.objects.create(id=identity, owner=actor, instrument=instrument, **bank)
                else:
                    fund, _ = FundInstrument.objects.get_or_create(fund_code=source["fund_code"])
                    holding = Holding.objects.create(id=identity, owner=actor, fund=fund, module=normalized["module"], bucket=source["bucket"])
                identities[identity] = holding
            if is_cash:
                revision = cash.write_revision(holding, old_holdings[identity], change["new"], confirmation, change["operation"])
            elif normalized["module"] == "bond":
                revision = bonds.write_revision(holding, old_holdings[identity], change["new"], confirmation,
                    change["operation"], carry=change.get("carry_forward", False))
            else:
                revision = _write_holding(holding, old_holdings[identity], change["new"], confirmation, change["operation"])
                if change["operation"] != "ARCHIVE" and not change.get("carry_forward", False):
                    from .fund_reconciliation import capture_check
                    source = next(item for item in normalized["changes"] if item["holding_id"] == identity)
                    capture_check(revision, old_holdings[identity], source.get("reported"), dated=dated,
                        funding=funding if identity == funded_holding else None)
            new_facts.append((holding.reference, old_holdings[identity], revision, change["operation"]))
            if settlement is not None:
                from .investment_settlement import write_settlement
                write_settlement(confirmation, revision, settlement, plan_revision=old_plans[identity],
                    challenge=EntityRef("confirmation_challenge", UUID(preview_id)) if high else None)
            if identity == funded_holding:
                from .holding_funding import write_funding
                write_funding(confirmation, revision, funding)
        for change in summary.get("dca_plans", []):
            identity = change.get("holding_id", change.get("plan_id"))
            old = old_plans[identity]
            if old:
                plan = old.plan
            elif "plan_id" in change:
                fund, _ = FundInstrument.objects.get_or_create(fund_code=change["fund_code"])
                plan = DCAPlan.objects.create(id=identity, owner=actor, module=normalized["module"], fund=fund)
            else:
                holding = identities[identity]
                plan = DCAPlan.objects.create(holding=holding, owner=actor, module=holding.module, fund=holding.fund)
            revision = _write_dca(plan, old, change["new"], confirmation)
            operation = change["operation"]
            audit_operation = "ARCHIVE" if operation == "REMOVE" else "REVISE" if old else "CREATE"
            new_facts.append((plan.reference, old, revision, audit_operation))
        for reference, old, new, operation in new_facts:
            record_audit(reference, actor, old, new, operation, confirmation=confirmation.reference,
                challenge=EntityRef("confirmation_challenge", UUID(preview_id)) if high else None, timestamp=confirmation.confirmed_at)
        for change in summary.get("holdings", []):
            if change["operation"] == "ARCHIVE":
                model = BondHolding if normalized["module"] == "bond" else Holding
                model.objects.filter(pk=change["holding_id"], archived_at__isnull=True).update(archived_at=confirmation.confirmed_at)
        return CommitResult(confirmation, False)

    result = run_short_write(mutate, idempotent=True, max_attempts=3)
    # The retryable short-write primitive forbids hooks inside its callback.
    # After a durable commit, on_commit runs immediately in autocommit mode.
    if (not result.replayed and isinstance(result.confirmation, AccountConfirmation)
            and normalized['module'] == 'equity'
            and (summary.get('holdings') or any('plan_id' in change for change in summary.get('dca_plans', ())))):
        from django.db import transaction
        from pam.market.fund_portfolio_policy import wakeup
        transaction.on_commit(wakeup, robust=True)
    return result
