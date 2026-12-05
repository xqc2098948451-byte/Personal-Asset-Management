"""UDR-015 append-only cash book, distinct from actual holding revisions.

Reads consume an explicitly captured event vector. No clock, collection or writes
occur while projecting it. All monetary inputs are exact CNY minor units.
"""
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
import re
from uuid import UUID, uuid4
from pam.core.clock import business_date as shanghai_date

from pam.core.values import INT64_MAX, utc_now
from pam.calculation.context import arithmetic

SCHEMA = 'cashflow-v1'
KINDS = ('BASELINE', 'INCOME', 'EXPENSE', 'BALANCE_CHECK', 'SALARY',
         'SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN', 'SIMULATED_INVESTMENT', 'RECONCILE_INVESTMENT', 'CANCEL_SIMULATION',
         'INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION')
MAX_EVENTS = 10000


class CashflowTransitionError(ValueError):
    def __init__(self, message, **details):
        self.details = details
        super().__init__(message)


def project_cashflow(snapshot, valuation_date):
    """Replay retained facts once; missing facts remain None, never invented zero."""
    with arithmetic():
        return _project_cashflow(snapshot, valuation_date)


def _project_cashflow(snapshot, valuation_date):
    if type(valuation_date) is not date or snapshot.get('schema_version') != SCHEMA:
        raise ValueError('Explicit cashflow schema and valuation date required.')
    events = snapshot['events']
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise ValueError('Bounded cashflow vector required.')
    balance = income = expense = None
    last_check = check_available = None
    plans = {}
    pending, reconciled, actual, seen, simulation_dates = {}, set(), [], set(), set()
    previous_date, previous_generation = None, 0
    accrued_sources = set()
    fields = {'id', 'kind', 'as_of_date', 'amount_minor', 'label', 'simulation_id',
              'actual_revision_id', 'plan_id', 'plan_revision_id', 'generation'}
    for row in events:
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError('Explicit cashflow event schema required.')
        for field in ('id', 'simulation_id', 'actual_revision_id', 'plan_id', 'plan_revision_id'):
            identity = row[field]
            if identity is None and field != 'id':
                continue
            try:
                parsed = UUID(identity) if isinstance(identity, str) else None
                if parsed is None or not parsed.int or str(parsed) != identity:
                    raise ValueError()
            except (ValueError, TypeError, AttributeError):
                raise ValueError('Invalid cashflow identity.') from None
        if type(row['generation']) is not int or not previous_generation < row['generation'] <= INT64_MAX:
            raise ValueError('Cashflow generation must advance.')
        previous_generation = row['generation']
        business_date = date.fromisoformat(row['as_of_date'])
        if business_date > valuation_date:
            continue
        if previous_date is not None and business_date < previous_date:
            raise ValueError('Cashflow dates must be monotonic.')
        previous_date = business_date
        if row['id'] in seen:
            raise ValueError('Cashflow identity already reconciled or recorded.')
        seen.add(row['id'])
        kind, minor = row['kind'], row['amount_minor']
        if kind not in KINDS or type(minor) is not int or not 0 <= minor <= INT64_MAX:
            raise ValueError('Invalid exact cashflow event.')
        value = Decimal(minor) / 100
        if kind in ('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION'):
            if not row['actual_revision_id'] or row['actual_revision_id'] in actual or row['plan_id'] or row['simulation_id']:
                raise ValueError('Unique confirmed investment revision required.')
            actual.append(row['actual_revision_id'])
        this_month = business_date.strftime('%Y-%m') == valuation_date.strftime('%Y-%m')
        if kind in ('SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN'):
            if minor <= 0 or not row.get('plan_id') or not row.get('plan_revision_id'):
                raise ValueError('Positive simulation plan required.')
            plans[row['plan_id']] = {'amount': value, 'as_of_date': row['as_of_date'],
                'plan_id': row['plan_id'], 'plan_revision_id': row['plan_revision_id'],
                'enabled': kind == 'SIMULATION_PLAN'}
            continue
        if kind == 'BASELINE':
            if balance is not None:
                raise ValueError('Baseline already configured; use a balance check.')
            balance = value
            continue
        if balance is None:
            if kind == 'SALARY':
                raise CashflowTransitionError('Cash baseline is unset.',
                    reason='SALARY_BASELINE_REQUIRED', period=row['as_of_date'][:7], submitted_date=row['as_of_date'])
            raise ValueError('Cash baseline is unset.')
        if kind == 'BALANCE_CHECK':
            if set(pending) - reconciled:
                raise ValueError('Resolve each pending simulation before a balance check.')
            last_check = {'as_of_date': row['as_of_date'], 'actual': value,
                          'simulated': balance, 'difference': value - balance}
            balance, check_available = value, row['as_of_date']
        elif kind in ('INCOME', 'SALARY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION'):
            if kind == 'SALARY':
                if check_available != row['as_of_date']:
                    raise CashflowTransitionError('An unused same-day pre-salary balance check is required.',
                        reason='SALARY_BASELINE_REQUIRED', period=row['as_of_date'][:7], submitted_date=row['as_of_date'])
                check_available = None
            balance += value
            if this_month:
                income = (income or Decimal(0)) + value
        elif kind in ('EXPENSE', 'SIMULATED_INVESTMENT', 'INVESTMENT_BUY'):
            if kind == 'SIMULATED_INVESTMENT':
                plan = plans.get(row.get('plan_id'))
                if plan is None or not plan['enabled'] or not row.get('plan_revision_id') or minor <= 0:
                    raise ValueError('Simulation plan is unset or disabled.')
                from .dca_schedule import source_dates
                sources = source_dates(row['label'], minor)
                if sources:
                    for revision, original_day, original_minor in sources:
                        identity = (row['plan_id'], original_day)
                        if original_day > row['as_of_date'] or identity in accrued_sources:
                            raise ValueError('DCA natural date already consumed or future.')
                        accrued_sources.add(identity)
                if plan['plan_revision_id'] != row['plan_revision_id'] or (sources is None and plan['amount'] != value):
                    raise ValueError('Simulation plan revision or amount requires explicit reenable.')
                simulation_date = (row['plan_id'], row['as_of_date'])
                if simulation_date in simulation_dates:
                    raise ValueError('Simulation already recorded for this date.')
                simulation_dates.add(simulation_date)
                pending[row['id']] = row
            if value > balance:
                raise CashflowTransitionError('Cash deduction exceeds the available book balance.',
                    reason='INSUFFICIENT_SETTLEMENT_CASH', field='amount', balance_scope='cash_book')
            balance -= value
            if this_month:
                expense = (expense or Decimal(0)) + value
        elif kind in ('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION'):
            identity = row['simulation_id']
            if identity in reconciled:
                raise ValueError('Simulation already reconciled.')
            if (identity not in pending or pending[identity]['amount_minor'] != minor
                    or pending[identity]['plan_id'] != row['plan_id']
                    or kind == 'RECONCILE_INVESTMENT' and not row['actual_revision_id']):
                raise ValueError('Matching simulation and confirmed actual revision required.')
            if kind == 'RECONCILE_INVESTMENT' and row['actual_revision_id'] in actual:
                raise ValueError('Actual revision already reconciled.')
            reconciled.add(identity)
            if kind == 'RECONCILE_INVESTMENT':
                actual.append(row['actual_revision_id'])
            else:
                balance += value
                if this_month:
                    expense = (expense or Decimal(0)) - value
        if balance < 0 or balance * 100 > INT64_MAX:
            raise ValueError('Cash balance exceeds exact minor-unit bounds.')
    configured = balance is not None
    pending_value = sum((Decimal(row['amount_minor']) / 100 for identity, row in pending.items()
                         if identity not in reconciled), Decimal(0)) if configured else None
    return {'schema_version': SCHEMA, 'state': 'READY' if configured else 'UNSET',
            'balance': balance, 'monthly_income': income, 'monthly_expense': expense,
            'pending_investment': pending_value, 'last_check': last_check, 'simulation_plan': None,
            'simulation_plans': list(plans.values()),
            'actual_revision_ids': actual,
            'pending_simulation_ids': [identity for identity in pending if identity not in reconciled],
            'missing_reasons': [] if configured else ['CASH_BASELINE_UNSET']}


def serialize_event(row):
    return {'id': str(row.pk), 'kind': row.kind, 'as_of_date': row.as_of_date.isoformat(),
            'amount_minor': row.amount_minor, 'label': row.label,
            'simulation_id': str(row.simulation_id) if row.simulation_id else None,
            'actual_revision_id': str(row.actual_revision_id) if row.actual_revision_id else None,
            'plan_id': str(row.plan_id) if row.plan_id else None,
            'plan_revision_id': str(row.plan_revision_id) if row.plan_revision_id else None,
            'generation': row.published_generation}


def snapshot_cashflow(owner_id, valuation_date, *, valuation_at=None):
    """Call inside the valuation capture's consistent transaction, never asset GET."""
    from .models import CashflowEvent
    selected = CashflowEvent.objects.filter(owner_id=owner_id, as_of_date__lte=valuation_date)
    if valuation_at is not None:
        from pam.core.values import require_utc
        require_utc(valuation_at)
        selected = selected.filter(created_at__lte=valuation_at)
    rows = list(selected.order_by('published_generation')[:MAX_EVENTS + 1])
    if len(rows) > MAX_EVENTS:
        raise ValueError('Cashflow capture exceeds its event bound.')
    return {'schema_version': SCHEMA, 'events': [serialize_event(row) for row in rows]}


def pending_actual_changes(snapshot, plans, accounts, lookup_revision):
    """Detect any unmatched actual change after a simulated transfer.

    Callers supply only their consistent capture or archive-local records. An
    unchanged later confirmation must not hide an earlier unassociated purchase.
    """
    closed = {row['simulation_id'] for row in snapshot['events']
              if row['kind'] in ('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION')}
    changed = set()
    for simulation in snapshot['events']:
        if simulation['kind'] != 'SIMULATED_INVESTMENT' or simulation['id'] in closed:
            continue
        plan = plans.get(simulation['plan_id'])
        if plan is None:
            changed.add(simulation['id'])
            continue
        for account in accounts:
            if (account['reference']['entity_type'] != 'holding_revision'
                    or account['entity']['fund_id'] != plan['fund_id']
                    or account['entity']['module'] != plan['module']):
                continue
            identity, seen = account['reference']['id'], set()
            for _ in range(1024):
                row = lookup_revision(identity)
                if row is None or identity in seen:
                    raise ValueError('CASH_PENDING_REVISION_CLOSURE_MISSING')
                seen.add(identity)
                if row['published_generation'] <= simulation['generation']:
                    break
                previous = lookup_revision(row['previous_revision_id']) if row['previous_revision_id'] else None
                if row['previous_revision_id'] and (previous is None
                        or previous['published_generation'] >= row['published_generation']):
                    raise ValueError('CASH_PENDING_REVISION_CLOSURE_MISSING')
                if previous is None or any(previous[key] != row[key] for key in ('units_scaled', 'total_cost_minor')):
                    changed.add(simulation['id'])
                    break
                identity = row['previous_revision_id']
            else:
                raise ValueError('CASHFLOW_RECONCILIATION_CHAIN_BOUND')
    return sorted(changed)


def record_cashflow(*, owner, value, write_guard=None):
    """Explicit owner command with durable idempotency and one generation CAS."""
    from .errors import ConfirmationError, date_conflict
    from .funds import KEY, MONEY, number, scaled, uuid_text
    from .models import CashflowEvent
    from pam.core.transactions import bump_generation, compare_generation, run_short_write
    from pam.authentication import managed_accounts
    from pam.authentication.owner import is_owner
    required = {'kind', 'as_of_date', 'amount', 'label', 'simulation_id',
                'actual_revision_id', 'plan_id', 'base_generation', 'idempotency_key'}
    if not isinstance(value, dict) or set(value) != required:
        raise ConfirmationError('INVALID_CASHFLOW_REQUEST')
    kind = value['kind']
    if kind in ('INVESTMENT_BUY', 'INVESTMENT_SELL', 'BOND_COUPON', 'BOND_REDEMPTION'):
        raise ConfirmationError('INVESTMENT_CONFIRMATION_REQUIRED')
    if kind not in KINDS:
        raise ConfirmationError('INVALID_CASHFLOW_REQUEST', details={'field': 'kind'})
    if type(value['base_generation']) is not int or not 0 <= value['base_generation'] <= INT64_MAX:
        raise ConfirmationError('INVALID_CASHFLOW_REQUEST', details={'field': 'base_generation'})
    try:
        business_date = date.fromisoformat(value['as_of_date'])
    except (ValueError, TypeError):
        raise ConfirmationError('INVALID_CASHFLOW_DATE', details={'field': 'as_of_date'}) from None
    if business_date.isoformat() != value['as_of_date']:
        raise ConfirmationError('INVALID_CASHFLOW_DATE', details={'field': 'as_of_date'})
    label = value['label']
    key = value['idempotency_key']
    if label is not None and (not isinstance(label, str) or len(label) > 160):
        raise ConfirmationError('INVALID_CASHFLOW_REQUEST', details={'field': 'label'})
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise ConfirmationError('INVALID_CASHFLOW_REQUEST', details={'field': 'idempotency_key'})
    amount = scaled(number(value['amount'], MONEY, field='amount'), MONEY) if value['amount'] is not None else None
    simulation = uuid_text(value['simulation_id'], field='simulation_id') if value['simulation_id'] is not None else None
    actual = uuid_text(value['actual_revision_id'], field='actual_revision_id') if value['actual_revision_id'] is not None else None
    plan_id = uuid_text(value['plan_id'], field='plan_id') if value['plan_id'] is not None else None
    plan_kind = kind in ('SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN', 'SIMULATED_INVESTMENT')
    if plan_kind != (plan_id is not None):
        raise ConfirmationError('CASH_SIMULATION_UNSET', 409)
    terminal = kind in ('RECONCILE_INVESTMENT', 'CANCEL_SIMULATION')
    if terminal != (simulation is not None) or (kind == 'RECONCILE_INVESTMENT') != (actual is not None):
        raise ConfirmationError('INVALID_CASHFLOW_RECONCILIATION')
    if (plan_kind or terminal) != (amount is None) or (amount == 0 and kind not in ('BASELINE', 'BALANCE_CHECK')):
        raise ConfirmationError('INVALID_CASHFLOW_AMOUNT', details={'field': 'amount'})
    canonical = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    request_hash = sha256(canonical.encode()).hexdigest()

    def save():
        if managed_accounts.enabled() and not is_owner(owner):
            raise ConfirmationError('OWNER_REQUIRED', 403)
        if write_guard is not None:
            write_guard()
        old = CashflowEvent.objects.filter(owner=owner, idempotency_key=key).first()
        if old:
            if old.request_hash != request_hash:
                raise ConfirmationError('IDEMPOTENCY_CONFLICT', 409)
            return serialize_event(old)
        if key.startswith('holding-funding:') or re.fullmatch(r'payment:[0-9a-f]{64}', key):
            raise ConfirmationError('INVALID_IDEMPOTENCY_KEY')
        today = shanghai_date(utc_now())
        if business_date > today:
            raise date_conflict(today, business_date, code='CASHFLOW_DATE_IN_FUTURE', status=400)
        compare_generation(value['base_generation'])
        snapshot = snapshot_cashflow(owner.pk, date.max)
        if snapshot['events'] and business_date < date.fromisoformat(snapshot['events'][-1]['as_of_date']):
            raise date_conflict(snapshot['events'][-1]['as_of_date'], business_date)
        if kind == 'SALARY':
            from .cashflow_settlement import require_uncredited_salary
            from .models import FinancialStateRevision
            state = FinancialStateRevision.objects.filter(owner=owner).order_by('-published_generation').first()
            if state and state.payload.get('salary_cash_position_id'):
                raise ConfirmationError('SALARY_ACCOUNT_COMMAND_REQUIRED', 409)
            require_uncredited_salary(owner, business_date)
        projected = project_cashflow(snapshot, business_date)
        if kind == 'BALANCE_CHECK' and projected['pending_simulation_ids']:
            raise ConfirmationError('CASH_PENDING_RECONCILIATION_REQUIRED', 409)
        event_amount = amount
        selected_plan = _require_dca_plan(owner, plan_id, business_date, require_active=kind != 'DISABLE_SIMULATION_PLAN') if plan_kind else None
        if selected_plan:
            event_amount = selected_plan.amount_minor
        if kind == 'SIMULATED_INVESTMENT':
            from .models import DCACashBinding
            if DCACashBinding.objects.filter(plan=selected_plan.plan, cash_position__owner=owner).exists():
                raise ConfirmationError('DCA_BOUND_CASH_AUTOMATIC_DEDUCTION', 409)
            if projected['state'] == 'UNSET' or not any(plan['plan_id'] == plan_id and plan['enabled']
                    and plan['plan_revision_id'] == str(selected_plan.pk)
                    and plan['amount'] == Decimal(selected_plan.amount_minor) / 100
                    for plan in projected['simulation_plans']):
                raise ConfirmationError('CASH_SIMULATION_UNSET', 409)
            from pam.market.announcement_checks import require_simulation
            _require_calendar(selected_plan.plan, business_date)
            from .dca_schedule import consumed_accrual_days, plan_histories, simulation_schedule, source_label
            history = plan_histories(owner.pk).get(plan_id)
            consumed = consumed_accrual_days(owner.pk, plan_id=plan_id, events=snapshot['events']).get(plan_id, set())
            schedule = simulation_schedule(history, snapshot['events'], business_date, consumed=consumed) if history else None
            applications = [r for r in (schedule or {}).get('applications', []) if r['date'] == business_date.isoformat()]
            if not applications and selected_plan.frequency_kind != 'DAILY' and schedule and schedule['state'] == 'READY':
                # Preserve the explicit one-off simulation command for existing
                # weekly/monthly plans; automated jobs still use their due dates.
                from .dca_purchase import purchase_quote
                quote=purchase_quote(format(Decimal(selected_plan.amount_minor)/100,'f'),selected_plan.purchase_terms)
                applications = [dict(amount_minor=selected_plan.amount_minor,quote=quote,origins=[dict(
                    revision_id=str(selected_plan.pk),date=business_date.isoformat(),amount_minor=selected_plan.amount_minor)])]
            if schedule is None or schedule['state'] != 'READY' or len(applications) != 1:
                raise ConfirmationError('DCA_SCHEDULE_REQUIRES_REVIEW', 409)
            application = applications[0]
            if consumed.intersection(origin['date'] for origin in application['origins']):
                raise ConfirmationError('DCA_ACCRUAL_ALREADY_CONSUMED', 409)
            if application['quote'] is None:
                raise ConfirmationError('DCA_FEE_REQUIRES_REVIEW', 409)
            require_simulation(owner.pk, selected_plan, business_date, utc_now())
            event_amount = application['amount_minor']
            try:
                event_label = source_label(application)
            except ValueError:
                raise ConfirmationError('DCA_SOURCE_REVIEW_REQUIRED', 409) from None
        if terminal:
            source = next((row for row in snapshot['events'] if row['id'] == simulation), None)
            if source is None or source['kind'] != 'SIMULATED_INVESTMENT':
                raise ConfirmationError('INVALID_CASHFLOW_RECONCILIATION')
            if kind == 'RECONCILE_INVESTMENT':
                _require_actual_revision(owner, actual, source, business_date)
            event_amount = source['amount_minor']
            from .models import DCAPlanRevision
            selected_plan = DCAPlanRevision.objects.get(pk=source['plan_revision_id'], plan__owner=owner)
        row = CashflowEvent(id=uuid4(), owner=owner, kind=kind, as_of_date=business_date,
            amount_minor=event_amount, label=event_label if kind == 'SIMULATED_INVESTMENT' else label, simulation_id=simulation, actual_revision_id=actual,
            plan=selected_plan.plan if selected_plan else None, plan_revision=selected_plan,
            idempotency_key=key, request_hash=request_hash,
            published_generation=value['base_generation'] + 1)
        try:
            project_cashflow({**snapshot, 'events': [*snapshot['events'], serialize_event(row)]}, business_date)
        except CashflowTransitionError as exc:
            raise ConfirmationError('INVALID_CASHFLOW_TRANSITION', 409, details=exc.details) from None
        except ValueError as exc:
            raise ConfirmationError('INVALID_CASHFLOW_TRANSITION', 409) from exc
        bump_generation(value['base_generation'])
        row.save()
        audit_cashflow(row)
        return serialize_event(row)
    return run_short_write(save, idempotent=True, max_attempts=3)


def audit_cashflow(row):
    from pam.core.audit import AuditChange, append_audit
    from pam.core.references import EntityRef, RevisionRef

    change = AuditChange(EntityRef('cashflow_event', row.pk), None,
        RevisionRef('cashflow_event_revision', row.pk, 1), row.created_at, 'CREATE')
    append_audit(row.owner, change)


def _require_dca_plan(owner, identity, business_date, *, require_active):
    from .models import DCAPlan, DCAPlanRevision
    from .confirmation import current_revision
    from .errors import ConfirmationError
    plan = DCAPlan.objects.select_related('fund', 'holding').filter(pk=identity, owner=owner).first()
    row = current_revision(plan, DCAPlanRevision, 'plan') if plan else None
    if (row is None or row.removed or row.amount_minor <= 0 or row.as_of_date > business_date
            or require_active and (not row.active or row.effective_date > business_date)
            or plan.holding_id and plan.holding.archived_at is not None):
        raise ConfirmationError('CASH_SIMULATION_PLAN_UNAVAILABLE', 409)
    return row


def _require_calendar(plan, business_date):
    from pam.market.trading_calendars import evaluate_dca_subscription
    from .errors import ConfirmationError
    result = evaluate_dca_subscription(plan.module, plan.fund.fund_code,
        plan.holding.bucket if plan.holding_id else None, business_date)
    if result.status != 'OPEN':
        raise ConfirmationError('CASH_SIMULATION_DATE_CLOSED' if result.status == 'CLOSED'
                                else 'CASH_SIMULATION_CALENDAR_UNSET', 409)


def _require_actual_revision(owner, identity, simulation, reconciliation_date):
    from .models import HoldingRevision, BondHoldingRevision
    from .errors import ConfirmationError
    for model in (HoldingRevision, BondHoldingRevision):
        row = model.objects.select_related('confirmation').filter(pk=identity, confirmation__owner=owner).first()
        if row is not None and date.fromisoformat(simulation['as_of_date']) <= row.as_of_date <= reconciliation_date:
            previous_cost = row.previous_revision.total_cost_minor if row.previous_revision_id else 0
            if (row.confirmation.published_generation > simulation['generation']
                    and row.total_cost_minor - previous_cost == simulation['amount_minor']):
                # A confirmed existing fund's cost increment must belong to the simulated plan.
                if simulation.get('plan_id'):
                    from .models import DCAPlan
                    plan = DCAPlan.objects.get(pk=simulation['plan_id'], owner=owner)
                    if not isinstance(row, HoldingRevision) or row.holding.fund_id != plan.fund_id or row.holding.module != plan.module:
                        continue
                return
    raise ConfirmationError('ACTUAL_INVESTMENT_CONFIRMATION_REQUIRED', 409)
