"""Existing valuation-slot cash simulation; no new timer, source or real trade."""
import calendar
from datetime import date
from zoneinfo import ZoneInfo


def due_on(kind, effective_date, day, *, subscription_status=None):
    if type(day) is not date or type(effective_date) is not date or kind not in ('DAILY','WORKDAY','WEEKLY','MONTHLY'):
        raise ValueError('An explicit dated existing DCA frequency is required.')
    if kind == 'WORKDAY' and subscription_status not in ('OPEN', 'CLOSED', 'UNKNOWN'):
        raise ValueError('A reviewed fund subscription calendar decision is required for workday DCA.')
    if day < effective_date:
        return False
    return (kind == 'DAILY' or kind == 'WORKDAY' and subscription_status == 'OPEN'
        or kind == 'WEEKLY' and day.weekday() == effective_date.weekday()
        or kind == 'MONTHLY' and day.day == min(effective_date.day, calendar.monthrange(day.year, day.month)[1]))


def eligible_plans(projection, plans, day):
    if projection['state'] != 'READY':
        return []
    enabled = {p['plan_id']:p for p in projection.get('simulation_plans', ()) if p['enabled']}
    from pam.market.trading_calendars import evaluate_dca_subscription

    due = []
    for plan in plans:
        selected = enabled.get(plan['plan_id'])
        if (not plan['active'] or selected is None or
                plan['revision_id'] != selected['plan_revision_id'] or
                date.fromisoformat(selected['as_of_date']) > day):
            continue
        if plan['module']=='gold':
            from pam.market.gold_catalog import catalog
            if (catalog()['shares'].get(plan['code'],{}).get('group')=='gold_qdii'
                    and evaluate_dca_subscription('gold',plan['code'],None,day).status!='OPEN'):
                continue
        status = (evaluate_dca_subscription(plan['module'], plan['code'], plan.get('bucket'), day).status
                  if plan['frequency_kind'] == 'WORKDAY' and day >= date.fromisoformat(plan['effective_date'])
                  else 'UNKNOWN')
        if due_on(plan['frequency_kind'], date.fromisoformat(plan['effective_date']), day,
                  subscription_status=status):
            due.append(plan)
    return due


def process_due_simulations(owner, context, *, at, guard):
    """No setup means no cash writes. Changed plans require a fresh explicit opt-in.

    Closed or unknown subscription days are skipped; past days are not backfilled.
    Unknown/suspended/limited purchase permission requires manual review and never
    silently reduces the plan amount. Event writes share the job's fencing check.
    """
    from pam.accounts.cashflow import snapshot_cashflow, project_cashflow, record_cashflow
    from pam.accounts.errors import ConfirmationError
    from pam.calculation.inputs import account_inputs
    from pam.calculation.publication import CurrentAssessmentView
    from pam.core.transactions import read_generation
    from pam.jobs.scheduler import _check_context
    from pam.core.values import require_utc
    from pam.market.calculation_closure_scope import require_live_setting
    require_utc(at)
    day = at.astimezone(ZoneInfo('Asia/Shanghai')).date()
    guard()
    snapshot = snapshot_cashflow(owner.pk, day, valuation_at=at)
    projected = project_cashflow(snapshot, day)
    if projected['state'] != 'READY' or not any(p['enabled'] for p in projected['simulation_plans']):
        return {'status':'UNSET', 'recorded':0, 'skipped':[]}
    plans = []
    account_rows = account_inputs(owner.pk)
    buckets = {row['entity']['id']: row['entity']['bucket'] for row in account_rows
               if row['reference']['entity_type'] == 'holding_revision' and row['entity'].get('module') == 'equity'}
    for row in account_rows:
        if row['reference']['entity_type'] == 'dca_plan_revision':
            plans.append({**row['data'], 'plan_id':row['entity']['id'], 'revision_id':row['reference']['id'],
                'code':row['entity']['fund_code'], 'module':row['entity']['module'],
                'bucket':buckets.get(row['entity'].get('holding_id'))})
    current = CurrentAssessmentView(owner.pk).get()
    constraints = (current or {}).get('rebalance_assessment', {}).get('execution_constraints', [])
    by_code = {r['code']:r for r in constraints}
    spent = {(r['plan_id'],r['as_of_date']) for r in snapshot['events'] if r['kind']=='SIMULATED_INVESTMENT'}
    recorded, skipped = 0, []
    def write_guard():
        _check_context(context)
        require_live_setting()
    for plan in eligible_plans(projected, plans, day):
        if (plan['plan_id'],day.isoformat()) in spent:
            continue
        constraint = by_code.get(plan['code'])
        if current is None or current['valuation_date'] != day.isoformat() or constraint is None or constraint['state'] != 'NORMAL':
            skipped.append({'plan_id':plan['plan_id'], 'reason':'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'})
            continue
        guard()
        try:
            record_cashflow(owner=owner, value=dict(kind='SIMULATED_INVESTMENT', as_of_date=day.isoformat(),
                amount=None, label='按已启用定投计划模拟扣款', simulation_id=None, actual_revision_id=None,
                plan_id=plan['plan_id'], base_generation=read_generation(),
                idempotency_key='dca-simulation:'+plan['plan_id']+':'+day.isoformat()),
                write_guard=write_guard)
            recorded += 1
        except ConfirmationError as exc:
            skipped.append({'plan_id':plan['plan_id'], 'reason':exc.code})
    guard()
    return {'status':'CHECKED', 'recorded':recorded, 'skipped':skipped}
