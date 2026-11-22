"""Exact investment settlement, separate from manual balance corrections."""
from datetime import date
from zoneinfo import ZoneInfo

from pam.core.values import INT64_MAX, utc_now
from .errors import ConfirmationError

KINDS = ('BUY', 'SELL', 'COUPON', 'REDEMPTION')
CASH_KINDS = ('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION')


def _actual_settlement_day(value):
    day = date.fromisoformat(value)
    if day > utc_now().astimezone(ZoneInfo('Asia/Shanghai')).date():
        raise ConfirmationError('SETTLEMENT_DATE_IN_FUTURE')
    return day


def abandon_investment(owner,preview_id,content_hash,base_generation):
    """Serialize with the original writer; either prove success or fence it forever."""
    from uuid import UUID
    import re
    from .models import InvestmentResolution, AccountConfirmation, DatedFundCheck
    from pam.core.transactions import run_short_write,read_generation,bump_generation
    try:identity=UUID(preview_id)
    except (ValueError,TypeError,AttributeError):raise ConfirmationError() from None
    if (str(identity)!=preview_id or type(content_hash) is not str or not re.fullmatch(r'[0-9a-f]{64}',content_hash)
            or type(base_generation) is not int or not 0<=base_generation<INT64_MAX):raise ConfirmationError()
    def proof(row,lookup):return dict(id=str(row.pk),lookup=lookup,preview_id=str(row.preview_id),content_hash=row.content_hash)
    def mutate():
        confirmation=AccountConfirmation.objects.filter(preview_id=identity).first()
        if confirmation:
            if confirmation.owner_id!=owner.pk or confirmation.content_hash!=content_hash:raise ConfirmationError('PREVIEW_OWNER_OR_HASH_DIFFERS',409)
            return proof(confirmation,'FOUND')
        historical = DatedFundCheck.objects.select_related('holding').filter(preview_id=identity).first()
        if historical:
            if historical.holding.owner_id != owner.pk or historical.content_hash != content_hash:
                raise ConfirmationError('PREVIEW_OWNER_OR_HASH_DIFFERS', 409)
            return proof(historical, 'FOUND')
        previous=InvestmentResolution.objects.filter(preview_id=identity).first()
        if previous:
            if previous.owner_id!=owner.pk or previous.content_hash!=content_hash:raise ConfirmationError('PREVIEW_OWNER_OR_HASH_DIFFERS',409)
            return proof(previous,'ABANDONED')
        current=read_generation()
        if base_generation>current:raise ConfirmationError('STALE_GENERATION',409)
        generation=bump_generation(current)
        row=InvestmentResolution.objects.create(owner=owner,preview_id=identity,content_hash=content_hash,
            base_generation=base_generation,published_generation=generation)
        return proof(row,'ABANDONED')
    return run_short_write(mutate)


def _fact(value):
    if (not isinstance(value, dict) or set(value) != {'quantity', 'cost'}
            or any(type(item) is not int or not 0 <= item <= INT64_MAX for item in value.values())):
        raise ConfirmationError('INVALID_SETTLEMENT_FACT')
    return value


def remaining_cost(cost, quantity, remaining):
    """Integer half-up, avoiding binary float and retaining all minor units."""
    return (2 * cost * remaining + quantity) // (2 * quantity) if quantity else 0


def _allocate(total, weights):
    denominator = sum(weights)
    if not denominator:
        if total:
            raise ConfirmationError('INVALID_LOT_ALLOCATION')
        return [0] * len(weights)
    values = [total * weight // denominator for weight in weights]
    ranked = sorted(range(len(weights)), key=lambda i: (-(total * weights[i] % denominator), i))
    for i in ranked[:total - sum(values)]:
        values[i] += 1
    return values


def resize_purchase_lots(lots, old_face, new_face, new_cost):
    from .funds import MONEY, encoded, scaled
    if not 0 <= new_face <= old_face or old_face <= 0:
        raise ConfirmationError('INVALID_LOT_ALLOCATION')
    faces = _allocate(new_face, [scaled(item['face_amount'], MONEY) for item in lots])
    weights = [scaled(item['total_cost'], MONEY) if face else 0 for item, face in zip(lots, faces)]
    costs = _allocate(new_cost, weights if sum(weights) else faces)
    return [dict(settlement_date=item['settlement_date'], face_amount=encoded(face, MONEY), total_cost=encoded(cost, MONEY))
            for item, face, cost in zip(lots, faces, costs)]


def _bond_settlement_lots(day, kind, old, new, amount, lots):
    from .funds import MONEY, encoded

    if kind == 'BUY':
        old_face = old['quantity'] if old else 0
        if old_face and lots is None:
            lots = [dict(settlement_date=None, face_amount=encoded(old_face, MONEY),
                         total_cost=encoded(old['cost'], MONEY))]
        return [*(lots or []), dict(settlement_date=day,
            face_amount=encoded(new['quantity'] - old_face, MONEY), total_cost=encoded(amount, MONEY))]
    if lots is not None and kind in ('SELL', 'REDEMPTION'):
        return resize_purchase_lots(lots, old['quantity'], new['quantity'], new['cost'])
    return lots


def settlement_effect(old, new, kind, amount):
    """One confirmed delta; actual all-in payment/receipt is authoritative."""
    old = _fact(old) if old is not None else {'quantity': 0, 'cost': 0}
    new = _fact(new)
    if kind not in KINDS or type(amount) is not int or not 0 < amount <= INT64_MAX:
        raise ConfirmationError('INVALID_SETTLEMENT_AMOUNT_OR_KIND')
    delta = new['quantity'] - old['quantity']
    removed = realized = interest = 0
    if kind == 'BUY':
        if delta <= 0 or new['cost'] != old['cost'] + amount:
            raise ConfirmationError('BUY_QUANTITY_OR_COST_MISMATCH')
    elif kind in ('SELL', 'REDEMPTION'):
        if delta >= 0 or not old['quantity']:
            raise ConfirmationError('SELL_QUANTITY_MISMATCH')
        if new['cost'] != remaining_cost(old['cost'], old['quantity'], new['quantity']):
            raise ConfirmationError('PROPORTIONAL_COST_MISMATCH')
        removed = old['cost'] - new['cost']
        realized = amount - removed
    else:
        if old != new or not old['quantity']:
            raise ConfirmationError('COUPON_MUST_NOT_CHANGE_HOLDING')
        interest = amount
    return dict(kind=kind, amount_minor=amount, cash_delta_minor=-amount if kind == 'BUY' else amount,
        quantity_delta=delta, removed_cost_minor=removed, realized_pl_minor=realized, interest_minor=interest)


def normalize_settlement(value):
    from .funds import exact_keys, MONEY, number, scaled
    exact_keys(value, ('kind', 'amount'))
    if value['kind'] not in KINDS:
        raise ConfirmationError('INVALID_SETTLEMENT_KIND')
    amount = number(value['amount'], MONEY)
    if scaled(amount, MONEY) <= 0:
        raise ConfirmationError('INVALID_SETTLEMENT_AMOUNT_OR_KIND')
    return dict(kind=value['kind'], amount=amount)


def public_effect(effect):
    from decimal import Decimal
    def amount(value):
        text = format(Decimal(value) / 100, 'f')
        return text.rstrip('0').rstrip('.') if '.' in text else text
    result = {key.removesuffix('_minor'): amount(effect[key]) for key in (
        'amount_minor', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor', 'cash_before_minor', 'cash_after_minor') if key in effect}
    return dict(kind=effect['kind'], quantity_delta=str(effect['quantity_delta']), **result)


def build_candidate(value, actor):
    """Build quantities and proportional costs on server; preview still signs it."""
    from uuid import uuid4
    from .confirmation import current_revision
    from .funds import MONEY, UNITS, business_date, encoded, exact_keys, number, scaled, uuid_text
    from .bonds import ORIGINAL_UNITS
    from .models import Holding, HoldingRevision, BondHolding, BondHoldingRevision, DCAPlan, DCAPlanRevision
    exact_keys(value, ('module', 'holding_id', 'instrument_code', 'bucket', 'kind', 'quantity', 'amount', 'as_of', 'base_generation'))
    module, kind = value['module'], value['kind']
    if module not in ('equity', 'gold', 'bond') or kind not in KINDS:
        raise ConfirmationError('INVALID_SETTLEMENT_MODULE_OR_KIND')
    day = business_date(value['as_of'])
    _actual_settlement_day(day)
    amount = scaled(number(value['amount'], MONEY), MONEY)
    units = scaled(number(value['quantity'], ORIGINAL_UNITS if module == 'bond' else UNITS), ORIGINAL_UNITS if module == 'bond' else UNITS)
    if module == 'bond' and units % 100:
        raise ConfirmationError('BOND_FACE_MINOR_PRECISION')
    size = units // 100 if module == 'bond' else units
    model, revisions = (BondHolding, BondHoldingRevision) if module == 'bond' else (Holding, HoldingRevision)
    holding = old = None
    bases = {}
    if value['holding_id'] is not None:
        identity = uuid_text(value['holding_id'])
        holding = model.objects.filter(pk=identity, owner=actor, **({} if module == 'bond' else {'module': module})).first()
        old = current_revision(holding, revisions, 'holding') if holding and holding.archived_at is None else None
        if old is None or old.as_of_date.isoformat() > day:
            raise ConfirmationError('HOLDING_UNAVAILABLE_FOR_SETTLEMENT', 409)
        if value['instrument_code'] is not None or value['bucket'] is not None:
            raise ConfirmationError('EXISTING_SETTLEMENT_IDENTITY_FIXED')
        plan = DCAPlan.objects.filter(holding=holding).first() if module != 'bond' else None
        dca = current_revision(plan, DCAPlanRevision, 'plan') if plan else None
        bases[identity] = dict(holding_revision=str(old.pk), dca_revision=str(dca.pk) if dca else None)
    else:
        if kind != 'BUY':
            raise ConfirmationError('EXISTING_HOLDING_REQUIRED')
        identity = str(uuid4())
    prior = _fact(fact_from_revision(old)) if old else dict(quantity=0, cost=0)
    if kind == 'COUPON':
        if size:
            raise ConfirmationError('COUPON_QUANTITY_MUST_BE_ZERO')
        new_quantity, cost = prior['quantity'], prior['cost']
    elif kind == 'BUY':
        new_quantity, cost = prior['quantity'] + size, prior['cost'] + amount
    else:
        new_quantity = prior['quantity'] - size
        if new_quantity < 0 or not prior['quantity']:
            raise ConfirmationError('SELL_EXCEEDS_HOLDING')
        cost = remaining_cost(prior['cost'], prior['quantity'], new_quantity)
    settlement_effect(prior if old else None, dict(quantity=new_quantity, cost=cost), kind, amount)
    change = dict(operation='REVISE' if old else 'CREATE', holding_id=identity, total_cost=encoded(cost, MONEY))
    if module == 'bond':
        change['quantity'] = dict(basis='DIRECT_FACE_AMOUNT', face_amount=encoded(new_quantity, MONEY))
        lots = _bond_settlement_lots(day, kind, prior, dict(quantity=new_quantity, cost=cost), amount,
                                    old.purchase_lots if old else None)
        if lots is not None:
            change['purchase_lots'] = lots
        if not old:
            change['bond_code'] = value['instrument_code']
    else:
        change.update(units=encoded(new_quantity, UNITS), in_transit={'kind': 'NONE'})
        if not old:
            change.update(fund_code=value['instrument_code'], bucket=value['bucket'])
    return dict(schema_version=1, module=module, period=day[:7], as_of=day, changes=[change], carry_forward=[], dca_changes=[],
        cash_settlement=dict(kind=kind, amount=encoded(amount, MONEY))), bases


def fact_from_revision(revision):
    return dict(quantity=revision.face_amount_minor if hasattr(revision, 'face_amount_minor') else revision.units_scaled,
                cost=revision.total_cost_minor)


def validate_settlement(candidate, summary, actor, *, check_cash):
    from .cashflow import project_cashflow, snapshot_cashflow
    from .funds import MONEY, UNITS, scaled
    day = _actual_settlement_day(candidate['as_of'])
    change = summary['holdings'][0]
    if change['operation'] not in ('CREATE', 'REVISE'):
        raise ConfirmationError('INVALID_SETTLEMENT_OPERATION')
    old, new = change['old'], change['new']
    is_bond = candidate['module'] == 'bond'
    kind = candidate['cash_settlement']['kind']
    if kind in ('COUPON', 'REDEMPTION') and not is_bond:
        raise ConfirmationError('BOND_SETTLEMENT_REQUIRED')
    def fact(value):
        if value is None:
            return None
        if not is_bond and value['in_transit']['kind'] != 'NONE':
            raise ConfirmationError('SETTLEMENT_PENDING_POSITION')
        return dict(quantity=scaled(value['quantity']['face_amount'], MONEY) if is_bond else scaled(value['units'], UNITS),
                    cost=scaled(value['total_cost'], MONEY))
    before, after = fact(old), fact(new)
    amount = scaled(candidate['cash_settlement']['amount'], MONEY)
    effect = settlement_effect(before, after, kind, amount)
    if is_bond:
        expected = _bond_settlement_lots(day.isoformat(), kind, before, after, amount,
                                         old.get('purchase_lots') if old else None)
        if new.get('purchase_lots') != expected:
            raise ConfirmationError('SETTLEMENT_BOND_LOTS_MISMATCH')
    if check_cash:
        snapshot = snapshot_cashflow(actor.pk, date.max)
        if snapshot['events'] and snapshot['events'][-1]['as_of_date'] > candidate['as_of']:
            raise ConfirmationError('CASHFLOW_DATE_BEFORE_LATEST', 409)
        projection = project_cashflow(snapshot, day)
        if projection['state'] != 'READY':
            raise ConfirmationError('CASH_BASELINE_UNSET', 409)
        if not is_bond and projection['pending_simulation_ids']:
            from .models import DCAPlan
            plan_ids = [row['plan_id'] for row in snapshot['events'] if row['id'] in projection['pending_simulation_ids']]
            if DCAPlan.objects.filter(pk__in=plan_ids, module=candidate['module'], fund__fund_code=new['fund_code']).exists():
                raise ConfirmationError('CASH_PENDING_RECONCILIATION_REQUIRED', 409)
        if projection['balance'] * 100 + effect['cash_delta_minor'] < 0:
            raise ConfirmationError('INSUFFICIENT_SETTLEMENT_CASH', 409)
        if projection['balance'] * 100 + effect['cash_delta_minor'] > INT64_MAX:
            raise ConfirmationError('SETTLEMENT_CASH_RANGE', 409)
        effect.update(cash_before_minor=int(projection['balance'] * 100),
                      cash_after_minor=int(projection['balance'] * 100) + effect['cash_delta_minor'])
    return effect


def write_settlement(confirmation, revision, effect):
    from .models import CashflowEvent, InvestmentSettlement
    from .funds import digest
    from pam.core.audit import AuditChange
    from pam.core.models import CoreAudit
    from pam.core.references import EntityRef, RevisionRef
    from pam.core.transactions import require_short_write_transaction
    require_short_write_transaction()
    event = CashflowEvent.objects.create(owner=confirmation.owner,
        kind=CASH_KINDS[KINDS.index(effect['kind'])], as_of_date=confirmation.as_of_date,
        amount_minor=effect['amount_minor'], label='投资结算', actual_revision_id=revision.pk,
        published_generation=confirmation.published_generation, created_at=confirmation.confirmed_at,
        idempotency_key='investment:' + str(confirmation.pk), request_hash=digest(dict(confirmation=str(confirmation.pk), effect=effect)))
    row = InvestmentSettlement.objects.create(owner=confirmation.owner, confirmation=confirmation, cash_event=event,
        **({'bond_revision': revision} if confirmation.module == 'bond' else {'fund_revision': revision}),
        **{key: effect[key] for key in ('kind', 'amount_minor', 'quantity_delta', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor')},
        created_at=confirmation.confirmed_at)
    change = AuditChange(EntityRef('cashflow_event', event.pk), None,
        RevisionRef('cashflow_event_revision', event.pk, 1), event.created_at, 'CREATE')
    CoreAudit.objects.create(actor=confirmation.owner, created_at=event.created_at, schema_version=1,
        payload=change.canonical_json(), content_hash=change.content_hash)
    return row
