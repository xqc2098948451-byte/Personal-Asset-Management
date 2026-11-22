"""UDR-015 captured cash facts and explicit missing configuration, without I/O."""
from datetime import date, time, timedelta
from zoneinfo import ZoneInfo
from uuid import UUID

from pam.accounts.cashflow import project_cashflow
from pam.core.references import RevisionRef
from .allocation import ValuedPosition
from .context import InputDate, Reason, make_metric

POLICY = 'UDR015_CALCULATION_CLOSURE_V1'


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


def cashflow_checkpoint(snapshot):
    from .models import json_text
    from .context import digest
    events = snapshot['events']
    if len(events) <= CASHFLOW_TAIL:
        return None
    prefix = events[:-CASHFLOW_TAIL]
    cutoff = prefix[-1]['as_of_date']
    state = project_cashflow({'schema_version': snapshot['schema_version'], 'events': prefix}, date.fromisoformat(cutoff))
    return {'schema': 'cashflow-prefix-v1', 'prefix_count': len(prefix), 'as_of': cutoff,
            'last_id': prefix[-1]['id'], 'sha256': digest(json_text(prefix)),
            'balance_minor': None if state['balance'] is None else int(state['balance'] * 100),
            'pending_minor': None if state['pending_investment'] is None else int(state['pending_investment'] * 100)}


def cashflow_evidence(snapshot, checkpoint, projection):
    events = snapshot['events']
    if checkpoint is None:
        return events, snapshot
    if checkpoint != cashflow_checkpoint(snapshot):
        raise ValueError('Cashflow checkpoint differs from captured ledger')
    start = checkpoint['prefix_count']
    anchors = {checkpoint['last_id']}
    cash = next((r for r in reversed(events) if r['kind'] not in NON_CASH_ANCHORS), None)
    if cash:
        anchors.add(cash['id'])
    if projection['pending_simulation_ids']:
        anchors.add(projection['pending_simulation_ids'][-1])
    rows = [row for row in events[:start] if row['id'] in anchors] + events[start:]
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
