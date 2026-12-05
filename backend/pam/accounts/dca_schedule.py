"""One pure dated accrual/application projection for budget, simulation and checks.

Original natural dates retain the immutable revision that formed the amount.
Only reviewed OPEN days release accumulated applications; unknown evidence is
retained and blocks a later guessed execution. No weekday or fee fallback.
"""
from datetime import date, timedelta
from decimal import Decimal
from pam.core.values import INT64_MAX

POLICY = 'DCA_NATURAL_ACCRUAL_V1'


def revision_fact(row):
    return dict(revision_id=str(row.pk),as_of_date=row.as_of_date.isoformat(),
        effective_date=row.effective_date.isoformat(),active=row.active,amount_minor=row.amount_minor,
        frequency_kind=row.frequency_kind,purchase_terms=row.purchase_terms,
        **({'removed': True} if row.removed else {}))


def project_schedule(revisions, start, end, calendar_status, *, enabled=None, execute_on=None):
    from pam.jobs.cash_simulation import due_on
    from .dca_purchase import purchase_quote
    if type(start) is not date or type(end) is not date or end<start or (end-start).days>18600 or len(revisions)>4096:
        raise ValueError('Bounded explicit DCA window required.')
    applications, carry, unresolved, reasons, accrued = [], [], [], set(), {}
    removals = {date.fromisoformat(row['as_of_date']) for row in revisions if row.get('removed')}
    selected = None
    for offset in range((end-start).days+1):
        day=start+timedelta(days=offset)
        eligible=[row for row in revisions if date.fromisoformat(row['as_of_date'])<=day]
        if eligible:selected=eligible[-1]
        if day in removals:
            # End unapplied accrual. Persisted cash applications keep their own history.
            carry.clear()
            unresolved.clear()
            reasons.clear()
        if selected is None or selected.get('removed'):continue
        status=calendar_status(day)
        if status not in ('OPEN','CLOSED','UNKNOWN'):raise ValueError('Explicit calendar status required.')
        effective=date.fromisoformat(selected['effective_date'])
        active=selected['active'] and selected['amount_minor']>0 and day>=effective
        if enabled is not None:active=active and enabled(day,selected['revision_id'])
        due=active and due_on(selected['frequency_kind'],effective,day,subscription_status=status)
        if active and status=='UNKNOWN' and (due or selected['frequency_kind']=='WORKDAY'):
            reasons.add('DCA_CALENDAR_UNKNOWN')
            unresolved.append(dict(date=day.isoformat(),revision_id=selected['revision_id'],amount_minor=selected['amount_minor'],reason='DCA_CALENDAR_UNKNOWN'))
        if due:
            source=dict(date=day.isoformat(),revision_id=selected['revision_id'],amount_minor=selected['amount_minor'])
            carry.append(source)
            month=day.strftime('%Y-%m');accrued[month]=accrued.get(month,0)+selected['amount_minor']
            if accrued[month]>INT64_MAX:raise ValueError('DCA amount exceeds exact bound.')
        if status=='OPEN' and carry and not reasons and (execute_on is None or execute_on(day)):
            gross=sum(row['amount_minor'] for row in carry)
            if gross>INT64_MAX:raise ValueError('DCA amount exceeds exact bound.')
            quote=purchase_quote(format(Decimal(gross)/100,'f'),selected.get('purchase_terms'))
            application=dict(date=day.isoformat(),amount_minor=gross,revision_id=selected['revision_id'],
                origins=carry,quote=quote,purchase_terms=selected.get('purchase_terms'))
            applications.append(application)
            carry=[]
    if carry:unresolved.extend(dict(row,reason='DCA_CALENDAR_UNKNOWN' if reasons else 'DCA_NEXT_OPEN_PENDING') for row in carry)
    return dict(policy=POLICY,state='UNKNOWN' if reasons else 'READY',applications=applications,
        accrued_by_month=accrued,unresolved=unresolved,reasons=sorted(reasons))


def plan_histories(owner_id, *, captured_at=None):
    """Capture immutable histories, never use a later plan to rewrite old dates."""
    from .models import DCAPlanRevision
    rows=DCAPlanRevision.objects.filter(plan__owner_id=owner_id).select_related('plan__fund','plan__holding','confirmation').order_by('confirmation__published_generation')
    if captured_at is not None:rows=rows.filter(created_at__lte=captured_at)
    histories={}
    for row in rows[:4097]:
        plan=row.plan
        group=histories.setdefault(str(plan.pk),dict(plan_id=str(plan.pk),module=plan.module,code=plan.fund.fund_code,
            bucket=plan.holding.bucket if plan.holding_id else None,revisions=[]))
        fact=revision_fact(row)
        if plan.holding_id and plan.holding.archived_at is not None and (captured_at is None or plan.holding.archived_at<=captured_at):
            # Archive writes its own inactive revision. Keep earlier accrual intact.
            if row.created_at>=plan.holding.archived_at:fact['active']=False
        group['revisions'].append(fact)
    if sum(len(p['revisions']) for p in histories.values())>4096:raise ValueError('DCA history exceeds bound.')
    return histories


def simulation_schedule(plan, events, end, *, calendar_status=None, consumed=frozenset()):
    from pam.market.trading_calendars import evaluate_dca_subscription
    signals=[r for r in events if r['plan_id']==plan['plan_id'] and r['kind'] in ('SIMULATION_PLAN','DISABLE_SIMULATION_PLAN')]
    if not signals:return None
    start=date.fromisoformat(signals[0]['as_of_date'])
    def enabled(day,revision):
        eligible=[r for r in signals if date.fromisoformat(r['as_of_date'])<=day]
        return bool(day.isoformat() not in consumed and eligible and eligible[-1]['kind']=='SIMULATION_PLAN'
            and eligible[-1]['plan_revision_id']==revision)
    return project_schedule(plan['revisions'],start,end,
        (calendar_status or (lambda day:evaluate_dca_subscription(plan['module'],plan['code'],plan['bucket'],day).status)),enabled=enabled,
        execute_on=lambda day:day==end or any(r['kind']=='SIMULATED_INVESTMENT' and r['plan_id']==plan['plan_id'] and r['as_of_date']==day.isoformat() for r in events))


def source_label(application):
    """Compact immutable source ranges; never silently truncate provenance."""
    import json
    ranges=[]
    for row in application['origins']:
        if ranges and ranges[-1][0]==row['revision_id'] and ranges[-1][3]==row['amount_minor'] and date.fromisoformat(row['date'])==date.fromisoformat(ranges[-1][2])+timedelta(days=1):
            ranges[-1][2]=row['date']
        else:ranges.append([row['revision_id'],row['date'],row['date'],row['amount_minor']])
    value='DCA1:'+json.dumps(ranges,separators=(',',':'))
    if len(value)>160:raise ValueError('DCA_SOURCE_REVIEW_REQUIRED')
    return value


def simulation_accrual_days(event):
    sources = source_dates(event.get('label'), event['amount_minor'])
    # Pre-DCA1 simulations represented one dated plan amount.
    return {day for _, day, _ in sources} if sources else {event['as_of_date']}


def consumed_accrual_days(owner_id, *, plan_id=None, events=None, captured_at=None, through=None):
    """Read both ledgers under the caller's snapshot or serialized writer."""
    from .models import DCADeductionRecord

    if events is None:
        from .cashflow import snapshot_cashflow
        events = snapshot_cashflow(owner_id, date.max)['events']
    consumed = {}
    for event in events:
        identity = event['plan_id']
        if event['kind'] == 'SIMULATED_INVESTMENT' and (plan_id is None or identity == str(plan_id)):
            consumed.setdefault(identity, set()).update(simulation_accrual_days(event))
    rows = DCADeductionRecord.objects.filter(plan__owner_id=owner_id)
    if plan_id is not None:
        rows = rows.filter(plan_id=plan_id)
    if captured_at is not None:
        rows = rows.filter(created_at__lte=captured_at)
    if through is not None:
        rows = rows.filter(deduction_date__lte=through)
    for identity, day in rows.exclude(status=DCADeductionRecord.Status.SKIPPED).values_list('plan_id', 'deduction_date'):
        # Cancellation and reversal keep the original consumption identity.
        consumed.setdefault(str(identity), set()).add(day.isoformat())
    return consumed


def _budget_simulation_sources(plan, events, as_of, applications, calendar_status):
    """Match cash debits and unpaid simulated accruals to their immutable natural dates."""
    today = as_of.isoformat()
    events = [row for row in events if row['plan_id'] == plan['plan_id'] and row['as_of_date'] <= today]
    scheduled = {row['date']: row['origins'] for row in applications}
    paid = set()
    for event in events:
        if event['kind'] != 'SIMULATED_INVESTMENT':
            continue
        sources = source_dates(event.get('label'), event.get('amount_minor'))
        if sources:
            paid.update((revision, day) for revision, day, _ in sources)
        elif event.get('plan_revision_id'):
            # Before source ranges were recorded, a debit was one dated plan amount.
            paid.add((event['plan_revision_id'], event['as_of_date']))
        else:
            paid.update((r['revision_id'], r['date']) for r in scheduled.get(event['as_of_date'], ()))
    simulation = simulation_schedule(plan, events, as_of, calendar_status=calendar_status)
    pending = {}
    if simulation:
        for row in simulation['applications']:
            pending.update(((r['revision_id'], r['date']), r['amount_minor']) for r in row['origins'])
        pending.update(((r['revision_id'], r['date']), r['amount_minor']) for r in simulation['unresolved']
                       if r['reason'] == 'DCA_NEXT_OPEN_PENDING')
        for key in paid:
            pending.pop(key, None)
    return paid, pending, simulation['reasons'] if simulation else []


def project_budget(plans, as_of, end, events, calendar_status, *, consumed=None):
    """Calendar-aware amounts from real plans. Manual budget fields are ignored.

    Accrual and application month are separate. Remaining reserves current-day
    and future applications plus any not-yet-open carry, once; a simulated
    application already debited today is excluded from the remaining reserve.
    """
    from calendar import monthrange
    from .financial_state import add_months
    first=as_of.replace(day=1)
    start=add_months(first,-1)
    end=end.replace(day=monthrange(end.year,end.month)[1])
    months={}
    month=first
    while month<=end:
        months[month.strftime('%Y-%m')]=dict(accrued_minor=0,application_minor=0,remaining_minor=0,state='READY',reasons=[])
        month=add_months(month,1)
    unresolved=[]
    prepaid={}
    current_month = as_of.strftime('%Y-%m')
    current = months[current_month]
    for plan in plans:
        result=project_schedule(plan['revisions'],start,end,lambda day:calendar_status(plan,day))
        paid, current_sources, simulation_reasons = _budget_simulation_sources(
            plan, events, as_of, result['applications'], lambda day: calendar_status(plan, day))
        paid_days = None if consumed is None else consumed.get(plan['plan_id'], set())
        def already_paid(key):
            return key in paid if paid_days is None else key[1] in paid_days
        if paid_days is not None:
            current_sources = {key: value for key, value in current_sources.items() if not already_paid(key)}
        if simulation_reasons:
            current.update(state='UNKNOWN', application_minor=None, remaining_minor=None, reasons=simulation_reasons)
        for month,amount in result['accrued_by_month'].items():
            if month in months:months[month]['accrued_minor']+=amount
        for row in result['applications']:
            month=row['date'][:7]
            if month not in months:continue
            if months[month]['application_minor'] is not None:months[month]['application_minor']+=row['amount_minor']
            if row['date'] < as_of.isoformat():
                continue
            for origin in row['origins']:
                key = (origin['revision_id'], origin['date'])
                amount = origin['amount_minor']
                if not already_paid(key) and (month == current_month or origin['date'][:7] <= current_month):
                    current_sources[key] = amount
                if month > current_month:
                    if already_paid(key) or key in current_sources:
                        prepaid[month] = prepaid.get(month, 0) + amount
                    elif months[month]['remaining_minor'] is not None:
                        months[month]['remaining_minor'] += amount
        for row in result['unresolved']:
            month = max(current_month, row['date'][:7])
            unresolved.append(dict(row,plan_id=plan['plan_id']))
            target=months[month]
            if row['reason']=='DCA_CALENDAR_UNKNOWN':
                target.update(state='UNKNOWN',application_minor=None,remaining_minor=None)
                target['reasons']=['DCA_CALENDAR_UNKNOWN']
            elif not already_paid((row['revision_id'], row['date'])):
                if month == current_month:
                    current_sources[(row['revision_id'], row['date'])] = row['amount_minor']
                elif target['remaining_minor'] is not None:
                    target['remaining_minor'] += row['amount_minor']
        if current['remaining_minor'] is not None:
            current['remaining_minor'] += sum(current_sources.values())
        if result['state']=='UNKNOWN':
            unknown_month=min(r['date'][:7] for r in result['unresolved'] if r['reason']=='DCA_CALENDAR_UNKNOWN')
            for key,target in months.items():
                if key<unknown_month:continue
                target.update(state='UNKNOWN',application_minor=None,remaining_minor=None,reasons=result['reasons'])
    for key,row in months.items():
        row['reserve_minor']=None if row['application_minor'] is None else row['application_minor']-prepaid.get(key,0)
        if any(value is not None and not 0<=value<=INT64_MAX for field,value in row.items() if field.endswith('_minor')):
            raise ValueError('DCA budget exceeds exact nonnegative bounds.')
    return dict(policy=POLICY,as_of=as_of.isoformat(),months=months,unresolved=unresolved)


def capture_budget(owner_id, as_of, *, captured_at=None, events=(), end=None, consumed=None):
    from calendar import monthrange
    from pam.market.trading_calendars import evaluate_dca_subscription
    if end is None:end=as_of.replace(day=monthrange(as_of.year,as_of.month)[1])
    plans=list(plan_histories(owner_id,captured_at=captured_at).values())
    from pam.market.calendar_runtime import snapshot_context
    with snapshot_context(captured_at):
        return project_budget(plans,as_of,end,events,
            lambda plan,day:evaluate_dca_subscription(plan['module'],plan['code'],plan['bucket'],day).status,
            consumed=consumed)


def source_dates(label, amount_minor):
    import json
    if not isinstance(label,str) or not label.startswith('DCA1:'):return None
    rows=json.loads(label[5:]);sources=[]
    if not isinstance(rows,list) or not rows:raise ValueError('DCA source ranges required.')
    for revision,start,end,minor in rows:
        from uuid import UUID
        if str(UUID(revision))!=revision or type(minor) is not int or minor<=0:raise ValueError('Invalid DCA sources.')
        first,last=date.fromisoformat(start),date.fromisoformat(end)
        if last<first or (last-first).days>18600:raise ValueError('Invalid DCA source dates.')
        sources.extend((revision,(first+timedelta(days=n)).isoformat(),minor) for n in range((last-first).days+1))
    if sum(r[2] for r in sources)!=amount_minor or len({r[1] for r in sources})!=len(sources):raise ValueError('DCA source total differs.')
    return sources
