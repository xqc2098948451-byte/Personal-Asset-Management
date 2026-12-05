"""Exact investment settlement, separate from manual balance corrections."""
from datetime import date
from pam.core.clock import business_date

from pam.core.values import INT64_MAX, utc_now
from .errors import ConfirmationError, date_conflict

KINDS = ('BUY', 'SELL', 'COUPON', 'REDEMPTION')
CASH_KINDS = ('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION')
TRADE_COMPANION_KEY_PREFIXES = ('close-cash:', 'close-archive:', 'reduce-cash:', 'buy-cash:')


def _actual_settlement_day(value):
    day = date.fromisoformat(value)
    today = business_date(utc_now())
    if day > today:
        raise date_conflict(today, day, code='SETTLEMENT_DATE_IN_FUTURE', status=400)
    return day


def abandonment_proof(owner, preview_id, content_hash, base_generation):
    from .challenge import token

    return token(dict(owner=owner.pk, preview_id=preview_id, content_hash=content_hash,
                      base_generation=base_generation), 'investment-abandon-v1')


def abandon_investment(owner,preview_id,content_hash,base_generation,proof_token=None):
    """Serialize with the original writer; either prove success or fence it forever."""
    from uuid import UUID
    import hmac
    import re
    from pam.authentication import managed_accounts
    from pam.authentication.owner import is_owner
    from .models import InvestmentResolution, AccountConfirmation, DatedFundCheck
    from pam.core.transactions import run_short_write,read_generation,bump_generation
    try:identity=UUID(preview_id)
    except (ValueError,TypeError,AttributeError):raise ConfirmationError() from None
    if (str(identity)!=preview_id or type(content_hash) is not str or not re.fullmatch(r'[0-9a-f]{64}',content_hash)
            or type(base_generation) is not int or not 0<=base_generation<INT64_MAX):raise ConfirmationError()
    formal = managed_accounts.enabled()
    if formal and (not isinstance(proof_token, str) or len(proof_token) > 2048 or not proof_token.isascii()
                   or not hmac.compare_digest(proof_token, abandonment_proof(
                       owner, preview_id, content_hash, base_generation))):
        raise ConfirmationError('INVALID_PREVIEW', 409)
    def proof(row,lookup):return dict(id=str(row.pk),lookup=lookup,preview_id=str(row.preview_id),content_hash=row.content_hash)
    def mutate():
        if formal and not is_owner(owner):
            raise ConfirmationError('OWNER_REQUIRED', 403)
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
        if base_generation > current:
            raise ConfirmationError('STALE_GENERATION', 409, details={
                'field': 'base_generation', 'submitted_generation': base_generation, 'current_generation': current,
            })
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
        raise ConfirmationError('INVALID_SETTLEMENT_AMOUNT_OR_KIND', details={
            'field': 'kind' if kind not in KINDS else 'amount',
        })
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
    from .funds import exact_keys, MONEY, number, scaled, uuid_text
    destination_key = next((key for key in ('close_to', 'reduce_to', 'buy_from') if isinstance(value, dict) and key in value), None)
    keys = ('kind', 'amount')
    exact_keys(value, (*keys, destination_key) if destination_key else keys)
    if value['kind'] not in KINDS:
        raise ConfirmationError('INVALID_SETTLEMENT_KIND', details={'field': 'kind'})
    amount = number(value['amount'], MONEY, field='amount')
    if scaled(amount, MONEY) <= 0:
        raise ConfirmationError('INVALID_SETTLEMENT_AMOUNT_OR_KIND', details={'field': 'amount'})
    result = dict(kind=value['kind'], amount=amount)
    if destination_key:
        expected_kind = 'BUY' if destination_key == 'buy_from' else 'SELL'
        if value['kind'] != expected_kind:
            raise ConfirmationError({'close_to': 'INVALID_FULL_CLOSE', 'reduce_to': 'INVALID_REDUCTION',
                'buy_from': 'INVALID_PURCHASE_SOURCE'}[destination_key])
        destination = value[destination_key]
        exact_keys(destination, ('position_id', 'revision_id'))
        result[destination_key] = {key: uuid_text(destination[key]) for key in ('position_id', 'revision_id')}
    return result


def _money_text(value):
    from decimal import Decimal
    text = format(Decimal(value) / 100, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def public_effect(effect):
    result = {key.removesuffix('_minor'): _money_text(effect[key]) for key in (
        'amount_minor', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor', 'cash_before_minor', 'cash_after_minor') if key in effect}
    for key in ('close_to', 'reduce_to', 'buy_from'):
        if target := effect.get(key):
            result[key] = dict(position_id=target['position_id'], revision_id=target['revision_id'], name=target['name'],
                cash_before=_money_text(target['cash_before_minor']), cash_after=_money_text(target['cash_after_minor']))
    return dict(kind=effect['kind'], quantity_delta=str(effect['quantity_delta']), **result)


def build_candidate(value, actor):
    """Build quantities and proportional costs on server; preview still signs it."""
    from uuid import uuid4
    from .confirmation import current_revision
    from .funds import MONEY, UNITS, business_date, encoded, exact_keys, number, scaled, uuid_text
    from .bonds import ORIGINAL_UNITS
    from .cash import settlement_cash_revision
    from .models import Holding, HoldingRevision, BondHolding, BondHoldingRevision, DCAPlan, DCAPlanRevision
    requested_kind = value.get('kind') if isinstance(value, dict) else None
    close, reduction = requested_kind == 'CLOSE', requested_kind == 'REDUCE'
    keys = ('module', 'holding_id', 'instrument_code', 'bucket', 'kind', 'quantity', 'amount', 'as_of', 'base_generation')
    cash_field = close or reduction or (requested_kind == 'BUY' and 'cash_position_id' in value)
    exact_keys(value, (*keys, 'cash_position_id') if cash_field else keys)
    module, kind = value['module'], value['kind']
    if module not in ('equity', 'gold', 'bond') or (not (close or reduction) and kind not in KINDS):
        raise ConfirmationError('INVALID_SETTLEMENT_MODULE_OR_KIND', details={
            'field': 'module' if module not in ('equity', 'gold', 'bond') else 'kind',
        })
    day = business_date(value['as_of'], field='as_of')
    actual_day = _actual_settlement_day(day)
    amount = scaled(number(value['amount'], MONEY, field='amount'), MONEY)
    destination = None
    if close or reduction or value.get('cash_position_id') is not None:
        if (close or reduction) and (value['holding_id'] is None or (close and value['quantity'] is not None)):
            raise ConfirmationError('INVALID_FULL_CLOSE' if close else 'INVALID_REDUCTION')
        target = settlement_cash_revision(actor, uuid_text(value['cash_position_id'], field='cash_position_id'), actual_day)
        destination = dict(position_id=str(target.position_id), revision_id=str(target.pk))
        if close or reduction:
            kind = 'SELL'
    if not close:
        unit = ORIGINAL_UNITS if module == 'bond' else UNITS
        units = scaled(number(value['quantity'], unit, field='quantity'), unit)
        if module == 'bond' and units % 100:
            raise ConfirmationError('BOND_FACE_MINOR_PRECISION', details={'field': 'quantity', 'allowed_scale': 4})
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
    if close:
        size = prior['quantity']
    if reduction and not 0 < size < prior['quantity']:
        raise ConfirmationError('INVALID_REDUCTION_QUANTITY')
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
    settlement = dict(kind=kind, amount=encoded(amount, MONEY))
    if destination is not None:
        settlement['close_to' if close else 'reduce_to' if reduction else 'buy_from'] = destination
    return dict(schema_version=1, module=module, period=day[:7], as_of=day, changes=[change], carry_forward=[], dca_changes=[],
        cash_settlement=settlement), bases


def fact_from_revision(revision):
    return dict(quantity=revision.face_amount_minor if hasattr(revision, 'face_amount_minor') else revision.units_scaled,
                cost=revision.total_cost_minor)


def require_fund_archive_dependencies(holding, owner):
    from django.db.models import Exists, OuterRef
    from .confirmation import current_revision
    from .models import CashflowEvent, DCAPlan, DCAPlanRevision
    pending = CashflowEvent.objects.filter(owner=owner, kind='SIMULATED_INVESTMENT',
        plan__fund_id=holding.fund_id, plan__module=holding.module)
    if pending.filter(~Exists(CashflowEvent.objects.filter(simulation_id=OuterRef('pk')))).exists():
        raise ConfirmationError('HOLDING_PENDING_SETTLEMENT', 409)
    independent = DCAPlan.objects.filter(owner=owner, module=holding.module, fund_id=holding.fund_id,
        holding__isnull=True).first()
    if independent:
        current = current_revision(independent, DCAPlanRevision, 'plan')
        if current and current.active:
            raise ConfirmationError('HOLDING_ACTIVE_INDEPENDENT_PLAN', 409)


def validate_settlement(candidate, summary, actor, *, check_cash, holding_revision=None, plan_revision=None):
    from .cash import settlement_cash_revision
    from .cashflow import project_cashflow, snapshot_cashflow
    from .funds import MONEY, UNITS, scaled
    day = _actual_settlement_day(candidate['as_of'])
    change = summary['holdings'][0]
    if change['operation'] not in ('CREATE', 'REVISE'):
        raise ConfirmationError('INVALID_SETTLEMENT_OPERATION')
    old, new = change['old'], change['new']
    is_bond = candidate['module'] == 'bond'
    cash_settlement = candidate['cash_settlement']
    kind = cash_settlement['kind']
    close_to = cash_settlement.get('close_to')
    reduce_to = cash_settlement.get('reduce_to')
    buy_from = cash_settlement.get('buy_from')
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
    if kind == 'BUY' and holding_revision is not None and holding_revision.as_of_date > day:
        raise date_conflict(holding_revision.as_of_date, day)
    if close_to and (holding_revision is None or holding_revision.as_of_date > day
            or not before or not before['quantity'] or after['quantity'] or after['cost']):
        raise ConfirmationError('INVALID_FULL_CLOSE', 409)
    if reduce_to and (holding_revision is None or holding_revision.as_of_date > day
            or not before or not 0 < after['quantity'] < before['quantity']):
        raise ConfirmationError('INVALID_REDUCTION_QUANTITY', 409)
    amount = scaled(cash_settlement['amount'], MONEY)
    effect = settlement_effect(before, after, kind, amount)
    if is_bond:
        expected = _bond_settlement_lots(day.isoformat(), kind, before, after, amount,
                                         old.get('purchase_lots') if old else None)
        if new.get('purchase_lots') != expected:
            raise ConfirmationError('SETTLEMENT_BOND_LOTS_MISMATCH')
    if check_cash:
        snapshot = snapshot_cashflow(actor.pk, date.max)
        if snapshot['events'] and snapshot['events'][-1]['as_of_date'] > candidate['as_of']:
            raise date_conflict(snapshot['events'][-1]['as_of_date'], day)
        projection = project_cashflow(snapshot, day)
        if projection['state'] != 'READY':
            raise ConfirmationError('CASH_BASELINE_UNSET', 409)
        if kind == 'BUY' and not buy_from:
            from .models import CashPosition

            # Preserve signed BUY records for opening backfills in a legacy
            # cash-book-only ledger. The opening journal still posts a debit.
            opening = next(row for row in snapshot['events'] if row['kind'] == 'BASELINE')
            if (opening['as_of_date'] != day.isoformat() or day >= business_date(utc_now())
                    or CashPosition.objects.filter(owner=actor).exists()):
                raise ConfirmationError('HOLDING_FUNDING_SOURCE_REQUIRED', details={'field': 'cash_position_id'})
        if not is_bond and not close_to and projection['pending_simulation_ids']:
            from .models import DCAPlan
            plan_ids = [row['plan_id'] for row in snapshot['events'] if row['id'] in projection['pending_simulation_ids']]
            if DCAPlan.objects.filter(pk__in=plan_ids, module=candidate['module'], fund__fund_code=new['fund_code']).exists():
                raise ConfirmationError('CASH_PENDING_RECONCILIATION_REQUIRED', 409)
        if projection['balance'] * 100 + effect['cash_delta_minor'] < 0:
            raise ConfirmationError('INSUFFICIENT_SETTLEMENT_CASH', 409, details={
                'field': 'amount', 'balance_scope': 'cash_book',
            })
        if projection['balance'] * 100 + effect['cash_delta_minor'] > INT64_MAX:
            raise ConfirmationError('SETTLEMENT_CASH_RANGE', 409)
        effect.update(cash_before_minor=int(projection['balance'] * 100),
                      cash_after_minor=int(projection['balance'] * 100) + effect['cash_delta_minor'])
        destination = close_to or reduce_to or buy_from
        if destination:
            if close_to and not is_bond:
                require_fund_archive_dependencies(holding_revision.holding, actor)
                if plan_revision and not plan_revision.removed and plan_revision.as_of_date > day:
                    raise ConfirmationError('DCA_DATE_BEFORE_CURRENT', 409)
            target = settlement_cash_revision(actor, destination['position_id'], day, destination['revision_id'])
            balance = target.amount_minor + effect['cash_delta_minor']
            if buy_from:
                from .dca_deduction import cash_available_minor
                if amount > cash_available_minor(target, day):
                    raise ConfirmationError('INSUFFICIENT_SETTLEMENT_CASH', 409, details={
                        'field': 'amount', 'balance_scope': 'cash_account',
                    })
            if balance > INT64_MAX:
                raise ConfirmationError('SETTLEMENT_CASH_RANGE', 409)
            effect['close_to' if close_to else 'reduce_to' if reduce_to else 'buy_from'] = dict(
                **destination, name=target.storage_label or '未命名存放位置',
                cash_before_minor=target.amount_minor, cash_after_minor=balance)
    return effect


def _trade_companion(trade, *, module, purpose, key, generation, facts):
    from uuid import uuid4
    from .funds import digest
    from .models import AccountConfirmation
    return AccountConfirmation.objects.create(owner=trade.owner, module=module, period=trade.period,
        as_of_date=trade.as_of_date, confirmed_at=trade.confirmed_at, source_kind='USER_MANUAL',
        content_hash=digest(dict(sale_confirmation=str(trade.pk), **facts)), preview_id=uuid4(),
        idempotency_key=f'{key}:{trade.pk}', request_hash=trade.request_hash,
        published_generation=generation, purpose=purpose)


def _write_trade_cash(confirmation, target, challenge, *, key):
    from pam.core.transactions import bump_generation
    from .cash import write_settled_balance
    from .confirmation import MANUAL
    from .funds import MONEY, encoded
    from .models import CashPositionRevision

    previous = CashPositionRevision.objects.select_related('position').get(pk=target['revision_id'])
    amount = target['cash_after_minor']
    cash_confirmation = _trade_companion(confirmation, module='cash', purpose=MANUAL, key=key,
        generation=bump_generation(confirmation.published_generation), facts=dict(position_id=str(previous.position_id),
            previous_revision=str(previous.pk), balance_minor=amount))
    return write_settled_balance(previous, encoded(amount, MONEY), cash_confirmation, challenge=challenge)


def _write_close_archive(confirmation, sold, plan_revision, challenge):
    from pam.core.audit import record_audit
    from pam.core.transactions import bump_generation
    from . import bonds
    from .confirmation import ARCHIVE, _write_dca, _write_holding, dca_fact, holding_fact
    from .models import BondHolding, Holding

    holding = sold.holding
    archived = _trade_companion(confirmation, module=confirmation.module, purpose=ARCHIVE, key='close-archive',
        generation=bump_generation(confirmation.published_generation + 1), facts=dict(holding_id=str(holding.pk),
            previous_revision=str(sold.pk)))
    if confirmation.module == 'bond':
        revision = bonds.write_revision(holding, sold, bonds.holding_fact(sold), archived, 'ARCHIVE')
        model = BondHolding
    else:
        revision = _write_holding(holding, sold, holding_fact(sold), archived, 'ARCHIVE')
        model = Holding
    record_audit(holding.reference, confirmation.owner, sold, revision, 'ARCHIVE',
        confirmation=archived.reference, challenge=challenge, timestamp=confirmation.confirmed_at)
    if plan_revision and not plan_revision.removed:
        plan = plan_revision.plan
        new_plan = _write_dca(plan, plan_revision, {**dca_fact(plan_revision), 'active': False, 'removed': True}, archived)
        record_audit(plan.reference, confirmation.owner, plan_revision, new_plan, 'ARCHIVE',
            confirmation=archived.reference, challenge=challenge, timestamp=confirmation.confirmed_at)
    if model.objects.filter(pk=holding.pk, archived_at__isnull=True).update(archived_at=archived.confirmed_at) != 1:
        raise ConfirmationError('STALE_REVISION', 409, details={'field': 'holding_id'})
    holding.archived_at = archived.confirmed_at


def cash_account_receipt(row):
    if row.cash_position_revision_id is None:
        return {}
    cash = row.cash_position_revision
    sold = row.bond_revision if row.bond_revision_id else row.fund_revision
    receipt = dict(cash_position_id=str(cash.position_id), cash_revision_id=str(cash.pk),
        cash_before=_money_text(cash.previous_revision.amount_minor), cash_after=_money_text(cash.amount_minor))
    if row.kind == 'BUY':
        return {'purchase_debit': receipt}
    if fact_from_revision(sold)['quantity'] > 0:
        return {'reduction': receipt}
    archive = sold.holding.revisions.get(previous_revision=sold, operation='ARCHIVE')
    return {'full_close': dict(receipt, archive_revision_id=str(archive.pk))}


def write_settlement(confirmation, revision, effect, *, plan_revision=None, challenge=None):
    from .models import CashflowEvent, InvestmentSettlement
    from .funds import digest
    from .cashflow import audit_cashflow
    from pam.core.transactions import require_short_write_transaction
    require_short_write_transaction()
    close_to = effect.get('close_to')
    event = CashflowEvent.objects.create(owner=confirmation.owner,
        kind=CASH_KINDS[KINDS.index(effect['kind'])], as_of_date=confirmation.as_of_date,
        amount_minor=effect['amount_minor'], label='投资结算', actual_revision_id=revision.pk,
        published_generation=confirmation.published_generation, created_at=confirmation.confirmed_at,
        idempotency_key='investment:' + str(confirmation.pk), request_hash=digest(dict(confirmation=str(confirmation.pk), effect=effect)))
    cash_revision = None
    if destination := close_to or effect.get('reduce_to') or effect.get('buy_from'):
        key = 'buy-cash' if effect['kind'] == 'BUY' else 'close-cash' if close_to else 'reduce-cash'
        cash_revision = _write_trade_cash(confirmation, destination, challenge, key=key)
    if close_to:
        _write_close_archive(confirmation, revision, plan_revision, challenge)
    row = InvestmentSettlement.objects.create(owner=confirmation.owner, confirmation=confirmation, cash_event=event,
        **({'bond_revision': revision} if confirmation.module == 'bond' else {'fund_revision': revision}),
        cash_position_revision=cash_revision,
        **{key: effect[key] for key in ('kind', 'amount_minor', 'quantity_delta', 'removed_cost_minor', 'realized_pl_minor', 'interest_minor')},
        created_at=confirmation.confirmed_at)
    audit_cashflow(event)
    return row
