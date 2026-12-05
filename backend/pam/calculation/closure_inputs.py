"""UDR-015 captured cash facts and explicit missing configuration, without I/O."""
from datetime import date, time, timedelta
from zoneinfo import ZoneInfo
from uuid import UUID

from pam.accounts.cashflow import project_cashflow
from pam.core.references import RevisionRef
from .allocation import ValuedPosition
from .context import InputDate, Reason, make_metric

POLICY = 'UDR015_CALCULATION_CLOSURE_V1'
CASH_BRIDGE_POLICY = 'VALUATION_CASH_BRIDGE_V1'


def cash_bridge(snapshot, valuation_date, deductions, budget):
    projection = project_cashflow(snapshot, valuation_date)
    ledger = projection['balance']
    net = deductions.get('cash_book_net_minor', 0)
    absorbed = deductions.get('cash_book_absorbed_minor', 0)
    ledger_minor = None if ledger is None else int(ledger * 100)
    return dict(ledger_balance_minor=ledger_minor, bound_deduction_net_minor=net,
        balance_check_absorbed_minor=absorbed,
        available_minor=None if ledger_minor is None else ledger_minor - net + absorbed,
        in_transit_minor=int((projection['pending_investment'] or 0) * 100)
            + sum(fund['pending_minor'] for fund in deductions.get('funds', {}).values()),
        future_reserve_minor=(budget or {}).get('months', {}).get(valuation_date.isoformat()[:7], {}).get('remaining_minor'))


def closing_reference_current(business_date, valuation_at):
    from pam.market.trading_calendars import evaluate_calendar,get_calendar
    from pam.core.values import require_utc
    require_utc(valuation_at)
    local = valuation_at.astimezone(ZoneInfo('Asia/Shanghai'))
    calendar = get_calendar('cn_interbank_bond')
    if business_date is None or calendar is None or not calendar.coverage_start <= business_date <= local.date() <= calendar.coverage_end:
        return False
    if any(evaluate_calendar(calendar,business_date+timedelta(days=offset)).status=='UNKNOWN'
            for offset in range((local.date()-business_date).days+1)):
        return False
    expected = max((day for day in calendar.trading_dates if day < local.date()
        or day == local.date() and local.time() >= time(17,15)), default=None)
    return business_date == expected


def salary_received_in_cash_book(snapshot, valuation_date):
    """A later balance check can change available cash without erasing a receipt."""
    first_day = valuation_date.replace(day=1).isoformat()
    cutoff = valuation_date.isoformat()
    return any(event['kind'] == 'SALARY' and event['amount_minor'] > 0
               and first_day <= event['as_of_date'] <= cutoff for event in snapshot['events'])


NON_CASH_ANCHORS = ('SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN', 'RECONCILE_INVESTMENT', 'SIMULATED_INVESTMENT')
CASHFLOW_TAIL = 64


def cashflow_checkpoint(snapshot, *, tail_count=None):
    from .models import json_text
    from .context import digest
    events = snapshot['events']
    variable_tail = tail_count is not None
    if not variable_tail:
        tail_count = CASHFLOW_TAIL
    if type(tail_count) is not int or not 0 <= tail_count <= CASHFLOW_TAIL:
        raise ValueError('Invalid cashflow checkpoint tail')
    if len(events) <= tail_count:
        return None
    prefix = events[:len(events) - tail_count]
    cutoff = prefix[-1]['as_of_date']
    state = project_cashflow({'schema_version': snapshot['schema_version'], 'events': prefix}, date.fromisoformat(cutoff))
    marker = {'schema': 'cashflow-prefix-v1', 'prefix_count': len(prefix), 'as_of': cutoff,
            'last_id': prefix[-1]['id'], 'sha256': digest(json_text(prefix)),
            'balance_minor': None if state['balance'] is None else int(state['balance'] * 100),
            'pending_minor': None if state['pending_investment'] is None else int(state['pending_investment'] * 100)}
    if variable_tail:
        marker.update(schema='cashflow-prefix-v2', tail_count=tail_count)
    return marker


def cashflow_anchors(events, projection):
    anchors = set()
    cash = next((r for r in reversed(events) if r['kind'] not in NON_CASH_ANCHORS), None)
    if cash:
        anchors.add(cash['id'])
    if projection['pending_simulation_ids']:
        anchors.add(projection['pending_simulation_ids'][-1])
    return anchors


def retained_cash_rows(events, start, anchors):
    return [row for row in events[:start] if row['id'] in anchors] + events[start:]


def capture_cashflow_evidence(snapshot, valuation_date, capacity):
    events = snapshot['events']
    if len(events) <= min(CASHFLOW_TAIL, capacity):
        return None, events
    if not events:
        raise ValueError('ACCOUNT_REVISION_CAPACITY_EXCEEDED')
    anchors = cashflow_anchors(events, project_cashflow(snapshot, valuation_date))
    if len(events) > CASHFLOW_TAIL:
        start = len(events) - CASHFLOW_TAIL
        rows = retained_cash_rows(events, start, anchors | {events[start - 1]['id']})
        if len(rows) <= capacity:
            return cashflow_checkpoint(snapshot), rows
    # The complete immutable prefix is hash-bound. Preserve the identities used by
    # the cash and pending positions, then fit as much recent detail as possible.
    if len(anchors) > capacity:
        raise ValueError('CASHFLOW_CONTEXT_ANCHORS_EXCEED_CAPACITY')
    retained = set(anchors)
    tail_count = 0
    for row in reversed(events[-CASHFLOW_TAIL:]):
        if row['id'] not in retained and len(retained) >= capacity:
            break
        retained.add(row['id'])
        tail_count += 1
    return (cashflow_checkpoint(snapshot, tail_count=tail_count),
            retained_cash_rows(events, len(events) - tail_count, anchors))


def cashflow_evidence(snapshot, checkpoint, projection):
    events = snapshot['events']
    if checkpoint is None:
        return events, snapshot
    variable_tail = checkpoint.get('schema') == 'cashflow-prefix-v2'
    expected = (cashflow_checkpoint(snapshot, tail_count=checkpoint.get('tail_count'))
                if variable_tail else cashflow_checkpoint(snapshot))
    if checkpoint != expected:
        raise ValueError('Cashflow checkpoint differs from captured ledger')
    start = checkpoint['prefix_count']
    anchors = cashflow_anchors(events, projection)
    if not variable_tail:
        anchors.add(checkpoint['last_id'])
    rows = retained_cash_rows(events, start, anchors)
    return rows, {'schema_version': snapshot['schema_version'], 'checkpoint': checkpoint, 'events': rows}


def cashflow_inputs(context, snapshot, positions, *, captured_actual_revisions=(), unresolved_actual_simulations=(),
                    checkpoint=None):
    projection = project_cashflow(snapshot, context.valuation_date)
    events, evidence = cashflow_evidence(snapshot, checkpoint, projection)
    refs = tuple(RevisionRef('cashflow_event_revision', UUID(row['id']), 1) for row in events)
    dates = tuple(InputDate('account', reference, date.fromisoformat(row['as_of_date']))
        for row, reference in zip(events, refs))
    represented = {str(value) for value in captured_actual_revisions}
    missing_actual = set(projection['actual_revision_ids']) - represented
    if missing_actual:
        projection = {**projection, 'state': 'UNAVAILABLE',
            'missing_reasons': [*projection['missing_reasons'], 'CASH_RECONCILIATION_NOT_CAPTURED']}
    if unresolved_actual_simulations:
        projection = {**projection, 'state': 'UNAVAILABLE',
            'missing_reasons': [*projection['missing_reasons'], 'CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED']}
    metrics = {}
    for key, value in (('balance', projection['balance']), ('monthly_income', projection['monthly_income']),
                       ('monthly_expense', projection['monthly_expense']), ('pending_investment', projection['pending_investment'])):
        if key == 'pending_investment' and missing_actual:
            value = None
        metrics['cashflow.' + key] = make_metric(context, value, 'CNY', dates, refs,
            inputs={'policy': POLICY, 'snapshot': evidence, 'purpose': key,
                'captured_actual_revisions': sorted(represented)},
            reason=Reason.INPUT_MISSING if value is None else None)
    # Available cash replaces old balances only in new-policy captures. Fixed
    # expense facts remain a separate monthly denominator, never another debit.
    selected = tuple(p for p in positions if p.asset_class != 'cash' or p.cash_kind == 'FIXED_EXPENSE')
    if projection['state'] == 'READY':
        economic = [(row, reference) for row, reference in zip(events, refs)
            if row['kind'] not in NON_CASH_ANCHORS]
        # A simulated transfer creates a separate invested component. Anchor
        # available cash to its last cash fact while retaining the full dated
        # event vector, so both components keep distinct account identities.
        row, reference = economic[-1]
        selected += (ValuedPosition(reference, 'cash', projection['balance'], 'CNY', dates, refs,
            True, None, 'EMERGENCY', None, calculation_context_hash=context.input_hash),)
        if projection['pending_investment']:
            pending_id = projection['pending_simulation_ids'][-1]
            reference = next(r for r in refs if str(r.id) == pending_id)
            selected += (ValuedPosition(reference, 'cash', projection['pending_investment'], 'CNY', dates, refs,
                True, None, 'PENDING_INVESTMENT', None, calculation_context_hash=context.input_hash),)
    return selected, projection, metrics
